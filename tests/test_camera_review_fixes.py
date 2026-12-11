"""Camera findings of the stability review (2026-12-11)."""

import pytest

pytest.importorskip("cv2")

from test_camera import PLATE, env, load_first, login  # noqa: E402,F401 - env is a fixture


def test_auto_align_puts_the_alignment_back_after_any_error(env):  # noqa: F811
    c = login(env["client"])
    env["scene"].place_plate(PLATE[0], PLATE[1], cx=9, cy=-6, angle=8)
    load_first(env, c)
    assert c.post("/api/camera/calibrate").status_code == 200
    station = env["station"]
    real, calls = station._see_outline, []

    def see(st, look):
        calls.append(1)
        if len(calls) == 2:  # after the first correction step: not an error of the portal's own kind
            raise ValueError("bad picture")
        return real(st, look)

    station._see_outline = see
    with pytest.raises(ValueError):
        station.auto_align({"username": "admin"})
    st = env["ctl"].status()
    a = st["job"]["align"]
    assert len(calls) == 2 and (a["dx"], a["dy"], a.get("angle", 0)) == (0, 0, 0)  # not left half-corrected
    assert st["state"] == "Loaded"  # the red light as it was before: off
