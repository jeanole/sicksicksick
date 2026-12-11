"""The template editor's changes to an .ezd, and the check that the saved file keeps everything else.

A change ("op") is one of
    {"op": "name",     "index": 3, "to": "LOGO"}          name an unnamed object (index in the base file)
    {"op": "rename",   "name": "T1", "to": "SERIAL"}
    {"op": "text",     "name": "TITLE", "text": "Typenschild"}   a text object's text (fixed text)
    {"op": "move",     "name": "LOGO", "dx": 1.5, "dy": -2}      mm
    {"op": "rotate",   "name": "LOGO", "angle": 90}             degrees, counter-clockwise, about its centre
    {"op": "scale",    "name": "LOGO", "sx": 1.2, "sy": 1.2}     about its centre
    {"op": "pen",      "name": "LOGO", "pen": 2}
    {"op": "delete",   "name": "OLD"}
    {"op": "add_text", "name": "NOTE", "text": "Made in Germany", "x": 0, "y": -20, "pen": 0, "height": 3}
                                                                 centre on (x, y); height mm (optional)
    {"op": "pen_set",  "pen": 1, "values": {"power": 60, "speed": 800}}
                                                                 a pen's own settings (common/pens.py: power,
                                                                 speed, freq, loops); every object with that
                                                                 pen changes with it

"name" ops are applied first, then the others in the order given (a rename is seen by the ops after it).

expect() checks the ops against the objects of the base file and says what the saved file must
hold; differences() compares that with what the saved file, loaded again, holds. Anything the DLL
changed that was not asked for is a difference: the file is then not used.
"""

from __future__ import annotations

import copy
import math
import re
from typing import Dict, List, Optional

from . import pens as pen_rules

OPS = ("name", "rename", "text", "move", "rotate", "scale", "pen", "delete", "add_text", "pen_set")
NAME_RE = re.compile(r"[A-Za-z0-9_\-]{1,60}")
MOVE_LIMIT_MM = 1000.0
SCALE_MIN, SCALE_MAX = 0.01, 100.0
TEXT_MAX = 255  # the DLL's text buffers
BOX_TOL_MM = 0.01


class EditError(ValueError):
    """An op that cannot be applied (the message says which and why)."""


def _num(op: Dict, key: str, default=None) -> float:
    v = op.get(key, default)
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise EditError("%s: %s must be a number" % (op.get("op"), key))
    if not math.isfinite(v):
        raise EditError("%s: %s must be a finite number" % (op.get("op"), key))
    return v


def _new_name(op: Dict, key: str = "to") -> str:
    n = op.get(key)
    if not isinstance(n, str) or not NAME_RE.fullmatch(n):
        raise EditError("%s: name %r: letters, digits, - and _ only (1-60)" % (op.get("op"), n))
    return n


def _text(op: Dict) -> str:
    t = op.get("text")
    if not isinstance(t, str) or not t or "\x00" in t or len(t) > TEXT_MAX:
        raise EditError("%s: the text must be 1-%d characters" % (op.get("op"), TEXT_MAX))
    return t


