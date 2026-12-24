"""Run the part recognition again on kept pictures: is the part found, where, and how long does it take.

For changes to laserportal/backend/vision.py: run it before and after, and compare.

    python tools/camera_replay.py samples/camera/2026-12-23/replay.json
    python tools/camera_replay.py SET.json --save before.json        (then change the code)
    python tools/camera_replay.py SET.json --against before.json     (exit code 1 when a part is no longer found)
    python tools/camera_replay.py SET.json --each                    (every way of looking by itself, not only the first that finds)
    python tools/camera_replay.py SET.json --only A --no-red         (one group; without the pictures with the red light on)

    python tools/camera_replay.py logs/camera/20261224-101500-0007-auto-align-not-converged.json
        (a report the program kept with its pictures, 0.8.49 on: all it needs is in it, and what the
         machine read is printed beside what this version reads)

SET.json describes the pictures (paths are relative to it):

    {"what": "a line of text",
     "sets": [{"name": "green paper",
               "kind": "plate",                    or "shape", "handle" (those need "db" and "template")
               "plate": [55, 90],                  mm, as in the template
               "mm_per_px": 0.17,                  no calibration kept: a plain scale, 0/0 in the picture's middle
               "db": "portal.sqlite", "template": "CE-Schild",   instead: calibration and taught part from a copy of the database
               "field": [100, 100],                mm; left out: the whole picture
               "empty": "pictures/35.jpg",         the empty field (each look may name its own)
               "frame": [55, 90],                  the layout's frame, mm: the red frame is read in the looks with "off"
               "looks": [{"picture": "pictures/37.jpg", "group": "A"},
                         {"picture": "pictures/38.jpg", "group": "A", "red": true, "off": "pictures/37.jpg"}]}]}

A look with "red" shows the red frame; with "off" (the same view without it) the frame is read as well, by
the rectangle round all that lit up and by its four lines, and told against the part found in "off".

Pictures of one "group" show the same part, not moved: how far apart it is found in them is printed, the
only measure of accuracy there is without knowing where the part really lies.

It runs the functions of vision.py in the order camera_station.py asks them (_find_part, _handle_in,
_outline_of, for a camera on the head). It does not run the station: no red light, no steps of the layout.
"""

import argparse
import base64
import json
import math
import os
import sqlite3
import sys
import time
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from laserportal import __version__  # noqa: E402
from laserportal.backend import vision as V  # noqa: E402

try:
    from laserportal.backend.camera_station import HANDLE_LIKE, PLATE_DOUBT
except Exception:   # the station needs more installed than the vision does
    HANDLE_LIKE, PLATE_DOUBT = 0.35, 0.04

SAME_MM, SAME_DEG = 0.05, 0.05   # --against: a part found this much elsewhere is told


def _half(a: float) -> float:
    """A direction that cannot tell 0 from 180, within (-90, 90]."""
    a = (a + 90.0) % 180.0 - 90.0
    return a + 180.0 if a <= -90.0 else a


def _read(path: str):
    img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise SystemExit("not a picture: %s" % path)
    return img


def _unpack(jpg: str):
    return cv2.imdecode(np.frombuffer(base64.b64decode(jpg), np.uint8), cv2.IMREAD_COLOR)


def _database(path: str) -> Dict:
    con = sqlite3.connect("file:%s?mode=ro" % path.replace("\\", "/"), uri=True)
    try:
        return {k: json.loads(v) for k, v in con.execute("select key, value from camera_data")}
    finally:
        con.close()


# ---- the ways of looking: each returns {"x", "y", "angle", ...} or raises V.VisionError ----

def _plate_row(p: Dict, how: str) -> Dict:
    return {"x": p["cx"], "y": p["cy"], "angle": _half(p["angle"]), "w": p.get("w"), "h": p.get("h"), "how": how,
            **({"edges": p["edges"]} if "edges" in p else {}), **({"error": p["error"]} if "error" in p else {})}


def plate_as_station(off, empty, h, size, field) -> Dict:
    """camera_station._find_part for a template with a plate's size and no taught part."""
    plates, how = [], ""
    if empty is not None:
        try:
            plates, how = V.find_plates(off, h, size, field, empty=empty), "patch against the empty field"
        except V.VisionError as e:
            if e.code not in ("light_changed", "size"):
                raise
    if not plates:
        plates, how = V.find_plates(off, h, size, field), "patch by contrast"
    at = V.edges_at(off, h, size, plates[0]) if plates else None
    if at:
        plates, how = [at], "edges, near the " + how
    elif plates and plates[0]["error"] > PLATE_DOUBT:
        near = plates[0]
        fitted = [p for p in V.fit_plates(off, h, size, field)
                  if math.hypot(p["cx"] - near["cx"], p["cy"] - near["cy"]) <= V.PLATE_SIZE_TOL * max(size)]
        if fitted:
            plates, how = fitted, "edges (the patch was not quite its size)"
    if not plates and empty is not None:
        plates, how = V.fit_plates(off, h, size, field, empty=empty), "edges"
    if not plates:
        raise V.VisionError("no_plate", "no part of %g x %g mm is seen in the field" % size)
    return _plate_row(plates[0], how)


