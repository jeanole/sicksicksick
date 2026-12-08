"""A drawn laser compartment for the demo and the tests: what a camera looking at the table at an
angle would see. A plate lies somewhere in the field; the red light traces the layout's frame where
the (simulated) laser points it; marks stay on the plate.

The scene knows the truth (where the plate is, the real pixel-to-mm relation); the portal has to
find it out from the pictures alone, as on the machine.
"""

from __future__ import annotations

import math
import random
import threading
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from .vision import rotate, to_px


def camera_matrix(size: Tuple[int, int], field: Tuple[float, float]) -> np.ndarray:
    """mm -> pixel matrix of a camera that looks at the field from the front left, a little tilted."""
    w, h = size
    fw, fh = field
    # The field's corners (mm: top left, top right, bottom right, bottom left) in the picture.
    mm = np.float32([[-fw / 2, fh / 2], [fw / 2, fh / 2], [fw / 2, -fh / 2], [-fw / 2, -fh / 2]])
    px = np.float32([[0.20 * w, 0.14 * h], [0.84 * w, 0.20 * h], [0.90 * w, 0.90 * h], [0.10 * w, 0.82 * h]])
    return cv2.getPerspectiveTransform(mm, px)


class Scene:
    """state(): what the laser does right now, as the demo tells it:
    {"job": id or None, "red": bool, "marking": bool, "frames": [[4 corner points mm], ...],
     "plate": (w, h) mm or None}."""

    _NEVER = object()   # no picture drawn yet

    def __init__(self, state: Callable[[], Dict], size: Tuple[int, int] = (960, 720),
                 field: Tuple[float, float] = (100.0, 100.0), seed: Optional[int] = None):
        self.state = state
        self.size = size
        self.field = field
        self.m = camera_matrix(size, field)       # mm -> px (the truth)
        self.rng = random.Random(seed)
        self.plate: Optional[Dict] = None         # {"cx", "cy", "angle", "w", "h"}: where the part really lies
        self.shape: Optional[List] = None         # the part's outline in its own mm (None: a w x h rectangle)
        self.part_in = True                       # False: the operator took the part out (empty field)
        self.marks: List[np.ndarray] = []         # marked frames, as pixel polygons
        # Focus aid: two red pointers that meet in the middle of the field when the surface is at
        # focus. height_mm = surface above focus; each dot moves by its own pixels per mm of height
        # (unequal, as a camera on the laser head, looking at an angle, sees them).
        self.focus_lights = True
        self.height_mm = 0.0                      # set by the column (the head too low = surface too high)
        self.gauge_mm = 0.0                       # a gauge block laid on the part
        self.dot_shift = ((7.0, 1.5), (-5.0, 2.5))
        self._shape_no = 0
        self._plate_size: Optional[Tuple[float, float]] = None
        self._job = self._NEVER
        self._was_marking = False
        self._lock = threading.Lock()
        self._table = self._draw_table()
        self._n = 0

    def _draw_table(self) -> np.ndarray:
        w, h = self.size
        rng = np.random.default_rng(7)
        img = np.full((h, w, 3), 46, np.uint8)
        img = cv2.add(img, rng.integers(0, 14, (h, w, 1), dtype=np.uint8).repeat(3, axis=2))
        fw, fh = self.field
        # The table's slots, to look like a machine table and not to be mistaken for a plate.
        for i in range(-2, 3):
            y = i * fh / 5
            a, b = to_px(np.linalg.inv(self.m), [[-fw * 0.7, y], [fw * 0.7, y]])
            cv2.line(img, tuple(int(v) for v in a), tuple(int(v) for v in b), (30, 30, 30), 2, cv2.LINE_AA)
        return cv2.GaussianBlur(img, (3, 3), 0)

    def _px(self, pts_mm) -> np.ndarray:
        return to_px(np.linalg.inv(self.m), pts_mm)

    def place_plate(self, w: float, h: float, cx: Optional[float] = None, cy: Optional[float] = None,
                    angle: Optional[float] = None) -> Dict:
        """Put a new, unmarked part on the table: somewhere near the middle unless told where."""
        fw, fh = self.field
        with self._lock:
            self.plate = {
                "w": w, "h": h,
                "cx": self.rng.uniform(-0.12, 0.12) * fw if cx is None else cx,
                "cy": self.rng.uniform(-0.12, 0.12) * fh if cy is None else cy,
                "angle": self.rng.uniform(-12, 12) if angle is None else angle}
            self.marks = []
            self.shape = None
            self.part_in = True
            return dict(self.plate)

    def place_part(self, shape: List, cx: Optional[float] = None, cy: Optional[float] = None,
                   angle: Optional[float] = None) -> Dict:
        """A part of any outline (points in its own mm, around its own origin)."""
        xs, ys = [p[0] for p in shape], [p[1] for p in shape]
        out = self.place_plate(max(xs) - min(xs), max(ys) - min(ys), cx, cy, angle)
        with self._lock:
            self.shape = [list(p) for p in shape]
        return out

    def _plate_corners(self) -> np.ndarray:
        p = self.plate
        own = self.shape or [(sx * p["w"] / 2, sy * p["h"] / 2) for sx, sy in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
        pts = [rotate(x, y, p["angle"]) for x, y in own]
        return np.array([[p["cx"] + x, p["cy"] + y] for x, y in pts])

    def dots_px(self) -> List[Tuple[float, float]]:
        """Where the two focus pointers hit the surface, in the picture (the truth, for tests)."""
        x0, y0 = self._px([[0.0, 0.0]])[0]
        up = self.height_mm + self.gauge_mm
        return [(x0 + up * kx, y0 + up * ky) for kx, ky in self.dot_shift]

    # -- what the demo's operator does by hand -------------------------------------------------

    def demo_state(self) -> Dict:
        return {"part_in": self.part_in, "gauge": self.gauge_mm > 0, "gauge_mm": DEMO_GAUGE_MM,
                "height_mm": round(self.height_mm, 2), "shape": DEMO_SHAPES[self._shape_no][0]}

    def demo(self, action: str) -> Dict:
        """part_out / part_in, up / down (the column, DEMO_STEP_MM), gauge (laid on or taken off),
        next_part (another part, somewhere near the middle), next_shape (another kind of part)."""
        if action in ("part_out", "part_in"):
            self.part_in = action == "part_in"
        elif action in ("up", "down"):   # the head up: the surface is further from it
            self.height_mm = max(-15.0, min(15.0, self.height_mm + (-DEMO_STEP_MM if action == "up" else DEMO_STEP_MM)))
        elif action == "gauge":
            self.gauge_mm = 0.0 if self.gauge_mm else DEMO_GAUGE_MM
        elif action in ("next_part", "next_shape"):
            if action == "next_shape":
                self._shape_no = (self._shape_no + 1) % len(DEMO_SHAPES)
            make = DEMO_SHAPES[self._shape_no][1]
            if make is None:
                w, h = (self.plate["w"], self.plate["h"]) if self.plate and self.shape is None else self._plate_size or (50.0, 20.0)
                self.place_plate(w, h)
            else:
                self.place_part(make())
        else:
            raise ValueError("unknown action %r" % action)
        return self.demo_state()

    def render(self) -> np.ndarray:
        st = self.state() or {}
        with self._lock:
            if st.get("job") != self._job:   # another job loaded: the operator put the next part in
                first, self._job = self._job is self._NEVER, st.get("job")
                self.marks = []
                if not (first and self.plate is not None):
                    self.plate = None
            self._plate_size = st.get("plate") or self._plate_size
            if self.plate is None and st.get("plate"):
                pw, ph = st["plate"]
                fw, fh = self.field
                self.plate = {"w": pw, "h": ph, "cx": self.rng.uniform(-0.12, 0.12) * fw,
                              "cy": self.rng.uniform(-0.12, 0.12) * fh, "angle": self.rng.uniform(-12, 12)}
            img = self._table.copy()
            if self.plate is not None and self.part_in:
                poly = self._px(self._plate_corners()).astype(np.int32)
                cv2.fillPoly(img, [poly], (188, 190, 186), cv2.LINE_AA)
                cv2.polylines(img, [poly], True, (120, 120, 120), 1, cv2.LINE_AA)
            frames_px = [self._px(f).astype(np.int32) for f in st.get("frames") or []]
            if st.get("marking"):
                self._was_marking = True
            elif self._was_marking:  # the mark has ended: it stays on the plate
                self._was_marking = False
                self.marks += frames_px
            for m in self.marks if self.part_in else []:
                cv2.fillConvexPoly(img, m, (70, 72, 70), cv2.LINE_AA)
            self._n += 1
            noise = np.random.default_rng(self._n).integers(0, 6, img.shape[:2], dtype=np.uint8)
            img = cv2.add(img, noise[:, :, None].repeat(3, axis=2))
            if st.get("red") or st.get("marking"):
                glow = np.zeros_like(img)
                for f in frames_px:
                    cv2.polylines(glow, [f], True, (40, 40, 255), 3, cv2.LINE_AA)
                img = cv2.add(img, cv2.GaussianBlur(glow, (5, 5), 0))
                for f in frames_px:
                    cv2.polylines(img, [f], True, (90, 90, 255), 1, cv2.LINE_AA)
            if self.focus_lights:
                for x, y in self.dots_px():   # drawn finer than one pixel (shift = 4 binary places)
                    c = (int(round(x * 16)), int(round(y * 16)))
                    cv2.circle(img, c, 6 * 16, (50, 50, 255), -1, cv2.LINE_AA, 4)
                    cv2.circle(img, c, 2 * 16, (255, 255, 255), -1, cv2.LINE_AA, 4)
            return img


def _round(r: float, n: int = 40, a0: float = 0.0, a1: float = 360.0) -> List[List[float]]:
    return [[r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), r * math.sin(math.radians(a0 + (a1 - a0) * i / n))]
            for i in range(n + (0 if a1 - a0 >= 360 else 1))]


