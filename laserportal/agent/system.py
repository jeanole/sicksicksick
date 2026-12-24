"""Operating-system helpers: is SIC Laser PC running, and the rotating DLL call log."""

from __future__ import annotations

import csv
import io
import logging
import logging.handlers
import os
import subprocess
import sys
import time
from typing import Callable, List, Optional

from .. import oscmd
from .drivers.base import Driver

OWNER_CHECK_TIMEOUT = 15.0  # seconds tasklist may take before connect gives up asking


def make_board_owner_check(process_names: List[str]) -> Callable[[], Optional[str]]:
    """Return a function giving the name of a running program that owns the board, or None."""
    wanted = {p.lower() for p in process_names}

    def check() -> Optional[str]:
        if sys.platform != "win32" or not wanted:
            return None
        # With a time limit: a hanging tasklist (WMI) must not hold connect for ever. A failure is
        # raised (OSError), not taken as "not running": the caller decides.
        try:
            res = oscmd.run(["tasklist", "/FO", "CSV", "/NH"], timeout=OWNER_CHECK_TIMEOUT,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise OSError("tasklist did not answer within %.0f s" % OWNER_CHECK_TIMEOUT)
        rows = [row for row in csv.reader(io.StringIO(res.stdout or "")) if len(row) > 1]
        if res.returncode != 0 or not rows:  # some program always runs: an empty list is a failed question
            raise OSError("tasklist failed (code %s): it is not known whether SIC Laser PC is running" % res.returncode)
        for row in rows:
            if row[0].lower() in wanted:
                return row[0]
        return None

    return check


def setup_call_log(log_dir: str) -> logging.Logger:
    """Rotating text log of every DLL call with its return code (spec section 9)."""
    os.makedirs(log_dir, exist_ok=True)
    logger = logging.getLogger("laserportal.dllcalls")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        h = logging.handlers.RotatingFileHandler(os.path.join(log_dir, "dll_calls.log"),
                                                 maxBytes=5_000_000, backupCount=10, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(threadName)s %(message)s"))
        logger.addHandler(h)
    return logger


# Calls the agent repeats on a timer: their answer is logged only when it changes (errors always).
POLLED = ("read_inputs", "read_inputs_live", "read_outputs", "board_info")
_UNSET = object()

class LoggingDriver(Driver):
    """Wraps a driver and logs every call, its duration and its outcome."""

    def __init__(self, inner: Driver, logger: logging.Logger):
        self._inner = inner
        self._log = logger
        self.name = inner.name
        self._polled = {}  # last answer of each POLLED call

    def __getattr__(self, item):  # attributes such as test hooks pass through
        return getattr(self._inner, item)

    @property
    def stop_supported(self):
        return getattr(self._inner, "stop_supported", True)

    @property
    def layout_supported(self):
        return getattr(self._inner, "layout_supported", False)

    @property
    def red_light_modes(self):
        return tuple(getattr(self._inner, "red_light_modes", ("frame",)))

    @property
    def entity_supported(self):
        return getattr(self._inner, "entity_supported", False)

    def layout_center(self): return self._wrap("layout_center")

    def set_offset(self, dx, dy, angle_deg=0.0, cx=0.0, cy=0.0):
        return self._wrap("set_offset", dx, dy, angle_deg, cx, cy)

    def _wrap(self, name: str, *args):
        t0 = time.perf_counter()
        shown = ", ".join(repr(a) for a in args)
        try:
            out = getattr(self._inner, name)(*args)
        except Exception as e:
            self._log.info("%s(%s) -> ERROR %s [%.0f ms]", name, shown, e, (time.perf_counter() - t0) * 1000)
            raise
        if name in POLLED:
            # Read every poll (up to 20 times a second): logged only when the answer changes.
            if self._polled.get(name, _UNSET) == out:
                return out
            self._polled[name] = out
        summary = "%d bytes" % len(out[0]) if name == "preview_image" and out else repr(out)
        if name == "text_objects":
            summary = "%d objects" % len(out)
        elif name == "fonts":
            summary = "%d fonts" % len(out)
        elif name == "curves":
            summary = "%d lines, %d points" % (len(out), sum(len(c[1]) for c in out))
        self._log.info("%s(%s) -> %s [%.0f ms]", name, shown, summary, (time.perf_counter() - t0) * 1000)
        return out

    def initialise(self): return self._wrap("initialise")
    def close(self): return self._wrap("close")
    def load_ezd(self, path): return self._wrap("load_ezd", path)
    def make_test_file(self, path, objects): return self._wrap("make_test_file", path, objects)
    def text_objects(self): return self._wrap("text_objects")
    def set_text(self, name, value): return self._wrap("set_text", name, value)
    def preview_image(self, width=600, height=400): return self._wrap("preview_image", width, height)
    def red_light_once(self, mode="frame", entity=None): return self._wrap("red_light_once", mode, entity)
    def mark(self): return self._wrap("mark")
    def mark_entity(self, name): return self._wrap("mark_entity", name)
    def board_info(self): return self._wrap("board_info")
    def fonts(self): return self._wrap("fonts")
    def set_pen_disabled(self, no, disabled): return self._wrap("set_pen_disabled", no, disabled)
    def mark_line(self, x1, y1, x2, y2, pen): return self._wrap("mark_line", x1, y1, x2, y2, pen)
    def mark_point(self, x, y, ms, pen): return self._wrap("mark_point", x, y, ms, pen)
    def mark_crosses(self, points, half): return self._wrap("mark_crosses", points, half)
    def mark_check_lines(self): return self._wrap("mark_check_lines")
    def stop_mark(self): return self._wrap("stop_mark")
    def read_inputs(self): return self._wrap("read_inputs")
    def read_inputs_live(self): return self._wrap("read_inputs_live")
    def read_outputs(self): return self._wrap("read_outputs")
    def write_outputs(self, value): return self._wrap("write_outputs", value)
    # Every Driver method must be here: the base class's fallbacks ("this driver cannot ...") would
    # otherwise answer instead of the real driver (tests/test_agent.py checks the list is complete).
    def check_text(self, value): return self._inner.check_text(value)  # not logged; a driver call all the same (worker only)
    def name_unnamed_texts(self, prefix="T"): return self._wrap("name_unnamed_texts", prefix)
    def entities(self): return self._wrap("entities")
    def curves(self): return self._wrap("curves")
    def save_ezd(self, path): return self._wrap("save_ezd", path)
    def new_file(self): return self._wrap("new_file")
    def add_file(self, path, name, x, y, align, ratio, pen, hatch):
        return self._wrap("add_file", path, name, x, y, align, ratio, pen, hatch)
    def move_entity(self, name, dx, dy): return self._wrap("move_entity", name, dx, dy)
    def rotate_entity(self, name, cx, cy, angle_deg): return self._wrap("rotate_entity", name, cx, cy, angle_deg)
    def scale_entity(self, name, cx, cy, sx, sy): return self._wrap("scale_entity", name, cx, cy, sx, sy)
    def entity_box(self, name): return self._wrap("entity_box", name)
    def delete_entity(self, name): return self._wrap("delete_entity", name)
    def rename_entity(self, name, new): return self._wrap("rename_entity", name, new)
    def name_entity(self, index, new): return self._wrap("name_entity", index, new)
    def set_entity_pen(self, name, pen): return self._wrap("set_entity_pen", name, pen)
    def add_text(self, name, text, x, y, align=8, pen=0): return self._wrap("add_text", name, text, x, y, align, pen)
    def pen(self, no): return self._wrap("pen", no)
    def set_pen(self, no, params): return self._wrap("set_pen", no, params)
