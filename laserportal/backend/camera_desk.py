"""Trying the camera at a desk, without a laser: for testing only.

Calibrating and aligning read the laser's red light in the picture, and the simulated laser has none.
With laser.driver "mock" and a real (usb) camera, two things stand in for it:

  the sheet   a page of printed markers at known places (sheet_html), laid on the table in place of
              the laser field. find_sheet() gives the pixel and mm pairs the red light gives on the machine.
  the light   DeskLight draws the simulated laser's frame into every picture, where the calibration puts
              it. Everything after that (finding the part, aligning, teaching) runs unchanged.

The frame is drawn on the sheet's plane: on a tall part it does not climb onto the part's top, as the
real red light does. Never used with a real laser: there the red light calibrates.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

from . import vision as V
from .camera_scene import frame_corners, shown_align

log = logging.getLogger("laserportal.camera")

COLS, ROWS = 5, 4                 # markers across and down the sheet, numbered from the top left
PAGE = (297.0, 210.0)             # A4, landscape
USABLE = (270.0, 170.0)           # at most this much of the field fits on it, with the ruler below
MIN_MARKERS = 6                   # fewer seen: part of the sheet is covered or out of the picture
DIM = 0.8                         # pictures are darkened to this: white paper leaves no room for red otherwise
AGENT_PAUSE_S = 2.0               # with a real laser, or after no answer: not asked again before
ASK_EVERY_S = 0.05                # how often the simulated laser is asked for its red light
FIRST_ANSWER_S = 2.0              # the first picture waits this long at most for the first answer
DEFAULT_BOX = (-15.0, -5.0, 15.0, 5.0)   # frame of a template whose size the simulated laser cannot read


# ------------------------------------------------------------------------------ the sheet

def _dictionary():
    aruco = getattr(cv2, "aruco", None)
    if aruco is None or not hasattr(aruco, "ArucoDetector"):
        raise V.VisionError("no_aruco", "this OpenCV cannot read the calibration sheet (4.7 or newer is needed)")
    return aruco, aruco.getPredefinedDictionary(aruco.DICT_4X4_50)


def sheet_markers(field: Tuple[float, float]) -> Dict[int, List[List[float]]]:
    """Marker number -> its corners in field mm (top left, top right, bottom right, bottom left)."""
    w, h = min(field[0], USABLE[0]), min(field[1], USABLE[1])
    s = min(14.0, w / (1.5 * COLS), h / (1.5 * ROWS))
    out = {}
    for r in range(ROWS):
        for c in range(COLS):
            x, y = -w / 2 + (w - s) * c / (COLS - 1), h / 2 - (h - s) * r / (ROWS - 1)
            out[r * COLS + c] = [[x, y], [x + s, y], [x + s, y - s], [x, y - s]]
    return out


def sheet_html(field: Tuple[float, float]) -> str:
    """The sheet as a page to print at 100 %: markers, the middle of the field, a 100 mm ruler."""
    aruco, words = _dictionary()
    cx, cy = PAGE[0] / 2, 10 + USABLE[1] / 2
    parts = []
    for no, corners in sheet_markers(field).items():
        x, y = cx + corners[0][0], cy - corners[0][1]
        s = corners[1][0] - corners[0][0]
        parts.append('<rect x="%.3f" y="%.3f" width="%.3f" height="%.3f"/>' % (x, y, s, s))
        bits = aruco.generateImageMarker(words, no, 6)   # 4 x 4 bits and the black border: one pixel each
        for j, i in zip(*np.nonzero(bits)):
            # A hair larger than its cell, so that no black line shows between two white ones.
            parts.append('<rect x="%.3f" y="%.3f" width="%.3f" height="%.3f" fill="#fff"/>'
                         % (x + i * s / 6, y + j * s / 6, s / 6 + 0.02, s / 6 + 0.02))
    parts.append('<path d="M%.2f %.2fh6M%.2f %.2fv6" stroke="#000" stroke-width="0.2"/>' % (cx - 3, cy, cx, cy - 3))
    x0, y0 = cx - 50, 195.0
    ticks = "".join("M%.1f %.1fv-%.1f" % (x0 + i * 10, y0, 4 if i % 5 == 0 else 2) for i in range(11))
    parts.append('<path d="M%.1f %.1fh100%s" stroke="#000" stroke-width="0.25" fill="none"/>' % (x0, y0, ticks))
    parts.append('<text x="%.1f" y="201" font-size="4" text-anchor="middle" font-family="sans-serif">100 mm '
                 '(100 %% drucken / print at 100 %%)</text>' % cx)
    return ('<!DOCTYPE html><html><head><meta charset="utf-8"><title>%g x %g mm</title><style>@page{size:A4 landscape;'
            'margin:0}body{margin:0}svg{display:block;background:#fff}</style></head><body><svg xmlns="http://www.w3.org/2000/svg" '
            'width="297mm" height="209mm" viewBox="0 0 297 209">%s</svg></body></html>' % (field[0], field[1], "".join(parts)))


def find_sheet(frame: np.ndarray, field: Tuple[float, float]) -> Dict:
    """The sheet's markers in a picture: {"px", "mm": corner pairs, "markers": how many were seen}."""
    aruco, words = _dictionary()
    params = aruco.DetectorParameters()
    params.cornerRefinementMethod = aruco.CORNER_REFINE_SUBPIX
    corners, ids, _rejected = aruco.ArucoDetector(words, params).detectMarkers(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
    where = sheet_markers(field)
    px, mm, seen = [], [], 0
    for c, no in zip(corners, [] if ids is None else np.asarray(ids).ravel()):
        if int(no) in where:
            px += np.asarray(c, dtype=np.float64).reshape(-1, 2).tolist()
            mm += where[int(no)]
            seen += 1
    if seen < MIN_MARKERS:
        raise V.VisionError("no_sheet", "only %d of %d markers of the calibration sheet are seen" % (seen, len(where)),
                            {"seen": seen, "needed": MIN_MARKERS})
    return {"px": px, "mm": mm, "markers": seen}


# ------------------------------------------------------------------------------ the light

class DeskLight:
    """Camera.overlay: draws what the simulated laser's red light shows into each picture."""

    def __init__(self, status: Callable[[], Dict], matrix: Callable[[], Optional[np.ndarray]], template_dir: str):
        self.status, self.matrix, self.template_dir = status, matrix, template_dir
        self.on = False            # a simulated laser is there (as last heard)
        self._st: Dict = {}        # the laser's state as last heard
        self._st_t: Optional[float] = None    # ... and when it was asked for
        self.as_of: Optional[float] = None    # the same for the picture drawn last (None: no simulated laser)
        self._asking: Optional[threading.Thread] = None
        self._ask_at = 0.0
        self._heard = threading.Event()
        self._boxes: Dict[str, Tuple] = {}

    def _box(self, template: str, filled: Dict) -> Tuple:
        """The frame around a template's objects: from the simulated laser's own file format (JSON);
        FILLED: the texts' real sizes with the job's values."""
        if template not in self._boxes:
            found = None
            try:
                with open(os.path.join(self.template_dir, template), "r", encoding="utf-8") as f:
                    found = [(str(o.get("name") or ""), [float(v) for v in o["box"]])
                             for o in json.load(f).get("objects", []) if o.get("box")]
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                pass
            if not found:
                log.info("camera desk test: no size known for %s, a frame of 30 x 10 mm is shown", template)
            self._boxes[template] = found or [("", DEFAULT_BOX)]
        bs = [filled.get(n) or b for n, b in self._boxes[template]]
        return (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs))

    def _ask(self) -> None:
        """The laser's state, again and again while the simulated one is there and pictures are wanted."""
        try:
            while True:
                asked = time.monotonic()
                st = self.status()
                self._st, self.on = st, st.get("driver") == "mock"
                self._st_t = asked   # after the state: read the other way round, never newer than it
                self._heard.set()
                if not self.on or time.monotonic() - self._wanted > 1.0:
                    if self.on:   # nobody looks any more: the next picture must not show this state
                        self._st = {}
                        self._heard.clear()
                        self._ask_at = 0.0
                        return
                    break
                time.sleep(ASK_EVERY_S)
        except Exception:  # noqa: BLE001 - the picture goes on without the light
            self._st = {}
        self._ask_at = time.monotonic() + (0.0 if self.on and self._st else AGENT_PAUSE_S)
        self._heard.set()

    def __call__(self, frame: np.ndarray) -> np.ndarray:
        self._wanted = time.monotonic()
        # Asked in a thread of its own: the camera never waits for the laser. With a real laser only
        # now and then, to notice a change to the simulated one.
        if time.monotonic() >= self._ask_at and (self._asking is None or not self._asking.is_alive()):
            self._asking = threading.Thread(target=self._ask, name="desk-light", daemon=True)
            self._asking.start()
        self._heard.wait(FIRST_ANSWER_S)   # only before the first answer
        self._heard.set()
        as_of, st = self._st_t, self._st
        self.as_of = as_of if self.on and st else None
        if not self.on:
            return frame
        out = cv2.convertScaleAbs(frame, alpha=DIM)
        h = self.matrix() if st.get("state") == "Preview" and st.get("job") else None
        if h is None:
            return out
        glow = np.zeros_like(out)
        box, align = self._box(st["job"]["template"], st["job"].get("boxes") or {}), shown_align(st)
        for sl in st["job"]["slots"]:
            pts = V.to_px(h, frame_corners(box, align, (sl["dx"], sl["dy"])))
            # Drawn finer than one pixel (shift = 4 binary places).
            cv2.polylines(glow, [np.round(pts * 16).astype(np.int32)], True, (40, 40, 255), 3, cv2.LINE_AA, 4)
        return cv2.add(out, cv2.GaussianBlur(glow, (3, 3), 0))
