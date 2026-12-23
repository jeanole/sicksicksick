"""Aligning ends where the frame fitted best, and a red frame only partly drawn is not measured."""
import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from laserportal.backend import vision as V  # noqa: E402
from test_camera import PLATE, calibrated, env, load_first, login  # noqa: E402,F401
from test_camera_reflections import H, SIZE, pictures  # noqa: E402


def test_the_glow_beside_a_line_does_not_move_the_frame():
    on, off = pictures(3, 10, 4, glare=False)
    x, y = V.to_mm(np.linalg.inv(H), [[3 + SIZE[0] / 2 + 2, 10]])[0]
    cv2.ellipse(on[0], (int(x), int(y)), (22, 90), 0, 0, 360, (90, 90, 250), -1)   # the lamp-bright spot on brushed steel
    all_lit, lines = V.find_outline(on, off, H), V.fit_frame(on, off, H, SIZE, 4.0)
    assert np.hypot(all_lit["cx"] - 3, all_lit["cy"] - 10) > 0.8
    assert lines["fitted"] == 4 and np.hypot(lines["cx"] - 3, lines["cy"] - 10) < 0.4


def test_not_converged_it_goes_back_to_the_best_step(env, monkeypatch):  # noqa: F811
    c, sc, st = login(env["client"]), env["scene"], env["station"]
    monkeypatch.setattr(st, "_hands_wait_s", 0.0)
    sc.place_plate(PLATE[0], PLATE[1], cx=6, cy=-4, angle=5)
    load_first(env, c)
    assert calibrated(c)
    see, looks = st._see_outline, []

    def passed(s, look):   # near after the second step, then every step goes too far
        m = see(s, look)
        looks.append(dict(m["align"]))
        off = {1: 8.0, 2: 3.0, 3: 0.4}.get(len(looks), 2.0)
        m.update(ok=False, off={"mm": off, "deg": 0.0}, correction={"dx": 0.7, "dy": 0.0, "angle": 0.0})
        return m

    monkeypatch.setattr(st, "_see_outline", passed)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200, r.text
    m, a = r.json(), env["ctl"].status()["job"]["align"]
    assert not m["converged"] and m["off"]["mm"] == 0.4 and len(looks) == st.max_steps + 1
    assert all(abs(a[k] - looks[2][k]) < 0.002 and abs(m["align"][k] - looks[2][k]) < 0.002 for k in ("dx", "dy", "angle"))


def test_a_frame_partly_drawn_is_looked_at_again(env, monkeypatch):  # noqa: F811
    st, taken = env["station"], []
    whole = {"cx": 0.0, "cy": 0.0, "long": 87.0, "short": 52.0, "angle": 90.0, "corners": [[0, 0]] * 4, "fitted": 4}
    partly = {k: v for k, v in dict(whole, cx=3.0, short=60.0).items() if k != "fitted"}
    monkeypatch.setattr(st, "_on_frames", lambda off: taken.append(1) or [])
    monkeypatch.setattr(st, "_found", lambda *a, **k: None)
    monkeypatch.setattr(st, "_frame_wanted", lambda *a: (55.0, 90.0))
    seen = []
    monkeypatch.setattr(st, "_frame_in", lambda *a: (seen.pop(0), True))
    for look in (lambda: st._frame_seen({}, {"t": {}, "off": None, "h": None, "shape": True}),
                 lambda: st._frame_to_teach({}, {}, None, None)):
        seen[:], taken[:] = [partly, whole], []
        assert look() is whole and len(taken) == 2
        seen[:], taken[:] = [partly, partly], []   # nothing better comes: as before
        assert look() is partly and len(taken) == 2