def _first(plates: List[Dict], how: str, size) -> Dict:
    if not plates:
        raise V.VisionError("no_plate", "no part of %g x %g mm is seen in the field" % size)
    return _plate_row(plates[0], how)


def outline(off, empty, h, size, field) -> Dict:
    """camera_station._outline_of: what differs from the empty field; of a plate all of it."""
    part = problem = None
    try:
        part = V.part_outline(off, empty, h, field)
    except V.VisionError as e:
        if size is None or e.code != "light_changed":
            raise
        problem = e
    if size is not None:
        whole = V.whole_plate(part, off, empty, h, size, field)
        if whole is not None:
            part = whole
        elif part is None:
            raise problem
    return part


def _outline_row(part: Dict) -> Dict:
    return {"x": part["cx"], "y": part["cy"], "angle": _half(part["axis"]), "area": part["area_mm2"],
            "pieces": part.get("pieces", 1), "how": "edges of the plate" if "edges" in part else "outline"}


def shape_as_station(off, empty, h, size, field, ref: Dict) -> Dict:
    """A taught outline: where it lies against the taught one (turned by, shifted by)."""
    part = outline(off, empty, h, size, field)
    lay = V.lay_over(ref, part)
    return {"x": lay["tx"], "y": lay["ty"], "angle": lay["angle"], "fit_mm": lay["rms_mm"],
            "area_share": part["area_mm2"] / max(ref["area_mm2"], 1e-6), "pieces": part.get("pieces", 1),
            "turn_unsure": bool(lay["turn_unsure"]), "how": "outline laid over the taught one"}


def handle_as_station(off, empty, h, field, target: Dict) -> Dict:
    """camera_station._handle_in: the end of the handle of a round part."""
    why = g = None
    try:
        g = V.handle_of(V.part_outline(off, empty, h, field))
        if abs(g["width"] - target["width_mm"]) <= HANDLE_LIKE * target["width_mm"]:
            return {"x": g["x"], "y": g["y"], "angle": g["angle"], "w": g["width"], "how": "outline"}
    except V.VisionError as e:
        why = e
    length = (target.get("reach") or 0.0) - target["disc_mm"] / 2
    try:
        g2 = V.handle_like(off, empty, h, field, target["width_mm"], max(length, 1.5 * target["width_mm"]), target["disc_mm"])
    except V.VisionError:
        if why is not None:
            raise why
        return {"x": g["x"], "y": g["y"], "angle": g["angle"], "w": g["width"], "how": "outline (another width)"}
    return {"x": g2["x"], "y": g2["y"], "angle": g2["angle"], "w": g2["width"],
            "how": "table's grain (%s)" % (why.code if why is not None else "width")}


def frame_rows(on, off, h, size, told: float) -> List[Tuple[str, Dict]]:
    """The red frame as camera_station._frame_in reads it: (way, row). TOLD: the angle the laser was told."""
    def row(o, how):
        return {"x": o["cx"], "y": o["cy"], "angle": V.outline_angle(o, told), "w": o["long"], "h": o["short"], "how": how}

    out = []
    for way, fn in (("fr-rect", lambda: V.find_outline([on], off, h)), ("fr-lines", lambda: V.fit_frame([on], off, h, size, told))):
        t0 = time.perf_counter()
        try:
            o = fn()
            r = dict(found=True, **row(o, "%d of 4 lines" % o["fitted"] if "fitted" in o else "all that lit up")) if o \
                else dict(found=False, code="no_frame", message="no rectangle of four lit lines of that size")
        except V.VisionError as e:
            r = dict(found=False, code=e.code, message=str(e))
        r["seconds"] = round(time.perf_counter() - t0, 2)
        out.append((way, r))
    return out


# ---- one set ----