def normalise(ops: List[Dict]) -> List[Dict]:
    """The ops checked one by one (types, ranges), "name" ops first. Raises EditError."""
    if not isinstance(ops, list) or not ops:
        raise EditError("no changes")
    out = []
    for raw in ops:
        if not isinstance(raw, dict) or raw.get("op") not in OPS:
            raise EditError("unknown change %r" % (raw.get("op") if isinstance(raw, dict) else raw))
        k = raw["op"]
        o = {"op": k}
        if k == "name":
            try:
                o["index"] = int(raw.get("index"))
            except (TypeError, ValueError):
                raise EditError("name: index must be a whole number")
            o["to"] = _new_name(raw)
        elif k == "add_text":
            o["name"] = _new_name(raw, "name")
            o["text"] = _text(raw)
            o["x"], o["y"] = _num(raw, "x", 0.0), _num(raw, "y", 0.0)
            if abs(o["x"]) > MOVE_LIMIT_MM or abs(o["y"]) > MOVE_LIMIT_MM:
                raise EditError("add_text: position beyond %.0f mm" % MOVE_LIMIT_MM)
            o["pen"] = int(_num(raw, "pen", 0))
            if raw.get("height") not in (None, ""):
                o["height"] = _num(raw, "height")
                if not 0.1 <= o["height"] <= 200:
                    raise EditError("add_text: height must be 0.1-200 mm")
        elif k == "pen_set":
            o["pen"] = int(_num(raw, "pen"))
            values = raw.get("values")
            if not isinstance(values, dict) or not values:
                raise EditError("pen_set: which settings (values)?")
            try:
                o["values"] = {f: pen_rules.clean(f, v) for f, v in values.items()}
            except ValueError as e:
                raise EditError("pen_set: pen %d: %s" % (o["pen"], e))
            if any(x["op"] == "pen_set" and x["pen"] == o["pen"] for x in out):
                raise EditError("pen_set: pen %d is changed twice" % o["pen"])
        else:
            if not isinstance(raw.get("name"), str) or not raw["name"]:
                raise EditError("%s: which object (name)?" % k)
            o["name"] = raw["name"]
            if k == "rename":
                o["to"] = _new_name(raw)
            elif k == "text":
                o["text"] = _text(raw)
            elif k == "move":
                o["dx"], o["dy"] = _num(raw, "dx", 0.0), _num(raw, "dy", 0.0)
                if abs(o["dx"]) > MOVE_LIMIT_MM or abs(o["dy"]) > MOVE_LIMIT_MM:
                    raise EditError("move: beyond %.0f mm" % MOVE_LIMIT_MM)
            elif k == "rotate":
                o["angle"] = _num(raw, "angle")
                if abs(o["angle"]) > 360:
                    raise EditError("rotate: angle must be -360..360 degrees")
            elif k == "scale":
                o["sx"], o["sy"] = _num(raw, "sx", 1.0), _num(raw, "sy", raw.get("sx", 1.0))
                if not (SCALE_MIN <= o["sx"] <= SCALE_MAX and SCALE_MIN <= o["sy"] <= SCALE_MAX):
                    raise EditError("scale: factor must be %g-%g" % (SCALE_MIN, SCALE_MAX))
            elif k == "pen":
                o["pen"] = int(_num(raw, "pen"))
        if "pen" in o and not 0 <= o["pen"] <= 255:
            raise EditError("%s: pen must be 0-255" % k)
        out.append(o)
    # Names first; pen settings last, so a pen an object was just moved onto can be set too.
    return ([o for o in out if o["op"] == "name"] + [o for o in out if o["op"] not in ("name", "pen_set")]
            + [o for o in out if o["op"] == "pen_set"])


def pen_changes(expected: List[Dict], ops: List[Dict]) -> Dict[int, Dict[str, float]]:
    """{pen: settings} the pen_set ops ask for. Only a pen some object uses after the changes (the
    .ezd has pens 0-255; a pen no object uses is not marked and not read back). Raises EditError."""
    used = {x["pen"] for x in expected if x["pen"] is not None}
    out = {}
    for o in ops:
        if o["op"] != "pen_set":
            continue
        if o["pen"] not in used:
            raise EditError("pen_set: no object uses pen %d (pens used: %s): give an object that pen first"
                            % (o["pen"], ", ".join(map(str, sorted(used))) or "none"))
        out[o["pen"]] = dict(o["values"])
    return out


def _centre(box):
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def turned_box(box: List[float], cx: float, cy: float, angle_deg: float) -> Optional[List[float]]:
    """Box of the object after turning about (cx, cy): exact only for multiples of 90 degrees."""
    if box is None or abs(angle_deg / 90 - round(angle_deg / 90)) > 1e-9:
        return None
    a = math.radians(angle_deg)
    c, s = round(math.cos(a)), round(math.sin(a))
    pts = [(cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c) for x in (box[0], box[2])
           for y in (box[1], box[3])]
    return [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]


def rough_turned_box(box: List[float], angle_deg: float) -> List[float]:
    """Box of the turned box about its centre (the object's own box is at most this): preview only."""
    cx, cy = _centre(box)
    a = math.radians(angle_deg)
    w, h = box[2] - box[0], box[3] - box[1]
    W, H = abs(w * math.cos(a)) + abs(h * math.sin(a)), abs(w * math.sin(a)) + abs(h * math.cos(a))
    return [cx - W / 2, cy - H / 2, cx + W / 2, cy + H / 2]


def scaled_box(box: List[float], cx: float, cy: float, sx: float, sy: float) -> List[float]:
    xs = sorted([cx + (box[0] - cx) * sx, cx + (box[2] - cx) * sx])
    ys = sorted([cy + (box[1] - cy) * sy, cy + (box[3] - cy) * sy])
    return [xs[0], ys[0], xs[1], ys[1]]


def text_box(text: str, cx: float, cy: float, height: float) -> List[float]:
    """A rough box for TEXT of HEIGHT mm centred on (cx, cy): for the preview only."""
    w = max(1, len(text)) * height * 0.62
    return [cx - w / 2, cy - height / 2, cx + w / 2, cy + height / 2]


