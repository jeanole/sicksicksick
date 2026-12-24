"""The patch says roughly where a plate is, its four edges say it exactly: a shadow beside it, or a size entered
that is a little off, must not move it."""

import math

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from laserportal.backend import vision as V  # noqa: E402

S, FIELD, REAL = 0.2, (120.0, 120.0), (55.0, 90.0)
H = np.array([[S, 0, -S * 400], [0, -S, S * 400], [0, 0, 1.0]])
AT, TURN = (6.0, -4.0), 11.0


def drawn(plate=True, shadow=0.0):
    img = np.clip(np.random.RandomState(1).normal(170, 2, (800, 800, 3)), 0, 255).astype(np.uint8)

    def fill(x0, x1, grey):
        pts = [V.rotate(x, y, TURN) for x, y in ((x0, -45), (x1, -45), (x1, 45), (x0, 45))]
        px = [((AT[0] + x) / S + 400, 400 - (AT[1] + y) / S) for x, y in pts]
        cv2.fillPoly(img, [np.int32(np.rint(px))], (grey,) * 3, lineType=cv2.LINE_AA)

    if plate:
        if shadow:
            fill(27.5, 27.5 + shadow, 130)
        fill(-27.5, 27.5, 60)
    return img


@pytest.mark.parametrize("entered", [(54.0, 89.0), (55.0, 90.0), (56.0, 91.0)])
def test_a_shadow_or_a_size_a_little_off_does_not_move_the_plate(entered):
    frame, empty = drawn(shadow=3.0), drawn(plate=False)
    rough = V.find_plates(frame, H, entered, FIELD, empty=empty)[0]
    off = lambda p: math.hypot(p["cx"] - AT[0], p["cy"] - AT[1])  # noqa: E731
    assert off(rough) > 1.0   # the shadow is in the patch
    p = V.edges_at(frame, H, entered, rough)
    assert off(p) < 0.15 and abs(p["angle"] - TURN) < 0.2 and abs(p["w"] - 55) < 0.5 and abs(p["h"] - 90) < 0.5
    part = V.part_outline(frame, empty, H, FIELD)   # and so for a taught plate
    whole = V.whole_plate(part, frame, empty, H, entered, FIELD)
    assert math.hypot(whole["cx"] - AT[0], whole["cy"] - AT[1]) < 0.15 and "edges" in whole


def test_no_edges_there_says_so():
    assert V.edges_at(drawn(plate=False), H, REAL, {"cx": 0.0, "cy": 0.0, "angle": 0.0}) is None
