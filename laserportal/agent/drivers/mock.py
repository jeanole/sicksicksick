"""Simulated laser board, for development and tests without the machine.

A mock template is any file; if it holds JSON like
    {"objects": [{"name": "SERIAL", "variable": false}, {"name": "DM", "variable": false}]}
those are its text objects, otherwise it has one object named TEXT1.
"""

from __future__ import annotations

import json
import threading
from html import escape
from typing import Dict, List, Optional, Tuple

from .base import Driver, DriverError, TextObject


class MockDriver(Driver):
    name = "mock"

    def __init__(self, mark_seconds: float = 2.0, red_light_seconds: float = 0.3, **_ignored):
        self.mark_seconds = float(mark_seconds)
        self.red_light_seconds = float(red_light_seconds)
        self.initialised = False
        self.inputs = 0
        # Test hooks
        self.fail_next_mark: Optional[int] = None
        self.disconnected = False
        self.marks: List[Dict[str, str]] = []
        self._objects: List[TextObject] = []
        self._texts: Dict[str, str] = {}
        self._stop = threading.Event()

    def _check(self, call: str) -> None:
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
        except (ValueError, UnicodeDecodeError, AttributeError, KeyError, TypeError):
            pass
        self._objects = objects or [TextObject("TEXT1", False, "")]
        self._texts = {o.name: o.text or "" for o in self._objects}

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
        lines = []
        y = 40
        for name, text in self._texts.items():
            lines.append(
                '<text x="20" y="%d" font-family="monospace" font-size="20">%s</text>'
                '<text x="20" y="%d" font-family="sans-serif" font-size="11" fill="#888">%s</text>'
                % (y, escape(text), y + 16, escape(name))
            )
            y += 50
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">'
            '<rect width="100%%" height="100%%" fill="#fff" stroke="#ccc"/>%s</svg>'
            % (width, height, width, height, "".join(lines))
        )
        return svg.encode("utf-8"), "image/svg+xml"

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

    def stop_mark(self) -> None:
        # Deliberately no _check(): stop must always be accepted.
        self._stop.set()

    def read_inputs(self) -> int:
        self._check("read_inputs")
        return self.inputs
