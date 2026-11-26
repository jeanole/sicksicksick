"""Simulated laser board, for development and tests without the machine.

A mock template is any file; if it holds JSON like
    {"objects": [{"name": "SERIAL", "variable": false}, {"name": "DM", "variable": false}]}
those are its text objects, otherwise it has one object named TEXT1.
"""

from __future__ import annotations

import json
import threading
from typing import Dict, List, Optional, Tuple

from ...common.preview import values_svg
from .base import Driver, DriverError, TestText, TextObject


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
        self._objects: List[TextObject] = []
        self._texts: Dict[str, str] = {}
        self._stop = threading.Event()

    def _check(self, call: str) -> None:
        if self.crash_on == call:
            import os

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
        self._objects = []
        self._texts = {}

    def load_ezd(self, path: str) -> None:
        self._check("load_ezd")
        try:
            with open(path, "rb") as f:
                raw = f.read()
        except OSError as e:
            raise DriverError("load_ezd", 3, str(e))
        objects = None
        try:
            data = json.loads(raw.decode("utf-8"))
            objects = [TextObject(o["name"], bool(o.get("variable", False)), o.get("text", ""))
                       for o in data.get("objects", [])]
            self._box = data.get("box")  # [minx, miny, maxx, maxy] of the layout, optional
        except (ValueError, UnicodeDecodeError, AttributeError, KeyError, TypeError):
            pass
        self._objects = objects or [TextObject("TEXT1", False, "")]
        self._texts = {o.name: o.text or "" for o in self._objects}
        if objects is None:
            self._box = None

    def make_test_file(self, path: str, objects: List[TestText]) -> None:
        """The mock's own .ezd format (JSON), as load_ezd reads it."""
        self._check("make_test_file")
        data = {"objects": [{"name": o.name, "text": o.text} for o in objects]}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        self.load_ezd(path)

    def text_objects(self) -> List[TextObject]:
        self._check("text_objects")
        return [TextObject(o.name, o.variable, self._texts.get(o.name)) for o in self._objects]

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
        b = getattr(self, "_box", None)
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
