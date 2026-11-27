"""Simulated laser board, for development and tests without the machine.

A mock template is any file; if it holds JSON like
    {"objects": [{"name": "SERIAL", "variable": false}, {"name": "DM", "variable": false}]}
those are its text objects, otherwise it has one object named TEXT1.

An object may also carry "kind" ("text", the default, or e.g. "curve", "file": not text),
"box" ([min x, min y, max x, max y] in field mm) and "pen" (0..255). A name "" is an
unnamed object, which text_objects() leaves out, as the real DLL does.

"pens" ({"1": {"power": 80, "speed": 1000, "freq": 30000, "name": "Stahl", "disabled": false}, ...})
sets pen settings (PEN_FIELDS names); every other pen has DEFAULT_PEN.
"""

from __future__ import annotations

import json
import os
import threading
from typing import Dict, List, Optional, Tuple

from ...common.preview import values_svg
from .base import PEN_FIELDS, Driver, DriverError, Entity, Pen, TestText, TextObject, placed_box

# Settings of a pen the mock file does not mention (plausible values for a fiber laser).
DEFAULT_PEN = {"loops": 1, "speed": 500.0, "power": 50.0, "current": 0.0, "freq": 20000, "q_pulse": 10.0,
               "start_tc": 300, "laser_off_tc": 100, "end_tc": 300, "poly_tc": 100, "jump_speed": 4000.0,
               "jump_pos_tc": 500, "jump_dist_tc": 100, "end_comp": 0.0, "acc_dist": 0.0, "point_time": 0.1,
               "pulse_point": False, "pulse_num": 1, "fly_speed": 0.0}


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

    def __init__(self, mark_seconds: float = 2.0, red_light_seconds: float = 0.3,
                 door_output_bit: Optional[int] = None, door_bit: int = 0, **_ignored):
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
        try:
            data = json.loads(raw.decode("utf-8"))
            ents = [{"name": str(o.get("name") or ""), "kind": o.get("kind") or "text", "text": o.get("text", ""),
                     "variable": bool(o.get("variable", False)), "box": o.get("box"), "pen": o.get("pen", 0)}
                    for o in data.get("objects", [])]
            box = data.get("box")  # [minx, miny, maxx, maxy] of the layout, optional
            pens = {str(k): dict(v) for k, v in (data.get("pens") or {}).items()}
        except (ValueError, UnicodeDecodeError, AttributeError, KeyError, TypeError):
            pass
        self._ents = ents or [{"name": "TEXT1", "kind": "text", "text": "", "variable": False, "box": None, "pen": 0}]
        self._texts = {e["name"]: e["text"] or "" for e in self._ents if e["name"] and e["kind"] == "text"}
        self._box = box if ents else None
        self._pens = pens if ents else {}
        self._pen_mem = {}  # like the DLL: the file's own pens again

    def make_test_file(self, path: str, objects: List[TestText]) -> None:
        """The mock's own .ezd format (JSON), as load_ezd reads it."""
        self._check("make_test_file")
        data = {"objects": [{"name": o.name, "text": o.text} for o in objects]}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        self.load_ezd(path)

    def text_objects(self) -> List[TextObject]:
        self._check("text_objects")
        return [TextObject(e["name"], e["variable"], self._texts.get(e["name"]))
                for e in self._ents if e["name"] and e["kind"] == "text"]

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
            else:
                o["kind"] = e["kind"]
            if e["box"]:
                o["box"] = e["box"]
            if e["pen"]:
                o["pen"] = e["pen"]
            objs.append(o)
        data = {"objects": objs}
        if self._box:
            data["box"] = self._box
        pens = dict(self._pens, **self._pen_mem)  # like the DLL: what is in memory, written pens too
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

    def pen(self, no: int) -> Pen:
        self._check("pen")
        if not 0 <= int(no) <= 255:
            raise DriverError("pen", 15, "invalid pen number")
        given = self._pens.get(str(int(no)), {})
        params = {f: given.get(f, DEFAULT_PEN[f]) for f, _ in PEN_FIELDS}
        written = self._pen_mem.get(str(int(no)))
        if written is not None:
            return Pen(int(no), dict(written), str(given.get("name", "Default")), False)
        return Pen(int(no), params, str(given.get("name", "Default")), bool(given.get("disabled", False)))

    def set_pen(self, no: int, params) -> None:
        self._check("set_pen")
        if not 0 <= int(no) <= 255:
            raise DriverError("set_pen", 15, "invalid pen number")
        self._pen_mem[str(int(no))] = {f: params[f] for f, _ in PEN_FIELDS}  # KeyError: a setting missing
        self.pen_writes.append((int(no), dict(self._pen_mem[str(int(no))])))

    def set_text(self, name: str, value: str) -> None:
        self._check("set_text")
        if name not in self._texts:
            raise DriverError("set_text", 4, "no text object %r" % name)
        self._texts[name] = value

    def preview_image(self, width: int = 600, height: int = 400) -> Optional[Tuple[bytes, str]]:
        self._check("preview_image")
        return values_svg(self._texts, width, height), "image/svg+xml"

    def red_light_once(self) -> None:
        self._check("red_light_once")
        self._stop.clear()
        self._stop.wait(self.red_light_seconds)

    def mark(self) -> None:
        self._check("mark")
        self._stop.clear()
        if self.fail_next_mark is not None:
            code, self.fail_next_mark = self.fail_next_mark, None
            raise DriverError("mark", code, "simulated board fault")
        stopped = self._stop.wait(self.mark_seconds)
        if self.disconnected:
            raise DriverError("mark", 2, "board lost during mark")
        if not stopped:
            self.marks.append(dict(self._texts))
            self.mark_offsets.append(self.offset)
            self.mark_rotations.append(self.rotation)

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
        # Deliberately no _check(): stop must always be accepted.
        self._stop.set()

    def read_inputs(self) -> int:
        self._check("read_inputs")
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
