"""A brushed plate that mirrors the lamps: in places as light as the paper it lies on, so that only some of it
differs from the empty field, elsewhere at every turn. Its size is known and its four edges are still seen."""
import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from laserportal.backend import camera_station as CS  # noqa: E402
from laserportal.backend import vision as V  # noqa: E402
from test_camera import PLATE, calibrated, env, load_first, login  # noqa: E402,F401
from test_camera_reflections import H4  # noqa: E402

SIZE, FIELD = (54.0, 89.0), (180.0, 180.0)


def paper(plate=None, glare_at=30.0, lit=None, seed=0):
    """A sheet of paper; PLATE (x, y, angle): dark steel, as light as the paper from GLARE_AT mm along it on.
    LIT: a place (mm) where the plate throws light on the paper beside it."""
    ys, xs = np.mgrid[0:600, 0:800]
    mm = V.to_mm(H4, np.column_stack([xs.ravel(), ys.ravel()]))
    img = np.full(mm.shape[0], 170.0)
    if lit is not None:
        img += 60 * np.exp(-(np.hypot(*(mm - lit).T) / 25.0) ** 2)
    if plate is not None:
        x, y, a = plate
        c, s = np.cos(np.radians(a)), np.sin(np.radians(a))
        v = (mm - (x, y)) @ np.array([-s, c])
        u = (mm - (x, y)) @ np.array([c, s])
        steel = 100 + 82 * np.clip((v + SIZE[1] / 2 - glare_at) / 25.0, 0, 1)
        img = np.where((abs(u) < SIZE[0] / 2) & (abs(v) < SIZE[1] / 2), steel, img)
    img = cv2.GaussianBlur(img.reshape(600, 800).astype(np.float32), (0, 0), 1.0)
    img += np.random.default_rng(seed).normal(0, 2, img.shape)
    return cv2.cvtColor(np.clip(img, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


@pytest.mark.parametrize("place,glare_at,lit", [((3, 2, 10), 40, None), ((-6, 5, -30), 20, None), ((4, -3, 80), 45, (50, 30))])
def test_all_of_the_plate_is_made_out(place, glare_at, lit):
    off, empty = paper(place, glare_at, lit, 1), paper(seed=2)
    part = V.part_outline(off, empty, H4, FIELD)
    assert abs(part["area_mm2"] / (SIZE[0] * SIZE[1]) - 1) > 0.05   # what differs is not the plate
    got = V.whole_plate(part, off, empty, H4, SIZE, FIELD)
    assert got and got["plate"] == list(SIZE)
    assert np.hypot(got["cx"] - place[0], got["cy"] - place[1]) < 0.5
    assert abs(V.norm180(got["axis"] - place[2] - 90)) < 0.5 and abs(got["area_mm2"] / (SIZE[0] * SIZE[1]) - 1) < 0.03
    # Taught here, found elsewhere under other light: laid over exactly.
    lay = V.lay_over(V.whole_plate(None, paper((0, 0, 0), 60, None, 3), empty, H4, SIZE, FIELD), got)
    assert lay["rms_mm"] < 0.4 and abs(V.norm180(lay["angle"] - place[2])) < 0.5


def test_no_plate_of_that_size_is_none():
    off, empty = paper((3, 2, 10), 40, None, 1), paper(seed=2)
    part = V.part_outline(off, empty, H4, FIELD)
    assert V.whole_plate(part, off, empty, H4, (40.0, 70.0), FIELD) is None
    far = np.array([[-90, 60], [-80, 60], [-80, 70], [-90, 70]], float)   # something else differs, far from it
    assert V.fit_plates(off, H4, SIZE, FIELD, empty=empty, about=far) == []


def shortened(monkeypatch, station, keep):
    """Only a part of the plate differs from the empty field: the share KEEP of its length, from one end."""
    whole = V.part_outline

    def some(*a, **k):
        p = whole(*a, **k)
        c, s = np.cos(np.radians(p["axis"])), np.sin(np.radians(p["axis"]))
        for n in ("points", "contour"):
            u = (p[n] - (p["cx"], p["cy"])) @ np.array([c, s])
            stop = u.min() + keep * (u.max() - u.min())
            p[n] = p[n] + np.outer(np.minimum(stop - u, 0), (c, s))
        p["area_mm2"] *= keep
        return p

    monkeypatch.setattr(station._vision(), "part_outline", some)


def test_taught_and_aligned_though_only_some_of_it_differs(env, monkeypatch):  # noqa: F811
    c, sc, station = login(env["client"]), env["scene"], env["station"]
    monkeypatch.setattr(station, "_hands_wait_s", 0.0)
    sc.place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    load_first(env, c)
    assert calibrated(c)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    sc.part_in = True
    shortened(monkeypatch, station, 0.6)
    r = c.post("/api/camera/teach", json={"shape": True})
    assert r.status_code == 200, r.text
    assert station.target("tag")["ref"]["plate"] == list(PLATE)
    shortened(monkeypatch, station, 0.8)   # turned, another part of it mirrors
    sc.place_plate(PLATE[0], PLATE[1], cx=6, cy=-4, angle=12)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200 and r.json()["converged"], r.text
    a = env["ctl"].status()["job"]["align"]
    assert np.hypot(a["dx"] - 6, a["dy"] + 4) < 0.6 and abs(a["angle"] - 12) < 0.6, a
    r = c.post("/api/camera/recognise")
    assert r.status_code == 200 and r.json()["matches"][0]["fits"], r.text
    # Not seen whole: refused, not laid somewhere over what is seen of it.
    before = dict(a)
    monkeypatch.setattr(station._vision(), "fit_plates", lambda *a, **k: [])
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 409 and "not made out whole" in r.json()["error"], r.text
    assert env["ctl"].status()["job"]["align"] == before


def test_a_reflection_that_stays_is_not_the_frame_once_that_was_seen(env, monkeypatch):  # noqa: F811
    st = env["station"]
    good = {"cx": 0.0, "cy": 0.0, "long": 90.0, "short": 55.0, "angle": 90.0, "corners": [[0, 0]] * 4}
    wrong = dict(good, long=100.0, short=47.0, angle=-49.0)
    seen = []
    monkeypatch.setattr(st, "_on_frames", lambda off: [])
    monkeypatch.setattr(st, "_found", lambda *a, **k: None)
    monkeypatch.setattr(st, "_frame_wanted", lambda *a: (55.0, 90.0))
    monkeypatch.setattr(st, "_looked_again", lambda s, look: {})
    monkeypatch.setattr(st, "_frame_in", lambda *a: seen.pop(0) if len(seen) > 1 else seen[0])
    look = {"t": {}, "off": None, "h": None, "shape": True}
    seen[:] = [(wrong, False)]
    assert st._frame_seen({}, dict(look)) is wrong   # never seen otherwise: this layout's frame looks like that
    seen[:] = [(good, True)]
    assert st._frame_seen({}, look) is good
    seen[:] = [(wrong, False)]
    with pytest.raises(CS.PortalError, match="not made out"):
        st._frame_seen({}, look)


def test_a_short_step_does_not_replace_the_scale_a_long_one_showed(env):  # noqa: F811
    st, look = env["station"], {"scale": 1.0}

    def step(mm, seen):
        st._learn_scale(look, ((0.0, 0.0), (mm, 0.0)), {"outline": {"cx": seen, "cy": 0.0}})
        return look["scale"]

    assert step(9.6, 9.3) == pytest.approx(9.3 / 9.6)
    assert step(1.7, 1.9) == pytest.approx(9.3 / 9.6)
    assert step(9.1, 17.7) == pytest.approx(9.3 / 9.6)   # a camera on the head: not twice as large
