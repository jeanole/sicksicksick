"""The target the laser burns to calibrate the camera: crosses at known places of the lens field.

Agent and portal both use this layout: the agent to burn it (test burn "target"), the portal to know
where each cross it finds in the picture belongs. It depends on WIDTH x HEIGHT alone (the area of the
part it is burnt on, centred on the field's middle), so the same size always gives the same crosses.

  the grid    NX x NY crosses, row by row from the top left (field y up), about PITCH_MM apart
  the marker  one more cross half a step above the top row, between its first and second cross:
              it says which corner is the top left and which way the picture is turned or mirrored

Everything, the arms included, lies inside WIDTH x HEIGHT.
"""

from __future__ import annotations

from typing import Dict, List

PITCH_MM = 18.0           # the crosses are about this far apart ...
MIN_N, MAX_N = 3, 7       # ... with this many in a row and in a column
MIN_MM = 20.0             # the smallest part to burn the target on (each side)
ARM_SHARE = 0.12          # half a cross's length: this share of the step between crosses ...
ARM_MM = (0.8, 3.0)       # ... within these limits


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def burn_target(width: float, height: float) -> Dict:
    """The crosses for a part of WIDTH x HEIGHT mm in the middle of the field.

    Returns {"width", "height", "nx", "ny", "pitch": [x, y], "arm": half length of a cross,
    "crosses": [[x, y], ...] the grid row by row from the top left, "marker": [x, y],
    "points": crosses and then the marker, as they are burnt}. Raises ValueError for a size below MIN_MM.
    """
    w, h = float(width), float(height)
    if not (w >= MIN_MM and h >= MIN_MM):   # also refuses NaN
        raise ValueError("the target needs at least %.0f x %.0f mm" % (MIN_MM, MIN_MM))
    nx = int(_clamp(round(w / PITCH_MM) + 1, MIN_N, MAX_N))
    ny = int(_clamp(round(h / PITCH_MM) + 1, MIN_N, MAX_N))
    arm = _clamp(ARM_SHARE * min(w / (nx - 1), h / (ny - 1)), *ARM_MM)
    gw = w - 2 * arm
    gh = (h - 2 * arm) / (1 + 0.5 / (ny - 1))   # the marker takes half a step above the grid
    px, py = gw / (nx - 1), gh / (ny - 1)
    top = h / 2 - arm - py / 2
    xs = [-gw / 2 + i * px for i in range(nx)]
    ys = [top - j * py for j in range(ny)]
    crosses: List[List[float]] = [[round(x, 4), round(y, 4)] for y in ys for x in xs]
    marker = [round(xs[0] + px / 2, 4), round(top + py / 2, 4)]
    return {"width": w, "height": h, "nx": nx, "ny": ny, "pitch": [round(px, 4), round(py, 4)], "arm": round(arm, 4),
            "crosses": crosses, "marker": marker, "points": crosses + [marker]}


def reach(t: Dict) -> float:
    """How far from the field's middle the target's burning goes (mm, the larger of x and y)."""
    return max(max(abs(x), abs(y)) for x, y in t["points"]) + t["arm"]