def expect(ents: List[Dict], texts: Dict[str, str], ops: List[Dict], estimate: bool = False) -> List[Dict]:
    """What the saved file must hold, object by object, in order: name, box (None = cannot be
    foretold), pen, text (None = as before), touched. ents: Entity dicts of the base file; texts:
    name -> text of its text objects. ops: normalise()d. Raises EditError for an op that does not
    fit the file (unknown or ambiguous object, a name already taken, ...).

    estimate: for the preview, a box that cannot be foretold is guessed instead ("approx": True)."""
    exp = [{"name": e.get("name") or "", "box": copy.copy(e.get("box")), "pen": e.get("pen"),
            "is_text": e.get("text"), "text": None, "was": e.get("name") or "", "touched": set(), "new": False,
            "approx": False, "index": i}
           for i, e in enumerate(ents)]

    def one(name: str, op: str) -> Dict:
        hits = [x for x in exp if x["name"] == name]
        if not hits:
            raise EditError("%s: there is no object %s" % (op, name))
        if len(hits) > 1:
            raise EditError("%s: %d objects are named %s: give them different names in SIC Laser PC"
                            % (op, len(hits), name))
        return hits[0]

    def free(name: str, op: str) -> None:
        if any(x["name"] == name for x in exp):
            raise EditError("%s: the name %s is taken" % (op, name))

    for o in ops:
        k = o["op"]
        if k == "pen_set":  # the pen's settings, not the objects: see expected_pens()
            continue
        if k == "name":
            if not 0 <= o["index"] < len(ents):
                raise EditError("name: there is no object number %d" % o["index"])
            x = exp[o["index"]]
            if x["name"]:
                raise EditError("name: object %d already has the name %s: rename it" % (o["index"], x["name"]))
            free(o["to"], k)
            x["name"] = o["to"]
            x["touched"].add("name")
            continue
        if k == "add_text":
            free(o["name"], k)
            exp.append({"name": o["name"], "pen": o["pen"], "is_text": True, "text": o["text"],
                        "box": text_box(o["text"], o["x"], o["y"], o.get("height") or 3.0) if estimate else None,
                        "was": "", "touched": {"add_text"}, "new": True, "approx": estimate, "index": None})
            continue
        x = one(o["name"], k)
        x["touched"].add(k)
        if k == "rename":
            free(o["to"], k)
            x["name"] = o["to"]
        elif k == "text":
            if x["is_text"] is False:
                raise EditError("text: %s is not a text object" % o["name"])
            old = x["text"] if x["text"] is not None else texts.get(x["was"]) or ""
            if estimate and x["box"]:
                b = x["box"]
                f = max(1, len(o["text"])) / max(1, len(old))
                cx, w = (b[0] + b[2]) / 2, (b[2] - b[0]) * f
                x["box"], x["approx"] = [cx - w / 2, b[1], cx + w / 2, b[3]], True
            else:
                x["box"] = None
            x["text"] = o["text"]
        elif k == "move":
            if x["box"]:
                b = x["box"]
                x["box"] = [b[0] + o["dx"], b[1] + o["dy"], b[2] + o["dx"], b[3] + o["dy"]]
        elif k == "rotate":
            nb = turned_box(x["box"], *_centre(x["box"]), o["angle"]) if x["box"] else None
            if nb is None and estimate and x["box"]:
                nb, x["approx"] = rough_turned_box(x["box"], o["angle"]), True
            x["box"] = nb
        elif k == "scale":
            x["box"] = scaled_box(x["box"], *_centre(x["box"]), o["sx"], o["sy"]) if x["box"] else None
        elif k == "pen":
            x["pen"] = o["pen"]
        elif k == "delete":
            exp.remove(x)
    names = [x["name"] for x in exp if x["name"]]
    if len(names) != len(set(names)):
        raise EditError("two objects would have the same name")
    for x in exp:
        x["touched"] = sorted(x["touched"])
    return exp


def _close(a, b, tol: float) -> bool:
    if isinstance(a, bool) or isinstance(b, bool) or not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return a == b
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def _dict_diff(a: Optional[Dict], b: Optional[Dict]) -> List[str]:
    if not a or not b:
        return []
    return [k for k in a if k in b and not _close(a[k], b[k], 1e-6)]


