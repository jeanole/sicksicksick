"""Aligning: every reading of the red frame near its place counts, so that a reading a little off is not chased
with one more drawing of the frame after the other."""

import math

import pytest

pytest.importorskip("cv2")

from test_camera import PLATE, load_first, login, make_env  # noqa: E402


def aligned(tmp_path, monkeypatch, wrong):
    """Auto-align with the frame read WRONG mm too far right: one number for each reading, the last one repeated."""
    env, close = make_env(tmp_path, "head")
    try:
        st, reads = env["station"], []
        c = login(env["client"])
        env["scene"].place_plate(PLATE[0], PLATE[1], cx=9, cy=-6, angle=0)
        load_first(env, c)
        assert c.post("/api/camera/calibrate").status_code == 200
        seen = st._frame_seen

        def misread(*a):
            by = wrong[min(len(reads), len(wrong) - 1)]
            reads.append(by)
            o = seen(*a)
            return dict(o, cx=o["cx"] + by, corners=[[x + by, y] for x, y in o["corners"]])

        monkeypatch.setattr(st, "_frame_seen", misread)
        r = c.post("/api/camera/auto-align")
        assert r.status_code == 200, r.text
        return r.json(), env["ctl"].status()["job"]["align"], len(reads)
    finally:
        close()


def test_two_readings_that_agree_end_it(tmp_path, monkeypatch):
    m, a, reads = aligned(tmp_path, monkeypatch, [0.0, 0.2, -0.05, 0.2])
    assert m["converged"] and m["readings"] == 2 and reads == 3 and m["steps"] == 2
    assert math.hypot(a["dx"] - 9, a["dy"] + 6) < 0.5


def test_readings_that_scatter_end_it_unconverged(tmp_path, monkeypatch):
    m, a, reads = aligned(tmp_path, monkeypatch, [0.0, 0.8, -0.8, 0.8, -0.8])
    assert not m["converged"] and reads == 4   # not drawn again and again for what cannot be told
    assert math.hypot(a["dx"] - 9, a["dy"] + 6) < 1.5


def test_there_and_back(tmp_path):
    env, close = make_env(tmp_path, "head")
    try:
        st = env["station"]
        load_first(env, login(env["client"]))
        now = env["ctl"].status()
        look = {"t": st._template(now)}
        a = dict(now["job"]["align"], dx=3.0, dy=-2.0, angle=20.0)
        c = {"dx": 1.5, "dy": 0.7, "angle": -35.0}
        back = st._from_to(now, look, a, st._asked(now, look, a, c))
        assert all(abs(back[k] - c[k]) < 1e-9 for k in c)
    finally:
        close()
