"""What the camera sees, in millimetres of the laser field.

Pure functions on images (numpy arrays, BGR as OpenCV gives them); no camera, no laser. The portal's
camera station (camera_station.py) feeds them frames and acts on the answers.

Coordinates: image pixels (x right, y down) and field millimetres as EzCad has them (x right, y up,
origin in the middle of the lens field). A calibration is the 3x3 matrix that takes pixels to
millimetres on the plane it was measured on (the part's surface at that time).

The idea the alignment rests on: the red light and the part are seen in the same picture. How far
the red outline is from where it should sit on the part is measured directly, so an imperfect
calibration only makes the correction converge in two steps instead of one.

Needs OpenCV and numpy (pip install "laserportal[camera]").
"""

from __future__ import annotations

import math
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np


class VisionError(Exception):
    """The picture does not show what was looked for. `code` is a short stable name for the screen;
    `detail` the numbers behind the decision, for the log (what was measured against which limit)."""

    def __init__(self, code: str, message: str, detail: Optional[Dict] = None):
        self.code = code
        self.detail = detail or {}
        super().__init__(message)


# ------------------------------------------------------------------------------ pixels <-> mm

def to_mm(h: np.ndarray, pts) -> np.ndarray:
    """Pixel points [[x, y], ...] in field mm."""
    p = np.asarray(pts, dtype=np.float64).reshape(-1, 1, 2)
    return cv2.perspectiveTransform(p, np.asarray(h, dtype=np.float64)).reshape(-1, 2)


def to_px(h: np.ndarray, pts) -> np.ndarray:
    """Field mm points in pixels."""
    return to_mm(np.linalg.inv(np.asarray(h, dtype=np.float64)), pts)


def fit_calibration(px: Sequence[Sequence[float]], mm: Sequence[Sequence[float]]) -> Dict:
    """The pixel -> mm matrix from point pairs (at least 4, not all on one line).

    Returns {"h": 3x3 list, "rms_mm", "max_mm", "errors_mm": per point}: how well the pairs fit, in mm.
    """
    a, b = np.asarray(px, dtype=np.float64), np.asarray(mm, dtype=np.float64)
    if a.shape != b.shape or a.ndim != 2 or a.shape[1] != 2 or len(a) < 4:
        raise VisionError("few_points", "a calibration needs at least 4 point pairs")
    # All on one line: no plane to fit.
    if np.linalg.matrix_rank(b - b.mean(axis=0), tol=1e-6) < 2 or np.linalg.matrix_rank(a - a.mean(axis=0), tol=1e-6) < 2:
        raise VisionError("degenerate", "the calibration points lie on one line")
    h, _ = cv2.findHomography(a, b, 0)
    if h is None or not np.all(np.isfinite(h)):
        raise VisionError("degenerate", "no calibration fits these points")
    err = np.linalg.norm(to_mm(h, a) - b, axis=1)
    return {"h": h.tolist(), "rms_mm": float(math.sqrt(float(np.mean(err ** 2)))), "max_mm": float(err.max()),
            "errors_mm": [float(e) for e in err]}


def mm_per_px(h: np.ndarray, at_mm: Tuple[float, float] = (0.0, 0.0)) -> float:
    """How many mm one pixel covers around a field point (the camera's resolution there)."""
    p = to_px(h, [at_mm])[0]
    q = to_mm(h, [p, p + (1.0, 0.0), p + (0.0, 1.0)])
    return float((np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[0])) / 2)


# ------------------------------------------------------------------------------ the burnt target

CROSS_MIN_LEVEL = 12.0    # a pixel belongs to a burnt cross when it changed by this many grey levels ...
CROSS_REL_LEVEL = 0.3     # ... and by this share of what the clearest crosses changed
CROSS_MIN_PX = 5          # a cross is at least this many pixels across: smaller is noise
CROSS_SIZE = (0.5, 2.0)   # ... and within this share of the typical cross's size: not a speck, not smoke
CROSS_FILL_MAX = 0.65     # two thin lines fill little of their box: a blob that fills more is no cross
CROSS_FILL_FROM_PX = 10   # ... told only from this size on (smaller ones are blurred into a blob)
CROSS_NEAR = 0.3          # a cross counts for its place when it lies within this share of the step to the next one


CROSS_JOINS = (0.0, 0.0025, 0.005)   # a broken cross's pieces are joined over this share of the picture's width (0: 1 pixel)
CROSS_SHAKE_PX = 0.2      # the camera shook by more than this between the two pictures: laid on each other first


