"""Simulated laser board, for development and tests without the machine.

A mock template is any file; if it holds JSON like
    {"objects": [{"name": "SERIAL", "variable": false}, {"name": "DM", "variable": false}]}
those are its text objects, otherwise it has one object named TEXT1.

An object may also carry "kind" ("text", the default, or e.g. "curve", "file": not text),
"box" ([min x, min y, max x, max y] in field mm) and "pen" (0..255). A name "" is an
unnamed object, which text_objects() leaves out, as the real DLL does.

"pens" ({"1": {"power": 80, "speed": 1000, "freq": 30000, "name": "Stahl", "disabled": false}, ...})
sets pen settings (PEN_FIELDS names, also "color" "#rrggbb" and PEN_EXTRA_FIELDS such as "wobble");
every other pen has DEFAULT_PEN.

A text object may carry "barcode" (true for a code) and "font" ({"font": "Arial", "height": 3, ...},
TEXT_FONT_FIELDS); without "font" it gets DEFAULT_FONT. "field_mm" sets the lens field the board
reports (default 110).
"""

from __future__ import annotations

import json
import os
import threading
from typing import Dict, List, Optional, Tuple

from ...common.preview import values_svg
from .base import (PEN_EXTRA_FIELDS, PEN_FIELDS, RED_LIGHT_MODES, TEXT_FONT_FIELDS, Driver, DriverError, Entity,
                   Pen, TestText, TextObject, placed_box)

# Settings of a pen the mock file does not mention (plausible values for a fiber laser).
DEFAULT_PEN = {"loops": 1, "speed": 500.0, "power": 50.0, "current": 0.0, "freq": 20000, "q_pulse": 10.0,
               "start_tc": 300, "laser_off_tc": 100, "end_tc": 300, "poly_tc": 100, "jump_speed": 4000.0,
               "jump_pos_tc": 500, "jump_dist_tc": 100, "end_comp": 0.0, "acc_dist": 0.0, "point_time": 0.1,
               "pulse_point": False, "pulse_num": 1, "fly_speed": 0.0}
DEFAULT_PEN_EXTRA = {"wobble": False, "wobble_diameter": 0.0, "wobble_distance": 0.0, "spi_wave": 0}
DEFAULT_FONT = {"font": "Arial", "height": 3.0, "width": 2.4, "angle": 0.0, "char_space": 0.3, "line_space": 1.0,
                "space_width": 1.5, "equal_width": False}
# Fonts the simulated SIC Laser PC has.
MOCK_FONTS = [{"name": "Arial", "kinds": ["truetype"]}, {"name": "Romans", "kinds": ["shx"]},
              {"name": "JczSingle", "kinds": ["jcz"]}, {"name": "Barcode", "kinds": ["barcode"]}]
# Colours SIC Laser PC gives pens 0, 1, 2, ... (the mock's guess).
PEN_COLORS = ("#000000", "#0000ff", "#ff0000", "#00ff00", "#ff00ff", "#00ffff", "#ffff00", "#808080")


def dxf_extents(path: str) -> Optional[List[float]]:
    """Rough extents of a DXF's ENTITIES section from its point codes (10/20 ..), and circles'
    radius. Good enough for a simulated import; the portal reads DXF files properly (ezdxf)."""
    try:
        with open(path, "rb") as f:
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return None
    xs, ys = [], []
    in_entities, kind, last = False, "", None
    for i in range(0, len(lines) - 1, 2):
        code, value = lines[i].strip(), lines[i + 1].strip()
        if code == "2" and value == "ENTITIES":
            in_entities = True
        elif code == "0" and value == "ENDSEC":
            in_entities = False
        if not in_entities:
            continue
        try:
            if code == "0":
                kind = value
            elif code in ("10", "11", "12", "13"):
                xs.append(float(value))
            elif code in ("20", "21", "22", "23"):
                ys.append(float(value))
                last = (xs[-1], ys[-1]) if xs else None
            elif code == "40" and kind in ("CIRCLE", "ARC") and last:
                r = float(value)
                xs += [last[0] - r, last[0] + r]
                ys += [last[1] - r, last[1] + r]
        except ValueError:
            continue
    if not xs or not ys:
        return None
    return [min(xs), min(ys), max(xs), max(ys)]


