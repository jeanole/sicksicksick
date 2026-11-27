"""The Warteschlange as a planning board: grouping, ordering, runs and drops (pure logic).

The data lives in order_plan and queue_item (db.py); Portal (service.py) reads the source records,
calls these functions and writes the result. Nothing here touches the database.

    effective template = once_template_name or item template_name or order template
                         or the part's only template, else none ("Ohne Vorlage")
    sort key           = by hand first (hand_rank), then laser date (none last), order, position

One priority for the whole queue: hand ranks are comparable across templates. Each template's
items are cut into runs in that order; the runs are listed by their first item ("runs" in the
plan), so the queue shows runs in the order they are wanted, whatever their template.
"""

from __future__ import annotations

import datetime as dt
from typing import Callable, Dict, List, Optional, Sequence

# Two ranks closer than this: the ranked items of the group are numbered 1, 2, 3 ... again.
MIN_GAP = 1e-6


def effective_template(once: Optional[str], item: Optional[str], order: Optional[str],
                       part_only: Optional[str]) -> Optional[str]:
    return once or item or order or part_only or None


def position_key(position: str) -> tuple:
    p = str(position or "")
    try:
        return (0, int(p), p)
    except ValueError:
        return (1, 0, p)


def sort_key(item: Dict) -> tuple:
    rank, date = item.get("hand_rank"), item.get("laser_date")
    return (rank is None, rank if rank is not None else 0.0, date is None, date or "",
            item.get("order_no") or "", position_key(item.get("position")))


def due(laser_date: Optional[str], today: Optional[dt.date] = None) -> Optional[str]:
    if not laser_date:
        return None
    today = (today or dt.date.today()).isoformat()
    if laser_date < today:
        return "overdue"
    if laser_date == today:
        return "today"
    return None


def valid_date(s: Optional[str]) -> Optional[str]:
    """'YYYY-MM-DD' or None; raises ValueError otherwise."""
    if s is None or str(s).strip() == "":
        return None
    # Stored zero-padded ("2026-9-1" -> "2026-09-01"): due dates are compared as text.
    return dt.datetime.strptime(str(s).strip(), "%Y-%m-%d").date().isoformat()