def _burnt_change(before: np.ndarray, after: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """How much each pixel changed by burning, and which changed enough to belong to a cross."""
    g0 = cv2.cvtColor(before, cv2.COLOR_BGR2GRAY).astype(np.float32)
    g1 = cv2.cvtColor(after, cv2.COLOR_BGR2GRAY).astype(np.float32)
    d = cv2.GaussianBlur(np.abs(g1 - g0), (3, 3), 0)
    d = np.clip(d - float(np.median(d)), 0, None)
    changed = float(np.mean(d > CROSS_MIN_LEVEL * 2))
    if changed > LIGHT_CHANGED_SHARE:
        raise VisionError("light_changed", "the picture changed all over, not only where the crosses were burnt",
                          {"changed_share": round(changed, 3), "limit": LIGHT_CHANGED_SHARE})
    top = float(np.percentile(d, 99.95))
    level = max(CROSS_MIN_LEVEL, CROSS_REL_LEVEL * top)
    return d, (d >= level).astype(np.uint8)


def find_crosses(before: np.ndarray, after: np.ndarray, join: float = 0.0, change=None) -> List[Dict]:
    """The crosses the laser burnt between two pictures of the same field: what changed, in thin
    crossing lines of about one size. Dark marks on a light part or light ones on a dark part alike.
    JOIN: gaps in a line are closed over this share of the picture's width (see read_target).
    CHANGE: _burnt_change of the two, when it is known already.

    Returns [{"x", "y": middle in pixels (to a fraction of one: weighted by how much each pixel
    changed), "size": across in pixels, "strength"}, ...], the clearest first."""
    d, mask = change or _burnt_change(before, after)
    k = max(3, int(round(join * d.shape[1])) | 1)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    found = []
    for i in range(1, n):
        x, y, bw, bh, area = (int(v) for v in stats[i])
        size = max(bw, bh)
        if size < CROSS_MIN_PX:
            continue
        if size >= CROSS_FILL_FROM_PX and area > CROSS_FILL_MAX * bw * bh:
            continue
        wgt = d[y:y + bh, x:x + bw] * (lab[y:y + bh, x:x + bw] == i)
        total = float(wgt.sum())
        if total <= 0:
            continue
        # Row and column sums, not a grid of coordinates: that takes hundreds of MB for a large spot in a large picture.
        found.append({"x": float(wgt.sum(axis=0, dtype=np.float64) @ np.arange(x, x + bw) / total),
                      "y": float(wgt.sum(axis=1, dtype=np.float64) @ np.arange(y, y + bh) / total), "size": float(size),
                      "strength": total})
    if found:
        typical = float(np.median(sorted(f["size"] for f in found)[-max(3, len(found) // 2):]))
        found = [f for f in found if CROSS_SIZE[0] * typical <= f["size"] <= CROSS_SIZE[1] * typical]
    return sorted(found, key=lambda f: -f["strength"])


def _corner_quads(pts: np.ndarray) -> List[np.ndarray]:
    """The four corners of a grid of points: the hull's four points that span the largest area."""
    hull = cv2.convexHull(pts.astype(np.float32)).reshape(-1, 2).astype(np.float64)
    if len(hull) > 12:   # the points along the edges: keep the ones where the hull turns most
        keep = cv2.approxPolyDP(hull.astype(np.float32).reshape(-1, 1, 2), 0.005 * cv2.arcLength(hull.astype(np.float32), True), True)
        hull = keep.reshape(-1, 2).astype(np.float64)
    if len(hull) < 4:
        return []
    best, area = None, 0.0
    idx = range(len(hull))
    for a in idx:
        for b in range(a + 1, len(hull)):
            for c in range(b + 1, len(hull)):
                for e in range(c + 1, len(hull)):
                    q = hull[[a, b, c, e]]
                    x, y = q[:, 0], q[:, 1]
                    s = 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))
                    if s > area:
                        best, area = q, s
    return [] if best is None else [best]


def _nearest_apart(p: np.ndarray) -> np.ndarray:
    """For each point, how far the nearest other one is."""
    dist = np.linalg.norm(p[:, None, :] - p[None, :, :], axis=2)
    np.fill_diagonal(dist, np.inf)
    return dist.min(axis=1)


def _assign(pred: np.ndarray, seen: np.ndarray) -> List[Tuple[int, int, float]]:
    """(place, cross, distance) for each place a cross lies near enough to (and that cross nearest
    to no other place)."""
    dist = np.linalg.norm(pred[:, None, :] - seen[None, :, :], axis=2)
    tol = CROSS_NEAR * _nearest_apart(pred)
    out = []
    for j in range(len(pred)):
        i = int(np.argmin(dist[j]))
        if dist[j, i] <= tol[j] and int(np.argmin(dist[:, i])) == j:
            out.append((j, i, float(dist[j, i])))
    return out


def match_target(seen: Sequence[Dict], target: Dict) -> Dict:
    """Which burnt cross is which: the crosses found in the picture (find_crosses) against the target
    burnt (common/target.py). The grid's four corners and the marker beside its top left corner say
    how the picture is turned or mirrored; then every cross is taken that lies near its place.

    Returns {"px": [[x, y], ...], "mm": [[x, y], ...] the pairs, "found": how many of "of" places,
    "extra": crosses seen that belong to no place}."""
    pts = np.asarray([[f["x"], f["y"]] for f in seen], dtype=np.float64)
    model = np.asarray(target["points"], dtype=np.float64)
    nx, ny = int(target["nx"]), int(target["ny"])
    n = len(model)
    corners_mm = model[[0, nx - 1, nx * ny - 1, (ny - 1) * nx]].astype(np.float32)   # TL, TR, BR, BL
    if len(pts) < 5:
        raise VisionError("few_crosses", "only %d burnt crosses seen, of %d" % (len(pts), n),
                          {"seen": len(pts), "burnt": n})
    best = None
    for m in range(len(pts)):   # which one is the marker: the rest is the grid
        rest = np.delete(pts, m, axis=0)
        for quad in _corner_quads(rest):
            for rev in (False, True):
                q = quad[::-1] if rev else quad
                for k in range(4):
                    corners = np.roll(q, -k, axis=0).astype(np.float32)
                    mm_to_px = cv2.getPerspectiveTransform(corners_mm, corners)
                    pred = cv2.perspectiveTransform(model.reshape(-1, 1, 2), mm_to_px).reshape(-1, 2)
                    tol = CROSS_NEAR * _nearest_apart(pred)
                    if np.linalg.norm(pred[-1] - pts[m]) > tol[-1]:
                        continue
                    pairs = _assign(pred, pts)
                    score = (len(pairs), -sum(p[2] for p in pairs))
                    if best is None or score > best[0]:
                        best = (score, pairs)
    if best is None:
        raise VisionError("no_target", "the burnt crosses do not make up the target: its corners or the marker "
                                       "beside the top left corner are not seen", {"seen": len(pts), "burnt": n})
    pairs = best[1]
    # Once more with all the pairs: the corners alone do not allow for the lens.
    if len(pairs) >= 4:
        h, _ = cv2.findHomography(model[[j for j, _, _ in pairs]], pts[[i for _, i, _ in pairs]], 0)
        if h is not None and np.all(np.isfinite(h)):
            pred = cv2.perspectiveTransform(model.reshape(-1, 1, 2), h).reshape(-1, 2)
            again = _assign(pred, pts)
            if len(again) >= len(pairs):
                pairs = again
    pairs.sort()
    return {"px": [[float(pts[i][0]), float(pts[i][1])] for _, i, _ in pairs], "mm": [model[j].tolist() for j, _, _ in pairs],
            "found": len(pairs), "of": n, "extra": len(pts) - len(pairs)}


def read_target(before: np.ndarray, after: np.ndarray, target: Dict) -> Tuple[List[Dict], Dict]:
    """find_crosses and match_target in one: (crosses seen, the match), in pixels of BEFORE. The larger the picture, the
    more pixels wide is a gap in a burnt line (brushed metal, a faint burn), and a cross then falls into pieces: each
    its own "cross", beside the real middle. So its pieces are joined over wider gaps as well. The more pixels, too, does
    a shake of the camera between the pictures count: brushed metal then changes all over, and the pictures are laid on
    each other first. The reading counts that gives the most crosses, of those the one that fits best. Raises the first
    reading's VisionError when none makes up the target."""
    best = problem = None
    for still in (True, False):
        if not still:
            s = view_moved(cv2.cvtColor(before, cv2.COLOR_BGR2GRAY), after)
            if not s["sure"] or s["px"] < CROSS_SHAKE_PX:
                break
            after = cv2.warpPerspective(after, np.asarray(s["m"], dtype=np.float64), (after.shape[1], after.shape[0]),
                                        flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        try:
            change = _burnt_change(before, after)
        except VisionError as e:
            problem = problem or e
            continue
        for join in CROSS_JOINS:
            seen = find_crosses(before, after, join, change)
            try:
                m = match_target(seen, target)
                rms = fit_calibration(m["px"], m["mm"])["rms_mm"]
            except VisionError as e:
                problem = problem or e
                continue
            if best is None or (m["found"], -rms) > best[0]:
                best = ((m["found"], -rms), seen, dict(m, join=join, shaken=not still))
            if m["found"] == m["of"] and not m["extra"]:
                return best[1], best[2]
    if best is None:
        raise problem
    return best[1], best[2]


# ------------------------------------------------------------------------------ red light

RED_MIN_LEVEL = 50        # a pixel counts as red light when its red channel rose by at least this (0..255)
RED_REL_LEVEL = 0.35      # ... and by this share of the strongest rise in the picture
RED_HEADROOM_MIN = 64     # a bright surface has little room left to get redder: the rise counts against that room
LIGHT_CHANGED_SHARE = 0.2  # more of the picture than this brighter: the room light changed, not the red light


LIGHT_GAIN = (0.7, 1.4)   # the whole picture darker or brighter by a factor in here: the camera's own exposure, or a lamp ...
LIGHT_SAME = 0.02         # ... and by less than this: nothing to allow for


def light_gain(on: np.ndarray, off: np.ndarray) -> float:
    """How much brighter the whole of ON is than OFF (1 = the same, or too different to be the exposure). Read
    from the green channel, which the red light hardly touches."""
    a, b = on[::4, ::4, 1].astype(np.float32), off[::4, ::4, 1].astype(np.float32)
    ok = (b >= 12) & (b <= 235) & (a <= 250)
    if ok.sum() < 200:
        return 1.0
    g = float(np.median(a[ok] / b[ok]))
    return g if LIGHT_GAIN[0] <= g <= LIGHT_GAIN[1] and abs(g - 1.0) > LIGHT_SAME else 1.0


def red_rise(on_frames: Sequence[np.ndarray], off_frame: np.ndarray) -> np.ndarray:
    """How much redder each pixel is with the red light on, 0..255.

    The galvo traces the outline faster or slower than the camera's exposure, so one frame may
    hold only part of it: the brightest value over several frames is taken. A saturated spot looks
    white, so the red channel alone is compared (it rises for red and for white). On a bright part
    (bare steel) the red channel is nearly full already and can rise only a little: the rise is
    counted as a share of the room that was left. Each picture is first brought to the brightness of the one
    without red light (light_gain): else a bright part counts as lit when the exposure drifts.
    """
    off = cv2.GaussianBlur(off_frame[:, :, 2], (3, 3), 0).astype(np.float32)
    room = np.maximum(255.0 - off, RED_HEADROOM_MIN)
    best = None
    for f in on_frames:
        if f.shape != off_frame.shape:
            raise VisionError("size", "the frames differ in size")
        d = cv2.GaussianBlur(f[:, :, 2], (3, 3), 0).astype(np.float32) / light_gain(f, off_frame) - off
        best = d if best is None else np.maximum(best, d)
    if best is None:
        raise VisionError("no_frames", "no camera frames")
    return np.clip(best * 255.0 / room, 0, 255).astype(np.uint8)


class RedGathering:
    """The red light's outline gathered one picture at a time, to know when enough were taken.

    The galvo may draw only part of the outline while the camera exposes one picture; the outline is
    whole once further pictures add nothing to it. add() returns how many pixels the picture lit by
    itself and the share of the outline so far that it added (1.0 for the first that lit any).
    Only the strongest rise per pixel is kept, as red_rise() does with all pictures at once.
    """

    def __init__(self, off_frame: np.ndarray):
        self.off_frame = off_frame
        self.off = cv2.GaussianBlur(off_frame[:, :, 2], (3, 3), 0).astype(np.float32)
        self.scale = 255.0 / np.maximum(255.0 - self.off, RED_HEADROOM_MIN)
        self.best: Optional[np.ndarray] = None
        self.lit = 0

    def add(self, frame: np.ndarray) -> Tuple[int, float]:
        if frame.shape[:2] != self.off.shape:
            raise VisionError("size", "the frames differ in size")
        d = cv2.GaussianBlur(frame[:, :, 2], (3, 3), 0).astype(np.float32) / light_gain(frame, self.off_frame) - self.off
        own = int(np.count_nonzero(d * self.scale >= RED_MIN_LEVEL))
        self.best = d if self.best is None else np.maximum(self.best, d)
        lit = int(np.count_nonzero(self.best * self.scale >= RED_MIN_LEVEL))
        added = (lit - self.lit) / float(lit) if lit else 0.0
        self.lit = lit
        return own, added


def red_mask(rise: np.ndarray) -> np.ndarray:
    peak = int(rise.max())
    if peak < RED_MIN_LEVEL:
        raise VisionError("no_red", "the camera does not see the red light",
                          {"peak": peak, "needed": RED_MIN_LEVEL})
    mask = (rise >= max(RED_MIN_LEVEL, RED_REL_LEVEL * peak)).astype(np.uint8)
    share = float(mask.mean())
    if share > LIGHT_CHANGED_SHARE:
        raise VisionError("light_changed", "the whole picture got brighter: the room light changed, or the door moved",
                          {"peak": peak, "share": round(share, 3), "limit": LIGHT_CHANGED_SHARE})
    # Drop single hot pixels; keep thin lines.
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = np.zeros_like(mask)
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] >= 4:
            keep[labels == i] = 1
    if not keep.any():
        raise VisionError("no_red", "the camera does not see the red light",
                          {"peak": peak, "lit_px": int(mask.sum()), "note": "only specks above the level"})
    return keep


def _rect(points: np.ndarray) -> Dict:
    """The smallest rectangle around points: centre, side lengths (long, short), direction of the
    long side in degrees (-90, 90], corners."""
    (cx, cy), (w, h), ang = cv2.minAreaRect(points.astype(np.float32))
    box = cv2.boxPoints(((cx, cy), (w, h), ang))
    e1, e2 = box[1] - box[0], box[2] - box[1]
    long_edge = e1 if np.linalg.norm(e1) >= np.linalg.norm(e2) else e2
    return {"cx": float(cx), "cy": float(cy), "long": float(max(w, h)), "short": float(min(w, h)),
            "angle": norm180(math.degrees(math.atan2(float(long_edge[1]), float(long_edge[0])))),
            "corners": [[float(x), float(y)] for x, y in box]}


def norm180(deg: float) -> float:
    """A line's direction, as an angle in (-90, 90]."""
    d = (deg + 90.0) % 180.0 - 90.0
    return 90.0 if d == -90.0 else d


TURN_LEAN = 2.5           # a part that looks the same turned, put in just across: always turned the same way (anticlockwise)


def nearest_turn(angle: float, to: float, period: float) -> float:
    """ANGLE plus a multiple of PERIOD degrees, the one nearest TO (a rectangle looks the same every
    180 degrees, a square every 90)."""
    return angle + period * round((to - angle) / period)


def find_outline(on_frames: Sequence[np.ndarray], off_frame: np.ndarray, h: Optional[np.ndarray] = None) -> Dict:
    """The red-light outline: the rectangle around everything that lit up.

    Without a calibration (H None) in pixels, y down: {"cx", "cy", "long", "short", "angle",
    "corners", "pixels"}. With one, in field mm (y up).
    """
    rise = red_rise(on_frames, off_frame)
    mask = red_mask(rise)
    ys, xs = np.nonzero(mask)
    pts = np.column_stack([xs, ys]).astype(np.float64)
    if h is not None:
        pts = to_mm(h, pts)
    out = _rect(pts)
    out["pixels"] = int(len(xs))
    out["peak"] = int(rise.max())   # how strongly the red light showed (0..255), for the log
    return out


FRAME_TURN_DEG = 8.0      # the frame's direction is known (the laser was told it): so far off at most
FRAME_SCALES = (0.85, 0.90, 0.95, 1.0, 1.05, 1.10, 1.15)   # it may look this much smaller or larger
FRAME_AROUND_MM = 160.0   # looked for this far around the field's middle
FRAME_SIDE_SEEN = 0.5     # a side counts as seen when this share of it is lit ...
FRAME_BESIDE_MM = 5.0     # ... and stands out against what is lit this far beside it (a glare is a patch, no line)
REDDER_LEVEL = 12.0        # a pixel got redder by at least this (red over the larger of green and blue, 0..255)
FRAME_CLEAR = 0.45        # how clearly the four sides stand out on average (1 = perfectly)


def fit_frame(on_frames: Sequence[np.ndarray], off_frame: np.ndarray, h: np.ndarray, size: Tuple[float, float],
              angle: float) -> Optional[Dict]:
    """The red frame among reflections: bare metal throws the red light all over the picture, and the
    rectangle around everything lit is then not the frame. Its SIZE (mm along the layout's x and y) and
    ANGLE are known, so a rectangle of four lit lines like that is looked for. The same as
    find_outline() in field mm, or None when no such rectangle stands out (three sides will do)."""
    rise = red_rise(on_frames, off_frame)
    # By the red alone; only when that shows no frame, by how much redder it is than grey.
    for lit in (lambda: red_mask(rise), lambda: _redder(on_frames, off_frame)):
        mask = lit()
        found = _frame_in_mask(mask, h, size, angle)
        if found:
            return dict(found, pixels=int(np.count_nonzero(mask)), peak=int(rise.max()))
    return None


def _redder(on_frames: Sequence[np.ndarray], off_frame: np.ndarray) -> np.ndarray:
    """1 where the picture got redder, not just brighter: the light in the room and its glare change all
    colours alike, and a faint red line on bright metal hardly adds to the red."""
    def red(f):
        b = cv2.GaussianBlur(f, (3, 3), 0).astype(np.float32)
        return b[:, :, 2] - np.maximum(b[:, :, 0], b[:, :, 1])

    d = np.max([red(f) for f in on_frames], axis=0) - red(off_frame)
    noise = 1.5 * float(np.median(np.abs(d - np.median(d))))
    return (d >= max(REDDER_LEVEL, float(np.median(d)) + 5 * noise)).astype(np.uint8)


def _frame_in_mask(mask: np.ndarray, h: np.ndarray, size: Tuple[float, float], angle: float) -> Optional[Dict]:
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return None
    pts = to_mm(h, np.column_stack([xs, ys]).astype(np.float64))
    pts = pts[np.abs(pts).max(axis=1) < FRAME_AROUND_MM]
    if len(pts) < 50:
        return None
    n = int(2 * FRAME_AROUND_MM) + 1   # 1 mm per pixel for the search
    beside = int(FRAME_BESIDE_MM)

    def turned(deg):
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        return pts @ np.array([[c, -s], [s, c]])   # into axes turned by DEG

    def moved(a, dx, dy):
        return cv2.warpAffine(a, np.float32([[1, 0, dx], [0, 1, dy]]), (n, n), flags=cv2.INTER_NEAREST)

    best = None
    for turn in np.arange(-FRAME_TURN_DEG, FRAME_TURN_DEG + 0.1, 1.0):
        q = np.rint(turned(angle + turn) + FRAME_AROUND_MM).astype(int)
        q = q[((q >= 0) & (q < n)).all(axis=1)]
        lit = np.zeros((n, n), np.float32)
        lit[q[:, 1], q[:, 0]] = 1.0
        lit = cv2.dilate(lit, np.ones((3, 3), np.uint8))
        for k in FRAME_SCALES:
            w, hh = size[0] * k, size[1] * k
            up = cv2.blur(lit, (1, max(3, int(round(hh)))), borderType=cv2.BORDER_CONSTANT)     # how much of a side here is lit
            across = cv2.blur(lit, (max(3, int(round(w))), 1), borderType=cv2.BORDER_CONSTANT)
            up = up - 0.5 * (moved(up, beside, 0) + moved(up, -beside, 0))
            across = across - 0.5 * (moved(across, 0, beside) + moved(across, 0, -beside))
            total = (moved(up, w / 2, 0) + moved(up, -w / 2, 0) + moved(across, 0, hh / 2) + moved(across, 0, -hh / 2)) / 4
            _lo, score, _a, at = cv2.minMaxLoc(total)
            if best is None or score > best[0]:
                best = (score, angle + turn, at[0] - FRAME_AROUND_MM, at[1] - FRAME_AROUND_MM, k)
    if best is None or best[0] < FRAME_CLEAR:
        return None
    # Exactly, from the lit points along its sides: middle, direction and size.
    _score, deg, cx, cy, k = best
    w, hh = size[0] * k, size[1] * k
    for near in (2.5, 1.5, 1.0, 1.0):
        q = turned(deg) - (cx, cy)
        sides, slopes = {}, []
        for axis, sign, half, span in ((0, -1, w / 2, hh), (0, 1, w / 2, hh), (1, -1, hh / 2, w), (1, 1, hh / 2, w)):
            across_, along = q[:, axis] - sign * half, q[:, 1 - axis]
            use = (np.abs(across_) < near) & (np.abs(along) < span / 2 - 2.0)
            if len(np.unique(np.rint(along[use]))) < FRAME_SIDE_SEEN * (span - 4.0):
                continue
            slope, _c, _off = _line(along[use], across_[use])
            slopes.append((-slope if axis == 0 else slope, span))
            sides[(axis, sign)] = sign * half + float(np.median(across_[use]))
        if len(sides) < 3:
            return None
        mid = [0.0, 0.0]
        lengths = [w, hh]
        for axis in (0, 1):
            if (axis, -1) in sides and (axis, 1) in sides:
                mid[axis], lengths[axis] = (sides[axis, -1] + sides[axis, 1]) / 2, sides[axis, 1] - sides[axis, -1]
        for axis in (0, 1):   # one side not seen: as large as the other direction says
            if not ((axis, -1) in sides and (axis, 1) in sides):
                lengths[axis] = size[axis] * lengths[1 - axis] / size[1 - axis]
                sign = 1 if (axis, 1) in sides else -1
                mid[axis] = sides[axis, sign] - sign * lengths[axis] / 2
        w, hh = lengths
        mx, my = cx + mid[0], cy + mid[1]
        turn = math.degrees(math.atan(sum(a * b for a, b in slopes) / sum(b for _a, b in slopes)))
        cx, cy = rotate(mx, my, -turn)   # the same place in the axes turned further
        deg += turn
    corners = [rotate(cx + i * w / 2, cy + j * hh / 2, deg) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    x, y = rotate(cx, cy, deg)
    return {"cx": float(x), "cy": float(y), "long": float(max(w, hh)), "short": float(min(w, hh)),
            "angle": float(norm180(deg if w >= hh else deg + 90.0)), "corners": [[float(a), float(b)] for a, b in corners],
            "fitted": len(sides)}


# ------------------------------------------------------------------------------ the part

PLATE_PX_PER_MM = 5.0     # the picture is laid flat at this scale before looking for the plate
PLATE_SIZE_TOL = 0.12     # a rectangle counts as the plate when both sides are within this share
PLATE_FILL_MIN = 0.80     # ... and it fills at least this much of its rectangle (not an L or a ring)


def flatten(frame: np.ndarray, h: np.ndarray, field: Tuple[float, float], margin: float = 0.15,
            scale: float = PLATE_PX_PER_MM) -> Tuple[np.ndarray, np.ndarray]:
    """The picture as seen from straight above, SCALE pixels per mm, the field plus a margin.
    Returns it and the 3x3 matrix from its pixels to field mm."""
    fw, fh = field[0] * (1 + 2 * margin), field[1] * (1 + 2 * margin)
    # mm (y up, origin centre) -> flat pixels (y down, origin top left)
    s = np.array([[scale, 0, fw / 2 * scale], [0, -scale, fh / 2 * scale], [0, 0, 1]], dtype=np.float64)
    size = (int(round(fw * scale)), int(round(fh * scale)))
    flat = cv2.warpPerspective(frame, s @ np.asarray(h, dtype=np.float64), size, flags=cv2.INTER_LINEAR,
                               borderMode=cv2.BORDER_REPLICATE)
    return flat, np.linalg.inv(s)


def find_plates(frame: np.ndarray, h: np.ndarray, plate: Tuple[float, float], field: Tuple[float, float],
                empty: Optional[np.ndarray] = None, scale: Tuple[float, float] = (1.0, 1.0),
                seen: Optional[List[Dict]] = None) -> List[Dict]:
    """Rectangles of the plate's size lying in the field, best fit first.

    plate: (width along the layout's x, height along its y) in mm. Each: {"cx", "cy" (mm), "angle":
    direction of the plate's own x axis in degrees (a rectangle cannot tell 0 from 180, a square not
    0 from 90: within (-90, 90] resp. (-45, 45]), "w", "h" as measured, "corners" (mm), "scale": how
    much larger than the plate it looks, "error": 0 = exactly the plate's shape at that scale}.

    EMPTY: a picture of the field without the part. Then the plate is what differs from it (a jig,
    the table's slots or a bright patch of the table are never taken for the plate); without it, a
    plate lighter or darker than what it lies on.

    SCALE: (smallest, largest) the plate may look against its size. A camera fixed to the housing
    sees a plate that lies higher than the plane it was calibrated on larger (nearer to it): then
    its sides must keep the plate's proportions, not its size. (1, 1): the plate's size, as a camera
    on the laser head sees every part at focus.

    SEEN: a list to append every shape looked at that was at least half the plate's area, taken or
    not, with its numbers and why it was not taken: for the log, when tuning the limits.
    """
    pw, ph = float(plate[0]), float(plate[1])
    if pw <= 0 or ph <= 0:
        raise VisionError("no_plate_size", "the template has no plate size")
    lo, hi = float(min(scale)), float(max(scale))
    flat, back = flatten(frame, h, field)
    want_long, want_short = max(pw, ph) * PLATE_PX_PER_MM, min(pw, ph) * PLATE_PX_PER_MM
    if empty is not None:
        if empty.shape != frame.shape:
            raise VisionError("size", "the picture of the empty field has another size: take it again")
        masks = [difference_mask(flat, flatten(empty, h, field)[0])]
    else:
        gray = cv2.GaussianBlur(cv2.cvtColor(flat, cv2.COLOR_BGR2GRAY), (5, 5), 0)
        _t, bright = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        masks = [bright, 255 - bright]  # a plate lighter or darker than what it lies on
    found = []
    for mask_no, mask in enumerate(masks):
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        for c in contours:
            area = cv2.contourArea(c)
            if area < 0.5 * want_long * want_short * lo * lo:
                continue
            r = _rect(c.reshape(-1, 2))
            if r["short"] <= 0:
                continue
            s_long, s_short = r["long"] / want_long, r["short"] / want_short
            s = min(max(math.sqrt(s_long * s_short), lo), hi)   # the scale it lies at, within the limits
            e_long, e_short = abs(s_long / s - 1), abs(s_short / s - 1)
            fill = area / (r["long"] * r["short"])
            why = ("size" if max(e_long, e_short) > PLATE_SIZE_TOL else "shape" if fill < PLATE_FILL_MIN else None)
            if seen is not None:
                at = to_mm(back, [[r["cx"], r["cy"]]])[0]
                seen.append({"mask": "empty" if empty is not None else ("lighter", "darker")[mask_no],
                             "cx": round(float(at[0]), 2), "cy": round(float(at[1]), 2),
                             "long_mm": round(r["long"] / PLATE_PX_PER_MM, 2), "short_mm": round(r["short"] / PLATE_PX_PER_MM, 2),
                             "scale": round(math.sqrt(s_long * s_short), 3), "error": round(max(e_long, e_short), 3),
                             "fill": round(fill, 3), "rejected": why})
            if why:
                continue
            corners = to_mm(back, r["corners"])
            centre = to_mm(back, [[r["cx"], r["cy"]]])[0]
            # Flat pixels have y down, mm y up: the direction turns over.
            long_dir = norm180(-r["angle"])
            square = abs(pw - ph) <= PLATE_SIZE_TOL * max(pw, ph) / 2
            if square:
                angle = nearest_turn(long_dir, 0.0, 90.0)
            else:
                angle = long_dir if pw >= ph else norm180(long_dir - 90.0)
            found.append({"cx": float(centre[0]), "cy": float(centre[1]), "angle": float(angle),
                          "w": (r["long"] if pw >= ph else r["short"]) / PLATE_PX_PER_MM,
                          "h": (r["short"] if pw >= ph else r["long"]) / PLATE_PX_PER_MM,
                          "square": square, "corners": [[float(x), float(y)] for x, y in corners],
                          "scale": float(math.sqrt(s_long * s_short)), "error": float(max(e_long, e_short))})
    # The same plate found in both masks (or twice as outer and inner contour): keep the better.
    found.sort(key=lambda p: p["error"])
    out: List[Dict] = []
    for p in found:
        if all(math.hypot(p["cx"] - q["cx"], p["cy"] - q["cy"]) > min(pw, ph) / 2 for q in out):
            out.append(p)
    return out


EDGE_PX_PER_MM = 3.0      # the picture is laid flat at this scale for the search by edges
EDGE_COARSE = 1.5         # ... and for the first look all over the field and all the way round
EDGE_CAP = 6.0            # an edge counts fully from this step in brightness on: a glare's hard edge no more than that
EDGE_ALONG_MM = 6.0       # ... taken over this length, so that scratches and grain cancel out
EDGE_SCALES = (0.96, 0.98, 1.0, 1.02, 1.04)   # each side by itself: a sheet is cut to a mm or so, a head stands a few mm off
EDGE_BESIDE_MM = 3.0      # a side must stand out against the lines this far beside it
EDGE_SLOT = 0.35          # darker than this share of the picture's middle brightness, and over 2 mm wide: a slot in the table
EDGE_SURE = 0.40          # how clearly the four sides stand out on average (1 = perfectly) ...
EDGE_SIDE = 0.12          # ... and the weakest of them, at least
EDGE_ALIKE = 0.85         # another rectangle this nearly as clear counts as well
EDGE_EMPTY = 0.6          # standing out this much as clearly in the empty field, it is no plate
EDGE_LOOKS = 10           # so many places of the first look are looked at closely
EDGE_ON_IT = 0.25         # a plate covers what differs from the empty field with at least this share of itself
EDGE_ROUGH_MM = 2.0       # where a plate is roughly known its edges are looked for this much further than its patch can be off
EDGE_ROUGH_TURNS = (-6.0, -4.0, -2.0, 0.0, 2.0, 4.0, 6.0)   # ... and turned by this much
EDGE_NEAR_MM = 1.5        # each side is then measured this far around where the search put it


def _step(im: np.ndarray, k: float, cap: float = EDGE_CAP) -> np.ndarray:
    """The step in brightness across an upright edge (K pixels per mm), 0..CAP."""
    d = np.zeros_like(im)
    d[:, 2:-2] = (im[:, 4:] + im[:, 3:-1] - im[:, 1:-3] - im[:, :-4]) / 2
    return np.minimum(np.abs(cv2.blur(d, (1, int(EDGE_ALONG_MM * k) | 1))), cap)


def fit_plates(frame: np.ndarray, h: np.ndarray, plate: Tuple[float, float], field: Tuple[float, float],
               empty: Optional[np.ndarray] = None, seen: Optional[List[Dict]] = None,
               about: Optional[np.ndarray] = None, turns: Optional[Sequence[float]] = None) -> List[Dict]:
    """Plates by their four edges: bare metal on bare metal is in places as light as what it lies on, and
    lamps draw bright bands over both, so find_plates() sees no whole patch. The size is known: rectangles
    of that size whose four sides stand out are it. The same entries as find_plates() gives, clearest first.

    EMPTY: the field without the part: a rectangle that stands out there as well is the table's or a
    jig's. Without it a gap between slots can look like a plate. SEEN: a list for the best places' numbers, taken or not.
    ABOUT: outline (mm) of what differs from the empty field, be it only some of the plate or more than it: only
    a rectangle that lies on it for a good part is the plate. TURNS: only these directions of the plate's x
    axis are looked at (degrees), when it is known roughly how it lies (see edges_at)."""
    pw, ph = float(plate[0]), float(plate[1])
    if pw <= 0 or ph <= 0:
        raise VisionError("no_plate_size", "the template has no plate size")
    size = max(field) + math.hypot(pw, ph) + 10.0   # mm, all that is looked at
    pictures = [frame] + ([empty] if empty is not None and empty.shape == frame.shape else [])

    def laid(k):   # flat at K pixels per mm, y up, so that angles turn as in mm: the pictures, and where an edge counts
        n = int(round(size * k))
        to_flat = np.array([[k, 0, n / 2], [0, k, n / 2], [0, 0, 1]], dtype=np.float64) @ np.asarray(h, dtype=np.float64)
        flat = [cv2.resize(cv2.warpPerspective(cv2.cvtColor(p, cv2.COLOR_BGR2GRAY), np.diag([2.0, 2.0, 1.0]) @ to_flat, (2 * n, 2 * n),
                                               borderMode=cv2.BORDER_REPLICATE), (n, n), interpolation=cv2.INTER_AREA)
                .astype(np.float32) for p in pictures]
        there = cv2.warpPerspective(np.ones(frame.shape[:2], np.uint8), to_flat, (n, n), flags=cv2.INTER_NEAREST) > 0
        if not there.any():
            raise VisionError("no_plate", "the field is outside the picture")
        # The picture's own edge is none of a plate, nor is the rim of a slot in the table (nearly black).
        slot = (there & (flat[0] < EDGE_SLOT * float(np.median(flat[0][there])))).astype(np.uint8)
        slot = cv2.morphologyEx(slot, cv2.MORPH_OPEN, np.ones((max(2, int(2 * k)),) * 2, np.uint8))
        no = cv2.dilate(((slot > 0) | ~there).astype(np.uint8), np.ones((int(3 * k) | 1,) * 2, np.uint8))
        return k, n, flat, 1.0 - no.astype(np.float32)

    def turned(im, k, n, a, cx=0.0, cy=0.0, m=0, outside=cv2.BORDER_REPLICATE):
        """M x M pixels of the flat picture in axes turned by A, CX, CY (mm) in the middle."""
        m = m or n
        c, s_, x, y = math.cos(math.radians(a)), math.sin(math.radians(a)), cx * k + n / 2, cy * k + n / 2
        return cv2.warpAffine(im, np.float32([[c, -s_, x - (c - s_) * m / 2], [s_, c, y - (s_ + c) * m / 2]]), (m, m),
                              flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=outside)

    def edges(of, a, *at, i=0):   # upright and level edges (0..1) in axes turned by A, in picture I
        k, n, flat, counts = of
        ok = turned(counts, k, n, a, *at, outside=cv2.BORDER_CONSTANT)
        im = turned(flat[i], k, n, a, *at)
        return [np.ascontiguousarray(o * _step(np.ascontiguousarray(p), k) / EDGE_CAP) for o, p in ((ok, im), (ok.T, im.T))]

    def sides(e, length, k):   # how much of an upright side with its middle here stands out
        c = cv2.blur(e, (1, max(3, int(round(length * k)))))
        b = int(round(EDGE_BESIDE_MM * k))
        return c - 0.5 * (np.roll(c, b, 1) + np.roll(c, -b, 1))

    def pair(c, half, axis):
        p, q = np.roll(c, half, axis), np.roll(c, -half, axis)
        return p + q, np.minimum(p, q)

    square = abs(pw - ph) <= PLATE_SIZE_TOL * max(pw, ph) / 2
    small = laid(EDGE_COARSE)
    k, n = small[:2]
    inside = np.zeros((n, n), np.float32)   # a plate's middle lies in the field
    cv2.rectangle(inside, *(tuple(int(round(n / 2 + i * v / 2 * k)) for v in field) for i in (-1, 1)), 1.0, -1)
    if about is not None:   # ... and not far from what was seen of it
        near_it = np.zeros((n, n), np.uint8)
        cv2.fillPoly(near_it, [np.rint(np.asarray(about) * k + n / 2).astype(np.int32)], 1)
        inside *= cv2.dilate(near_it, np.ones((int(min(pw, ph) * k) | 1,) * 2, np.uint8))

    def lies_on(q) -> bool:
        if about is None:
            return True
        _top, _mean, _least, a, w, hh, x, y = q
        c = [[(x + p) * k + n / 2, (y + o) * k + n / 2] for p, o in (rotate(i * w / 2, j * hh / 2, a) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)))]
        own, it = np.zeros((n, n), np.uint8), np.zeros((n, n), np.uint8)
        cv2.fillPoly(own, [np.rint(c).astype(np.int32)], 1)
        cv2.fillPoly(it, [np.rint(np.asarray(about) * k + n / 2).astype(np.int32)], 1)
        return int((own & it).sum()) >= EDGE_ON_IT * int(own.sum())

    places = []
    for a in range(-45, 45, 2) if turns is None else turns:
        e = [cv2.dilate(x, np.ones((1, 3), np.uint8)) for x in edges(small, a)]   # wider: the size is not exact yet
        ok = turned(inside, k, n, a, outside=cv2.BORDER_CONSTANT) > 0.5
        for way in (0,) if square or turns is not None else (0, 90):   # the plate the other way round in the same turn
            w, hh = (pw, ph) if way == 0 else (ph, pw)
            us, um = pair(sides(e[0], hh, k), int(round(w * k / 2)), 1)
            vs, vm = pair(sides(e[1], w, k).T, int(round(hh * k / 2)), 0)
            rate = np.where(ok, (us + vs) / 4 + np.minimum(um, vm), -9.0)
            for _ in range(2):
                _lo, top, _at, (x, y) = cv2.minMaxLoc(rate)
                places.append((top, a + way, *rotate((x - n / 2) / k, (y - n / 2) / k, a)))
                cv2.circle(rate, (x, y), int(8 * k), -9.0, -1)
    places.sort(key=lambda q: -q[0])
    apart = []
    for q in places:
        if len(apart) < EDGE_LOOKS and all(math.hypot(q[2] - o[2], q[3] - o[3]) > 5 or abs((q[1] - o[1] + 90) % 180 - 90) > 8 for o in apart):
            apart.append(q)

    fine = laid(EDGE_PX_PER_MM)
    k, n = fine[:2]
    m = int(round((max(pw, ph) * EDGE_SCALES[-1] + 16.0) * k))   # around one plate
    lo, hi = int(m / 2 - 4 * k), int(m / 2 + 4 * k) + 2   # its middle is looked for only here
    ys, xs = np.mgrid[lo:hi, lo:hi]
    near = np.hypot(xs - m / 2, ys - m / 2) <= 4 * k

    def middle(c, half):   # pair() of upright sides, where the plate's middle may be
        p, q = c[lo:hi, lo - half:hi - half], c[lo:hi, lo + half:hi + half]
        return p + q, np.minimum(p, q)

    def closely(i, a0, x0, y0):   # the clearest rectangle of about that size at this place in picture I
        best = None
        for a in (a0 + d for d in (-1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5)):
            e = edges(fine, a, x0, y0, m, i=i)
            u, v = sides(e[0], ph, k), sides(e[1], pw, k)
            us = [(f, *middle(u, int(round(pw * f * k / 2)))) for f in EDGE_SCALES]
            vs = [(f, *(g.T for g in middle(v, int(round(ph * f * k / 2))))) for f in EDGE_SCALES]
            for fw, usum, umin in us:
                for fh, vsum, vmin in vs:
                    mean, least = (usum + vsum) / 4, np.minimum(umin, vmin)
                    _lo, top, _at, (x, y) = cv2.minMaxLoc(np.where(near, mean + least, -9.0))
                    top -= 0.5 * (abs(fw - 1) + abs(fh - 1))   # alike: the nearer size
                    if best is None or top > best[0]:
                        dx, dy = rotate((x + lo - m / 2) / k, (y + lo - m / 2) / k, a)
                        best = (top, float(mean[y, x]), float(least[y, x]), a, pw * fw, ph * fh, x0 + dx, y0 + dy)
        return best

    found, table = [], []
    for _top, a, x, y in apart:
        best = closely(0, a, x, y)
        if not lies_on(best):
            continue
        if best[1] >= EDGE_SURE and best[2] >= EDGE_SIDE and len(pictures) > 1:
            there_too = closely(1, a, x, y)
            if there_too[0] >= EDGE_EMPTY * best[0]:
                table.append(best)
                continue
        found.append(best)
    found.sort(key=lambda b: -b[0])
    out: List[Dict] = []
    for q in found + table:
        top, mean, least, a, w, hh, x, y = q
        sure = mean >= EDGE_SURE and least >= EDGE_SIDE
        why = ("in the empty field too" if q in table else "unclear" if not sure else "less clear" if out and top < EDGE_ALIKE * found[0][0]
               else "same place" if any(math.hypot(x - q["cx"], y - q["cy"]) <= min(pw, ph) / 2 for q in out) else None)
        if seen is not None:
            seen.append({"mask": "edges", "cx": round(x, 2), "cy": round(y, 2), "long_mm": round(max(w, hh), 2),
                         "short_mm": round(min(w, hh), 2), "scale": round(math.sqrt(w * hh / (pw * ph)), 3),
                         "error": round(max(abs(w / pw - 1), abs(hh / ph - 1)), 3), "fill": round(mean, 3), "rejected": why})
        if why is None:
            x, y, a, w, hh = _measured_sides(lambda *at: turned(fine[2][0], k, n, *at, m), k, m, x, y, a, w, hh)
            corners = [[x + p, y + q] for p, q in (rotate(i * w / 2, j * hh / 2, a) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)))]
            out.append({"cx": x, "cy": y, "angle": nearest_turn(a, 0.0, 90.0) if square else norm180(a), "w": w, "h": hh,
                        "square": square, "corners": corners, "scale": math.sqrt(w * hh / (pw * ph)),
                        "error": max(abs(w / pw - 1), abs(hh / ph - 1)), "edges": round(mean, 3)})
    return out