class MockDriver(Driver):
    name = "mock"
    layout_supported = True
    red_light_modes = RED_LIGHT_MODES
    entity_supported = True

    def __init__(self, mark_seconds: float = 2.0, red_light_seconds: float = 0.3,
                 door_output_bit: Optional[int] = None, door_bit: int = 0, field_mm: float = 110.0,
                 laser_ready: bool = True, **_ignored):
        self.field_mm = float(field_mm)
        self.laser_ready = bool(laser_ready)  # test hook: the laser source reports not ready
        self.red_lights: List[Tuple[str, Optional[str]]] = []  # every red-light pass (mode, object), for tests
        self.burns: List[Tuple] = []                           # every test burn, for tests
        self.cross_seconds = 0.1                               # simulated laser time per test cross
        self.entity_marks: List[str] = []                      # every mark_entity call, for tests
        self._pen_off: Dict[str, bool] = {}                    # set_pen_disabled since the last load
        self.door_output_bit = door_output_bit
        self.door_bit = door_bit
        self.outputs = 0
        self.mark_seconds = float(mark_seconds)
        self.red_light_seconds = float(red_light_seconds)
        self.initialised = False
        self.inputs = 0
        # Test hooks
        self.fail_next_mark: Optional[int] = None
        self.disconnected = False
        self.hang_on: Optional[str] = None   # method name that never returns (simulated DLL hang)
        self.crash_on: Optional[str] = None  # method name that kills the process outright
        self.seh_on: Optional[str] = None    # method name that raises what ctypes raises on an access violation
        self.marks: List[Dict[str, str]] = []
        self.mark_offsets: List[Tuple[float, float]] = []  # offset of each entry in marks
        self.offset: Tuple[float, float] = (0.0, 0.0)
        self.rotation: Tuple[float, float, float] = (0.0, 0.0, 0.0)  # angle in degrees, centre x, y
        self.transforms: List = []                                  # every set_offset call, for tests
        self.mark_rotations: List[Tuple[float, float, float]] = []
        self.added_files: List[Dict] = []                           # every add_file call, for tests
        self._ents: List[Dict] = []    # objects of the loaded file: name, kind, text, variable, box, pen
        self._texts: Dict[str, str] = {}
        self._box = None
        self._pens: Dict[str, Dict] = {}  # pens the loaded file sets ("1": {...}), as in the mock JSON
        self._pen_mem: Dict[str, Dict] = {}  # pens written with set_pen since the last load (memory only)
        self.pen_writes: List[Tuple[int, Dict]] = []  # every set_pen call, for tests
        self._stop = threading.Event()

    def _check(self, call: str) -> None:
        if self.crash_on == call:
            os._exit(3)
        if self.seh_on == call:
            raise OSError("exception: access violation writing 0x00000000")
        if self.hang_on == call:
            import time

            while True:
                time.sleep(3600)
        if self.disconnected:
            raise DriverError(call, 2, "board not found (simulated USB unplug)")
        if not self.initialised and call != "initialise":
            raise DriverError(call, 1, "not initialised")

    def initialise(self) -> None:
        self._check("initialise")
        self.initialised = True

    def close(self) -> None:
        self.initialised = False
        self._ents = []
        self._texts = {}

    def load_ezd(self, path: str) -> None:
        self._check("load_ezd")
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError as e:
            raise DriverError("load_ezd", 3, str(e))
        ents = None
        box = None
        pens = {}
        curves = None
        try:
            data = json.loads(raw.decode("utf-8"))
            ents = [{"name": str(o.get("name") or ""), "kind": o.get("kind") or "text", "text": o.get("text", ""),
                     "variable": bool(o.get("variable", False)), "box": o.get("box"), "pen": o.get("pen", 0),
                     "barcode": bool(o.get("barcode", False)), "font": o.get("font"), "angle": o.get("angle", 0.0)}
                    for o in data.get("objects", [])]
            self.field_mm = float(data.get("field_mm") or self.field_mm)
            box = data.get("box")  # [minx, miny, maxx, maxy] of the layout, optional
            pens = {str(k): dict(v) for k, v in (data.get("pens") or {}).items()}
            curves = data.get("curves")  # [[pen, [[x, y], ...]], ...], as lmc1_GetAllCurveFromLib
        except (ValueError, UnicodeDecodeError, AttributeError, KeyError, TypeError):
            pass
        self._ents = ents or [{"name": "TEXT1", "kind": "text", "text": "", "variable": False, "box": None, "pen": 0,
                               "barcode": False, "font": None}]
        self._texts = {}
        for e in self._ents:  # of several objects of one name, the first one's text, as with the DLL
            if e["name"] and e["kind"] == "text":
                self._texts.setdefault(e["name"], e["text"] or "")
        self._box = box if ents else None
        self._pens = pens if ents else {}
        self._curves = curves if ents else None
        self._pen_mem = {}  # like the DLL: the file's own pens again
        self._pen_off = {}

    def make_test_file(self, path: str, objects: List[TestText]) -> None:
        """The mock's own .ezd format (JSON), as load_ezd reads it."""
        self._check("make_test_file")
        data = {"objects": [{"name": o.name, "text": o.text} for o in objects]}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        self.load_ezd(path)

    def new_file(self) -> None:
        self._check("new_file")
        self._ents, self._texts, self._box, self._curves = [], {}, None, None
        self._pens, self._pen_mem, self._pen_off = {}, {}, {}

    def text_objects(self) -> List[TextObject]:
        self._check("text_objects")
        out, seen = [], set()
        for e in self._ents:
            if not e["name"] or e["kind"] != "text" or e["name"] in seen:
                continue  # several objects of one name are one field, as with the laser's DLL
            seen.add(e["name"])
            out.append(TextObject(e["name"], e["variable"], self._texts.get(e["name"]), e.get("barcode", False),
                                  {f: (e.get("font") or {}).get(f, DEFAULT_FONT[f]) for f in TEXT_FONT_FIELDS}))
        return out

    # -- editing the loaded file -----------------------------------------------------

    def name_unnamed_texts(self, prefix: str = "T") -> List[str]:
        self._check("name_unnamed_texts")
        taken = {e["name"] for e in self._ents}
        given, n = [], 1
        for e in self._ents:
            if e["name"] or e["kind"] != "text":
                continue
            while "%s%d" % (prefix, n) in taken:
                n += 1
            e["name"] = "%s%d" % (prefix, n)
            taken.add(e["name"])
            self._texts[e["name"]] = e["text"] or ""
            given.append(e["name"])
        return given

    def curves(self):
        self._check("curves")
        if getattr(self, "_curves", None) is None:
            raise DriverError("curves", -3, "this file has no drawn lines for the mock")
        return [(int(p), [[float(x), float(y)] for x, y in pts]) for p, pts in self._curves]

    def entities(self) -> List[Entity]:
        self._check("entities")
        return [Entity(i, e["name"], e["kind"] == "text", list(e["box"]) if e["box"] else None, e["pen"])
                for i, e in enumerate(self._ents)]

    def save_ezd(self, path: str) -> None:
        self._check("save_ezd")
        objs = []
        for e in self._ents:
            o = {"name": e["name"]}
            if e["kind"] == "text":
                o["text"] = self._texts.get(e["name"], e["text"]) if e["name"] else e["text"]
                if e["variable"]:
                    o["variable"] = True
                if e.get("barcode"):
                    o["barcode"] = True
                if e.get("font"):
                    o["font"] = e["font"]
            else:
                o["kind"] = e["kind"]
            if e["box"]:
                o["box"] = e["box"]
            if e["pen"]:
                o["pen"] = e["pen"]
            if e.get("angle"):
                o["angle"] = e["angle"]
            objs.append(o)
        data = {"objects": objs}
        if self._box:
            data["box"] = self._box
        # Like the DLL: what is in memory, written pens too. Writing sets the settings only: the pen's
        # name and colour stay, and it is on again (unless switched off since, below).
        pens = dict(self._pens)
        for no, params in self._pen_mem.items():
            kept = {k: v for k, v in (self._pens.get(no) or {}).items() if k != "disabled"}
            pens[no] = dict(kept, **params)
        for no, off in self._pen_off.items():
            pens[no] = dict(pens.get(no) or {}, disabled=off)
        if pens:
            data["pens"] = pens
        try:
            with open(path, "wb") as f:
                f.write(json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"))
        except OSError as e:
            raise DriverError("save_ezd", 17, str(e))

    def add_file(self, path: str, name: str, x: float, y: float, align: int, ratio: float, pen: int,
                 hatch: bool) -> None:
        self._check("add_file")
        if not os.path.isfile(path):
            raise DriverError("add_file", 12, "cannot read %s" % path)
        if not 0 <= int(pen) <= 255:
            raise DriverError("add_file", 15, "invalid pen number")
        ext = dxf_extents(path) if path.lower().endswith(".dxf") else None
        w, h = ((ext[2] - ext[0]) * ratio, (ext[3] - ext[1]) * ratio) if ext else (10.0 * ratio, 10.0 * ratio)
        box = placed_box(float(x), float(y), w, h, int(align))
        self._ents.append({"name": name, "kind": "file", "text": "", "variable": False, "box": box, "pen": int(pen)})
        self.added_files.append({"path": path, "name": name, "x": x, "y": y, "align": align, "ratio": ratio,
                                 "pen": pen, "hatch": bool(hatch)})

    # -- the template editor -------------------------------------------------------------

    def _ent(self, call: str, name: str) -> Dict:
        self._check(call)
        hits = [e for e in self._ents if e["name"] == name and name]
        if not hits:
            raise DriverError(call, 18, "NOFINDENT (object not found)")
        return hits[0]

    def move_entity(self, name: str, dx: float, dy: float) -> None:
        e = self._ent("move_entity", name)
        if e["box"]:
            b = e["box"]
            e["box"] = [b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy]

    def rotate_entity(self, name: str, cx: float, cy: float, angle_deg: float) -> None:
        import math

        e = self._ent("rotate_entity", name)
        if e["box"]:  # the box of the turned box (a rectangle object)
            b, a = e["box"], math.radians(angle_deg)
            pts = [(x, y) for x in (b[0], b[2]) for y in (b[1], b[3])]
            rot = [(cx + (x - cx) * math.cos(a) - (y - cy) * math.sin(a),
                    cy + (x - cx) * math.sin(a) + (y - cy) * math.cos(a)) for x, y in pts]
            e["box"] = [min(p[0] for p in rot), min(p[1] for p in rot), max(p[0] for p in rot), max(p[1] for p in rot)]
        e["angle"] = (e.get("angle", 0.0) + angle_deg) % 360

    def scale_entity(self, name: str, cx: float, cy: float, sx: float, sy: float) -> None:
        e = self._ent("scale_entity", name)
        if e["box"]:
            b = e["box"]
            xs = sorted([cx + (b[0] - cx) * sx, cx + (b[2] - cx) * sx])
            ys = sorted([cy + (b[1] - cy) * sy, cy + (b[3] - cy) * sy])
            e["box"] = [xs[0], ys[0], xs[1], ys[1]]
        e["sx"] = e.get("sx", 1.0) * sx  # kept when the text changes, as with the DLL

    def entity_box(self, name: str) -> Optional[List[float]]:
        e = self._ent("entity_box", name)
        return list(e["box"]) if e["box"] else None

    def delete_entity(self, name: str) -> None:
        self._ent("delete_entity", name)
        self._ents = [e for e in self._ents if e["name"] != name]
        self._texts.pop(name, None)

    def rename_entity(self, name: str, new: str) -> None:
        self._ent("rename_entity", name)
        for e in self._ents:
            if e["name"] == name:  # like the DLL: every object of that name
                e["name"] = new
        if name in self._texts:
            self._texts[new] = self._texts.pop(name)

    def name_entity(self, index: int, new: str) -> None:
        self._check("name_entity")
        if not 0 <= int(index) < len(self._ents):
            raise DriverError("name_entity", 18, "NOFINDENT (object not found)")
        e = self._ents[int(index)]
        old, e["name"] = e["name"], new
        if e["kind"] == "text":
            self._texts[new] = self._texts.pop(old, None) if old else (e["text"] or "")

    def set_entity_pen(self, name: str, pen: int) -> None:
        e = self._ent("set_entity_pen", name)
        if not 0 <= int(pen) <= 255:
            raise DriverError("set_entity_pen", 15, "invalid pen number")
        e["pen"] = int(pen)

    def add_text(self, name: str, text: str, x: float, y: float, align: int = 8, pen: int = 0) -> None:
        self._check("add_text")
        if not 0 <= int(pen) <= 255:
            raise DriverError("add_text", 15, "invalid pen number")
        h = DEFAULT_FONT["height"]
        w = max(1, len(text)) * DEFAULT_FONT["width"]
        self._ents.append({"name": name, "kind": "text", "text": text, "variable": False,
                           "box": placed_box(float(x), float(y), w, h, int(align)), "pen": int(pen),
                           "barcode": False, "font": None})
        self._texts[name] = text

    def pen(self, no: int) -> Pen:
        self._check("pen")
        if not 0 <= int(no) <= 255:
            raise DriverError("pen", 15, "invalid pen number")
        key = str(int(no))
        given = self._pens.get(key, {})
        params = {f: given.get(f, DEFAULT_PEN[f]) for f, _ in PEN_FIELDS}
        color = str(given.get("color") or PEN_COLORS[int(no) % len(PEN_COLORS)])
        extra = {f: given.get(f, DEFAULT_PEN_EXTRA[f]) for f, _ in PEN_EXTRA_FIELDS}
        written = self._pen_mem.get(key)
        disabled = False if written is not None else bool(given.get("disabled", False))  # writing switches it on
        disabled = self._pen_off.get(key, disabled)
        return Pen(int(no), dict(written) if written is not None else params, str(given.get("name", "Default")),
                   disabled, color, extra)

    def set_pen(self, no: int, params) -> None:
        self._check("set_pen")
        if not 0 <= int(no) <= 255:
            raise DriverError("set_pen", 15, "invalid pen number")
        self._pen_mem[str(int(no))] = {f: params[f] for f, _ in PEN_FIELDS}  # KeyError: a setting missing
        self._pen_off.pop(str(int(no)), None)  # like lmc1_SetPenParam: the pen is on again
        self.pen_writes.append((int(no), dict(self._pen_mem[str(int(no))])))

    def set_pen_disabled(self, no: int, disabled: bool) -> None:
        self._check("set_pen_disabled")
        if not 0 <= int(no) <= 255:
            raise DriverError("set_pen_disabled", 15, "invalid pen number")
        self._pen_off[str(int(no))] = bool(disabled)

    def _off_pens(self) -> set:
        """Pens whose objects a mark leaves out (switched off in the file or since the load)."""
        return {int(k) for k, v in self._pens.items() if v.get("disabled") and k not in self._pen_mem
                and k not in self._pen_off} | {int(k) for k, v in self._pen_off.items() if v}

    def set_text(self, name: str, value: str) -> None:
        self._check("set_text")
        if name not in self._texts:
            raise DriverError("set_text", 4, "no text object %r" % name)
        for e in self._ents:
            if e["name"] == name and e["kind"] == "text" and e["box"]:
                # Like a left-aligned text in the DLL: as wide as its letters, scale kept.
                b, was = e["box"], self._texts[name] or e["text"] or ""
                turn = round((e.get("angle") or 0.0) / 90.0) % 4
                if not turn and len(was) > 2 and b[3] - b[1] > 1.2 * (b[2] - b[0]):
                    turn = 3   # drawn turned, without saying so: reads downwards
                wide = (b[3] - b[1]) if turn % 2 else (b[2] - b[0])
                if "char_w" not in e:
                    e["char_w"] = wide / max(1, len(was)) / e.get("sx", 1.0)
                n = max(1, len(value)) * e["char_w"] * e.get("sx", 1.0)
                e["box"] = ([b[0], b[1], b[0] + n, b[3]], [b[0], b[1], b[2], b[1] + n],
                            [b[2] - n, b[1], b[2], b[3]], [b[0], b[3] - n, b[2], b[3]])[turn]
        self._texts[name] = value

    def preview_image(self, width: int = 600, height: int = 400) -> Optional[Tuple[bytes, str]]:
        self._check("preview_image")
        return values_svg(self._texts, width, height), "image/svg+xml"

    def red_light_once(self, mode: str = "frame", entity: Optional[str] = None) -> None:
        self._check("red_light_once")
        if mode not in self.red_light_modes:
            raise DriverError("red_light_once", -2, "no red-light mode %r" % mode)
        if entity and entity not in {e["name"] for e in self._ents if e["name"]}:
            raise DriverError("red_light_once", 18, "NOFINDENT (object not found)")
        self.red_lights.append((mode, entity))
        del self.red_lights[:-50]
        self._stop.clear()
        self._stop.wait(self.red_light_seconds)

    def _fire(self, call: str, seconds: float) -> bool:
        """Simulated laser time; True if it ran to the end (not stopped)."""
        self._check(call)
        self._stop.clear()
        if self.fail_next_mark is not None:
            code, self.fail_next_mark = self.fail_next_mark, None
            raise DriverError(call, code, "simulated board fault")
        stopped = self._stop.wait(seconds)
        if self.disconnected:
            raise DriverError(call, 2, "board lost during mark")
        return not stopped

    def mark(self) -> bool:
        done = self._fire("mark", self.mark_seconds)
        if done:
            off = self._off_pens()
            # Objects whose pen is switched off are not marked.
            self.marks.append({n: v for n, v in self._texts.items()
                               if not any(e["name"] == n and e["pen"] in off for e in self._ents)})
            self.mark_offsets.append(self.offset)
            self.mark_rotations.append(self.rotation)
        return not done  # as the DLL: True when the mark was stopped

    def mark_entity(self, name: str) -> bool:
        self._check("mark_entity")
        if name not in {e["name"] for e in self._ents if e["name"]}:
            raise DriverError("mark_entity", 18, "NOFINDENT (object not found)")
        done = self._fire("mark_entity", self.mark_seconds / 2)
        if done:
            self.entity_marks.append(name)
            self.marks.append({name: self._texts[name]} if name in self._texts else {})
            self.mark_offsets.append(self.offset)
            self.mark_rotations.append(self.rotation)
        return not done

    # -- board, fonts, test burns -----------------------------------------------------

    def board_info(self) -> Dict:
        self._check("board_info")
        return {"laser_ready": self.laser_ready, "board_type": 1, "card_sn": 92252, "demo": False,
                "field_mm": self.field_mm}

    def fonts(self) -> List[Dict]:
        self._check("fonts")
        return [dict(f) for f in MOCK_FONTS]

    def mark_line(self, x1: float, y1: float, x2: float, y2: float, pen: int) -> None:
        if self._fire("mark_line", 0.3):
            self.burns.append(("line", float(x1), float(y1), float(x2), float(y2), int(pen)))

    def mark_point(self, x: float, y: float, ms: float, pen: int) -> None:
        if self._fire("mark_point", min(float(ms), 1000.0) / 1000.0):
            self.burns.append(("point", float(x), float(y), float(ms), int(pen)))

    def mark_crosses(self, points, half: float) -> None:
        if self._fire("mark_crosses", self.cross_seconds * len(points)):
            self.burns.append(("crosses", [tuple(map(float, p)) for p in points], float(half)))

    def mark_check_lines(self) -> None:
        if self._fire("mark_check_lines", 1.0):
            self.burns.append(("check_lines",))

    def layout_center(self):
        self._check("layout_center")
        b = self._box
        return ((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0) if b else None

    def set_offset(self, dx: float, dy: float, angle_deg: float = 0.0, cx: float = 0.0, cy: float = 0.0) -> None:
        self._check("set_offset")
        self.offset = (float(dx), float(dy))
        self.rotation = (float(angle_deg), float(cx), float(cy))
        self.transforms.append((self.offset, self.rotation))

    def stop_mark(self) -> None:
        # Deliberately no _check(): stop must always be accepted. Only the crash hook (tests).
        if self.seh_on == "stop_mark":
            raise OSError("exception: access violation reading 0x00000000")
        self._stop.set()

    def read_inputs(self) -> int:
        self._check("read_inputs")
        return self.inputs

    def read_inputs_live(self) -> int:
        self._check("read_inputs_live")
        return self.inputs

    # Demo: switching output door_output_bit on closes the simulated door (input door_bit -> 0).
    def read_outputs(self) -> int:
        self._check("read_outputs")
        return self.outputs

    def write_outputs(self, value: int) -> None:
        self._check("write_outputs")
        self.outputs = int(value) & 0xFFFF
        if self.door_output_bit is not None and self.outputs >> self.door_output_bit & 1:
            self.inputs &= ~(1 << self.door_bit)