def build_groups(items: List[Dict], group_info: Callable[[Optional[str]], Dict]) -> List[Dict]:
    """Group items by effective template, sort, cut into runs by the template's capacity.

    group_info(name) -> {"template_id", "version", "capacity", "layout_error"}.
    """
    by_name: Dict[Optional[str], List[Dict]] = {}
    for it in items:
        by_name.setdefault(it["template_name"], []).append(it)
    groups = []
    for name, its in by_name.items():
        its.sort(key=sort_key)
        info = group_info(name)
        cap = max(1, int(info.get("capacity") or 1))
        runs = [{"index": i // cap, "items": its[i:i + cap]} for i in range(0, len(its), cap)]
        groups.append({"template_name": name, "template_id": info.get("template_id"),
                       "version": info.get("version"), "capacity": cap,
                       "layout_error": info.get("layout_error"), "runs": runs})
    groups.sort(key=lambda g: (g["template_name"] is None, sort_key(g["runs"][0]["items"][0])))
    return groups


def global_order(groups: List[Dict]) -> List[Dict]:
    """Every item of the queue in priority order (items of "Ohne Vorlage" last)."""
    its = [it for g in groups if g["template_name"] is not None for r in g["runs"] for it in r["items"]]
    its.sort(key=sort_key)
    return its + [it for g in groups if g["template_name"] is None for r in g["runs"] for it in r["items"]]


def flat_runs(groups: List[Dict]) -> List[Dict]:
    """All runs of all templates in the order they are wanted (by their first item)."""
    out = []
    for g in groups:
        for r in g["runs"]:
            out.append({"template_name": g["template_name"], "template_id": g["template_id"],
                        "version": g["version"], "capacity": g["capacity"], "layout_error": g["layout_error"],
                        "index": r["index"], "runs_of_template": len(g["runs"]), "items": r["items"]})
    out.sort(key=lambda r: (r["template_name"] is None, sort_key(r["items"][0])))
    return out


def into_run(order: Sequence[Dict], moved: Sequence[str], run_index: int, capacity: int) -> tuple:
    """(before_ref, after_ref) that puts the moved items into run run_index of one template.

    order: the template's items in priority order. They take the run's last places; what no
    longer fits moves on to the next run. run_index >= the number of runs: after the last item.
    Both None: the template has no other items.
    """
    if run_index < 0:
        raise PlaceError("run_index must be 0 or more")
    moved_set = set(moved)
    rest = [it["ref"] for it in order if it["ref"] not in moved_set]
    cap = max(1, int(capacity or 1))
    p = min(len(rest), max(run_index * cap, (run_index + 1) * cap - len(moved)))
    if p < len(rest):
        return rest[p], None
    return None, (rest[-1] if rest else None)


def matches(item: Dict, q: str) -> bool:
    q = (q or "").strip().lower()
    if not q:
        return True
    hay = [item.get("order_no"), item.get("ref"), item.get("part_type"), item.get("position"),
           item.get("template_name")] + list((item.get("values") or {}).values())
    return any(q in str(h).lower() for h in hay if h)


def filter_groups(groups: List[Dict], q: str) -> List[Dict]:
    """Keep the runs as cut from the whole queue; show only the matching items."""
    if not (q or "").strip():
        return groups
    out = []
    for g in groups:
        runs = []
        for r in g["runs"]:
            its = [it for it in r["items"] if matches(it, q)]
            if its:
                runs.append({"index": r["index"], "items": its})
        if runs:
            out.append(dict(g, runs=runs))
    return out


def filter_runs(runs: List[Dict], q: str) -> List[Dict]:
    if not (q or "").strip():
        return runs
    out = []
    for r in runs:
        its = [it for it in r["items"] if matches(it, q)]
        if its:
            out.append(dict(r, items=its))
    return out


class PlaceError(ValueError):
    pass


def place(order: Sequence[Dict], runs: Sequence[Sequence[str]], moved: Sequence[str],
          before_ref: Optional[str] = None, after_ref: Optional[str] = None,
          run_index: Optional[int] = None, capacity: Optional[int] = None) -> Dict[str, float]:
    """New hand_rank values for a drop into one group.

    order: the target group's items in shown order (dicts with "ref" and "hand_rank"), moved
    items included if they are in it already. runs: the refs of each run as shown. moved: the
    refs dropped, in the order they keep. Exactly one of before_ref / after_ref / run_index
    (len(runs) = end of the group). With capacity, run_index puts the moved items into that run:
    they take its last places and what no longer fits moves on to the next run. Without it, after
    the last item of that run.

    Placing relative to an item not placed by hand first ranks every item from the top of the
    group down to and including that item, in their current order. Returns {ref: rank} for the
    moved items and every item whose rank changes.
    """
    if sum(x is not None for x in (before_ref, after_ref, run_index)) != 1:
        raise PlaceError("give exactly one of before_ref, after_ref, run_index")
    moved = list(moved)
    moved_set = set(moved)
    if before_ref in moved_set or after_ref in moved_set:
        raise PlaceError("an item cannot be placed next to itself")
    rest = [it for it in order if it["ref"] not in moved_set]
    idx = {it["ref"]: i for i, it in enumerate(rest)}
    if before_ref is not None:
        p = idx[before_ref]
        anchor = p
    elif after_ref is not None:
        p = idx[after_ref] + 1
        anchor = p - 1
    else:
        if run_index < 0:
            raise PlaceError("run_index must be 0 or more")
        if run_index >= len(runs):
            p = len(rest)
        elif capacity:
            # Runs are cut from the final order every `capacity` items: land inside run_index.
            p = min(len(rest), max(run_index * capacity, (run_index + 1) * capacity - len(moved)))
        else:
            p = 0
            for k in range(run_index, -1, -1):
                left = [r for r in runs[k] if r not in moved_set and r in idx]
                if left:
                    p = idx[left[-1]] + 1
                    break
        anchor = p - 1

    ranks: Dict[str, float] = {}
    top = max([it["hand_rank"] for it in rest if it["hand_rank"] is not None] or [0.0])
    for i in range(0, anchor + 1):
        if rest[i]["hand_rank"] is None:
            top += 1.0
            ranks[rest[i]["ref"]] = top

    def rank_of(i):
        return ranks.get(rest[i]["ref"], rest[i]["hand_rank"])

    def bounds():
        return (rank_of(p - 1) if p > 0 else None), (rank_of(p) if p < len(rest) else None)

    n = len(moved)
    lo, hi = bounds()
    if lo is not None and hi is not None and (hi - lo) / (n + 1) < MIN_GAP:
        k = 0
        for i in range(len(rest)):  # the ranked items come first in a group's order
            if rank_of(i) is None:
                break
            k += 1
            ranks[rest[i]["ref"]] = float(k)
        lo, hi = bounds()
    if lo is None and hi is None:
        vals = [1.0 + i for i in range(n)]
    elif lo is None:
        vals = [hi - (n - i) for i in range(n)]
    elif hi is None:
        vals = [lo + 1.0 + i for i in range(n)]
    else:
        step = (hi - lo) / (n + 1)
        vals = [lo + step * (i + 1) for i in range(n)]
    for ref, v in zip(moved, vals):
        ranks[ref] = v
    return ranks