class Set:
    def __init__(self, spec: Dict, base: str):
        self.spec, self.base, self.name = spec, base, spec.get("name", "")
        self.kind = spec.get("kind", "plate")
        self.size = tuple(float(v) for v in spec["plate"]) if spec.get("plate") else None
        self.target = self.cal = None
        if spec.get("db"):
            data = _database(self._path(spec["db"]))
            self.cal = data.get("calibration")
            self.target = data.get("target:" + spec.get("template", ""))
            if self.cal is None:
                raise SystemExit("%s: no calibration in the database" % spec["db"])
        if spec.get("taught"):
            self.target = spec["taught"]
        if self.kind in ("shape", "handle") and self.target is None:
            raise SystemExit('set %s: kind "%s" needs "db" and "template" with a taught part' % (self.name, self.kind))
        if self.kind == "plate" and self.size is None:
            raise SystemExit('set %s: kind "plate" needs "plate": [width, height]' % self.name)
        self._pictures: Dict[str, np.ndarray] = {}
        self._parts: Dict[str, Dict] = {}

    def _path(self, p: str) -> str:
        return p if os.path.isabs(p) else os.path.join(self.base, p)

    def picture(self, p: Optional[str]):
        if p is None:
            return None
        if p not in self._pictures:
            self._pictures[p] = _read(self._path(p))
        return self._pictures[p]

    def calibration(self, off, look: Optional[Dict] = None) -> Tuple[np.ndarray, Tuple[float, float]]:
        """Pixels to mm for this picture, and the field."""
        hh, ww = off.shape[:2]
        if look and look.get("h"):   # as the machine used it for this very picture
            field = tuple(self.spec.get("field") or (100.0, 100.0))
            return np.array(look["h"], dtype=np.float64), (float(field[0]), float(field[1]))
        if self.cal is not None:
            h = np.array(self.cal["h"], dtype=np.float64)
            size = self.cal.get("size")
            if size and (int(size[0]), int(size[1])) != (ww, hh):
                raise SystemExit("set %s: the calibration is for pictures of %d x %d, this one is %d x %d"
                                 % (self.name, size[0], size[1], ww, hh))
            field = tuple(self.spec.get("field") or (100.0, 100.0))
        else:
            s = float(self.spec["mm_per_px"])
            h = np.array([[s, 0.0, -s * ww / 2], [0.0, -s, s * hh / 2], [0.0, 0.0, 1.0]])
            field = tuple(self.spec.get("field") or (ww * s * 0.9, hh * s * 0.9))
        return h, (float(field[0]), float(field[1]))

    def ways(self, each: bool):
        """[(name, function of (off, empty, h, field))]"""
        size, target = self.size, self.target
        if self.kind == "handle":
            return [("station", lambda o, e, h, f: handle_as_station(o, e, h, f, target))]
        if self.kind == "shape":
            ref = target["ref"]
            plate = tuple(ref["plate"]) if ref.get("plate") else size
            return [("station", lambda o, e, h, f: shape_as_station(o, e, h, plate, f, ref))]
        ways = [("station", lambda o, e, h, f: plate_as_station(o, e, h, size, f))]
        if each:
            ways += [("outline", lambda o, e, h, f: _outline_row(outline(o, e, h, size, f))),
                     ("patch", lambda o, e, h, f: _first(V.find_plates(o, h, size, f, empty=e), "patch", size)),
                     ("contrast", lambda o, e, h, f: _first(V.find_plates(o, h, size, f), "contrast", size)),
                     ("edges", lambda o, e, h, f: _first(V.fit_plates(o, h, size, f, empty=e), "edges", size))]
        return ways

    def run(self, each: bool, only: Optional[str], red: bool, say=print) -> List[Dict]:
        rows = []
        for look in self.spec["looks"]:
            if (only and look.get("group") != only) or (look.get("red") and not red):
                continue
            off = self.picture(look["picture"])
            empty = self.picture(look.get("empty", self.spec.get("empty")))
            if empty is not None and empty.shape != off.shape:
                raise SystemExit("set %s: %s and its empty field are not of one size" % (self.name, look["picture"]))
            h, field = self.calibration(off, look)
            for way, fn in self.ways(each) if not look.get("frame_only") else []:
                if empty is None and way in ("outline", "patch", "edges"):
                    continue
                row = {"set": self.name, "picture": look["picture"], "group": look.get("group"), "way": way,
                       "red": bool(look.get("red"))}
                t0 = time.perf_counter()
                try:
                    row.update(found=True, **fn(off, empty, h, field))
                except V.VisionError as e:
                    row.update(found=False, code=e.code, message=str(e))
                row["seconds"] = round(time.perf_counter() - t0, 2)
                if way == "station" and row["found"]:
                    self._parts[look["picture"]] = row
                rows.append(row)
                say(_line(row))
                if look.get("machine"):
                    say("  %-32s %-8s %s" % ("", "machine", look["machine"]))
            if look.get("off") and (look.get("frame") or self.spec.get("frame")):
                rows += self._frame(look, off, h, field, say)
        return rows

    def _frame(self, look: Dict, on, h, field, say) -> List[Dict]:
        """The red frame in a look with the red light on, against the part in the same view without it."""
        off, part = self.picture(look["off"]), self._parts.get(look["off"])
        if part is None:
            try:
                part = self.ways(False)[0][1](off, self.picture(look.get("empty", self.spec.get("empty"))),
                                              *self.calibration(off, look))
            except V.VisionError:
                part = {}
            self._parts[look["off"]] = part
        told = look.get("told", part.get("angle", 0.0) if self.kind == "plate" else 0.0)
        rows = []
        for way, r in frame_rows(on, off, h, tuple(float(v) for v in look.get("frame") or self.spec["frame"]), told):
            row = {"set": self.name, "picture": look["picture"], "group": None, "way": way, "red": True, **r}
            if row["found"] and part and self.kind == "plate":
                row["from_part"] = [round(row["x"] - part["x"], 3), round(row["y"] - part["y"], 3)]
            rows.append(row)
            say(_line(row))
        if look.get("machine"):
            say("  %-32s %-8s %s" % ("", "machine", look["machine"]))
        return rows


