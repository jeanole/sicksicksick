"""Calibrating the camera from a printed sheet, with the real laser's red light: the other way to the
burnt target (camera_station.calibrate) when nothing is to be burnt.

  the sheet   an A4 page printed at 100 %: markers ("QR codes", ArUco 4x4) at known places, the box the
              red light is shown on, and two rulers with numbers to check with a ruler that it was
              printed 1:1. Its millimetres (x right, y up) have their origin in the box's middle.
  the light   the laser shows the box with its red light (agent preview_box); the operator lays the
              sheet so that the printed box lies under it. Then the camera reads the markers with the
              light off (pixel -> sheet mm) and where the light lies on the sheet: the box in the
              middle (where the sheet lies in the field, turned how far) and then its left half (which
              way round). Neither has to lie exactly: both are measured.

The red light, not the beam, is what places the sheet: where the laser's settings shift one against
the other, the burnt target is the better way. Its size is not taken from it either: a red light is often drawn a
few percent smaller than the beam (the field lens bends red less far than the laser's infrared; 4 % on
the first machine measured), and all of it lies about the field's middle, so the middle and the turn
hold. The millimetres are the sheet's own, hence the rulers to measure. Only a red light's box that
looks larger than asked for (a sheet printed too small) or far too small is refused.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

import numpy as np

from . import vision as V

PAGE = (297.0, 210.0)      # A4, landscape
COLS, ROWS = 6, 4          # markers across and down, numbered from the top left
STEP_MM = (14.0, 30.0)     # markers this far apart (P), from the field's size
MARK_SHARE = 0.6           # a marker's side, of P: the gaps between them are where the red light runs
FIRST_ID = 20              # marker numbers from here (the desk's testing sheet uses 0..19)
MIN_MARKERS = 6            # fewer seen: part of the sheet is covered or out of the picture
RULER_MM = 100.0           # the long ruler; the short one is half of it
SCALE_LIMITS = (0.90, 1.025)  # the red light's box on the sheet, of the size asked for (its line's width included)


def step(field: Tuple[float, float]) -> float:
    """P: the markers' step, so that the sheet's markers fill most of the field."""
    p = min(field[0] / (COLS + 0.2), field[1] / (ROWS + 0.2))
    return round(max(STEP_MM[0], min(STEP_MM[1], p)), 1)


def layout(field: Tuple[float, float]) -> Dict:
    """Where everything is, in sheet mm (origin: the box's middle, y up).

    {"step": P, "mark": marker side, "markers": {number: 4 corners (top left, top right, bottom right,
    bottom left)}, "box": the red light's box [x0, y0, x1, y1] (4P x 2P), "half": its left half,
    the box shown to tell which way round the sheet lies}. Every edge of a box runs in a gap between
    markers."""
    p = step(field)
    s = round(MARK_SHARE * p, 2)
    markers = {}
    for r in range(ROWS):
        for c in range(COLS):
            x, y = (c - (COLS - 1) / 2) * p, ((ROWS - 1) / 2 - r) * p
            markers[FIRST_ID + r * COLS + c] = [[x - s / 2, y + s / 2], [x + s / 2, y + s / 2],
                                                [x + s / 2, y - s / 2], [x - s / 2, y - s / 2]]
    return {"step": p, "mark": s, "markers": markers, "box": [-2 * p, -p, 2 * p, p], "half": [-2 * p, -p, 0.0, p]}


def _dictionary():
    from .camera_desk import _dictionary as words
    return words()


def sheet_html(field: Tuple[float, float]) -> str:
    """The sheet as a page to print at 100 % (A4 landscape)."""
    import cv2  # noqa: F401 - the markers' bits come from OpenCV

    aruco, words = _dictionary()
    lay = layout(field)
    p = lay["step"]
    cx, cy = PAGE[0] / 2, 16 + (ROWS / 2 + 0.3) * p      # the box's middle on the page (mm from the top left)
    parts = []
    for no, corners in lay["markers"].items():
        x, y = cx + corners[0][0], cy - corners[0][1]
        s = corners[1][0] - corners[0][0]
        parts.append('<rect x="%.3f" y="%.3f" width="%.3f" height="%.3f"/>' % (x, y, s, s))
        bits = aruco.generateImageMarker(words, no, 6)   # 4 x 4 bits and the black border: one pixel each
        for j, i in zip(*np.nonzero(bits)):
            parts.append('<rect x="%.3f" y="%.3f" width="%.3f" height="%.3f" fill="#fff"/>'
                         % (x + i * s / 6, y + j * s / 6, s / 6 + 0.02, s / 6 + 0.02))
    x0, y0, x1, y1 = lay["box"]
    parts.append('<path d="M%.2f %.2fH%.2fV%.2fH%.2fZ" fill="none" stroke="#c00" stroke-width="0.35" stroke-dasharray="3 2"/>'
                 % (cx + x0, cy - y1, cx + x1, cy - y0, cx + x0))
    parts.append('<path d="M%.2f %.2fh8M%.2f %.2fv8" stroke="#000" stroke-width="0.25"/>' % (cx - 4, cy, cx, cy - 4))
    size = min(3.0, 0.12 * p)    # the label stays in the gap between the box's edge and the markers
    parts.append('<text x="%.2f" y="%.2f" font-size="%.2f" fill="#c00">Rotlicht-Rahmen / red-light frame</text>'
                 % (cx + x0 + 1, cy - y1 - 0.6, size))
    parts.append(_ruler(cx - RULER_MM / 2, PAGE[1] - 22, RULER_MM, across=False))
    parts.append(_ruler(12, cy + RULER_MM / 4, RULER_MM / 2, across=True))
    lines = ("Mit 100 %% drucken (tatsächliche Größe, nicht „an Seite anpassen“). Nachmessen: der lange Maßstab "
             "muss genau %d mm haben, der kurze %d mm." % (RULER_MM, RULER_MM / 2),
             "Print at 100 %% (actual size, not \"fit to page\"). Check: the long ruler must measure exactly %d mm, "
             "the short one %d mm." % (RULER_MM, RULER_MM / 2))
    steps = ("1. Maßstäbe nachmessen (100 mm / 50 mm). · Check the rulers.",
             "2. Im Portal „Rotlicht zeigen“: das Blatt flach so legen, dass der rote gestrichelte Rahmen unter "
             "dem Rotlicht liegt (auf 1–2 mm genügt). · Lay the sheet so the dashed frame lies under the red light.",
             "3. „Einmessen“ drücken, Blatt danach wegnehmen und das leere Feld aufnehmen. · Calibrate, then take the "
             "sheet away and take the empty field.")
    top = cy + (ROWS / 2 + 0.6) * p
    for k, text in enumerate(steps):
        parts.append('<text x="12" y="%.1f" font-size="3.2">%s</text>' % (top + 5 * k, _esc(text)))
    for k, text in enumerate(lines):
        parts.append('<text x="12" y="%.1f" font-size="3.2">%s</text>' % (PAGE[1] - 8 + 4.5 * k, _esc(text)))
    parts.append('<text x="12" y="9" font-size="4.5" font-weight="bold">SickShitServer · Kamera einmessen · '
                 'Feld %d × %d mm · Raster %.1f mm</text>' % (field[0], field[1], p))
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%gmm" height="%gmm" viewBox="0 0 %g %g" '
           'font-family="Arial, sans-serif">%s</svg>' % (PAGE[0], PAGE[1], PAGE[0], PAGE[1], "".join(parts)))
    return ("<!doctype html><html><head><meta charset='utf-8'><title>Kamera-Einmessblatt</title><style>"
            "@page{size:A4 landscape;margin:0}html,body{margin:0;width:297mm;height:210mm;overflow:hidden}svg{display:block}</style></head><body>%s"
            "</body></html>" % svg)


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _ruler(x: float, y: float, length: float, across: bool) -> str:
    """A ruler of LENGTH mm with a tick every mm, longer ones every 5 and 10, numbered in cm; along x
    from (x, y), or ACROSS: along y, upwards from (x, y)."""
    d = []
    for i in range(int(round(length)) + 1):
        t = 4.0 if i % 10 == 0 else 2.6 if i % 5 == 0 else 1.6
        d.append("M%.2f %.2fv%.2f" % (x + i, y, -t) if not across else "M%.2f %.2fh%.2f" % (x, y - i, t))
    line = ("M%.2f %.2fh%.2f" % (x, y, length)) if not across else ("M%.2f %.2fv%.2f" % (x, y, -length))
    nums = "".join('<text x="%.2f" y="%.2f" font-size="3" text-anchor="middle">%d</text>'
                   % (((x + c * 10, y + 4) if not across else (x + 8, y - c * 10 + 1)) + (c,))
                   for c in range(int(length // 10) + 1))
    label = ('<text x="%.2f" y="%.2f" font-size="3">%d mm (cm)</text>' % (x + length + 3, y, length) if not across
             else '<text x="%.2f" y="%.2f" font-size="3">%d mm (cm)</text>' % (x - 1, y + 7, length))
    return ('<path d="%s %s" stroke="#000" stroke-width="0.2" fill="none"/>' % (line, "".join(d))) + nums + label


def find_sheet(frame, field: Tuple[float, float]) -> Dict:
    """The sheet's markers in a picture: {"px", "mm": corner pairs, "markers": how many were seen}."""
    import cv2

    aruco, words = _dictionary()
    params = aruco.DetectorParameters()
    params.cornerRefinementMethod = aruco.CORNER_REFINE_SUBPIX
    corners, ids, _rejected = aruco.ArucoDetector(words, params).detectMarkers(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
    where = layout(field)["markers"]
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


def place(lay: Dict, whole: Dict, half: Dict) -> Dict:
    """Where the sheet lies in the field, from where the red light's box (WHOLE) and its left half
    (HALF) were seen on it (find_outline in sheet mm). Field mm = R(turn) (sheet mm - shift).

    {"turn", "shift": [x, y], "scale": the red light's box, seen / asked for, "half_off_mm": how far
    the half lies from where the box puts it}. Raises VisionError when they do not agree."""
    x0, y0, x1, y1 = lay["box"]
    bw, bh = x1 - x0, y1 - y0
    # From the long side: the width of the light's line counts least there. (Not from the difference of the
    # sides: that makes a small error of either twice as large.)
    scale = whole["long"] / bw
    if not SCALE_LIMITS[0] <= scale <= SCALE_LIMITS[1]:
        raise V.VisionError("sheet_scale", "the red light's box is %.1f x %.1f mm on the sheet instead of %.0f x %.0f mm: "
                            "was the sheet printed at 100 %%?" % (whole["long"], whole["short"], bw, bh),
                            {"long": whole["long"], "short": whole["short"], "scale": scale})
    want = (scale * (lay["half"][0] + lay["half"][2]) / 2, scale * (lay["half"][1] + lay["half"][3]) / 2)
    best = None
    for turn in (-whole["angle"], 180.0 - whole["angle"]):
        hx, hy = V.rotate(half["cx"] - whole["cx"], half["cy"] - whole["cy"], turn)
        off = float(np.hypot(hx - want[0], hy - want[1]))
        if best is None or off < best["half_off_mm"]:
            best = {"turn": (turn + 180.0) % 360.0 - 180.0, "half_off_mm": off}
    if best["half_off_mm"] > max(2.0, 0.1 * lay["step"]):
        raise V.VisionError("sheet_half", "the red light's half box is not where the whole one puts it (%.1f mm off)"
                            % best["half_off_mm"], {"off_mm": best["half_off_mm"]})
    return dict(best, shift=[float(whole["cx"]), float(whole["cy"])], scale=scale)


def to_field(where: Dict) -> np.ndarray:
    """The 3x3 matrix sheet mm -> field mm of PLACE's answer."""
    c, s = np.cos(np.radians(where["turn"])), np.sin(np.radians(where["turn"]))
    sx, sy = where["shift"]
    return np.array([[c, -s, -(c * sx - s * sy)], [s, c, -(s * sx + c * sy)], [0.0, 0.0, 1.0]])


def boxes(lay: Dict) -> List[List[float]]:
    return [list(lay["box"]), list(lay["half"])]


def sheet_picture(field: Tuple[float, float], px_per_mm: float = 8.0, paper: int = 150):
    """The printed sheet as a picture (for the drawn camera): its markers on paper of grey PAPER (a
    camera exposed for the table sees white paper about so). Returns the picture and the sheet mm
    [x0, y0, x1, y1] it covers."""
    import cv2

    aruco, words = _dictionary()
    lay = layout(field)
    p, s = lay["step"], lay["mark"]
    x1, y1 = (COLS / 2 + 0.2) * p, (ROWS / 2 + 0.2) * p
    w, h = int(round(2 * x1 * px_per_mm)), int(round(2 * y1 * px_per_mm))
    img = np.full((h, w, 3), paper, np.uint8)
    side = int(round(s * px_per_mm))
    for no, corners in lay["markers"].items():
        bits = aruco.generateImageMarker(words, no, side)
        dark = cv2.cvtColor(np.where(bits > 127, paper, 20).astype(np.uint8), cv2.COLOR_GRAY2BGR)
        c, r = int(round((corners[0][0] + x1) * px_per_mm)), int(round((y1 - corners[0][1]) * px_per_mm))
        img[r:r + side, c:c + side] = dark
    return img, [-x1, -y1, x1, y1]
