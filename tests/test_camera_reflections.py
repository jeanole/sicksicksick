"""The red frame on bare metal: reflections light up all over the picture, only the frame counts."""
import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from laserportal.backend import vision as V  # noqa: E402

SIZE = (54.0, 88.0)
# A camera that looks at the table from the side: picture pixels -> field mm.
MM = np.float32([[-60, 95], [60, 95], [60, -60], [-60, -60]])
PX = np.float32([[420, 160], [1000, 150], [1130, 1000], [250, 990]])
H = cv2.getPerspectiveTransform(PX, MM)


def pictures(cx, cy, deg, glare=True, sides=(0, 1, 2, 3), noise=0):
    rng = np.random.default_rng(4)
    off = np.full((1100, 1400, 3), 90, np.uint8)
    off = np.clip(off + rng.normal(0, 3, off.shape), 0, 255).astype(np.uint8)
    on = off.copy()
    back = np.linalg.inv(H)
    c = [V.rotate(i * SIZE[0] / 2, j * SIZE[1] / 2, deg) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    c = V.to_mm(back, [[x + cx, y + cy] for x, y in c])
    red = np.zeros(off.shape[:2], np.uint8)
    for k in sides:
        cv2.line(red, tuple(int(round(v)) for v in c[k]), tuple(int(round(v)) for v in c[(k + 1) % 4]), 255, 2)
    if glare:
        cv2.line(red, (100, 40), (1300, 60), 255, 5)          # the bar at the back mirrors the frame
        cv2.ellipse(red, (930, 760), (45, 25), 20, 0, 360, 255, -1)  # and a shiny spot next to it
        cv2.line(red, (1150, 300), (1290, 900), 255, 4)
    on[:, :, 2] = np.maximum(on[:, :, 2], red)
    return [on], off


@pytest.mark.parametrize("cx, cy, deg", [(-14, 37, 0.5), (3, 20, 14.0), (-8, 12, -16.0)])
def test_the_frame_is_found_among_reflections(cx, cy, deg):
    on, off = pictures(cx, cy, deg)
    assert V.find_outline(on, off, H)["long"] > 110   # what was measured before: everything lit
    f = V.fit_frame(on, off, H, SIZE, deg + 1.5)
    assert f and abs(f["cx"] - cx) < 0.3 and abs(f["cy"] - cy) < 0.3
    assert abs(V.outline_angle(f, deg) - deg) < 0.3 and abs(f["long"] - 88) < 0.7 and abs(f["short"] - 54) < 0.7


@pytest.mark.parametrize("missing", range(4))
def test_three_sides_will_do(missing):
    on, off = pictures(-14, 37, 3.0, sides=[k for k in range(4) if k != missing])
    f = V.fit_frame(on, off, H, SIZE, 3.0)
    assert f and abs(f["cx"] + 14) < 0.5 and abs(f["cy"] - 37) < 0.5 and f["fitted"] == 3


def test_reflections_alone_are_no_frame():
    on, off = pictures(0, 0, 0, sides=())
    assert V.fit_frame(on, off, H, SIZE, 0.0) is None
    on, off = pictures(0, 20, 40.0)   # turned as the laser was not told
    assert V.fit_frame(on, off, H, SIZE, 0.0) is None


# ------------------------------------------------------------------------------ the whole way, on the drawn camera

from laserportal.backend import camera_station as CS  # noqa: E402
from test_camera import (PLATE, calibrated, env, load_first, login, shape_vessel)  # noqa: E402,F401


@pytest.fixture
def taught(env):  # noqa: F811
    """The pot taught by its outline, the frame at 5, 1 with the pot at 2, 1."""
    c, sc = login(env["client"]), env["scene"]
    sc.place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    load_first(env, c)
    assert calibrated(c)
    sc.place_part(shape_vessel(), cx=2, cy=1, angle=0)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    sc.part_in = True
    assert c.post("/api/align", json={"dx": 5.0, "dy": 1.0, "angle": 0.0}).status_code == 200
    r = c.post("/api/camera/teach", json={"shape": True})
    assert r.status_code == 200, r.text
    return env, c, sc


def glare(monkeypatch, station, only=False):
    """Red light mirrored by bare metal in every picture taken with it on. ONLY: the frame itself is not seen."""
    grab = station._on_frames

    def on_frames(off, *a, **k):
        frames = [off.copy()] if only else [f.copy() for f in grab(off, *a, **k)]
        for f in frames:
            h, w = f.shape[:2]
            cv2.line(f, (int(.03 * w), int(.05 * h)), (int(.97 * w), int(.08 * h)), (90, 90, 255), 4)
            cv2.line(f, (int(.95 * w), int(.2 * h)), (int(.9 * w), int(.95 * h)), (90, 90, 255), 4)
        return frames

    monkeypatch.setattr(station, "_on_frames", on_frames)
    monkeypatch.setattr(station, "_hands_wait_s", 0.0)


def test_aligning_and_teaching_in_spite_of_reflections(taught, monkeypatch):
    env, c, sc = taught  # noqa: F811
    glare(monkeypatch, env["station"])
    sc.place_part(shape_vessel(), cx=-7, cy=6, angle=14)
    assert c.post("/api/align", json={"dx": 0.0, "dy": 0.0, "angle": 0.0}).status_code == 200
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200 and r.json()["converged"], r.text
    a, (wx, wy) = env["ctl"].status()["job"]["align"], V.rotate(3, 0, 14)
    assert np.hypot(a["dx"] - (-7 + wx), a["dy"] - (6 + wy)) < 0.8 and abs(a["angle"] - 14) < 0.9
    f = env["station"].target("tag")["f"]
    r = c.post("/api/camera/teach")
    assert r.status_code == 200, r.text
    assert np.hypot(*(np.subtract(env["station"].target("tag")["f"], f))) < 0.8


def test_reflections_without_the_frame_are_refused_and_nothing_is_taught_or_moved(taught, monkeypatch):
    env, c, _sc = taught  # noqa: F811
    glare(monkeypatch, env["station"], only=True)
    before, a = env["station"].target("tag"), dict(env["ctl"].status()["job"]["align"])
    for path in ("auto-align", "measure", "teach"):
        r = c.post("/api/camera/" + path)
        assert r.status_code == 409 and "red frame is not made out" in r.json()["error"], (path, r.text)
    assert env["station"].target("tag") == before and env["ctl"].status()["job"]["align"] == a


def test_how_far_is_counted_from_where_the_frame_was(taught, monkeypatch):
    """A layout drawn beside its file's middle has a large dx of its own: 1 mm more is not "too far off"."""
    env, c, sc = taught  # noqa: F811
    monkeypatch.setattr(CS, "MOVE_LIMIT_MM", 8.0)
    sc.place_part(shape_vessel(), cx=11, cy=1, angle=0)      # the frame belongs at 14, 1
    assert c.post("/api/align", json={"dx": 12.0, "dy": 0.0, "angle": 0.0}).status_code == 200
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200 and r.json()["converged"], r.text
    assert c.post("/api/align", json={"dx": 0.0, "dy": 0.0, "angle": 0.0}).status_code == 200
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 409 and "too far off" in r.json()["error"] and "limit is 8 mm" in r.json()["error"]


def test_a_part_seen_only_in_part_is_not_taught(taught, monkeypatch):
    env, c, _sc = taught  # noqa: F811
    whole = V.part_outline

    def some(*a, **k):   # its ends mirror the table: only a strip in the middle differs from the empty field
        p = whole(*a, **k)
        p["points"] = p["points"][np.abs(p["points"][:, 0] - p["cx"]) < 4]
        return p

    monkeypatch.setattr(env["station"]._vision(), "part_outline", some)
    before = env["station"].target("tag")
    r = c.post("/api/camera/teach", json={"shape": True})
    assert r.status_code == 409 and "only some of the part" in r.json()["error"], r.text
    assert env["station"].target("tag") == before


# -- a bare plate on a bare table: found by its edges ----------------------------------------------

H4 = np.array([[0.25, 0.0, -100.0], [0.0, -0.25, 75.0], [0.0, 0.0, 1.0]])   # 4 px per mm, 200 x 150 mm


def bare_table(seed=0, plate=None, angle=0.0, size=(90.0, 55.0)):
    """A steel table with slots, scratches and the lamps' glare; PLATE: where a plate as light as the table lies."""
    rng = np.random.default_rng(1)
    img = np.full((600, 800), 150.0, np.float32)
    x = np.arange(800)
    img += 60 * np.exp(-((x - 300) / 60.0) ** 2)
    for a, b in zip(rng.integers(0, 600, (60, 2)), rng.integers(0, 600, (60, 2))):
        cv2.line(img, (int(a[0] * 1.3), int(a[1])), (int(a[0] * 1.3 + (b[0] - 300) / 8), int(a[1] + (b[1] - 300) / 8)), 185.0, 1)
    for u in (120, 700):
        cv2.rectangle(img, (u, 0), (u + 14, 599), 15.0, -1)
    if plate is not None:
        c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
        on = np.array([[plate[0] + c * i * size[0] / 2 - s * j * size[1] / 2, plate[1] + s * i * size[0] / 2 + c * j * size[1] / 2]
                       for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
        mask = np.zeros(img.shape, np.uint8)
        cv2.fillPoly(mask, [np.round(V.to_px(H4, on) * 16).astype(np.int32)], 1, cv2.LINE_8, 4)
        steel = np.full(img.shape, 160.0, np.float32) + 85 * np.exp(-((x - 480) / 25.0) ** 2) + 80 * np.exp(-((x - 250) / 20.0) ** 2)
        img = np.where(mask > 0, steel, img)
    img = cv2.GaussianBlur(img, (0, 0), 1.0) + np.random.default_rng(seed).normal(0, 3, img.shape)
    return cv2.cvtColor(np.clip(img, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)


@pytest.mark.parametrize("place,angle", [((3, 2), 0), ((-6, 10), 21), ((8, -8), 90)])
def test_a_bare_plate_is_found_by_its_edges(place, angle):
    seen = []
    got = V.fit_plates(bare_table(3, place, angle), H4, (90, 55), (200, 200), bare_table(4), seen)
    assert got, seen
    assert np.hypot(got[0]["cx"] - place[0], got[0]["cy"] - place[1]) < 0.5, got[0]
    assert abs((got[0]["angle"] - angle + 90) % 180 - 90) < 0.5 and got[0]["error"] < 0.02
    assert abs(got[0]["w"] - 90) < 1 and abs(got[0]["h"] - 55) < 1


def test_the_table_itself_is_no_plate():
    """A rectangle that is in the empty field as well is not taken, whatever its size."""
    table = bare_table(4, (0, 0), 0)   # something of the plate's size is part of the table
    assert V.fit_plates(bare_table(3, (0, 0), 0), H4, (90, 55), (200, 200))
    seen = []
    assert V.fit_plates(bare_table(3, (0, 0), 0), H4, (90, 55), (200, 200), table, seen) == []
    assert "in the empty field too" in [c["rejected"] for c in seen]
    assert V.fit_plates(bare_table(3), H4, (90, 55), (200, 200), bare_table(4)) == []


def test_aligning_onto_a_plate_found_only_by_its_edges(env, monkeypatch, tmp_path):  # noqa: F811
    c, sc, station = login(env["client"]), env["scene"], env["station"]
    sc.place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    load_first(env, c)
    assert calibrated(c)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    sc.part_in = True
    sc.place_plate(PLATE[0], PLATE[1], cx=4, cy=-3, angle=6)
    v = station._vision()
    monkeypatch.setattr(v, "find_plates", lambda *a, **k: [])
    monkeypatch.setattr(station, "picture_dir", str(tmp_path / "Prüfbilder"))
    monkeypatch.setattr(station, "keep_pictures", "all")
    r = c.post("/api/camera/auto-align")
    if station.fixed:   # a plate lying higher looks larger to it: its size is not known in the picture
        assert r.status_code == 409
        monkeypatch.setattr(station, "mount", "head")
        r = c.post("/api/camera/auto-align")
    assert r.status_code == 200 and r.json()["converged"], r.text
    a = env["ctl"].status()["job"]["align"]
    assert abs(a["angle"] - 6) < 0.6, a
    found = [n["name"] for n in station.pictures() if n["name"].endswith("-found.jpg")]
    img = cv2.imdecode(np.fromfile(station.picture_file(found[0]), np.uint8), cv2.IMREAD_COLOR).astype(int)
    assert ((img[..., 1] - np.maximum(img[..., 0], img[..., 2])) > 80).sum() > 200   # the part's outline, green


def test_a_part_laid_down_right_after_loading_stays_where_it_was_put():
    """The scene puts "the next part" in for another job, but not over one laid down for that job already."""
    from laserportal.backend.camera_scene import Scene, shape_flange
    job = {"job": 1, "plate": (40.0, 14.0)}
    sc = Scene(lambda: dict(job), seed=3)
    sc.render()
    job["job"] = 2
    sc.place_part(shape_flange(), 0, 2, 5)   # before any picture was drawn with job 2
    sc.render()
    assert (sc.plate["cx"], sc.plate["cy"], sc.plate["angle"]) == (0, 2, 5)
    job["job"] = 3
    sc.render()
    assert (sc.plate["cx"], sc.plate["cy"], sc.plate["angle"]) != (0, 2, 5)   # the next one, as before


def test_a_frame_found_among_reflections_that_sits_right_already(taught, monkeypatch):
    """Measured within tolerance at once: the answer is a plain yes, one that can be sent to the browser."""
    env, c, _sc = taught  # noqa: F811
    glare(monkeypatch, env["station"])
    fitted, fit = [], V.fit_frame
    monkeypatch.setattr(env["station"]._vision(), "fit_frame", lambda *a: fitted.append(fit(*a)) or fitted[-1])
    monkeypatch.setattr(env["station"], "tol_mm", 1.0)
    monkeypatch.setattr(env["station"], "tol_deg", 1.0)
    for path in ("measure", "auto-align"):
        r = c.post("/api/camera/" + path)
        assert r.status_code == 200 and r.json()["ok"] is True, r.text
    assert fitted and all(type(v) in (float, int) for f in fitted for k, v in f.items() if k != "corners"), fitted