def from_report(path: str) -> Dict:
    """The set a report of the program describes (the .json kept beside an action's pictures)."""
    with open(path, encoding="utf-8") as f:
        rep = json.load(f)
    rp, stem = rep.get("replay"), os.path.basename(path)[:-5]
    if not rp:
        raise SystemExit("%s: a report of a program before 0.8.49, without what the replay needs: describe its pictures "
                         "in a set file" % path)
    pic = lambda n: None if not n else "%s-%s.jpg" % (stem, n)   # noqa: E731
    taught, t = rp.get("taught"), rp.get("template") or {}
    kind = taught["kind"] if taught and taught.get("kind") in ("shape", "handle") else "plate"
    looks = []
    for off, h in rp["h"].items():
        told = [k for k in rp["looks"] if k["pictures"].get("off") == off]
        said = "" if not told else "part at (%.3f, %.3f) mm, %.3f deg" % (told[0]["part"]["cx"], told[0]["part"]["cy"],
                                                                         told[0]["part"]["angle"])
        looks.append({"picture": pic(off), "empty": pic(rp["empty"].get(off)), "h": h, "group": "the action", "machine": said})
        for k in told:
            fr = k["frame"]
            looks.append({"picture": pic(k["pictures"]["on"]), "off": pic(off), "empty": pic(rp["empty"].get(off)), "h": h,
                          "red": True, "frame_only": True, "frame": k.get("frame_wanted"), "told": k["align"]["angle"],
                          "machine": "frame at (%.3f, %.3f) mm, %.2f x %.2f mm, %.3f deg%s; off by %.3f mm / %.3f deg%s"
                                     % (fr["cx"], fr["cy"], fr["long"], fr["short"], fr["angle"],
                                        ", %d of 4 lines" % fr["fitted"] if "fitted" in fr else ", all that lit up",
                                        k["off_by"]["mm"], k["off_by"]["deg"], ", WITHIN" if k.get("ok") else "")})
    looks = [k for k in looks if k["picture"] and (not k.get("frame_only") or k["frame"])]
    one = {"name": "%s #%s" % (rep["name"], rep["no"]), "kind": kind, "field": rp["field"], "taught": taught, "looks": looks}
    if kind == "plate":
        if not t.get("plate_width_mm"):
            raise SystemExit("%s: neither a taught part nor a plate's size in the report" % path)
        one["plate"] = [t["plate_width_mm"], t["plate_height_mm"]]
    return {"what": "%s #%s of program %s: %s%s" % (rep["name"], rep["no"], rep.get("version"), rep["outcome"],
                                                  ": " + rep["message"] if rep.get("message") else ""), "sets": [one]}


def _line(r: Dict) -> str:
    head = "  %-32s %-8s" % (r["picture"][-32:] + ("  red" if r["red"] else ""), r["way"])
    if not r["found"]:
        return "%s NOT FOUND  %-14s %5.1f s   %s" % (head, r["code"], r["seconds"], r["message"][:70])
    more = "".join("  %s %s" % (k, ("%.2f" % r[k]) if isinstance(r[k], float) else r[k])
                   for k in ("w", "h", "fit_mm", "area_share", "pieces", "edges", "from_part") if r.get(k) is not None)
    return "%s x %8.3f  y %8.3f mm  %8.3f deg  %5.1f s   %s%s" % (head, r["x"], r["y"], r["angle"], r["seconds"], r["how"], more)