def edges_at(frame: np.ndarray, h: np.ndarray, plate: Tuple[float, float], rough: Dict,
             seen: Optional[List[Dict]] = None) -> Optional[Dict]:
    """The plate measured by its four edges where it was roughly seen, or None when they are not clear there.
    ROUGH: "cx", "cy" (mm), "angle" of its x axis, and "scale" if it looks larger than PLATE there. What was seen as a
    patch has the shadow and the glare beside the plate in it, or lacks what mirrors the lamps: good enough to
    know where to look, not to say where the plate lies."""
    s = float(rough.get("scale") or 1.0)
    size = (float(plate[0]) * s, float(plate[1]) * s)
    x, y = float(rough["cx"]), float(rough["cy"])
    reach = PLATE_SIZE_TOL / 2 * max(size) + EDGE_ROUGH_MM   # a patch too long by the most allowed, all at one end
    here = np.array([[1.0, 0.0, -x], [0.0, 1.0, -y], [0.0, 0.0, 1.0]]) @ np.asarray(h, dtype=np.float64)
    told: List[Dict] = []
    found = fit_plates(frame, here, size, (2 * reach, 2 * reach), seen=told,
                       turns=[float(rough["angle"]) + d for d in EDGE_ROUGH_TURNS])
    if seen is not None:
        seen.extend(dict(q, cx=round(q["cx"] + x, 2), cy=round(q["cy"] + y, 2)) for q in told)
    if not found:
        return None
    p = found[0]
    p.update(cx=p["cx"] + x, cy=p["cy"] + y, corners=[[u + x, v + y] for u, v in p["corners"]], scale=p["scale"] * s)
    return p