def differences(expected: List[Dict], after_ents: List[Dict], before_texts: Dict[str, str],
                after_texts: Dict[str, str], before_fonts: Dict[str, Dict], after_fonts: Dict[str, Dict],
                before_pens: Dict[int, Dict], after_pens: Dict[int, Dict],
                pen_sets: Optional[Dict[int, Dict]] = None) -> List[str]:
    """What the saved file holds that was not asked for (empty = the file is right).
    pen_sets: pen_changes(), the settings that must have the new values."""
    pen_sets = pen_sets or {}
    out = []
    got = [e.get("name") or "" for e in after_ents]
    want = [x["name"] for x in expected]
    if len(got) != len(want):
        return ["%d objects in the saved file, %d expected (%s instead of %s)"
                % (len(got), len(want), ", ".join(n or "-" for n in got), ", ".join(n or "-" for n in want))]
    if got != want:
        if sorted(got) != sorted(want):
            return ["the saved file has the objects %s, expected %s" % (", ".join(n or "-" for n in got),
                                                                       ", ".join(n or "-" for n in want))]
        # Same objects in another order: match named ones by name, unnamed ones in their order.
        named = {e["name"]: e for e in after_ents if e.get("name")}
        unnamed = iter([e for e in after_ents if not e.get("name")])
        pairs = [(x, named[x["name"]] if x["name"] else next(unnamed)) for x in expected]
    else:
        pairs = list(zip(expected, after_ents))
    for x, e in pairs:
        label = x["name"] or ("unnamed object (was %s)" % (x["was"] or "unnamed"))
        if x["box"] is not None and e.get("box") is not None:
            if any(abs(p - q) > BOX_TOL_MM for p, q in zip(x["box"], e["box"])):
                out.append("%s: box %s, expected %s" % (label, [round(v, 3) for v in e["box"]],
                                                         [round(v, 3) for v in x["box"]]))
        elif x["box"] is not None and not x["new"]:
            out.append("%s: its size cannot be read any more" % label)
        if x["pen"] is not None and e.get("pen") is not None and x["pen"] != e["pen"]:
            out.append("%s: pen %s, expected %s" % (label, e["pen"], x["pen"]))
        if not x["name"] or x["is_text"] is False:
            continue
        if x["text"] is not None:
            if after_texts.get(x["name"]) != x["text"]:
                out.append("%s: text %r, expected %r" % (label, after_texts.get(x["name"]), x["text"]))
        elif x["was"] and x["was"] in before_texts and after_texts.get(x["name"]) != before_texts[x["was"]]:
            out.append("%s: text %r, was %r" % (label, after_texts.get(x["name"]), before_texts[x["was"]]))
        if x["was"] and not ({"scale", "rotate"} & set(x["touched"])):
            changed = _dict_diff(before_fonts.get(x["was"]), after_fonts.get(x["name"]))
            if changed:
                out.append("%s: font settings changed (%s)" % (label, ", ".join(changed)))
    for no, params in sorted(before_pens.items()):
        asked = pen_sets.get(no, {})  # those are checked below, against the new values
        changed = _dict_diff({k: v for k, v in params.items() if k not in asked}, after_pens.get(no))
        if changed:
            out.append("pen %d: settings changed (%s)" % (no, ", ".join(changed)))

    def g(v):
        return "%g" % v if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)

    for no, values in sorted(pen_sets.items()):
        got = after_pens.get(no)
        if got is None:
            out.append("pen %d: its settings cannot be read back" % no)
            continue
        wrong = ["%s %s, expected %s" % (f, g(got.get(f)), g(v)) for f, v in sorted(values.items())
                 if not _close(got.get(f), v, 1e-6)]
        if wrong:
            out.append("pen %d: %s" % (no, ", ".join(wrong)))
    return out


def summary(ops: List[Dict]) -> str:
    """The changes in one line, for the change log."""
    out = []
    for o in ops:
        k = o["op"]
        if k == "name":
            out.append("object %d named %s" % (o["index"], o["to"]))
        elif k == "rename":
            out.append("%s renamed %s" % (o["name"], o["to"]))
        elif k == "text":
            out.append("%s text %r" % (o["name"], o["text"]))
        elif k == "move":
            out.append("%s moved %g/%g mm" % (o["name"], o["dx"], o["dy"]))
        elif k == "rotate":
            out.append("%s turned %g°" % (o["name"], o["angle"]))
        elif k == "scale":
            out.append("%s scaled %g×%g" % (o["name"], o["sx"], o["sy"]))
        elif k == "pen":
            out.append("%s pen %d" % (o["name"], o["pen"]))
        elif k == "delete":
            out.append("%s deleted" % o["name"])
        elif k == "pen_set":
            out.append("pen %d set to %s" % (o["pen"], ", ".join("%s %g" % (f, v) for f, v in sorted(o["values"].items()))))
        elif k == "add_text":
            out.append("text %s %r added at %g/%g mm%s, pen %d" % (
                o["name"], o["text"], o["x"], o["y"], (", %g mm high" % o["height"]) if o.get("height") else "",
                o["pen"]))
    return "; ".join(out)


def renames(ops: List[Dict]) -> Dict[str, str]:
    """Final name -> the object's name in the base file, for objects renamed by OPS (normalise()d):
    their mapping goes with them."""
    cur = {}  # current name -> base name
    for o in ops:
        if o["op"] == "rename":
            cur[o["to"]] = cur.pop(o["name"], o["name"])
    return {new: old for new, old in cur.items() if new != old}