def _turn_apart(angles: List[float], half: bool) -> float:
    """The largest difference between directions (those of a plate cannot tell 0 from 180)."""
    period = 180.0 if half else 360.0
    return max((abs((a - b + period / 2) % period - period / 2) for a in angles for b in angles), default=0.0)


def summary(rows: List[Dict], kinds: Dict[str, str]) -> List[str]:
    out = []
    for key in sorted({(r["set"], r["way"]) for r in rows}):
        mine = [r for r in rows if (r["set"], r["way"]) == key]
        found = [r for r in mine if r["found"]]
        secs = sorted(r["seconds"] for r in mine)
        out.append("%s, %s: found in %d of %d pictures; %.1f s each (%.1f to %.1f)"
                   % (key[0], key[1], len(found), len(mine), secs[len(secs) // 2], secs[0], secs[-1]))
        for g in sorted({r["group"] for r in found if r["group"]}):
            for red in ((False,), (False, True)):
                same = [r for r in found if r["group"] == g and r["red"] in red]
                if len(same) < 2 or (len(red) == 2 and not any(r["red"] for r in same)):
                    continue
                out.append("   group %s, %d pictures of the unmoved part%s: x %.3f  y %.3f mm  %.3f deg apart"
                           % (g, len(same), " (with those under the red light)" if len(red) == 2 else "",
                              max(r["x"] for r in same) - min(r["x"] for r in same),
                              max(r["y"] for r in same) - min(r["y"] for r in same),
                              _turn_apart([r["angle"] for r in same], kinds[key[0]] == "plate")))
    return out


def against(rows: List[Dict], before: Dict) -> Tuple[List[str], bool]:
    """What differs from an earlier run, and whether a part found then is not found now."""
    old = {(r["set"], r["picture"], r["way"]): r for r in before["rows"]}
    out, worse, faster = [], False, []
    for r in rows:
        o = old.get((r["set"], r["picture"], r["way"]))
        if o is None:
            continue
        name = "%s %s (%s)" % (r["set"], r["picture"], r["way"])
        if o["found"] and not r["found"]:
            worse = True
            out.append("  LOST   %s: was found, now %s" % (name, r["code"]))
        elif r["found"] and not o["found"]:
            out.append("  NEW    %s: was %s, now found" % (name, o["code"]))
        elif r["found"]:
            d = math.hypot(r["x"] - o["x"], r["y"] - o["y"])
            a = abs((r["angle"] - o["angle"] + 90.0) % 180.0 - 90.0)
            if d > SAME_MM or a > SAME_DEG:
                out.append("  MOVED  %s: %.3f mm and %.3f deg from where it was found before" % (name, d, a))
        if o["seconds"] > 0:
            faster.append(r["seconds"] / o["seconds"])
    if faster:
        out.append("  time: %.2f x that of %s (middle of %d looks)" % (sorted(faster)[len(faster) // 2],
                                                                    before.get("version", "?"), len(faster)))
    return out or ["  nothing differs"], worse


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run the part recognition again on kept pictures.")
    ap.add_argument("set", help="the JSON that describes the pictures, or a report the program kept with its pictures")
    ap.add_argument("--each", action="store_true", help="every way of looking by itself as well (plates)")
    ap.add_argument("--only", help="only the looks of this group")
    ap.add_argument("--no-red", action="store_true", help="leave out the pictures with the red light on")
    ap.add_argument("--save", help="write the results to this file")
    ap.add_argument("--against", help="compare with a file written by --save; exit code 1 when a part is lost")
    a = ap.parse_args(argv)
    with open(a.set, encoding="utf-8") as f:
        spec = json.load(f)
    if "sets" not in spec:
        spec = from_report(a.set)
    base = os.path.dirname(os.path.abspath(a.set))
    print("%s\nprogram %s" % (spec.get("what", a.set), __version__))
    rows, kinds = [], {}
    for s in spec["sets"]:
        one = Set(s, base)
        kinds[one.name] = one.kind
        print("\n== %s (%s)" % (one.name, one.kind))
        rows += one.run(a.each, a.only, not a.no_red)
    print()
    print("\n".join(summary(rows, kinds)))
    if a.save:
        with open(a.save, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"version": __version__, "set": os.path.basename(a.set), "rows": rows}, f, indent=1)
    if a.against:
        with open(a.against, encoding="utf-8") as f:
            lines, worse = against(rows, json.load(f))
        print("\nagainst %s:\n%s" % (a.against, "\n".join(lines)))
        return 1 if worse else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
