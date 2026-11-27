"""Alignment points of objects added to an .ezd (lmc1_AddFileToLib, lmc1_AddTextToLib)."""

from __future__ import annotations

from typing import List

# Where (x, y) sits on an object added with add_file (SDK nAlign, 2018 manual p. 30):
#   6 --- 5 --- 4
#   7     8     3
#   0 --- 1 --- 2
ALIGN_POINTS = {0: (0.0, 0.0), 1: (0.5, 0.0), 2: (1.0, 0.0), 3: (1.0, 0.5), 4: (1.0, 1.0),
                5: (0.5, 1.0), 6: (0.0, 1.0), 7: (0.0, 0.5), 8: (0.5, 0.5)}


def placed_box(x: float, y: float, w: float, h: float, align: int) -> List[float]:
    """Box of a w x h object whose ALIGN point is put on (x, y)."""
    fx, fy = ALIGN_POINTS[int(align)]
    x0, y0 = x - fx * w, y - fy * h
    return [x0, y0, x0 + w, y0 + h]
