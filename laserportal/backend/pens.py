"""Pens of a template version: what the agent read from the .ezd, set against the previous version.

A pen's settings (power, speed, frequency, ...) are stored in the .ezd itself, so they belong to a
template version; the objects only name a pen number. The portal shows them and says what changed
between versions. The file is never changed: the station may only change a pen for one run, within
the ranges set here (docs/sdk-notes.md "Pen parameters").
"""

from __future__ import annotations

from typing import Dict, List, Optional

# The settings shown in the portal, in this order; the rest are kept and compared all the same.
SHOWN = ("power", "speed", "freq", "q_pulse", "loops", "jump_speed")
# How a setting is written in change notes (unit as the SDK gives it).
UNITS = {"power": "%", "speed": "mm/s", "freq": "Hz", "q_pulse": "µs", "jump_speed": "mm/s", "current": "A",
         "start_tc": "µs", "laser_off_tc": "µs", "end_tc": "µs", "poly_tc": "µs", "jump_pos_tc": "µs",
         "jump_dist_tc": "µs", "end_comp": "mm", "acc_dist": "mm", "point_time": "ms", "fly_speed": "mm/s"}


def _same(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(float(a) - float(b)) <= 1e-9 * max(1.0, abs(float(a)), abs(float(b)))
    return a == b


def changes(old: Optional[Dict], new: Dict) -> Dict[str, List]:
    """Settings of one pen that differ: {field: [old, new]} (name and on/off included)."""
    if old is None:
        return {}
    out = {}
    for k in sorted(set(old.get("params") or {}) | set(new.get("params") or {})):
        a, b = (old.get("params") or {}).get(k), (new.get("params") or {}).get(k)
        if not _same(a, b):
            out[k] = [a, b]
    for k in ("name", "disabled"):
        if old.get(k) is not None and new.get(k) is not None and old.get(k) != new.get(k):
            out[k] = [old.get(k), new.get(k)]
    return out


def table(pens: Optional[List[Dict]], entities: Optional[List[Dict]], prev: Optional[List[Dict]]) -> List[Dict]:
    """One row per pen the objects use: its settings, the objects, and what changed against PREV
    (the previous version's pens; None = nothing to compare with)."""
    if not pens:
        return []
    by_pen: Dict[int, List[str]] = {}
    for e in entities or []:
        if e.get("pen") is not None:
            by_pen.setdefault(e["pen"], []).append(e.get("name") or "")
    before = {p["no"]: p for p in prev or []}
    rows = []
    for p in sorted(pens, key=lambda p: p["no"]):
        names = by_pen.get(p["no"], [])
        rows.append({"no": p["no"], "name": p.get("name"), "disabled": p.get("disabled"), "params": p.get("params") or {},
                     "objects": sorted(n for n in names if n), "unnamed": sum(1 for n in names if not n),
                     "changed": changes(before.get(p["no"]), p) if prev is not None else {},
                     "new": prev is not None and p["no"] not in before})
    return rows


def warnings(rows: List[Dict]) -> List[Dict]:
    """A pen switched off in the .ezd: its objects are not marked."""
    return [{"code": "pen_disabled", "pen": r["no"], "objects": r["objects"], "unnamed": r["unnamed"]}
            for r in rows if r.get("disabled")]


def _fmt(field: str, v) -> str:
    if isinstance(v, bool) or v is None:
        return str(v)
    if isinstance(v, float):
        v = round(v, 3)
        v = int(v) if v == int(v) else v
    unit = UNITS.get(field)
    return "%s %s" % (v, unit) if unit else str(v)


def adjustable(rows: List[Dict], limits: Dict) -> List[Dict]:
    """The pens the station may change for a run: those with a range set and switched on, with the
    template's values of the adjustable settings and the ranges."""
    from ..common.pens import ADJUSTABLE

    out = []
    for r in rows:
        lim = {f: rng for f, rng in (limits or {}).get(str(r["no"]), {}).items() if f in ADJUSTABLE}
        if lim and not r.get("disabled"):
            out.append({"no": r["no"], "name": r.get("name"), "objects": r["objects"], "unnamed": r["unnamed"],
                        "params": {f: r["params"].get(f) for f in ADJUSTABLE}, "limits": lim})
    return out


def carry_limits(limits: Optional[Dict], old_pens: Optional[List[Dict]], new_pens: Optional[List[Dict]]):
    """The station ranges of a version, as a new version of the file may take them over.

    A range was set against the pen's value in the old file: it is kept only where the new file has
    the same pen, switched on, with that setting unchanged. Returns (kept, dropped): kept as
    {"1": {"power": [60, 90]}}, dropped as ["pen 1 power", ...] (pens unknown: all dropped).
    """
    old = {p["no"]: p for p in old_pens or []}
    new = {p["no"]: p for p in new_pens or []}
    kept: Dict[str, Dict[str, list]] = {}
    dropped: List[str] = []
    for no in sorted(limits or {}, key=int):
        a, b = old.get(int(no)), new.get(int(no))
        for f, rng in sorted((limits[no] or {}).items()):
            if a and b and not b.get("disabled") and _same((a.get("params") or {}).get(f),
                                                           (b.get("params") or {}).get(f)):
                kept.setdefault(no, {})[f] = rng
            else:
                dropped.append("pen %s %s" % (no, f))
    return kept, dropped


def run_note(changes: Optional[Dict]) -> str:
    """For the mark log: pen settings changed for this run, '' if none.
    changes: {"1": {"power": [template value, value used]}} as the agent reports them."""
    parts = []
    for no in sorted(changes or {}, key=int):
        for k, (a, b) in sorted(changes[no].items()):
            parts.append("pen %s %s %s (template %s)" % (no, k, _fmt(k, b), _fmt(k, a)))
    return "pens changed for this run: " + ", ".join(parts) if parts else ""


def note(rows: List[Dict], prev_version: Optional[int]) -> str:
    """For the change log: what the new version changes in the pens, '' if nothing."""
    parts = []
    for r in rows:
        if r["new"]:
            parts.append("pen %d new" % r["no"])
        for k, (a, b) in sorted(r["changed"].items()):
            parts.append("pen %d %s %s -> %s" % (r["no"], k, _fmt(k, a), _fmt(k, b)))
    if not parts or prev_version is None:
        return ""
    return "pens against v%d: %s" % (prev_version, ", ".join(parts))