def shape_pipe() -> List[List[float]]:
    """A piece of pipe lying on its side: from above a long rectangle."""
    return [[-32, -7], [32, -7], [32, 7], [-32, 7]]


def shape_ring() -> List[List[float]]:
    """A round pipe part (a ring, a cap): no direction of its own."""
    return _round(16)


def shape_flange() -> List[List[float]]:
    """A round plate with a handle (an orifice plate): the handle gives the direction."""
    return _round(15, 36, 18, 342) + [[30, -5], [30, 5]]


def shape_vessel() -> List[List[float]]:
    """A condensate pot lying on its side: a body with a round end and a neck."""
    return [[x - 6, y] for x, y in _round(13, 18, 90, 270)] + [[10, -13], [10, -4], [24, -4], [24, 4], [10, 4], [10, 13]]


DEMO_SHAPES = (("plate", None), ("pipe", shape_pipe), ("ring", shape_ring), ("flange", shape_flange), ("vessel", shape_vessel))
DEMO_STEP_MM = 0.5
DEMO_GAUGE_MM = 5.0


def frame_corners(box: List[float], align: Dict, slot: Tuple[float, float] = (0.0, 0.0)) -> List[List[float]]:
    """Corners (mm) of a layout frame [x0, y0, x1, y1] as the laser draws it: turned by the
    alignment's angle about its centre (cx, cy), then shifted by the alignment and the plate's place."""
    x0, y0, x1, y1 = box
    out = []
    for x, y in ((x0, y1), (x1, y1), (x1, y0), (x0, y0)):
        rx, ry = rotate(x - align.get("cx", 0.0), y - align.get("cy", 0.0), align.get("angle", 0.0))
        out.append([rx + align.get("cx", 0.0) + align.get("dx", 0.0) + slot[0],
                    ry + align.get("cy", 0.0) + align.get("dy", 0.0) + slot[1]])
    return out


def angle_of(corners_mm) -> float:
    """Direction of a frame's top edge, degrees (for tests)."""
    (x0, y0), (x1, y1) = corners_mm[0], corners_mm[1]
    return math.degrees(math.atan2(y1 - y0, x1 - x0))