def _measured_sides(turned, k: float, m: int, x: float, y: float, a: float, w: float, hh: float) -> Tuple[float, ...]:
    """A rectangle found, exactly: each side a line through where the step in brightness is steepest along it.
    TURNED(angle, x, y): the picture (M x M, K pixels per mm) in the rectangle's axes. Its x, y, angle, w, h."""
    for near in (EDGE_NEAR_MM, EDGE_NEAR_MM / 2):
        im = turned(a, x, y)
        at, slopes = {}, []
        off = np.arange(-near, near + 0.01, 0.1)
        for axis, half, length in ((0, w / 2, hh), (1, hh / 2, w)):
            e = _step(np.ascontiguousarray(im if axis == 0 else im.T), k, 255.0)
            rows = np.arange(-length / 2 + EDGE_ALONG_MM / 2, length / 2 - EDGE_ALONG_MM / 2 + 0.01, 2.0)
            for sign in (-1, 1):
                at[axis, sign] = sign * half
                cols, lines = np.meshgrid((m / 2 + (sign * half + off) * k), m / 2 + rows * k)
                strip = cv2.remap(e, cols.astype(np.float32), lines.astype(np.float32), cv2.INTER_LINEAR)
                clear = strip.max(axis=1) >= EDGE_CAP / 2
                if clear.sum() < max(4, 0.3 * len(rows)):
                    continue
                there = off[strip.argmax(axis=1)]
                slope, mid, _off = _line(rows[clear], there[clear])
                at[axis, sign] += mid
                slopes.append((-slope if axis == 0 else slope, float(clear.sum())))
        dx, dy = rotate((at[0, -1] + at[0, 1]) / 2, (at[1, -1] + at[1, 1]) / 2, a)
        x, y, w, hh = x + dx, y + dy, at[0, 1] - at[0, -1], at[1, 1] - at[1, -1]
        if slopes:
            a += math.degrees(math.atan(sum(p * q for p, q in slopes) / sum(q for _p, q in slopes)))
    return float(x), float(y), float(a), float(w), float(hh)


def pick_plate(plates: List[Dict], near: Tuple[float, float]) -> Dict:
    """The plate the red light is meant for: the one nearest to where the outline is now."""
    if not plates:
        raise VisionError("no_plate", "no part of the plate's size is seen in the field")
    return min(plates, key=lambda p: math.hypot(p["cx"] - near[0], p["cy"] - near[1]))


# ------------------------------------------------------------------------------ outline against plate

def rotate(x: float, y: float, deg: float) -> Tuple[float, float]:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return x * c - y * s, x * s + y * c


def outline_angle(outline: Dict, commanded: float) -> float:
    """Direction of the outline's own x axis: its rectangle's direction, turned by the multiple of 90
    degrees that is nearest to the angle the laser was told (the frame of a layout may be wider or
    taller, so its long side alone does not say which side is x)."""
    return nearest_turn(outline["angle"], commanded, 90.0)


def placement(outline: Dict, plate: Dict, commanded_angle: float) -> Dict:
    """Where the outline sits on the plate, in the plate's own axes: {"ox", "oy" (mm from the plate's
    centre), "angle" (outline against plate, degrees)}. The plate's direction is read as the one
    nearest the outline's (a plate put in upside down cannot be told from its rectangle)."""
    oa = outline_angle(outline, commanded_angle)
    pa = nearest_turn(plate["angle"], oa, 90.0 if plate.get("square") else 180.0)
    ox, oy = rotate(outline["cx"] - plate["cx"], outline["cy"] - plate["cy"], -pa)
    return {"ox": ox, "oy": oy, "angle": oa - pa, "plate_angle": pa, "outline_angle": oa}


def correction_to(outline: Dict, want: Tuple[float, float], want_angle: float, commanded_angle: float) -> Dict:
    """How to move the layout so that the outline's centre comes to WANT (mm) with its own x axis at
    WANT_ANGLE: {"dx", "dy", "angle"} to ADD to the alignment, and "off" (how far it is from there)."""
    oa = outline_angle(outline, commanded_angle)
    dx, dy = want[0] - outline["cx"], want[1] - outline["cy"]
    da = (want_angle - oa + 180.0) % 360.0 - 180.0
    return {"dx": dx, "dy": dy, "angle": da, "off": {"mm": math.hypot(dx, dy), "deg": abs(da)}, "outline_angle": oa}


def correction(outline: Dict, plate: Dict, commanded_angle: float, target: Optional[Dict] = None) -> Dict:
    """How to move the layout so that the outline sits on the plate as TARGET says ({"ox", "oy",
    "angle"} from placement() of a part aligned by hand; None = centred and parallel).

    Returns {"dx", "dy" (mm), "angle" (degrees)} to ADD to the alignment, and "off": how far the
    outline is from its place now (mm and degrees), for the operator.
    """
    target = target or {"ox": 0.0, "oy": 0.0, "angle": 0.0}
    now = placement(outline, plate, commanded_angle)
    # The plate looks the same turned by its period (180 degrees, a square 90): take the turn of it
    # that is nearest the taught angle, for the angle and the offset alike. Else, with a target near
    # +-period/2, a little noise flips the side and the part looks almost half a period off.
    period = 90.0 if plate.get("square") else 180.0
    pa = nearest_turn(now["plate_angle"], now["outline_angle"] - target["angle"] + TURN_LEAN, period)
    wx, wy = rotate(target["ox"], target["oy"], pa)
    dx, dy = plate["cx"] + wx - outline["cx"], plate["cy"] + wy - outline["cy"]
    da = target["angle"] - (now["outline_angle"] - pa)
    return {"dx": dx, "dy": dy, "angle": da, "off": {"mm": math.hypot(dx, dy), "deg": abs(da)},
            "plate_angle": pa, "outline_angle": now["outline_angle"]}


# ------------------------------------------------------------------------------ a part of any shape

# A part that is no rectangle of a known size (pipe, vessel, round piece) is found by its outline:
# the picture is compared with one of the empty field (with the jig in it), what differs is the part.
# Its outline is laid over the outline taught once with a part aligned by hand; the turn and shift
# that make them fit say where this part lies against the taught one.

PART_COLOUR_LOW = 5.0     # ... and from this colour difference on where it touches what clearly is the part
BEYOND_LEVEL = 3.0        # behind the end of a handle the colour differs from the empty table's by less than this
LOCAL_MM = 5.0            # the part's own colour is taken from about this far around
PART_DIFF_LEVEL = 28      # a pixel belongs to the part when it differs from the empty field by this (0..255)
PART_COLOUR_LEVEL = 10    # ... or its colour does (Lab a/b, 0..255): steel on wood is about as bright as the wood
PART_AROUND_MM = 100.0    # a part is followed this far outside the laser field: long ones stick out of it
PART_MIN_MM2 = 25.0       # smaller than this is dirt, not a part
PART_MAX_POINTS = 300     # outline points kept (about one per mm for a 100 mm part)
ROUND_BELOW = 1.2         # long axis / short axis below this: the outline has no direction of its own


def seen_area(frame: np.ndarray, h: np.ndarray, flat: np.ndarray, back: np.ndarray) -> np.ndarray:
    """1 where a flattened picture shows something the camera saw, 0 beyond the picture's edge."""
    hh, ww = flat.shape[:2]
    to_pic = np.linalg.inv(np.asarray(h, dtype=np.float64)) @ back
    seen = cv2.warpPerspective(np.ones(frame.shape[:2], np.uint8), np.linalg.inv(to_pic), (ww, hh), flags=cv2.INTER_NEAREST)
    # Beyond the camera's horizon the sum turns over and would show the picture a second time.
    w = to_pic[2, 0] * np.arange(ww)[None, :] + to_pic[2, 1] * np.arange(hh)[:, None] + to_pic[2, 2]
    seen[w * w[hh // 2, ww // 2] <= 0] = 0
    return seen


def differences(flat: np.ndarray, flat_empty: np.ndarray, here: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray, Dict]:
    """How much brighter (signed) and how differently coloured each pixel is than in the picture of the
    empty field (both laid flat), in which direction the colour differs (Lab a, b), and both
    brightnesses for the log. HERE: the pixels to level by."""
    g = cv2.GaussianBlur(cv2.cvtColor(flat, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.float32)
    g0 = cv2.GaussianBlur(cv2.cvtColor(flat_empty, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.float32)
    # The same scene a little brighter or darker (exposure, door): level it before comparing.
    g0 *= float(np.clip(np.median(g[here]) / max(float(np.median(g0[here])), 1.0), 0.6, 1.6))
    lab, lab0 = (cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_BGR2LAB), (5, 5), 0)[:, :, 1:].astype(np.float32)
                 for f in (flat, flat_empty))
    d = lab - lab0
    d -= np.median(d[here], axis=0)   # the camera's white balance drifted: the whole picture, not the part
    return g - g0, np.hypot(d[:, :, 0], d[:, :, 1]), d, {"brightness": round(float(np.median(g[here])), 1),
                                                      "brightness_empty": round(float(np.median(g0[here])), 1)}


def _changed(bright: np.ndarray, colour: np.ndarray, here: np.ndarray, about: Dict) -> np.ndarray:
    mask = (here & ((np.abs(bright) >= PART_DIFF_LEVEL) | (colour >= PART_COLOUR_LEVEL))).astype(np.uint8)
    share = float(mask[here].mean())
    if share > 0.6:
        raise VisionError("light_changed", "nearly the whole picture differs from the empty field: the light changed, "
                                           "or the camera was moved (a camera on the laser head: is the head at "
                                           "focus height? Check the focus first). Else take the empty field again",
                          {"changed_share": round(share, 3), "limit": 0.6, **about})
    return _grown(mask, bright, colour, here)


def _shadow(bright: np.ndarray, colour: np.ndarray) -> np.ndarray:
    """Clearly darker than the empty table, but hardly of another colour."""
    return (bright < -0.5 * PART_DIFF_LEVEL) & (colour < PART_COLOUR_LEVEL)


def _grown(mask: np.ndarray, bright: np.ndarray, colour: np.ndarray, here: np.ndarray) -> np.ndarray:
    """The mask with the paler rest of the part. Bare metal mirrors its surroundings: one end of a part
    may differ clearly from the table and the other hardly. What touches the clear part counts from
    a difference on that the table itself, away from the part, does not show. Not where it is only
    darker: that is the part's shadow, beside it or in its bore hole."""
    table = here & (cv2.dilate(cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)), np.ones((31, 31), np.uint8)) == 0)
    if table.sum() < 2000:
        return mask
    # By the median: the pale end itself still counts as table here and must not raise the limit.
    low = max(PART_COLOUR_LOW, 3.5 * float(np.median(colour[table])))
    if low >= PART_COLOUR_LEVEL:
        return mask
    wide = (here & ((mask > 0) | ((colour >= low) & ~_shadow(bright, colour)))).astype(np.uint8)
    labels = cv2.connectedComponents(cv2.morphologyEx(wide, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)))[1]
    clear = np.bincount(labels[mask > 0], minlength=labels.max() + 1)
    whole = np.bincount(labels.ravel(), minlength=labels.max() + 1)
    keep = clear > 0.2 * whole
    keep[0] = False
    return ((mask > 0) | keep[labels]).astype(np.uint8)


def difference_mask(flat: np.ndarray, flat_empty: np.ndarray) -> np.ndarray:
    """255 where the picture differs from the one of the empty field (both laid flat) in brightness or
    in colour, else 0."""
    here = np.ones(flat.shape[:2], bool)
    bright, colour, _way, about = differences(flat, flat_empty, here)
    return _changed(bright, colour, here, about) * 255


def _own_colour(part: np.ndarray, colour: np.ndarray, way: np.ndarray) -> np.ndarray:
    """COLOUR counted only in the direction the part itself differs in. Metal throws light on the table
    beside it, and that differs too, but the other way (a bluish part, an orange glow). Unchanged for
    a part of no colour of its own, or of several."""
    inner = cv2.erode(part, np.ones((9, 9), np.uint8)) > 0
    if not inner.any():
        return colour
    u = np.median(way[inner], axis=0)
    size = float(np.hypot(*u))
    if size < PART_COLOUR_LOW:
        return colour
    own = np.clip(way @ (u / size), 0, None).astype(np.float32)
    return own if float((own[inner] >= 0.6 * colour[inner]).mean()) > 0.7 else colour


def _sharpened(part: np.ndarray, bright: np.ndarray, colour: np.ndarray) -> np.ndarray:
    """The part's mask with its edge half-way between part and table, not where the first difference
    shows: that is off by the blur and takes the part's shadow in. By colour where the part has another
    colour than the table (a shadow has none), else by brightness; unchanged where neither shows it whole."""
    # Only around the part, as far as the blur below reaches: the picture laid flat is many times larger.
    x, y, w, hh = cv2.boundingRect(part)
    reach = int(4 * LOCAL_MM * PLATE_PX_PER_MM) + 12
    here = np.s_[max(0, y - reach):y + hh + reach, max(0, x - reach):x + w + reach]
    whole, part, bright, colour = part, part[here], bright[here], colour[here]

    def back(mask):
        out = np.zeros_like(whole)
        out[here] = mask
        return out

    inner = cv2.erode(part, np.ones((9, 9), np.uint8)) > 0
    if not inner.any():
        return whole
    around = cv2.dilate(part, np.ones((5, 5), np.uint8)) > 0
    level = float(np.median(bright[inner]))
    # How coloured the part is hereabouts: metal mirrors, one end may be much paler than the other.
    size = (0, 0)
    near = cv2.GaussianBlur(inner.astype(np.float32), size, LOCAL_MM * PLATE_PX_PER_MM)
    local = cv2.GaussianBlur(np.where(inner, colour, 0).astype(np.float32), size, LOCAL_MM * PLATE_PX_PER_MM) / np.maximum(near, 1e-3)
    tint = float(np.median(colour[inner]))
    local = np.clip(np.where(near > 0.02, local, tint), 0.4 * tint, None)
    plain = np.where(_shadow(bright, colour), 0, colour)
    for values, half, full, least in ((plain, local / 2, tint, PART_COLOUR_LEVEL),
                                      (bright * np.sign(level), abs(level) / 2, abs(level), 2.0 * PART_DIFF_LEVEL)):
        if full < least:
            continue
        mask = (around & (values >= half)).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
        if n < 2:
            continue
        k = 1 + int(stats[1:, cv2.CC_STAT_AREA].argmax())
        if stats[k, cv2.CC_STAT_AREA] >= 0.8 * int(part.sum()):
            return back(labels == k)
    return whole


def _round_hole(contour: np.ndarray, back: np.ndarray) -> Optional[Dict]:
    """A hole of the part's mask as a circle in mm, or None when it is too small or not round."""
    area = cv2.contourArea(contour)
    (_x, _y), r = cv2.minEnclosingCircle(contour)
    d = 2 * math.sqrt(area / math.pi) / PLATE_PX_PER_MM
    if d < HOLE_MIN_MM or area < 0.65 * math.pi * r * r:
        return None
    m = cv2.moments(contour)
    x, y = to_mm(back, [[m["m10"] / m["m00"], m["m01"] / m["m00"]]])[0]
    return {"x": float(x), "y": float(y), "d": float(d)}


def part_outline(frame: np.ndarray, empty: np.ndarray, h: np.ndarray, field: Tuple[float, float]) -> Dict:
    """The part in FRAME, as what differs from the picture EMPTY of the field without it.

    Returns {"points": outline in field mm (N x 2 array, at most PART_MAX_POINTS), "cx", "cy": centre
    of its area, "axis": direction of its long axis in degrees (-90, 90], "long": long/short axis
    ratio (1 = round), "area_mm2", "clipped": part of it leaves the picture}.
    """
    if frame.shape != empty.shape:
        raise VisionError("size", "the picture of the empty field has another size: take it again")
    wide = (field[0] + 2 * PART_AROUND_MM, field[1] + 2 * PART_AROUND_MM)
    flat, back = flatten(frame, h, wide, margin=0.0)
    seen = seen_area(frame, h, flat, back)
    bright, colour, way, about = differences(flat, flatten(empty, h, wide, margin=0.0)[0], seen > 0)
    mask = _changed(bright, colour, seen > 0, about)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        raise VisionError("no_part", "no part is seen in the field", {"changed_share": round(float(mask.mean()), 4)})
    # What differs most inside the laser field is the part, not something that moved beside it.
    edge = int(PART_AROUND_MM * PLATE_PX_PER_MM)
    labels = cv2.connectedComponents(mask)[1]
    sizes = np.bincount(labels[edge:-edge, edge:-edge].ravel())
    sizes[0] = 0
    if sizes.max() == 0:
        raise VisionError("no_part", "no part is seen in the field", {"changed_share": round(float(mask.mean()), 4)})
    own = (labels == int(sizes.argmax())).astype(np.uint8)
    colour = _own_colour(own, colour, way)
    own = _sharpened(own, bright, colour)
    found, tree = cv2.findContours(own, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    c = max((k for k, t in zip(found, tree[0]) if t[3] < 0), key=cv2.contourArea)
    holes = [g for g in (_round_hole(k, back) for k, t in zip(found, tree[0]) if t[3] >= 0) if g]
    area = cv2.contourArea(c) / PLATE_PX_PER_MM ** 2
    if area < PART_MIN_MM2:
        raise VisionError("no_part", "no part is seen in the field",
                          {"largest_mm2": round(float(area), 1), "needed_mm2": PART_MIN_MM2})
    pts = c.reshape(-1, 2).astype(np.float64)
    inside = cv2.erode(cv2.copyMakeBorder(seen, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0), np.ones((7, 7), np.uint8))[1:-1, 1:-1]
    at_edge = inside[pts[:, 1].astype(int), pts[:, 0].astype(int)] == 0
    m = cv2.moments(c)
    centre = to_mm(back, [[m["m10"] / m["m00"], m["m01"] / m["m00"]]])[0]
    # Second moments in flat pixels (y down); the axis is turned over for mm (y up).
    mu20, mu02, mu11 = m["mu20"] / m["m00"], m["mu02"] / m["m00"], m["mu11"] / m["m00"]
    common = math.sqrt(4 * mu11 ** 2 + (mu20 - mu02) ** 2)
    l1, l2 = (mu20 + mu02 + common) / 2, max((mu20 + mu02 - common) / 2, 1e-9)
    axis = norm180(-math.degrees(0.5 * math.atan2(2 * mu11, mu20 - mu02)))
    keep = pts[~at_edge]  # where the picture cuts the part off there is no outline to lay over
    if len(keep) < 20:
        raise VisionError("no_part", "the part fills the picture: its outline is not seen",
                          {"outline_points": int(len(pts)), "at_edge": int(at_edge.sum())})
    step = max(1, int(math.ceil(len(keep) / PART_MAX_POINTS)))
    return {"points": to_mm(back, keep[::step]), "cx": float(centre[0]), "cy": float(centre[1]), "axis": float(axis),
            "long": float(math.sqrt(l1 / l2)), "area_mm2": float(area), "clipped": bool(at_edge.any()),
            "tint": (np.where(_shadow(bright, colour), 0, colour), back), "holes": holes,   # round holes the table is seen through: {"x", "y", "d"} in mm
            "contour": to_mm(back, pts), "cut": at_edge,   # every outline point, and where the picture's edge cut it
            "pieces": len(contours)}   # more than one: something else lies in the field too (only the largest is taken)


HOLE_MIN_MM = 2.0         # smaller gaps in a part are noise or old marking, not a bore hole
DISC_OFF_MM = 0.7         # a point counts for the disc's circle when it lies this near to it
DISC_ARC_MIN = 120        # ... and the points must go round at least this many degrees of it
DISC_ARC_CUT = 70         # ... of one that the edge of the picture cuts: the handle is what counts
SIDE_OFF_MM = 0.6         # the handle's sides are straight: their points lie this near to a line (median)
END_OFF_MM = 0.5          # ... and its end by this much from a clean edge


def _disc(pts: np.ndarray, r_in: float, r_most: float = 2.0) -> Optional[Tuple[np.ndarray, float, int]]:
    """The circle most outline points lie on (centre, radius, degrees of it seen), also when part of it
    is outside the picture. R_IN: the radius of the largest circle inside the outline, as a guide; the
    disc's is at most R_MOST times that."""
    rng = np.random.default_rng(0)   # the same answer for the same picture
    best, best_n = None, 0
    for _ in range(400):
        a, b, c = pts[rng.choice(len(pts), 3, replace=False)]
        m = 2 * np.array([b - a, c - a])
        if abs(np.linalg.det(m)) < 1e-6:
            continue
        at = np.linalg.solve(m, [b @ b - a @ a, c @ c - a @ a])
        r = float(np.linalg.norm(a - at))
        if not 0.85 * r_in <= r <= r_most * r_in:
            continue
        n = int((np.abs(np.linalg.norm(pts - at, axis=1) - r) < DISC_OFF_MM).sum())
        if n > best_n:
            best, best_n = (at, r), n
    if best is None:
        return None
    for _ in range(3):   # all points on it, by least squares
        on = pts[np.abs(np.linalg.norm(pts - best[0], axis=1) - best[1]) < DISC_OFF_MM]
        if len(on) < 10:
            return None
        x, y, q = np.linalg.lstsq(np.column_stack([2 * on, np.ones(len(on))]), (on ** 2).sum(axis=1), rcond=None)[0]
        best = (np.array([x, y]), math.sqrt(max(q + x * x + y * y, 0.0)))
    turn = np.degrees(np.arctan2(on[:, 1] - best[0][1], on[:, 0] - best[0][0]))
    return best[0], best[1], 10 * len(np.unique((turn // 10).astype(int)))


def _line(x: np.ndarray, y: np.ndarray) -> Tuple[float, float, float]:
    """y = k x + c through most of the points, and how far their median is from it."""
    k, c = np.polyfit(x, y, 1)
    for _ in range(4):
        off = np.abs(y - k * x - c)
        use = off <= max(2.0 * float(np.median(off)), 0.1)
        k, c = np.polyfit(x[use], y[use], 1)
    return float(k), float(c), float(np.median(np.abs(y - k * x - c)))


def handle_of(part: Dict) -> Dict:
    """The handle of a round part (an orifice plate, a blank: any disc with a strip on it), whatever
    the size of either: {"x", "y": middle of the handle's end (mm), "angle": direction from the disc
    to that end (degrees), "width", "length", "reach": from the disc's middle to that end, "disc_mm": the disc's diameter, "hole": the bore hole
    nearest that end as {"from_end", "across", "d"}, None when there is none, "holes": all of them}. PART: from part_outline().

    The disc is the circle most of the outline lies on; what sticks out of it is the handle.
    Its two long sides give the direction, its end the place: a mark placed against them sits alike on
    plates of every size."""
    pts, cut = np.asarray(part["contour"], dtype=np.float64), np.asarray(part["cut"], dtype=bool)
    s = PLATE_PX_PER_MM
    low = pts.min(axis=0) - 2.0
    size = np.ceil((pts.max(axis=0) + 2.0 - low) * s).astype(int)
    mask = np.zeros((size[1], size[0]), np.uint8)
    cv2.fillPoly(mask, [np.round((pts - low) * s).astype(np.int32)], 1)
    r = cv2.minMaxLoc(cv2.distanceTransform(mask, cv2.DIST_L2, 5))[1] / s

    def no(why: str, **detail) -> VisionError:
        return VisionError("no_handle", "no handle is seen on the part (%s)" % why,
                           {"disc_mm": round(2 * r, 1), **{k: round(float(v), 1) for k, v in detail.items()}})

    if (~cut).sum() < 50:
        raise no("its outline is not in the picture")
    # Of a disc that is mostly outside the picture the largest circle inside is much too small.
    disc = _disc(pts[~cut], r, 4.0 if cut.any() else 2.0)
    if disc is None or disc[2] < (DISC_ARC_CUT if cut.any() else DISC_ARC_MIN):
        raise no("no disc", arc_deg=0 if disc is None else disc[2])
    centre, r = disc[0], disc[1]
    ys, xs = np.mgrid[0:size[1], 0:size[0]]
    outside = np.hypot(xs / s + low[0] - centre[0], ys / s + low[1] - centre[1]) > 1.05 * r + 1.0
    n, labels, stats, middles = cv2.connectedComponentsWithStats(((mask > 0) & outside).astype(np.uint8))
    order = sorted(range(1, n), key=lambda i: -stats[i, cv2.CC_STAT_AREA])
    if not order:
        raise no("nothing sticks out of the disc")
    if len(order) > 1 and stats[order[1], cv2.CC_STAT_AREA] > 0.5 * stats[order[0], cv2.CC_STAT_AREA]:
        raise no("two pieces stick out alike")
    px = np.clip(np.round((pts - low) * s).astype(int), 0, size - 1)
    near = cv2.dilate((labels == order[0]).astype(np.uint8), np.ones((3, 3), np.uint8))
    mine = near[px[:, 1], px[:, 0]] > 0
    rim, rim_cut = pts[mine], cut[mine]
    u = low + middles[order[0]] / s - centre
    return _strip(part, rim, rim_cut, centre, u / np.linalg.norm(u), r, no)


def _strip(part: Dict, rim: np.ndarray, rim_cut: np.ndarray, centre: np.ndarray, u: np.ndarray, r: float, no) -> Dict:
    """What handle_of() returns, from the outline points RIM of the strip itself. U points to its end as
    seen from CENTRE; R is the disc's radius; NO makes the refusal."""
    for _ in range(3):   # the sides say the direction better than the middle does
        along, across = (rim - centre) @ u, (rim - centre) @ np.array([-u[1], u[0]])
        a, b = along.min(), along.max()
        body = (along > a + 0.1 * (b - a)) & (along < b - 0.2 * (b - a)) & ~rim_cut
        mid = float(np.median(across[body])) if body.any() else 0.0
        left, right = body & (across > mid), body & (across < mid)
        if left.sum() < 10 or right.sum() < 10:
            raise no("its sides are not seen")
        (k1, c1, e1), (k2, c2, e2) = _line(along[left], across[left]), _line(along[right], across[right])
        turn = math.atan((k1 + k2) / 2)
        u = np.array([u[0] * math.cos(turn) - u[1] * math.sin(turn), u[0] * math.sin(turn) + u[1] * math.cos(turn)])
    v = np.array([-u[1], u[0]])
    along, across = (rim - centre) @ u, (rim - centre) @ v
    at_mid = (along.min() + along.max()) / 2
    width, mid = (k1 - k2) * at_mid + c1 - c2, ((k1 + k2) * at_mid + c1 + c2) / 2
    if abs(k1 - k2) > 0.1 or width > 1.6 * r or max(e1, e2) > SIDE_OFF_MM:
        raise no("what sticks out is no straight strip", width_mm=width, sides_off_mm=max(e1, e2), taper=k1 - k2)
    tip = (np.abs(across - mid) < 0.3 * width) & (along > at_mid)
    if not tip.any() or rim_cut[tip].mean() > 0.1:
        raise VisionError("handle_cut", "the end of the part's handle is not in the picture")
    # The end is a clean edge, straight or round. A ragged one is where the part stopped showing
    # against the table, not where it ends: marking by that would be centimetres off.
    ragged = 0.0
    if tip.sum() > 8:
        x, y = across[tip] - mid, along[tip]
        keep = np.ones(len(x), bool)
        for _ in range(3):   # a crumb at the edge does not count
            off = np.abs(np.polyval(np.polyfit(x[keep], y[keep], 2), x) - y)
            keep = off <= max(float(np.percentile(off, 80)), 0.1)
        ragged = float(np.percentile(off, 75))
    if ragged > END_OFF_MM:
        raise VisionError("handle_unclear", "the end of the part's handle is not clearly seen against the table",
                          {"ragged_mm": round(ragged, 2), "limit_mm": END_OFF_MM})
    end = float(np.median(along[tip]))
    length = end - float(along.min())
    if length < 0.8 * width:
        raise no("what sticks out is too short", length_mm=length, width_mm=width)
    if "tint" in part:
        # At its end the colour drops to the table's. A part that only fades there goes on, unseen.
        colour, back = part["tint"]

        def tint(a: float, b: float) -> float:
            to, w = np.meshgrid(np.linspace(a, b, 12), np.linspace(-0.3, 0.3, 15) * width)
            at = to_px(back, centre + (end + to.ravel())[:, None] * u + (mid + w.ravel())[:, None] * v).astype(int)
            ok = (at >= 0).all(axis=1) & (at[:, 0] < colour.shape[1]) & (at[:, 1] < colour.shape[0])
            return float(np.median(colour[at[ok, 1], at[ok, 0]])) if ok.any() else 0.0

        inside, beyond = tint(-4.0, -1.0), tint(1.5, 5.0)
        if beyond > max(BEYOND_LEVEL, 0.6 * inside):
            raise VisionError("handle_unclear", "the end of the part's handle is not clearly seen against the table",
                              {"colour_inside": round(inside, 1), "colour_beyond": round(beyond, 1)})
    x, y = centre + end * u + mid * v
    holes = []
    for q in part.get("holes", ()):
        at = np.array([q["x"] - x, q["y"] - y])
        back_, side = float(-at @ u), float(at @ v)
        if 0 < back_ < length / 2 and abs(side) + q["d"] / 2 < width / 2:
            holes.append({"from_end": back_, "across": side, "d": q["d"]})
    holes.sort(key=lambda q: q["from_end"])
    return {"x": float(x), "y": float(y), "angle": math.degrees(math.atan2(u[1], u[0])), "width": float(width),
            "length": length, "reach": end, "disc_mm": 2 * r, "hole": holes[0] if holes else None, "holes": holes}


GRAIN_MM = 5.0            # the table's grain is compared over patches of this size
GRAIN_LEAST = 1.0         # a table smoother than this (percent of its brightness) has no grain to go by
GRAIN_TABLE = 0.25        # left, right and beyond the end the grain must agree at least this well on average ...
GRAIN_STEP = 0.2          # ... and this much better than on the handle
STRIP_WIDTH = 0.12        # a handle looked for by its width has it within this share


def _grain(flat: np.ndarray, flat_empty: np.ndarray) -> Optional[np.ndarray]:
    """How well the fine structure of each place agrees with the empty field's (0..1): high where the
    table is seen, whatever the light does, low where anything lies on it. None: a table too smooth."""
    s, fine = PLATE_PX_PER_MM, []
    for f in (flat, flat_empty):
        g = cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (0, 0), 0.12 * s).astype(np.float32)
        g = 100.0 * cv2.log(g + 8.0)
        fine.append(g - cv2.GaussianBlur(g, (0, 0), 3.0 * s))
    k = int(GRAIN_MM * s) | 1
    mean = lambda x: cv2.boxFilter(x, -1, (k, k))  # noqa: E731
    (a, b), (ma, mb) = fine, (mean(fine[0]), mean(fine[1]))
    va, vb = (np.maximum(mean(x * x) - m * m, 1.0) for x, m in ((a, ma), (b, mb)))
    if float(np.sqrt(np.median(vb))) <= GRAIN_LEAST:
        return None
    return np.clip((mean(a * b) - ma * mb) / np.sqrt(va * vb), 0.0, 1.0)


def _strip_ends(table: np.ndarray, seen: np.ndarray, width: float, length: float) -> List[Tuple]:
    """Where the end of a strip WIDTH mm wide may lie in TABLE (1 px per mm, 1 = table seen), best first:
    (score, x, y, direction in degrees of the picture)."""
    yy, xx = np.nonzero(seen)
    if not len(yy):
        return []
    y0, x0 = int(yy.min()), int(xx.min())
    table, seen = (m[y0:int(yy.max()) + 1, x0:int(xx.max()) + 1] for m in (table, seen))
    reach = int(math.ceil(length + width / 2 + 8))
    ys, xs = np.mgrid[-reach:reach + 1, -reach:reach + 1].astype(np.float32)
    value, weight, half, found = (table * seen).astype(np.float32), seen.astype(np.float32), width / 2, []

    def look(deg: float) -> None:
        t = math.radians(deg)
        along, across = xs * math.cos(t) + ys * math.sin(t), -xs * math.sin(t) + ys * math.cos(t)
        body = (along > -length) & (along < 0)
        zones = (body & (along < -1) & (np.abs(across) < half - 1), body & (across > half + 1.5) & (across < half + 6),
                 body & (across < -half - 1.5) & (across > -half - 6), (along > 1.5) & (along < 6) & (np.abs(across) < half))
        got = []
        for z in zones:
            z = z.astype(np.float32)
            w = cv2.filter2D(weight, -1, z, borderType=cv2.BORDER_CONSTANT)
            v = cv2.filter2D(value, -1, z, borderType=cv2.BORDER_CONSTANT)
            got.append(np.where(w > 0.7 * z.sum(), v / np.maximum(w, 1.0), np.nan))
        around = np.minimum(np.minimum(got[1], got[2]), got[3])
        score = np.where((around >= GRAIN_TABLE) & (around - got[0] >= GRAIN_STEP), around - got[0], 0.0)
        score = np.nan_to_num(score)
        _, best, _, at = cv2.minMaxLoc(score.astype(np.float32))
        if best > 0:
            found.append((best, float(at[0] + x0), float(at[1] + y0), deg))

    for k in range(24):
        look(15.0 * k)
    for _best, _x, _y, deg in _places(found)[:4]:
        look(deg - 5.0)
        look(deg + 5.0)
    return _places(found)


def _places(found: List[Tuple]) -> List[Tuple]:
    """The best of each place and rough direction, best first."""
    out: List[Tuple] = []
    for q in sorted(found, reverse=True):
        if all(math.hypot(q[1] - p[1], q[2] - p[2]) > 12 or abs((q[3] - p[3] + 180) % 360 - 180) > 25 for p in out):
            out.append(q)
    return out


def _relit(flat: np.ndarray, flat_empty: np.ndarray, table: np.ndarray) -> np.ndarray:
    """The empty field in the light FLAT was taken in: brightness and colour levelled, as a slope over the
    cut-out, by what is TABLE in both."""
    ys, xs = np.nonzero(table)
    pick = slice(None, None, max(1, len(xs) // 4000))
    hh, ww = table.shape
    base = lambda x, y: np.stack([np.ones_like(x), x / ww - 0.5, y / hh - 0.5], axis=-1)  # noqa: E731
    a = base(xs[pick].astype(np.float64), ys[pick].astype(np.float64))
    small = [cv2.GaussianBlur(f, (0, 0), 1.0 * PLATE_PX_PER_MM).astype(np.float64) + 4.0 for f in (flat, flat_empty)]
    gy, gx = np.mgrid[0:hh, 0:ww].astype(np.float64)
    every, out = base(gx, gy), flat_empty.astype(np.float64)
    for c in range(3):
        v = np.log(small[0][ys, xs, c] / small[1][ys, xs, c])[pick]
        keep = np.ones(len(v), bool)
        for _ in range(4):
            k = np.linalg.lstsq(a[keep], v[keep], rcond=None)[0]
            off = np.abs(a @ k - v)
            keep = off <= max(2.5 * float(np.median(off)), 1e-3)
        out[:, :, c] *= np.exp(every @ k)
    return np.clip(out, 0, 255).astype(np.uint8)


def handle_like(frame: np.ndarray, empty: np.ndarray, h: np.ndarray, field: Tuple[float, float], width: float,
                length: float, disc_mm: float) -> Dict:
    """The end of a handle of known WIDTH in a picture in which more than the part is new: an arm, its
    shadow, the light it changes. Returns what handle_of() does (the disc's size as given, not measured), and
    "part": the strip's own outline.

    The table is told from what lies on it by its grain, the handle is the strip of that width with table
    to both sides and beyond its end; the strip alone is then measured against the table beside it."""
    def no(why: str, **detail) -> VisionError:
        return VisionError("no_handle", "no handle is seen on the part (%s)" % why,
                           {k: round(float(v), 1) for k, v in detail.items()})

    wide = (field[0] + 2 * PART_AROUND_MM, field[1] + 2 * PART_AROUND_MM)
    flat, back = flatten(frame, h, wide, margin=0.0)
    flat0, s = flatten(empty, h, wide, margin=0.0)[0], PLATE_PX_PER_MM
    seen, table = seen_area(frame, h, flat, back), _grain(flat, flat0)
    if table is None:
        raise no("the table is too smooth to tell it from a part")
    size = (int(flat.shape[1] / s), int(flat.shape[0] / s))
    small = cv2.resize(table, size, interpolation=cv2.INTER_AREA)
    whole, length = 0.85 * length, max(1.5 * width, min(2.5 * width, 0.7 * length))
    ends = _strip_ends(small, (cv2.resize(seen.astype(np.float32), size, interpolation=cv2.INTER_AREA) > 0.95), width, length)
    if not ends:
        raise no("no strip %.0f mm wide with table around it" % width)
    last = None
    for _score, x, y, deg in ends[:5]:
        try:
            g = _strip_at(flat, flat0, back, seen, table, ((x + 0.5) * s, (y + 0.5) * s), deg, width, length, disc_mm, no)
        except VisionError as e:
            last = last or e
            continue
        # Now that it is known where it lies: once more over as much of its length as is free.
        end = to_px(back, [[g["x"], g["y"]]])[0]
        for far in (whole, length):
            try:
                return _strip_at(flat, flat0, back, seen, table, end, -g["angle"], width, far, disc_mm, no)
            except VisionError:
                pass
        return g
    raise last


def _strip_at(flat, flat0, back, seen, table, end, deg: float, width: float, length: float, disc_mm: float, no) -> Dict:
    s, t = PLATE_PX_PER_MM, math.radians(deg)
    r = int((length + width / 2 + 10) * s)
    x0, y0 = max(0, int(end[0]) - r), max(0, int(end[1]) - r)
    cut = np.s_[y0:int(end[1]) + r, x0:int(end[0]) + r]
    f, e, ok, grain = flat[cut], flat0[cut], seen[cut] > 0, table[cut]
    ys, xs = np.mgrid[0:f.shape[0], 0:f.shape[1]].astype(np.float32)
    dx, dy = (xs + x0 - end[0]) / s, (ys + y0 - end[1]) / s
    along, across = dx * math.cos(t) + dy * math.sin(t), np.abs(-dx * math.sin(t) + dy * math.cos(t))
    here = ok & (along > -length) & (along < 7) & (across < width / 2 + 7)
    beside = here & ((across > width / 2 + 3) | (along > 3))
    if (beside & (grain > GRAIN_TABLE)).sum() < 500:
        raise no("the table beside it is not seen")
    e = _relit(f, e, beside & (grain > GRAIN_TABLE))
    bright = (cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.float32)
              - cv2.GaussianBlur(cv2.cvtColor(e, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.float32))
    lab = [cv2.GaussianBlur(cv2.cvtColor(q, cv2.COLOR_BGR2LAB), (5, 5), 0)[:, :, 1:].astype(np.float32) for q in (f, e)]
    way = lab[0] - lab[1]
    colour = np.hypot(way[:, :, 0], way[:, :, 1])
    core = here & (along < -1.5) & (across < width / 2 - 1.5)
    u = np.median(way[core], axis=0)
    size = float(np.hypot(*u))
    level = float(np.median(bright[core]))
    # By colour when the strip has one of its own (a shadow has none), else by brightness.
    if size >= PART_COLOUR_LOW:
        value, full = np.clip(way @ (u / size), 0, None).astype(np.float32), size
    elif abs(level) >= PART_DIFF_LEVEL:
        value, full = bright * np.sign(level), abs(level)
    else:
        raise no("it hardly differs from the table", colour=size, brightness=level)
    # How much of it there is hereabouts: metal mirrors, one end may be paler than the other.
    w = cv2.GaussianBlur(core.astype(np.float32), (0, 0), LOCAL_MM * s)
    local = cv2.GaussianBlur(np.where(core, value, 0).astype(np.float32), (0, 0), LOCAL_MM * s) / np.maximum(w, 1e-3)
    local = np.clip(np.where(w > 0.02, local, full), 0.4 * full, None)
    mask = (here & (value >= local / 2)).astype(np.uint8)
    mask = cv2.morphologyEx(cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8)), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    _n, labels = cv2.connectedComponents(mask)
    counts = np.bincount(labels[core], minlength=2)
    counts[0] = 0
    if counts.max() < 0.6 * core.sum():
        raise no("it is not seen in one piece")
    own = (labels == int(counts.argmax())).astype(np.uint8)
    found, tree = cv2.findContours(own, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    c = max((k for k, q in zip(found, tree[0]) if q[3] < 0), key=cv2.contourArea)
    move = np.array([[1, 0, x0], [0, 1, y0], [0, 0, 1]], dtype=np.float64)
    here_back = back @ move   # the cut-out's pixels to mm
    holes = [q for q in (_round_hole(k, here_back) for k, q in zip(found, tree[0]) if q[3] >= 0) if q]
    px = c.reshape(-1, 2)
    inner = cv2.erode(here.astype(np.uint8), np.ones((5, 5), np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0) > 0
    base = to_mm(here_back, [[end[0] - x0 - length * s * math.cos(t), end[1] - y0 - length * s * math.sin(t)]])[0]
    tip = to_mm(here_back, [[end[0] - x0, end[1] - y0]])[0]
    part = {"holes": holes, "tint": (np.where(here, value, 0), here_back)}
    line = to_mm(here_back, px)
    g = _strip(part, line, ~inner[px[:, 1], px[:, 0]], base, (tip - base) / np.linalg.norm(tip - base),
               max(disc_mm / 2, width), no)
    if abs(g["width"] - width) > STRIP_WIDTH * width:
        raise no("the strip has another width", width_mm=g["width"], wanted_mm=width)
    mid = line.mean(axis=0)
    g.update(disc_mm=float(disc_mm), part={
        "points": line[::max(1, len(line) // PART_MAX_POINTS)], "cx": float(mid[0]), "cy": float(mid[1]), "clipped": True,
        "area_mm2": float(cv2.contourArea(c)) / s ** 2})
    return g


def _rigid(p: np.ndarray, q: np.ndarray) -> Tuple[float, np.ndarray]:
    """The turn (degrees) and shift that take points P onto their partners Q as well as possible."""
    pc, qc = p.mean(axis=0), q.mean(axis=0)
    a, b = p - pc, q - qc
    theta = math.atan2(float((a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum()), float((a * b).sum()))
    c, s = math.cos(theta), math.sin(theta)
    return math.degrees(theta), qc - np.array([c * pc[0] - s * pc[1], s * pc[0] + c * pc[1]])


def similarity(own, seen, max_off: float = 1.5) -> Optional[Callable]:
    """Lays the rectangle OWN (4 corners, mm) onto the one SEEN, whichever corner SEEN starts with:
    a function moving points along with it (turn, shift, size), or None when they do not agree.

    The red line has a width and glows: the rectangle seen is larger by the same amount both ways.
    The difference of its sides is free of that and tells the size; a nearly square one cannot."""
    p, q = np.asarray(own, dtype=np.float64), np.asarray(seen, dtype=np.float64)
    z, best = p[:, 0] + 1j * p[:, 1], None
    for way in (q, q[::-1]):
        for n in range(4):
            c = np.roll(way, n, axis=0)
            w = c[:, 0] + 1j * c[:, 1]
            k = np.vdot(z - z.mean(), w - w.mean()) / max(float((abs(z - z.mean()) ** 2).sum()), 1e-9)
            off = float(abs(k * (z - z.mean()) + w.mean() - w).max())
            # A rectangle fits turned by half as well: the one nearest to where it was sent.
            if off <= max_off and 0.7 < abs(k) < 1.4 and (best is None or abs(np.angle(k)) < abs(np.angle(best[0]))):
                best = (k, w.mean())
    if best is None:
        return None
    sides = lambda c: sorted(float(np.hypot(*(c[i] - c[i + 1]))) for i in (0, 1))  # noqa: E731
    (s0, l0), (s1, l1) = sides(p), sides(q)
    size = (l1 - s1) / (l0 - s0) if l0 - s0 > 0.3 * l0 else 1.0
    best = (best[0] / abs(best[0]) * float(np.clip(size, 0.7, 1.4)), best[1])

    def onto(pts):
        a = np.asarray(pts, dtype=np.float64)
        w = best[0] * (a[:, 0] + 1j * a[:, 1] - z.mean()) + best[1]
        return np.column_stack([w.real, w.imag])
    return onto


def sticks_out(pts, part) -> float:
    """How far (mm) the farthest of PTS lies outside the PART's outline; 0: all on it."""
    c = np.asarray(part, dtype=np.float32).reshape(-1, 1, 2)
    return max(0.0, max(-cv2.pointPolygonTest(c, (float(x), float(y)), True) for x, y in np.asarray(pts)))


def _turned(pts: np.ndarray, deg: float, shift) -> np.ndarray:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return pts @ np.array([[c, s], [-s, c]]) + np.asarray(shift)


def _fit_outlines(ref: np.ndarray, cur: np.ndarray, deg: float, shift: np.ndarray, rounds: int = 30) -> Tuple[float, np.ndarray, float]:
    """Refine a first guess: each taught point looks for its nearest point on the outline seen, the
    worst sixth is left out (a clamp, a cut-off end), the rest say how to turn and shift."""
    err = float("inf")
    for _ in range(rounds):
        moved = _turned(ref, deg, shift)
        d = np.linalg.norm(moved[:, None, :] - cur[None, :, :], axis=2)
        near = d.argmin(axis=1)
        dist = d[np.arange(len(ref)), near]
        use = dist <= np.quantile(dist, 0.85)
        new_err = float(np.sqrt(np.mean(dist[use] ** 2)))
        ddeg, dshift = _rigid(moved[use], cur[near[use]])
        deg, shift = deg + ddeg, _turned(shift[None, :], ddeg, dshift)[0]
        if abs(err - new_err) < 1e-4:
            err = new_err
            break
        err = new_err
    return deg, shift, err


CORNER_CLEAR_MM = 0.8     # the outline's worst place (CORNER_SHARE of it) this much further off: not the same turned


def _corner_off(ref: np.ndarray, cur: np.ndarray, deg: float, shift: np.ndarray) -> float:
    """How far apart (mm) two outlines are where they are furthest: a corner that only one of them has."""
    d = np.linalg.norm(_turned(ref, deg, shift)[:, None, :] - cur[None, :, :], axis=2)
    return max(float(np.sort(x)[-max(3, int(round(CORNER_SHARE * len(x)))):].mean()) for x in (d.min(axis=0), d.min(axis=1)))


CORNER_SHARE = 0.02
PLATE_WHOLE = 0.03        # an outline is all of a plate already when its sides are this near to the plate's ...
PLATE_WHOLE_FILL = 0.97   # ... and it fills this much of its rectangle
PLATE_SIDES = 0.55        # its four edges must be this clear on average (real pictures: plates from 0.67 on, slots and
                          # shadows that happen to lie like one up to 0.51): a wrong place is worse than none


def whole_plate(part: Optional[Dict], frame: np.ndarray, empty: np.ndarray, h: np.ndarray, plate: Tuple[float, float],
                field: Tuple[float, float], seen: Optional[List[Dict]] = None) -> Optional[Dict]:
    """PART (from part_outline) with the outline of the whole plate, when it is a plate of that size.

    A brushed plate mirrors the lamps: in places it is as light as the paper or the table it lies on, and
    the outline of what differs ends there, elsewhere at every turn of the plate. The lamps also light the
    paper beside it. The plate's four edges are still seen, and its size is known (see fit_plates). PART
    None: too much of the picture differs to tell a part from it. None: no such plate is seen.
    "plate": its sides (mm along its x and y)."""
    pw, ph = float(plate[0]), float(plate[1])
    found: List[Dict] = []
    whole = False
    if part is not None and not part["clipped"]:
        r = _rect(np.asarray(part["contour"]))
        far = max(abs(r["long"] / max(pw, ph) - 1), abs(r["short"] / min(pw, ph) - 1))
        whole = far <= PLATE_WHOLE and part["area_mm2"] >= PLATE_WHOLE_FILL * r["long"] * r["short"]
        if far <= PLATE_SIZE_TOL:   # the outline says where the plate is, its edges say it exactly
            near = edges_at(frame, h, plate, {"cx": r["cx"], "cy": r["cy"], "angle": r["angle"] - (0.0 if pw >= ph else 90.0)}, seen)
            found = [near] if near and near["edges"] >= PLATE_SIDES else []
    if not found and whole:
        return dict(part, plate=[pw, ph])
    found = found or fit_plates(frame, h, plate, field, empty=empty, seen=seen, about=None if part is None else part["contour"])
    if not found or found[0]["edges"] < PLATE_SIDES:
        return None
    p = found[0]
    c = np.asarray(p["corners"], dtype=np.float64)
    n = PART_MAX_POINTS
    each = [max(2, int(round(n * np.linalg.norm(c[(i + 1) % 4] - c[i]) / (2 * (p["w"] + p["h"]))))) for i in range(4)]
    pts = np.vstack([c[i] + (c[(i + 1) % 4] - c[i]) * np.linspace(0, 1, m, endpoint=False)[:, None] for i, m in enumerate(each)])
    return {**(part or {"holes": [], "pieces": 1}), "points": pts, "contour": pts, "cut": np.zeros(len(pts), bool),
            "cx": p["cx"], "cy": p["cy"], "axis": float(norm180(p["angle"] + (0.0 if p["w"] >= p["h"] else 90.0))),
            "long": max(p["w"], p["h"]) / min(p["w"], p["h"]), "area_mm2": p["w"] * p["h"], "clipped": False,
            "plate": [pw, ph], "edges": p["edges"]}


def lay_over(ref: Dict, cur: Dict) -> Dict:
    """Where the part seen (CUR) lies against the taught one (REF), both from part_outline():
    {"angle" (degrees), "tx", "ty" (mm)}: a taught point p is now at turn(p, angle) + (tx, ty).
    "rms_mm": how well the outlines fit; "turn_unsure": turned the other way round it would fit as
    well (a symmetric part: the turn nearest the taught position was taken); "ways": all turns it fits in.
    """
    rp, cp = np.asarray(ref["points"], dtype=np.float64), np.asarray(cur["points"], dtype=np.float64)
    rc, cc = np.array([ref["cx"], ref["cy"]]), np.array([cur["cx"], cur["cy"]])
    if ref["long"] >= ROUND_BELOW and cur["long"] >= ROUND_BELOW:
        first = cur["axis"] - ref["axis"]
        starts = [first, first + 180.0]
    else:
        starts = [0.0, 90.0, 180.0, 270.0]
    fits = []
    for deg in starts:
        shift = cc - _turned(rc[None, :], deg, (0.0, 0.0))[0]   # centre on centre
        d, t, e = _fit_outlines(rp, cp, deg, shift)
        d = (d + 180.0) % 360.0 - 180.0
        fits.append((e, _corner_off(rp, cp, d, t), d, t))
    best = min(f[0] for f in fits)
    # Symmetric shapes fit several ways: take the turn nearest to how the part was taught (TURN_LEAN: just
    # across, a little noise must not decide which way round it is marked).
    same = [f for f in fits if f[0] <= best * 1.5 + 0.1]
    # A corner cut off hardly counts in the whole outline, but it is far off where it is: that says the way round too.
    corner = min(f[1] for f in same)
    same = [f for f in same if f[1] <= corner * 1.5 + CORNER_CLEAR_MM]
    e, _a, d, t = min(same, key=lambda f: abs(f[2] - TURN_LEAN))
    return {"angle": float(d), "tx": float(t[0]), "ty": float(t[1]), "rms_mm": float(e),
            "turn_unsure": len({round(f[2] / 5.0) for f in same}) > 1,
            "ways": [{"angle": float(f[2]), "tx": float(f[3][0]), "ty": float(f[3][1]), "rms_mm": float(f[0])} for f in same]}


# ------------------------------------------------------------------------------ which way round

# A plate looks the same turned by 180 degrees, but for a bore hole, a stamp or another small mark on it: a round
# spot unlike the metal around it. The clearest one is kept with the taught part and looked for in both turns.
SPOT_PX_PER_MM = 6.0
SPOT_RADII = (1.0, 1.8, 3.0)   # mm: sizes of spots; around each a ring from 2.2 to 3 times as far says what it differs from
SPOT_MIN = 28.0           # a spot differs from its ring by this at least (Lab, 0..255) ...
SPOT_CLEAR = 6.0          # ... and by this many times what the part's surface does itself
SPOT_NEAR_MM = 1.5        # it is looked for this far around its place
POINTER_LIGHT, POINTER_RED = 180, 40   # the red light's dot on a part: this bright, and this much redder than grey
SPOT_TWICE = 1.8          # it shows this many times as clearly as the same place in any other turn, and ...
SPOT_LIKE = 0.35          # ... with at least this share of how clearly it was taught


def _spots(frame: np.ndarray, h: np.ndarray, x: float, y: float, half: float, r: float) -> np.ndarray:
    """How a disc of radius R (mm) differs from the ring around it (Lab), for each place of the square around X, Y
    (mm) with HALF its side: SPOT_PX_PER_MM pixels per mm, y up. 0 where the laser's red pointer shines."""
    k, m = SPOT_PX_PER_MM, half + 3.0 * r + 0.5
    n = 2 * int(round(m * k)) + 1
    to = np.array([[k, 0, n // 2 - k * x], [0, k, n // 2 - k * y], [0, 0, 1]], dtype=np.float64) @ np.asarray(h, dtype=np.float64)
    flat = cv2.warpPerspective(frame, to, (n, n), borderMode=cv2.BORDER_REPLICATE)
    lab = cv2.cvtColor(flat, cv2.COLOR_BGR2LAB).astype(np.float32)
    q = int(math.ceil(3.0 * r * k))
    far = np.hypot(*np.mgrid[-q:q + 1, -q:q + 1]) / k
    disc, ring = ((w / w.sum()).astype(np.float32) for w in ((far <= r).astype(np.float64), ((far >= 2.2 * r) & (far <= 3.0 * r)).astype(np.float64)))
    d = cv2.filter2D(lab, cv2.CV_32F, disc - ring)
    red = flat[:, :, 2].astype(np.int16)
    red = ((red >= POINTER_LIGHT) & (red - flat[:, :, :2].max(axis=2) >= POINTER_RED)).astype(np.uint8)
    if red.any():   # bright red, with all that it reaches (its middle may be white)
        d[cv2.dilate(red, (far <= 3.0 * r).astype(np.uint8)) > 0] = 0
    c = int(round(half * k))
    return d[n // 2 - c:n // 2 + c + 1, n // 2 - c:n // 2 + c + 1]


def _spot_at(frame: np.ndarray, h: np.ndarray, spot: Dict, lay: Dict) -> float:
    """How clearly the taught SPOT shows where it lies with the part laid as LAY says (its own kind of difference)."""
    x, y = rotate(spot["x"], spot["y"], lay["angle"])
    d = _spots(frame, h, x + lay["tx"], y + lay["ty"], SPOT_NEAR_MM, spot["r"])
    return float((d @ np.asarray(spot["way"], dtype=np.float32)).max())


def turns_of(part: Dict) -> List[Dict]:
    """The turns about its middle in which a part of an even outline may look the same (as lay_over()'s "ways")."""
    out = []
    for deg in ((0.0, 180.0) if part["long"] >= ROUND_BELOW else (0.0, 90.0, 180.0, 270.0)):
        x, y = rotate(part["cx"], part["cy"], deg)
        out.append({"angle": deg, "tx": part["cx"] - x, "ty": part["cy"] - y})
    return out


def find_spot(frame: np.ndarray, h: np.ndarray, part: Dict, ways: Sequence[Dict]) -> Optional[Dict]:
    """The small mark that tells how a part lies that looks the same turned: {"x", "y" (mm, as it lies), "r",
    "way": the direction it differs in (Lab), "size": by how much}, or None. WAYS: the turns its outline fits in."""
    pts = np.asarray(part["points"], dtype=np.float64)
    (x0, y0), (x1, y1) = pts.min(axis=0), pts.max(axis=0)
    cx, cy, half = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0) / 2
    best = None
    for r in SPOT_RADII:
        d = _spots(frame, h, cx, cy, half, r)
        c, inside = d.shape[0] // 2, np.zeros(d.shape[:2], np.uint8)
        cv2.fillPoly(inside, [np.rint((pts - (cx, cy)) * SPOT_PX_PER_MM + c).astype(np.int32)], 1)
        inside = cv2.copyMakeBorder(inside, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
        clear = cv2.distanceTransform(inside, cv2.DIST_L2, 5)[1:-1, 1:-1] >= (3.0 * r + 0.3) * SPOT_PX_PER_MM
        size = np.linalg.norm(d, axis=2)
        if clear.sum() < 100:
            continue
        least = max(SPOT_MIN, SPOT_CLEAR * float(np.median(size[clear])))
        size = np.where(clear, size, 0).astype(np.float32)
        for _ in range(6):
            _lo, top, _at, (i, j) = cv2.minMaxLoc(size)
            if top < least:
                break
            spot = {"x": cx + (i - c) / SPOT_PX_PER_MM, "y": cy + (j - c) / SPOT_PX_PER_MM, "r": r,
                    "way": [float(v) / top for v in d[j, i]], "size": float(top)}
            other = max([_spot_at(frame, h, spot, w) for w in ways if abs((w["angle"] + 180) % 360 - 180) > 5] or [0.0])
            if top >= SPOT_TWICE * max(other, 0.0) and (best is None or top > best["size"]):
                best = spot
            cv2.circle(size, (i, j), int(3 * r * SPOT_PX_PER_MM), 0, -1)
    return best


def way_round(frame: np.ndarray, h: np.ndarray, spot: Dict, ways: Sequence[Dict]) -> Tuple[Optional[Dict], List[float]]:
    """Which of the turns WAYS the part lies in, by its taught SPOT (None: it does not show clearly in one of
    them only), and how clearly it shows in each, as a share of how it was taught."""
    shows = [_spot_at(frame, h, spot, w) / spot["size"] for w in ways]
    k = int(np.argmax(shows))
    sure = shows[k] >= SPOT_LIKE and all(shows[k] >= SPOT_TWICE * s for i, s in enumerate(shows) if i != k)
    return (ways[k] if sure else None), [round(s, 2) for s in shows]


# ------------------------------------------------------------------------------ has the camera moved?

SHIFT_GRID = (6, 4)       # patches across and down the picture, each looked for in the new one
SHIFT_PATCH = 1 / 12.0    # a patch is this share of the picture's width
SHIFT_SEARCH = 1 / 24.0   # ... and is looked for this far around its place (a larger knock: no answer)
SHIFT_MATCH_MIN = 0.6     # a patch counts when it is found this clearly (normalised correlation)
SHIFT_HALVED = 1700       # a picture wider than this is compared at half its size
SHIFT_AGREE_PX = 1.5      # patches that agree on the shift within this many pixels are one vote
SHIFT_TEXTURE_MIN = 2.5   # a patch plainer than this (grey levels, standard deviation) has nothing to recognise


def turned_over(part: Dict) -> Dict:
    """How a part compares with itself turned by 180 degrees: {"rms_mm": how far the outlines stay
    apart, "corner_mm": where they are furthest apart, "round": no direction at all}."""
    pts = np.asarray(part["points"], dtype=np.float64)
    far = np.hypot(*(pts - pts.mean(axis=0)).T)
    c = np.array([part["cx"], part["cy"]])
    d, t, e = _fit_outlines(pts, pts, 180.0, c - _turned(c[None, :], 180.0, (0.0, 0.0))[0])
    return {"rms_mm": float(e), "corner_mm": _corner_off(pts, pts, d, t), "round": bool(far.max() < 1.1 * far.min())}


def picture_shift(reference: np.ndarray, frame: np.ndarray) -> Dict:
    """How far the whole picture has moved against REFERENCE (an earlier one from the same camera):
    {"dx", "dy", "px" (pixels), "sure": most of the picture agrees on it, "patches": how many did,
    "of": how many could be found at all}.

    For a camera fixed to the housing, the table, the jig and the housing stay where they are, so a
    shift of the whole picture means the camera itself was moved (knocked, or its bracket gave way).
    Small patches all over the picture are looked for in the new one: a part that lies elsewhere or
    the red light moves only a few of them, the camera moves all. Patches without anything to
    recognise (a plain surface) do not vote. Not sure (too few patches agree): no verdict."""
    s = _patches(reference, frame)[1]
    if not len(s):
        return {"dx": 0.0, "dy": 0.0, "px": 0.0, "sure": False, "patches": 0, "of": 0}
    # The shift most patches agree on (a few on a moved part or on the red light do not).
    votes = [int(np.sum(np.linalg.norm(s - q, axis=1) <= SHIFT_AGREE_PX)) for q in s]
    best = s[int(np.argmax(votes))]
    agree = s[np.linalg.norm(s - best, axis=1) <= SHIFT_AGREE_PX]
    dx, dy = (float(v) for v in agree.mean(axis=0))
    return {"dx": dx, "dy": dy, "px": float(math.hypot(dx, dy)), "patches": int(len(agree)), "of": int(len(s)),
            "sure": bool(len(agree) >= max(4, 0.4 * len(s)))}


def _patches(reference: np.ndarray, frame: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """The patches of REFERENCE found again in FRAME: their middles and how far each has moved (N x 2 each)."""
    if reference.shape[:2] != frame.shape[:2]:
        raise VisionError("size", "the pictures have different sizes")
    gray = lambda f: cv2.GaussianBlur(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) if f.ndim == 3 else f, (3, 3), 0)  # noqa: E731
    a, b = gray(reference), gray(frame)
    k = 2 if a.shape[1] > SHIFT_HALVED else 1   # a large picture at half its size: as good, four times as fast
    if k > 1:
        a, b = (cv2.resize(f, (f.shape[1] // k, f.shape[0] // k), interpolation=cv2.INTER_AREA) for f in (a, b))
    hh, ww = a.shape
    p, r = max(16, int(ww * SHIFT_PATCH)), max(8, int(ww * SHIFT_SEARCH))
    mids, shifts = [], []
    for i in range(SHIFT_GRID[0]):
        for j in range(SHIFT_GRID[1]):
            x = int(r + (ww - p - 2 * r) * i / (SHIFT_GRID[0] - 1))
            y = int(r + (hh - p - 2 * r) * j / (SHIFT_GRID[1] - 1))
            patch = a[y:y + p, x:x + p]
            if float(patch.std()) < SHIFT_TEXTURE_MIN:   # nothing to recognise
                continue
            res = cv2.matchTemplate(b[y - r:y + p + r, x - r:x + p + r], patch, cv2.TM_CCOEFF_NORMED)
            _mn, best, _ml, (bx, by) = cv2.minMaxLoc(res)
            if best < SHIFT_MATCH_MIN:
                continue

            def finer(c0: float, c1: float, c2: float) -> float:   # the peak between pixels
                d = c0 - 2 * c1 + c2
                return 0.0 if abs(d) < 1e-9 else 0.5 * (c0 - c2) / d

            fx = finer(res[by, bx - 1], res[by, bx], res[by, bx + 1]) if 0 < bx < res.shape[1] - 1 else 0.0
            fy = finer(res[by - 1, bx], res[by, bx], res[by + 1, bx]) if 0 < by < res.shape[0] - 1 else 0.0
            mids.append((x + p / 2, y + p / 2))
            shifts.append((bx + fx - r, by + fy - r))
    return np.array(mids, dtype=np.float64).reshape(-1, 2) * k, np.array(shifts, dtype=np.float64).reshape(-1, 2) * k


def view_moved(reference: np.ndarray, frame: np.ndarray) -> Dict:
    """How the camera's view moved from REFERENCE to FRAME, small knocks to a fraction of a pixel, large
    ones and turns as well: {"m": reference px -> frame px (3 x 3), "px": the most the picture's middle or
    a corner moved, "dx", "dy": its middle, "turn": degrees, "points", "of", "sure"}."""
    near = _near(reference, frame)
    if near["sure"]:
        return near
    far = laid_onto(reference, frame)
    if not far["sure"]:
        return far
    size = (frame.shape[1], frame.shape[0])
    rest = _near(cv2.warpPerspective(reference, far["m"], size, borderMode=cv2.BORDER_CONSTANT, borderValue=(128,) * 3), frame)
    if rest["sure"]:
        far.update(_move(rest["m"] @ far["m"], frame))
    return far


def _move(m: np.ndarray, frame: np.ndarray) -> Dict:
    hh, ww = frame.shape[:2]
    marks = np.float64([[ww / 2, hh / 2], [0, 0], [ww, 0], [ww, hh], [0, hh]])
    d = cv2.perspectiveTransform(marks[None], m)[0] - marks
    return {"m": m, "px": float(np.linalg.norm(d, axis=1).max()), "dx": float(d[0][0]), "dy": float(d[0][1]),
            "turn": math.degrees(math.atan2(m[1, 0], m[0, 0]))}


def move_from(at: Sequence, seen: Sequence, frame: np.ndarray, tol: float) -> Dict:
    """view_moved from a few points known to lie AT (px) when nothing has moved, and SEEN in FRAME: a shift,
    a turn and a little scale that at least three, and half of them, follow to within TOL px. Those on a raised part
    are seen elsewhere and do not agree with the rest."""
    none = {**_move(np.eye(3), frame), "points": 0, "of": len(at), "sure": False}
    if len(at) < 3:
        return none
    a, b = np.float64(at), np.float64(seen)
    best = None
    for i in range(len(a)):
        for j in range(i + 1, len(a)):
            agree = np.zeros(len(a), bool)
            agree[[i, j]] = True
            for _ in range(3):   # from two of them, then from all that agree
                za, zb = a[agree] @ [1, 1j], b[agree] @ [1, 1j]
                ca, cb = za.mean(), zb.mean()
                size = float((abs(za - ca) ** 2).sum())
                if size < 1.0:
                    break
                k = complex((np.conj(za - ca) * (zb - cb)).sum() / size)
                off = abs(k * (a @ [1, 1j] - ca) + cb - b @ [1, 1j])
                agree = off <= tol
                if agree.sum() < 3:
                    break
            else:
                if abs(abs(k) - 1) <= SPOTS_SCALE and (best is None or (agree.sum(), -off[agree].max()) > best[0]):
                    best = ((agree.sum(), -off[agree].max()), k, cb - k * ca)
    if best is None:
        return none
    (n, _), k, t = best
    m = np.array([[k.real, -k.imag, t.real], [k.imag, k.real, t.imag], [0.0, 0.0, 1.0]])
    return {**_move(m, frame), "points": int(n), "of": len(a), "sure": bool(2 * n >= len(a))}


def moved_px(m: np.ndarray, frame: np.ndarray) -> float:
    """How far M moves the picture's middle or a corner at most."""
    return _move(m, frame)["px"]


def _near(reference: np.ndarray, frame: np.ndarray) -> Dict:
    """view_moved for a small move, from the patches found again."""
    at, s = _patches(reference, frame)
    none = {**_move(np.eye(3), frame), "points": 0, "of": len(s), "sure": False}
    if len(s) < 4:
        return none
    k = 2 if frame.shape[1] > SHIFT_HALVED else 1
    need = max(4, 0.4 * len(s))
    best = s[int(np.argmax([np.sum(np.linalg.norm(s - q, axis=1) <= k) for q in s]))]
    plain = np.linalg.norm(s - best, axis=1) <= k
    m, n = np.eye(3), int(plain.sum())
    m[:2, 2] = s[plain].mean(axis=0)
    turned, agree = cv2.estimateAffinePartial2D(at, at + s, method=cv2.RANSAC, ransacReprojThreshold=0.7 * k, maxIters=2000)
    if turned is not None and abs(math.hypot(turned[0, 0], turned[1, 0]) - 1) <= LAID_SCALE:
        agree = agree.ravel() > 0
        wide = agree.any() and np.ptp(at[agree], axis=0).min() > 0.3 * frame.shape[0]
        if wide and agree.sum() >= n + 2:   # only when a turn explains clearly more than a shift alone
            m, n = np.vstack([turned, [0.0, 0.0, 1.0]]), int(agree.sum())
    return {**_move(m, frame), "points": n, "of": len(s), "sure": bool(n >= need)}


LAID_WIDTH = 800          # the pictures are matched at about this width
LAID_LIGHTER = 0.8        # a point counts when its best match is this much better than its second best
LAID_POINTS = 40          # at least this many points agree on one move, ...
LAID_AGREE = 0.5          # ... this share of all that match, ...
LAID_CELLS = 5            # ... spread over this many of 4 x 3 cells of the picture (a moved part fills few)
LAID_STILL = 0.2          # and no more than this share of them say that nothing moved
SPOTS_SCALE = 0.06        # move_from: the spots may all lie on a part a little higher than the table
LAID_SCALE = 0.03         # larger or smaller than this: another height, not a knock


def laid_onto(reference: np.ndarray, frame: np.ndarray) -> Dict:
    """Where the view of REFERENCE lies in FRAME when the camera was turned or moved further than
    small patches are looked for, by points recognised all over it (to a pixel or so): see view_moved."""
    if reference.shape[:2] != frame.shape[:2]:
        raise VisionError("size", "the pictures have different sizes")
    hh, ww = frame.shape[:2]
    k = min(1.0, LAID_WIDTH / ww)
    even = cv2.createCLAHE(3.0, (8, 8))
    small = lambda f: even.apply(cv2.resize(f[:, :, 1] if f.ndim == 3 else f, None, fx=k, fy=k, interpolation=cv2.INTER_AREA))  # noqa: E731
    none = {**_move(np.eye(3), frame), "points": 0, "of": 0, "sure": False}
    orb = cv2.ORB_create(4000)
    (ka, da), (kb, db) = (orb.detectAndCompute(small(f), None) for f in (reference, frame))
    if da is None or db is None or len(ka) < LAID_POINTS or len(kb) < LAID_POINTS:
        return none
    good = [p[0] for p in cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(da, db, k=2)
            if len(p) == 2 and p[0].distance < LAID_LIGHTER * p[1].distance]
    if len(good) < LAID_POINTS:
        return {**none, "of": len(good)}
    a = (np.float32([ka[g.queryIdx].pt for g in good]) + 0.5) / k - 0.5
    b = (np.float32([kb[g.trainIdx].pt for g in good]) + 0.5) / k - 0.5
    m, agree = cv2.estimateAffinePartial2D(a, b, method=cv2.RANSAC, ransacReprojThreshold=2.0 / k, maxIters=4000)
    if m is None:
        return {**none, "of": len(good)}
    agree = agree.ravel() > 0
    m = np.vstack([m, [0.0, 0.0, 1.0]])
    cells = len({(int(x * 4 / ww), int(y * 3 / hh)) for x, y in b[agree]})
    still = int((np.linalg.norm(a - b, axis=1)[~agree] < 2.0 / k).sum())
    scale, n = float(math.hypot(m[0, 0], m[1, 0])), int(agree.sum())
    return {**_move(m, frame), "points": n, "of": len(good),
            "sure": bool(n >= LAID_POINTS and n >= LAID_AGREE * len(good) and cells >= LAID_CELLS
                         and still <= LAID_STILL * n and abs(scale - 1) <= LAID_SCALE)}


def relaid(reference: np.ndarray, m: np.ndarray, frame: np.ndarray) -> np.ndarray:
    """REFERENCE as the camera would see it from where it took FRAME (M: see laid_onto). What it never
    saw is taken from FRAME: nothing differs there."""
    size = (frame.shape[1], frame.shape[0])
    seen = cv2.warpPerspective(np.full(reference.shape[:2], 255, np.uint8), m, size, flags=cv2.INTER_NEAREST)
    seen = cv2.erode(seen, np.ones((9, 9), np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=255) > 0
    out = frame.copy()
    out[seen] = cv2.warpPerspective(reference, m, size, flags=cv2.INTER_LINEAR)[seen]
    return out


# ------------------------------------------------------------------------------ focus: two red dots

# The machine's focus aid: two red pointers that meet on the surface when it is at the focus
# distance. Higher or lower, the dots move apart. They are always on, so they are found in one
# picture by what they look like: very bright, red, often with a white (overexposed) middle.

DOT_RED_MIN = 170         # red channel of a dot's rim
DOT_REDNESS_MIN = 45      # ... and this much redder than green and blue
DOT_MAX_SHARE = 0.02      # larger than this share of the picture: a red part, not a pointer


def find_red_dots(frame: np.ndarray, most: int = 2) -> List[Dict]:
    """The red pointer dots in one picture, largest first: [{"x", "y" (pixels, finer than one),
    "pixels"}]. Two dots that touch are one."""
    b, g, r = (frame[:, :, i].astype(np.int16) for i in range(3))
    red = ((r >= DOT_RED_MIN) & (r - np.maximum(g, b) >= DOT_REDNESS_MIN)).astype(np.uint8)
    red = cv2.morphologyEx(red, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    contours, _ = cv2.findContours(red, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    dots = []
    for c in contours:
        m = cv2.moments(c)   # of the filled outline: the white middle counts as part of the dot
        if m["m00"] < 4 or m["m00"] > DOT_MAX_SHARE * frame.shape[0] * frame.shape[1]:
            continue
        dots.append({"x": float(m["m10"] / m["m00"]), "y": float(m["m01"] / m["m00"]), "pixels": int(m["m00"])})
    dots.sort(key=lambda d: -d["pixels"])
    return dots[:most]


def fit_focus(at_focus: Sequence[Dict], at_gauge: Sequence[Dict], gauge_mm: float) -> Dict:
    """The focus calibration from two pictures: the dots at focus (meeting: one dot, or two close
    together) and with the surface GAUGE_MM higher (a gauge block on the part: two dots apart).

    Returns {"p0": where they meet, "ka", "kb": how far each dot moves per mm the surface is higher
    (pixels), "split_px_per_mm": how fast they move apart}.
    """
    if not at_focus:
        raise VisionError("no_dots", "no red dot is seen")
    if len(at_gauge) < 2:
        raise VisionError("dots_touch", "with the gauge on, the two dots still touch: use a thicker gauge")
    if not gauge_mm or abs(gauge_mm) < 0.5:
        raise VisionError("gauge", "the gauge must be at least 0.5 mm thick")
    p0 = np.mean([[d["x"], d["y"]] for d in at_focus], axis=0)
    a, b = (np.array([d["x"], d["y"]]) for d in at_gauge[:2])
    ka, kb = (a - p0) / gauge_mm, (b - p0) / gauge_mm
    split = float(np.linalg.norm(ka - kb))
    if split < 0.3:
        raise VisionError("dots_touch", "the dots hardly move apart with this gauge: use a thicker one")
    return {"p0": [float(p0[0]), float(p0[1])], "ka": [float(ka[0]), float(ka[1])], "kb": [float(kb[0]), float(kb[1])],
            "split_px_per_mm": split}


def focus_height(dots: Sequence[Dict], cal: Dict) -> Dict:
    """How far the surface is from focus, from the dots seen and fit_focus()'s calibration.

    Returns {"mm": above focus (+ = surface too high, the head must go up) or None when the dots do
    not fit the calibration at all, "sure": the direction is known (False: only the amount),
    "apart_mm": the amount from the dots' distance alone (None when they touch), "fit_px": how far
    the dots are from where the calibration puts them for that height}.
    """
    if not dots:
        raise VisionError("no_dots", "no red dot is seen: are the focus pointers on, and inside the picture?")
    p0, ka, kb = (np.array(cal[k], dtype=np.float64) for k in ("p0", "ka", "kb"))
    pts = [np.array([d["x"], d["y"]]) - p0 for d in dots[:2]]
    split = float(np.linalg.norm(ka - kb))
    if len(pts) == 2:
        apart = float(np.linalg.norm(pts[0] - pts[1])) / split
        fits = []
        for u, v in ((pts[0], pts[1]), (pts[1], pts[0])):   # which dot is which pointer is not known
            hmm = float(u @ ka + v @ kb) / float(ka @ ka + kb @ kb)
            res = math.sqrt(float(np.sum((u - hmm * ka) ** 2) + np.sum((v - hmm * kb) ** 2)) / 2)
            fits.append((res, hmm))
        fits.sort()
        (res, hmm), (res2, _h2) = fits
        limit = max(4.0, 0.25 * apart * split)
        if res > limit:
            # The dots are not where the calibration expects them (the camera sits on the housing and
            # the part has another height, or it was knocked): their distance still gives the amount.
            return {"mm": apart, "sure": False, "apart_mm": apart, "fit_px": res, "dots": 2}
        return {"mm": hmm, "sure": res2 > 2 * res + 2.0, "apart_mm": apart, "fit_px": res, "dots": 2}
    # One dot: they meet, or nearly. Where the pair's middle sits still tells the height when the
    # camera looks at an angle (the middle then wanders with height).
    mid = (ka + kb) / 2
    n = float(mid @ mid)
    # One dot is only "they meet" where both would still run into one: further off, the other one is
    # hidden or outside the picture, and what is left says nothing about the height.
    size = 2.0 * math.sqrt(max(float(dots[0].get("pixels") or 0.0), 0.0) / math.pi)
    if n < 0.25:   # under half a pixel per mm: no telling from the middle
        if float(np.linalg.norm(pts[0])) > max(6.0, size):
            return {"mm": None, "sure": False, "apart_mm": None, "fit_px": float(np.linalg.norm(pts[0])), "dots": 1}
        return {"mm": 0.0, "sure": False, "apart_mm": None, "fit_px": float(np.linalg.norm(pts[0])), "dots": 1}
    hmm = float(pts[0] @ mid) / n
    res = float(np.linalg.norm(pts[0] - hmm * mid))
    if res > 6.0 or (size > 0 and abs(hmm) * split > 1.5 * size + 4.0):
        return {"mm": None, "sure": False, "apart_mm": None, "fit_px": res, "dots": 1}
    return {"mm": hmm, "sure": True, "apart_mm": None, "fit_px": res, "dots": 1}
