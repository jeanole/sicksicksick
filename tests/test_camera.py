"""Camera in the laser compartment: the vision maths, the capture service, and the station flow
(calibrate with burnt crosses, find the part, put the layout on it) against the simulated laser and a
drawn compartment that knows where the part really lies."""

import json
import math
import re
import threading
import time

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from fastapi.testclient import TestClient  # noqa: E402

from laserportal.agent.api import create_app as create_agent_app  # noqa: E402
from laserportal.agent.controller import Controller  # noqa: E402
from laserportal.agent.drivers.mock import MockDriver  # noqa: E402
from laserportal.backend import vision as V  # noqa: E402
from laserportal.backend.agent_client import AgentClient  # noqa: E402
from laserportal.backend.app import create_app  # noqa: E402
from laserportal.backend.auth import Auth  # noqa: E402
from laserportal.backend.camera import Camera, CameraError, mjpeg_part  # noqa: E402
from laserportal.backend.camera_scene import (Scene, camera_matrix, frame_corners, shown_align, shape_flange,  # noqa: E402
                                              shape_pipe, shape_ring, shape_vessel)
from laserportal.backend.camera_station import CameraStation  # noqa: E402
from laserportal.backend.db import Database  # noqa: E402
from laserportal.backend.service import Portal  # noqa: E402
from laserportal.backend.source import LocalSource  # noqa: E402
from laserportal.common.target import burn_target  # noqa: E402

FIELD = (120.0, 80.0)
BOX = [-20.0, -7.0, 20.0, 7.0]     # the layout's frame
PLATE = (50.0, 20.0)


# ------------------------------------------------------------------------------ vision

def scene_with(state, **plate):
    sc = Scene(lambda: state, field=FIELD, seed=1)
    sc.place_plate(PLATE[0], PLATE[1], **plate)
    return sc


def calibrate(sc, state):
    state.update(red=False, frames=[])
    off = sc.render()
    px, mm = [], []
    for dx in (-30, 0, 30):
        for dy in (-20, 0, 20):
            state.update(red=True, frames=[frame_corners(BOX, {"dx": dx, "dy": dy})])
            o = V.find_outline([sc.render(), sc.render()], off)
            px.append([o["cx"], o["cy"]])
            mm.append([dx, dy])
    state.update(red=False, frames=[])
    return V.fit_calibration(px, mm)


def burnt_target(sc, burns, w, h):
    before = sc.render()
    t = burn_target(w, h)
    burns.append(("crosses", t["points"], t["arm"]))
    return t, before, sc.render()


def test_the_target_is_the_same_for_a_size_and_stays_inside_it():
    for w, h in ((20, 20), (35, 60), (72, 48), (110, 75), (300, 300)):
        t = burn_target(w, h)
        assert t == burn_target(w, h)
        assert 3 <= t["nx"] <= 7 and 3 <= t["ny"] <= 7 and len(t["points"]) == t["nx"] * t["ny"] + 1
        xs, ys = [p[0] for p in t["points"]], [p[1] for p in t["points"]]
        assert min(xs) - t["arm"] >= -w / 2 - 1e-6 and max(xs) + t["arm"] <= w / 2 + 1e-6
        assert min(ys) - t["arm"] >= -h / 2 - 1e-6 and max(ys) + t["arm"] <= h / 2 + 1e-6
    with pytest.raises(ValueError):
        burn_target(19, 40)


@pytest.mark.parametrize("turn", ["none", "mirror", "half", "quarter", "upside_down"])
def test_burnt_crosses_calibrate_however_the_picture_is_turned(turn):
    """The marker beside the top left cross tells which cross is which, also in a turned or mirrored picture."""
    burns = []
    sc = Scene(lambda: {"job": None}, field=FIELD, seed=5, burns=lambda: burns)
    sc.place_plate(80, 60, 0, 0, 3)
    t, before, after = burnt_target(sc, burns, 70, 50)
    H, W = before.shape[:2]
    f, back = {"none": (lambda i: i, lambda p: p),
               "mirror": (lambda i: cv2.flip(i, 1), lambda p: [W - 1 - p[0], p[1]]),
               "half": (lambda i: cv2.rotate(i, cv2.ROTATE_180), lambda p: [W - 1 - p[0], H - 1 - p[1]]),
               "quarter": (lambda i: cv2.rotate(i, cv2.ROTATE_90_CLOCKWISE), lambda p: [p[1], H - 1 - p[0]]),
               "upside_down": (lambda i: cv2.flip(i, 0), lambda p: [p[0], H - 1 - p[1]])}[turn]
    m = V.match_target(V.find_crosses(f(before), f(after)), t)
    assert m["found"] == m["of"] == 21 and m["extra"] == 0
    truth = V.to_px(np.linalg.inv(sc.m), m["mm"])
    assert np.abs(np.array([back(p) for p in m["px"]]) - truth).max() < 0.5


def test_calibration_from_burnt_crosses_matches_the_real_camera():
    burns = []
    sc = Scene(lambda: {"job": None}, field=FIELD, seed=5, burns=lambda: burns)
    t, before, after = burnt_target(sc, burns, 100, 70)
    m = V.match_target(V.find_crosses(before, after), t)
    cal = V.fit_calibration(m["px"], m["mm"])
    assert cal["rms_mm"] < 0.1
    h, truth = np.array(cal["h"]), np.linalg.inv(camera_matrix(sc.size, FIELD))
    pts = [[480, 360], [800, 600], [300, 500], [620, 250]]
    assert np.abs(V.to_mm(h, pts) - V.to_mm(truth, pts)).max() < 0.1
    assert 0.1 < V.mm_per_px(h) < 0.3


def test_crosses_not_burnt_or_burnt_over_old_ones_are_refused():
    burns = []
    sc = Scene(lambda: {"job": None}, field=FIELD, seed=5, burns=lambda: burns)
    t, before, after = burnt_target(sc, burns, 60, 40)
    with pytest.raises(V.VisionError) as e:   # the same picture twice: nothing was burnt
        V.match_target(V.find_crosses(before, before), t)
    assert e.value.code == "few_crosses"
    # Half the crosses covered (an arm, a clamp): the corners are missing, nothing is guessed.
    seen = [c for c in V.find_crosses(before, after) if c["x"] < 480]
    with pytest.raises(V.VisionError):
        V.match_target(seen, t)


def test_calibration_refuses_too_few_points_and_points_on_a_line():
    with pytest.raises(V.VisionError) as e:
        V.fit_calibration([[0, 0], [1, 0], [0, 1]], [[0, 0], [1, 0], [0, 1]])
    assert e.value.code == "few_points"
    with pytest.raises(V.VisionError) as e:
        V.fit_calibration([[0, 0], [1, 1], [2, 2], [3, 3]], [[0, 0], [1, 1], [2, 2], [3, 3]])
    assert e.value.code == "degenerate"


def test_red_light_is_found_on_the_dark_table_and_on_the_bright_plate():
    state = {"job": 1, "plate": PLATE}
    sc = scene_with(state, cx=0, cy=0, angle=0)   # the frame lies fully on the plate (little red headroom)
    off = sc.render()
    state.update(red=True, frames=[frame_corners(BOX, {})])
    o = V.find_outline([sc.render()], off)
    want = V.to_px(np.linalg.inv(camera_matrix(sc.size, FIELD)), [[0, 0]])[0]
    assert math.hypot(o["cx"] - want[0], o["cy"] - want[1]) < 2.0


def test_no_red_light_and_a_change_of_room_light_are_told_apart():
    state = {"job": 1, "plate": PLATE}
    sc = scene_with(state)
    off = sc.render()
    with pytest.raises(V.VisionError) as e:
        V.find_outline([sc.render()], off)
    assert e.value.code == "no_red"
    with pytest.raises(V.VisionError) as e:
        V.find_outline([cv2.add(off, np.full_like(off, 90))], off)
    assert e.value.code == "light_changed"


@pytest.mark.parametrize("cx,cy,angle", [(8, -5, 7), (-12, 6, -15), (0, 0, 0), (5, 9, 30)])
def test_the_plate_is_found_where_it_lies(cx, cy, angle):
    state = {"job": 1, "plate": PLATE}
    sc = scene_with(state, cx=cx, cy=cy, angle=angle)
    h = np.array(calibrate(sc, state)["h"])
    plates = V.find_plates(sc.render(), h, PLATE, FIELD)
    assert len(plates) == 1
    p = plates[0]
    assert math.hypot(p["cx"] - cx, p["cy"] - cy) < 0.5
    assert abs(p["angle"] - angle) < 0.6
    assert abs(p["w"] - 50) < 1.5 and abs(p["h"] - 20) < 1.5


def test_a_part_of_another_size_is_not_taken_for_the_plate():
    state = {"job": 1, "plate": PLATE}
    sc = scene_with(state, cx=0, cy=0, angle=0)
    h = np.array(calibrate(sc, state)["h"])
    assert V.find_plates(sc.render(), h, (70.0, 20.0), FIELD) == []
    with pytest.raises(V.VisionError) as e:
        V.pick_plate([], (0, 0))
    assert e.value.code == "no_plate"


def test_upright_plate_angle_is_about_its_own_x_axis():
    # A plate taller than wide in the layout: its long side stands, its own x axis lies.
    state = {"job": 1, "plate": (20.0, 50.0)}
    sc = Scene(lambda: state, field=FIELD, seed=1)
    sc.place_plate(20.0, 50.0, cx=3, cy=2, angle=5)
    h = np.array(calibrate(sc, state)["h"])
    p = V.find_plates(sc.render(), h, (20.0, 50.0), FIELD)[0]
    assert abs(p["angle"] - 5) < 0.6 and abs(p["w"] - 20) < 1.5 and abs(p["h"] - 50) < 1.5


def test_correction_converges_onto_the_plate():
    state = {"job": 1, "plate": PLATE}
    sc = scene_with(state, cx=8, cy=-5, angle=7)
    h = np.array(calibrate(sc, state)["h"])
    off = sc.render()
    plates = V.find_plates(off, h, PLATE, FIELD)
    align = {"dx": 0.0, "dy": 0.0, "angle": 0.0}
    for _ in range(3):
        state.update(red=True, frames=[frame_corners(BOX, align)])
        o = V.find_outline([sc.render(), sc.render()], off, h)
        c = V.correction(o, V.pick_plate(plates, (o["cx"], o["cy"])), align["angle"])
        align = {k: align[k] + c[k] for k in align}
    assert c["off"]["mm"] < 0.15 and c["off"]["deg"] < 0.2
    assert math.hypot(align["dx"] - 8, align["dy"] + 5) < 0.5 and abs(align["angle"] - 7) < 0.6


def test_a_taught_target_is_reproduced_on_a_part_lying_elsewhere():
    outline = {"cx": 3.0, "cy": 4.0, "angle": 0.0}
    plate = {"cx": 0.0, "cy": 0.0, "angle": 0.0}
    target = V.placement(outline, plate, 0.0)
    assert (round(target["ox"], 6), round(target["oy"], 6), round(target["angle"], 6)) == (3.0, 4.0, 0.0)
    # The next part lies at (10, 0), turned by 90 degrees: the frame belongs 3 along and 4 across its axes.
    c = V.correction({"cx": 0.0, "cy": 0.0, "angle": 0.0}, {"cx": 10.0, "cy": 0.0, "angle": 90.0}, 0.0,
                     {"ox": 3.0, "oy": 4.0, "angle": 0.0})
    # The plate's direction is read as the one nearest the outline's: 90 could be -90 for a rectangle.
    assert abs(abs(c["angle"]) - 90.0) < 1e-6
    x, y = V.rotate(3.0, 4.0, c["plate_angle"])
    assert abs(c["dx"] - (10.0 + x)) < 1e-6 and abs(c["dy"] - y) < 1e-6


def test_a_target_near_a_quarter_turn_is_not_taken_for_a_half_turn_off():
    """Taught at 89 degrees to the plate, now seen at 91 (noise): 2 degrees off, not 178. A rectangle
    looks the same every 180 degrees, a square every 90, so the offset turns with it."""
    target = {"ox": 3.0, "oy": 4.0, "angle": 89.0}
    for plate_angle, square, period in ((0.0, False, 180.0), (0.0, True, 90.0), (30.0, False, 180.0)):
        plate = {"cx": 10.0, "cy": 0.0, "angle": plate_angle, "square": square}
        for seen in (88.0, 90.5, 91.0):
            outline = {"cx": 0.0, "cy": 0.0, "angle": plate_angle + seen}
            c = V.correction(outline, plate, plate_angle + seen, target)
            assert abs(c["angle"] - (89.0 - seen)) < 1e-6, (plate_angle, square, seen, c["angle"])
            assert c["off"]["deg"] <= period / 2
            # The frame belongs 3 along and 4 across the plate's axes, as the angle reads them.
            x, y = V.rotate(3.0, 4.0, c["plate_angle"])
            assert abs(c["dx"] - (10.0 + x)) < 1e-6 and abs(c["dy"] - y) < 1e-6
            assert abs(((c["plate_angle"] - plate_angle) / period) - round((c["plate_angle"] - plate_angle) / period)) < 1e-9


def test_angles_of_rectangles():
    assert V.norm180(190) == 10 and V.norm180(-90) == 90 and V.norm180(90) == 90
    assert V.nearest_turn(85, 0, 90) == -5 and V.nearest_turn(-170, 5, 180) == 10
    # A frame taller than wide: its long side is not its x axis; the commanded angle says which.
    assert V.outline_angle({"angle": 88.0}, 0.0) == pytest.approx(-2.0)


def empty_and_ref(sc, shape):
    """The empty field, and the outline of SHAPE lying straight in the middle."""
    sc.place_part(shape, 0, 0, 0)
    sc.part_in = False
    empty = sc.render()
    sc.part_in = True
    h = np.linalg.inv(camera_matrix(sc.size, FIELD))
    return empty, h, V.part_outline(sc.render(), empty, h, FIELD)


@pytest.mark.parametrize("make", [shape_vessel, shape_flange])
def test_a_part_of_any_shape_is_found_by_its_outline(make):
    sc = Scene(lambda: {"job": 1}, field=FIELD, seed=1)
    empty, h, ref = empty_and_ref(sc, make())
    assert ref["area_mm2"] > 400 and not ref["clipped"] and len(ref["points"]) <= V.PART_MAX_POINTS
    for cx, cy, ang in ((6, -4, 12), (-8, 5, -25), (3, 3, 170)):
        sc.place_part(make(), cx, cy, ang)
        r = V.lay_over(ref, V.part_outline(sc.render(), empty, h, FIELD))
        # A taught point p is now at turn(p, angle) + t: the part's own origin went to (cx, cy).
        assert abs(r["angle"] - ang) < 0.6 and math.hypot(r["tx"] - cx, r["ty"] - cy) < 0.4
        assert r["rms_mm"] < 0.4 and not r["turn_unsure"]


def test_a_pipe_looks_the_same_turned_round_and_a_ring_at_any_angle():
    sc = Scene(lambda: {"job": 1}, field=FIELD, seed=1)
    empty, h, ref = empty_and_ref(sc, shape_pipe())
    sc.place_part(shape_pipe(), 3, 3, 170)
    r = V.lay_over(ref, V.part_outline(sc.render(), empty, h, FIELD))
    assert abs(r["angle"] + 10) < 0.6 and r["turn_unsure"]          # the turn nearest to how it was taught
    assert math.hypot(r["tx"] - 3, r["ty"] - 3) < 0.4
    empty, h, ref = empty_and_ref(sc, shape_ring())
    sc.place_part(shape_ring(), -8, 5, 40)
    r = V.lay_over(ref, V.part_outline(sc.render(), empty, h, FIELD))
    assert abs(r["angle"]) < 1.0 and r["turn_unsure"]               # a ring gives the place, not the angle
    assert math.hypot(r["tx"] + 8, r["ty"] - 5) < 0.4


def test_part_outline_says_when_there_is_no_part_or_the_light_changed():
    sc = Scene(lambda: {"job": 1}, field=FIELD, seed=1)
    empty, h, _ref = empty_and_ref(sc, shape_vessel())
    sc.part_in = False
    with pytest.raises(V.VisionError) as e:
        V.part_outline(sc.render(), empty, h, FIELD)
    assert e.value.code == "no_part"
    with pytest.raises(V.VisionError) as e:
        V.part_outline(np.full_like(empty, 250), empty, h, FIELD)
    assert e.value.code == "light_changed"
    with pytest.raises(V.VisionError) as e:
        V.part_outline(empty[:100], empty, h, FIELD)
    assert e.value.code == "size"


def focus_scene():
    sc = scene_with({"job": 1, "plate": PLATE}, cx=0, cy=0, angle=0)
    at_focus = V.find_red_dots(sc.render())
    sc.height_mm = 5.0
    cal = V.fit_focus(at_focus, V.find_red_dots(sc.render()), 5.0)
    return sc, cal


def test_the_two_focus_dots_give_the_height_and_its_direction():
    sc, cal = focus_scene()
    assert cal["split_px_per_mm"] == pytest.approx(math.hypot(12, 1), abs=0.1)   # as the scene moves them
    for mm in (-6, -2.4, -0.5, 0, 0.2, 1.0, 1.5, 3.3, 8):
        sc.height_mm = mm
        f = V.focus_height(V.find_red_dots(sc.render()), cal)
        assert f["mm"] == pytest.approx(mm, abs=0.1) and f["sure"], (mm, f)
        assert f["dots"] == (2 if abs(mm) >= 1.5 else 1)   # near focus they run into one


def test_focus_dots_are_found_finer_than_a_pixel_and_a_red_part_is_no_dot():
    sc, _cal = focus_scene()
    sc.height_mm = 4.0
    dots = sorted(V.find_red_dots(sc.render()), key=lambda d: d["x"])
    truth = sorted(sc.dots_px())
    assert len(dots) == 2 and all(math.hypot(d["x"] - t[0], d["y"] - t[1]) < 0.3 for d, t in zip(dots, truth))
    img = np.full((300, 400, 3), 40, np.uint8)
    img[50:250, 50:350] = (40, 40, 230)     # a red part fills the picture: not a pointer
    assert V.find_red_dots(img) == []


def test_focus_from_dots_that_do_not_fit_the_calibration_gives_the_amount_only():
    sc, cal = focus_scene()
    sc.height_mm = 3.0
    dots = [{"x": d["x"] + 60, "y": d["y"] + 40} for d in V.find_red_dots(sc.render())]   # the camera was knocked
    f = V.focus_height(dots, cal)
    assert f["mm"] == pytest.approx(3.0, abs=0.1) and not f["sure"]
    with pytest.raises(V.VisionError):
        V.focus_height([], cal)
    # A gauge too thin to part the dots is no calibration.
    one = [{"x": 10.0, "y": 10.0}]
    with pytest.raises(V.VisionError) as e:
        V.fit_focus(one, one, 5.0)
    assert e.value.code == "dots_touch"


# ------------------------------------------------------------------------------ capture service

class FlakySource:
    """Fails to open the first time; then gives numbered pictures."""
    opens = 0

    def __init__(self):
        self.n = 0
        self.closed = False

    def open(self):
        FlakySource.opens += 1
        if FlakySource.opens == 1:
            raise CameraError("camera 0 cannot be opened")

    def read(self):
        time.sleep(0.01)
        self.n += 1
        return np.full((48, 64, 3), self.n % 250, np.uint8)

    def close(self):
        self.closed = True


def test_camera_off_and_unknown_sources():
    cam = Camera(source="off")
    assert not cam.enabled and "camera.source" in cam.problem
    with pytest.raises(CameraError):
        cam.frame()
    with pytest.raises(ValueError):
        Camera(source="webcam")
    with pytest.raises(ValueError):
        Camera(source="usb", rotate=45)
    assert not Camera(source="mock").enabled   # the drawn camera needs a scene (the demo has one)


def test_camera_gives_fresh_pictures_recovers_and_closes_when_nobody_looks(monkeypatch):
    import laserportal.backend.camera as C

    monkeypatch.setattr(C, "RETRY_S", 0.05)
    monkeypatch.setattr(C, "IDLE_CLOSE_S", 0.3)
    FlakySource.opens = 0
    made = []

    def make():
        made.append(FlakySource())
        return made[-1]

    cam = Camera(source="usb", make_source=make)
    try:
        seq, f = cam.frame(timeout=3)          # the first open fails, the second gives pictures
        assert f.shape == (48, 64, 3) and FlakySource.opens == 2
        frames = cam.fresh(3, skip=1, timeout=3)
        vals = [int(x[0, 0, 0]) for x in frames]
        assert vals == sorted(vals) and len(set(vals)) == 3 and vals[0] > int(f[0, 0, 0])
        s1, j1 = cam.jpeg(timeout=3)
        assert j1[:2] == b"\xff\xd8" and mjpeg_part(j1).startswith(b"--frame\r\nContent-Type: image/jpeg")
        st = cam.status()
        assert st["running"] and st["size"] == [64, 48] and st["error"] is None
        # A live view keeps it open past the idle time; without one it closes.
        cam.viewer(True)
        time.sleep(0.6)
        assert cam.status()["running"]
        cam.viewer(False)
        end = time.time() + 5
        while cam.status()["running"] and time.time() < end:
            time.sleep(0.05)
        assert not cam.status()["running"] and made[-1].closed
        # And opens again when asked.
        cam.frame(timeout=3)
        assert cam.status()["running"]
    finally:
        cam.close()
    assert not cam.status()["running"]


def test_camera_turns_and_mirrors_the_picture():
    class One:
        def open(self): pass
        def close(self): pass

        def read(self):
            time.sleep(0.01)
            img = np.zeros((40, 60, 3), np.uint8)
            img[0, 0] = 255      # top left
            return img

    cam = Camera(source="usb", make_source=One, rotate=90)
    try:
        _s, f = cam.frame(timeout=3)
        assert f.shape == (60, 40, 3) and f[0, 39, 0] == 255   # clockwise: top left goes top right
    finally:
        cam.close()
    cam = Camera(source="usb", make_source=One, mirror=True)
    try:
        _s, f = cam.frame(timeout=3)
        assert f[0, 59, 0] == 255
    finally:
        cam.close()


# ------------------------------------------------------------------------------ station flow

KEY = "k"
EZD = json.dumps({"objects": [{"name": "TAG", "text": "FT-000", "box": [-20, 1, 20, 7], "pen": 1},
                              {"name": "RATING", "text": "DN50", "box": [-20, -7, 20, -2], "pen": 1}]}).encode()


class SteadyClient(TestClient):
    """Asks the camera for something only once it has seen what the test changed in the drawn scene: the
    picture it holds and the one being drawn are from before (no operator is that quick)."""
    cam = None

    def request(self, method, url, *a, **kw):
        if self.cam is not None and method == "POST" and "/api/camera/" in str(url) and self.cam.status()["running"]:
            try:
                self.cam.fresh(1, skip=1, timeout=2.0)
            except CameraError:   # a test of a camera that gives no pictures
                pass
        return super().request(method, url, *a, **kw)


def make_env(tmp_path, mount):
    tmp_path = tmp_path / mount
    tmp_path.mkdir()
    tdir = tmp_path / "templates"
    tdir.mkdir()
    driver = MockDriver(mark_seconds=0.2, red_light_seconds=0.02)
    ctl = Controller(driver, str(tdir), door_input_bit=0, input_poll_seconds=0, call_timeout=5)
    db = Database(str(tmp_path / "portal.sqlite"))
    auth = Auth(db, 12)
    source = LocalSource(db)
    portal = Portal(db, AgentClient(api_key=KEY, http=TestClient(create_agent_app(ctl, KEY))), source, str(tdir),
                    field_width_mm=FIELD[0], field_height_mm=FIELD[1])
    auth.create_user("admin", "admin-pass", "admin")
    auth.create_user("op", "operator-pass", "operator")
    ctl.connect()
    admin = {"username": "admin"}
    t = portal.upload_template("tag", EZD, admin)
    portal.update_fields(t["id"], [{"object_name": "TAG", "source_column": "tag", "max_length": 16},
                                   {"object_name": "RATING", "source_column": "=DN{dn}", "max_length": 16}])
    portal.update_layout(t["id"], {"plate_width_mm": PLATE[0], "plate_height_mm": PLATE[1]})
    portal.activate_template(t["id"])
    portal.assign_part_type("TAG", "tag")
    for i in (1, 2, 3):
        source.upsert("V1", "%d0" % i, "TAG", {"tag": "FT-%d" % i, "dn": "50"}, "test")

    def state():
        st = ctl.status()
        job = st.get("job")
        box = (st.get("preview") or {}).get("box") if st["state"] == "Preview" else None   # the red light of a box
        if not job:
            return {"job": None, "red": bool(box), "frames": [frame_corners(box, {})] if box else []}
        return {"job": job["job_id"], "red": st["state"] == "Preview", "marking": st["state"] == "Marking" and bool(st.get("current_attempt")),   # a test burn marks no job
                "frames": [frame_corners(box, {})] if box else
                [frame_corners(BOX, shown_align(st), (sl["dx"], sl["dy"])) for sl in job["slots"]],
                "plate": PLATE}

    driver.cross_seconds = 0.005
    scene = Scene(state, field=FIELD, seed=5, mount=mount, burns=lambda: driver.burns)
    cam = Camera(source="mock", fps=60, scene=scene)
    # Angle tolerance 0.3 degrees, not the station's 0.2: in this simulated 960 x 720 picture of a
    # 120 x 80 mm field, 0.2 degrees moves the ends of the 40 mm frame by about one pixel. The
    # measured angle then jitters by up to about 0.25 degrees from one step to the next (more
    # pictures do not help), so auto-align at 0.2 sometimes used up its steps and failed on CI.
    station = CameraStation(portal, cam, settle_s=0.08, frames=3, tol_deg=0.3, mount=mount, hands_wait_s=0,
                            picture_dir=str(tmp_path / "camera-pictures"))
    app = create_app(portal, auth, ["testclient"], camera=station)
    client = SteadyClient(app)
    client.cam = cam
    office = TestClient(create_app(portal, auth, [], camera=station))
    env = {"ctl": ctl, "portal": portal, "scene": scene, "cam": cam, "station": station, "client": client,
           "office": office, "template": t, "db": db}
    SCENES[id(client)] = SCENES[id(office)] = scene

    def close():
        cam.close()
        portal.stop_background()
        ctl.shutdown()
    return env, close


@pytest.fixture
def env(tmp_path):
    """A camera on the laser head (as designed first): its picture moves with the column."""
    e, close = make_env(tmp_path, "head")
    yield e
    close()


@pytest.fixture
def fixed_env(tmp_path):
    """A camera fixed to the housing (the default since 0.8.16)."""
    e, close = make_env(tmp_path, "housing")
    yield e
    close()


SCENES = {}   # id(test client) -> its drawn compartment


def calibrated(client, **size):
    """Calibrate (the laser burns the target on what lies in the field), then the operator takes the
    part with the crosses out and puts the next one in: a part like it, in the same place."""
    r = client.post("/api/camera/calibrate", json=size or None)
    assert r.status_code == 200, r.text
    SCENES[id(client)].take_target_out()
    return r


def login(client, user="admin", pw="admin-pass"):
    assert client.post("/api/login", json={"username": user, "password": pw}).status_code == 200
    return client


def load_first(env, client):
    r = client.post("/api/jobs/from-source", json={"ref": "V1/10"})
    assert r.status_code == 200, r.text
    job = r.json()
    assert client.post("/api/jobs/%d/load" % job["id"]).status_code == 200
    return job


def test_calibrate_then_auto_align_puts_the_frame_on_the_part(env):
    c = login(env["client"])
    env["scene"].place_plate(PLATE[0], PLATE[1], cx=9, cy=-6, angle=8)
    job = load_first(env, c)

    r = c.post("/api/camera/measure")
    assert r.status_code == 409 and "not calibrated" in r.json()["error"]

    r = c.post("/api/camera/calibrate")
    assert r.status_code == 200, r.text
    cal = r.json()["calibration"]
    assert cal["points_used"] == 21 and cal["rms_mm"] < 0.2 and cal["by"] == "admin" and cal["burnt"]["width"] == 72
    assert r.json()["calibration_fits"] is True
    st = env["ctl"].status()
    assert st["state"] == "Loaded" and st["job"]["align"]["dx"] == 0 and st["job"]["align"]["dy"] == 0  # as before

    r = c.post("/api/camera/measure")
    assert r.status_code == 200, r.text
    m = r.json()
    assert math.hypot(m["plate"]["cx"] - 9, m["plate"]["cy"] + 6) < 0.6 and abs(m["plate"]["angle"] - 8) < 0.7
    assert not m["ok"] and m["off"]["mm"] > 8 and len(m["px"]["plate"]) == 4 and len(m["px"]["target"]) == 4
    assert env["ctl"].status()["state"] == "Loaded"   # measuring leaves the red light as it was: off

    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200, r.text
    m = r.json()
    assert m["converged"] and m["ok"] and 1 <= m["steps"] <= 4
    a = env["ctl"].status()["job"]["align"]
    assert math.hypot(a["dx"] - 9, a["dy"] + 6) < 0.6 and abs(a["angle"] - 8) < 0.7
    assert env["ctl"].status()["state"] == "Preview"   # the red light stays on: the operator sees the result
    assert c.get("/api/camera").json()["last"]["job_id"] == str(job["id"])

    # In the change log: who calibrated, without the matrix.
    rows = c.get("/api/changes").json()
    rows = rows["rows"] if isinstance(rows, dict) else rows
    cam_rows = [x for x in rows if x["area"] == "camera"]
    assert cam_rows and "rms" in (cam_rows[0]["note"] or "") and '"h"' not in (cam_rows[0]["new_value"] or "")


def test_teach_keeps_where_the_operator_put_the_frame(env):
    c = login(env["client"])
    env["scene"].place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    load_first(env, c)
    assert calibrated(c)
    # By hand: the frame 4 mm to the right of the plate's middle, 2 mm up.
    assert c.post("/api/align", json={"dx": 4.0, "dy": 2.0, "angle": 0.0}).status_code == 200
    r = c.post("/api/camera/teach")
    assert r.status_code == 200, r.text
    tg = r.json()["target"]
    assert abs(tg["ox"] - 4) < 0.5 and abs(tg["oy"] - 2) < 0.5 and abs(tg["angle"]) < 0.6

    # The next part lies elsewhere: the frame goes to the same place on it.
    env["scene"].place_plate(PLATE[0], PLATE[1], cx=-10, cy=5, angle=-6)
    assert c.post("/api/align", json={"dx": 0.0, "dy": 0.0, "angle": 0.0}).status_code == 200
    m = c.post("/api/camera/auto-align").json()
    assert m["converged"] and m["taught"]
    a = env["ctl"].status()["job"]["align"]
    wx, wy = V.rotate(4, 2, -6)
    assert math.hypot(a["dx"] - (-10 + wx), a["dy"] - (5 + wy)) < 0.7 and abs(a["angle"] + 6) < 0.8

    assert c.delete("/api/camera/target", params={"template": "tag"}).status_code == 200
    assert env["station"].target("tag") is None


def test_camera_refusals(env, monkeypatch):
    c = login(env["client"])
    burns = env["ctl"].driver.burns
    # The target must fit on a part and in the field; nothing is burnt then.
    for w, h in ((15, 40), (40, 15), (130, 40), (40, 90)):
        r = c.post("/api/camera/calibrate", json={"width_mm": w, "height_mm": h})
        assert r.status_code == 422, (w, h, r.text)
    # The door open: the laser refuses to burn.
    env["ctl"].driver.inputs = 1 << 0
    r = c.post("/api/camera/calibrate")
    assert r.status_code == 409 and "door" in r.json()["error"]
    env["ctl"].driver.inputs = 0
    assert burns == [] and env["station"].calibration() is None
    # No job is needed, and the size is the operator's: the next calibration offers it again.
    assert env["ctl"].status()["state"] == "Idle"
    r = calibrated(c, width_mm=40, height_mm=30)
    assert r.json()["target_size"] == [40, 30] and r.json()["calibration"]["burnt"]["width"] == 40
    assert len(burns) == 1 and len(burns[0][1]) == 3 * 3 + 1
    assert env["ctl"].status()["state"] == "Idle"
    env["scene"].place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    load_first(env, c)
    assert calibrated(c)
    # A part too far off for the alignment: nothing is moved.
    env["scene"].place_plate(PLATE[0], PLATE[1], cx=20, cy=-12, angle=5)
    monkeypatch.setattr("laserportal.backend.camera_station.MOVE_LIMIT_MM", 15.0)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 409 and "too far off" in r.json()["error"]
    a = env["ctl"].status()["job"]["align"]
    assert a["dx"] == 0 and a["dy"] == 0 and a["angle"] == 0
    # No part at all.
    with env["scene"]._lock:
        env["scene"].plate = None
    env["scene"].state = lambda: {"job": "x", "frames": []}
    r = c.post("/api/camera/measure")
    assert r.status_code == 409 and "no part" in r.json()["error"]


def test_who_may_do_what_with_the_camera(env):
    off = login(env["office"])
    assert off.get("/api/camera").json()["is_station"] is False
    assert off.get("/api/camera/snapshot.jpg").status_code == 200       # office PCs may look
    for path in ("/api/camera/calibrate", "/api/camera/measure", "/api/camera/auto-align", "/api/camera/teach"):
        assert off.post(path).status_code == 403                        # ... but only the station moves the layout
    op = login(env["client"], "op", "operator-pass")
    assert op.post("/api/camera/calibrate").status_code == 403          # calibrating is for admins
    anon = TestClient(env["client"].app)
    assert anon.get("/api/camera/snapshot.jpg").status_code == 401
    assert anon.get("/api/camera/stream").status_code == 401


def test_snapshot_is_a_jpeg_and_a_portal_without_camera_says_so(env):
    c = login(env["client"])
    r = c.get("/api/camera/snapshot.jpg")
    assert r.status_code == 200 and r.content[:2] == b"\xff\xd8" and r.headers["content-type"] == "image/jpeg"
    img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
    assert img.shape[:2] == (720, 960)
    bare = login(TestClient(create_app(env["portal"], Auth(env["db"], 12), ["testclient"])))
    st = bare.get("/api/camera").json()
    assert st["camera"]["enabled"] is False and st["calibration"] is None
    assert bare.get("/api/camera/snapshot.jpg").status_code == 503
    assert bare.post("/api/camera/auto-align").status_code == 503
    # ... and none of the camera's functions exist: the portal is as it was without one.
    assert bare.get("/api/camera/focus").status_code == 503 and bare.post("/api/camera/empty").status_code == 503
    assert bare.get("/api/camera/teaching").json()["target"] is None


def test_live_view_stream_sends_pictures_and_counts_its_viewer(env):
    """The stream's generator, driven directly (a test client would wait for its end)."""
    import anyio

    login(env["client"])
    app = env["client"].app
    route = next(r for r in app.routes if getattr(r, "path", "") == "/api/camera/stream")

    class Req:
        async def is_disconnected(self):
            return False

    async def go():
        resp = await route.endpoint(Req(), {"username": "admin"})
        assert resp.media_type.startswith("multipart/x-mixed-replace")
        parts = []
        it = resp.body_iterator
        async for chunk in it:
            parts.append(chunk)
            assert env["cam"].status()["viewers"] == 1
            if len(parts) == 3:
                break
        await it.aclose()
        return parts

    parts = anyio.run(go)
    assert all(p.startswith(b"--frame\r\n") and b"\xff\xd8" in p for p in parts)
    assert env["cam"].status()["viewers"] == 0


def test_several_plates_in_one_run_are_refused_for_now(env):
    c = login(env["client"])
    r = c.post("/api/batches", json={"refs": ["V1/10", "V1/20"], "template_id": env["template"]["id"]})
    assert r.status_code == 200, r.text
    body = r.json()
    bid = body["batches"][0]
    assert c.post("/api/batches/%d/load" % bid).status_code == 200
    r = c.post("/api/camera/measure")
    assert r.status_code == 409 and "one plate per run" in r.json()["error"]


# ------------------------------------------------------------------------------ parts of any shape

def test_a_part_taught_by_example_is_found_by_its_outline(env):
    c = login(env["client"])
    sc = env["scene"]
    sc.place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    load_first(env, c)
    assert calibrated(c)
    assert c.get("/api/camera/teaching").json() == {"template": "tag", "target": None, "empty": None, "plate": list(PLATE),
                                                    "mount": "head", "part_type": "TAG", "part": None, "templates": ["tag"],
                                                    "linked": False, "place_missing": False}

    # A condensate pot instead of a plate: the plate finder does not know it.
    sc.place_part(shape_vessel(), cx=2, cy=1, angle=0)
    assert c.post("/api/camera/measure").status_code == 409
    r = c.post("/api/camera/teach", json={"shape": True})
    assert r.status_code == 409 and "empty field" in r.json()["error"]

    # Step 1: the field without the part. Step 2: the part, the frame put on its neck by hand.
    sc.part_in = False
    r = c.post("/api/camera/empty")
    assert r.status_code == 200, r.text
    assert r.json()["empty"]["by"] == "admin" and r.json()["empty"]["size"] == [960, 720]
    assert c.get("/api/camera/empty.jpg", params={"template": "tag"}).content[:2] == b"\xff\xd8"
    sc.part_in = True
    assert c.post("/api/align", json={"dx": 5.0, "dy": 1.0, "angle": 0.0}).status_code == 200
    r = c.post("/api/camera/teach", json={"shape": True})
    assert r.status_code == 200, r.text
    tg = r.json()["target"]
    assert tg["kind"] == "shape" and tg["points"] > 50 and "ref" not in tg and abs(tg["f"][0] - 5) < 0.5
    assert c.get("/api/camera/teaching").json()["target"]["kind"] == "shape"

    # The next pot lies elsewhere and turned: the frame goes to the same place on it.
    sc.place_part(shape_vessel(), cx=-7, cy=6, angle=14)
    assert c.post("/api/align", json={"dx": 0.0, "dy": 0.0, "angle": 0.0}).status_code == 200
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200, r.text
    m = r.json()
    assert m["converged"] and m["mode"] == "shape" and m["taught"] and not m["plate"]["turn_unsure"]
    assert len(m["px"]["plate"]) > 20
    # Where the frame was on the taught part (5, 1 with the part at 2, 1), carried along with the part.
    wx, wy = V.rotate(5 - 2, 1 - 1, 14)
    a = env["ctl"].status()["job"]["align"]
    assert math.hypot(a["dx"] - (-7 + wx), a["dy"] - (6 + wy)) < 0.8 and abs(a["angle"] - 14) < 0.9

    # Another part altogether is not taken for it.
    sc.place_part(shape_ring(), cx=0, cy=0, angle=0)
    r = c.post("/api/camera/measure")
    assert r.status_code == 409 and "does not look like the part taught" in r.json()["error"]

    # "Keep this position" again keeps teaching by outline; the change log holds no outline or picture.
    sc.place_part(shape_vessel(), cx=0, cy=0, angle=0)
    assert c.post("/api/camera/teach").json()["target"]["kind"] == "shape"
    rows = c.get("/api/changes").json()
    rows = rows["rows"] if isinstance(rows, dict) else rows
    assert not any("jpg" in (x["new_value"] or "") or '"ref"' in (x["new_value"] or "") for x in rows if x["area"] == "camera")

    # Forgetting it: the template is a plate of its size again.
    r = c.delete("/api/camera/target", params={"template": "tag"})
    assert r.status_code == 200 and r.json()["target"] is None and r.json()["empty"] is None
    sc.place_plate(PLATE[0], PLATE[1], cx=3, cy=2, angle=4)
    assert c.post("/api/camera/measure").json()["mode"] == "plate"


# ------------------------------------------------------------------------------ focus check

def test_focus_check_is_taught_with_a_gauge_and_tells_how_far_off(env):
    c = login(env["client"])
    sc = env["scene"]
    sc.place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    sc.height_mm = 3.0

    f = c.get("/api/camera/focus").json()
    assert f["problem"] == "not_calibrated" and len(f["dots"]) == 2 and f["apart_px"] > 20 and f["mm"] is None

    # Teaching wants the dots together first.
    r = c.post("/api/camera/focus/teach", json={"step": "focus"})
    assert r.status_code == 409 and "far apart" in r.json()["error"]
    r = c.post("/api/camera/focus/teach", json={"step": "gauge", "gauge_mm": 5})
    assert r.status_code == 409 and "step 1" in r.json()["error"]
    sc.height_mm = 0.0
    r = c.post("/api/camera/focus/teach", json={"step": "focus"})
    assert r.status_code == 200 and r.json()["problem"] == "half_calibrated"
    r = c.post("/api/camera/focus/teach", json={"step": "gauge", "gauge_mm": 5})
    assert r.status_code == 409 and "thicker gauge" in r.json()["error"]     # nothing was laid on
    sc.gauge_mm = 5.0
    r = c.post("/api/camera/focus/teach", json={"step": "gauge", "gauge_mm": 5})
    assert r.status_code == 200, r.text
    f = r.json()
    assert f["problem"] is None and f["mm"] == pytest.approx(5.0, abs=0.1) and f["move"] == "up" and not f["ok"]
    sc.gauge_mm = 0.0
    st = c.get("/api/camera").json()
    assert st["focus"]["ready"] and st["focus"]["gauge_mm"] == 5 and st["tolerance"]["focus_mm"] == 0.5

    # The operator moves the column and reads the number.
    for mm, move, ok in ((2.4, "up", False), (-1.8, "down", False), (0.3, None, True), (0.0, None, True)):
        sc.height_mm = mm
        f = c.get("/api/camera/focus").json()
        assert f["mm"] == pytest.approx(mm, abs=0.1) and f["move"] == move and f["ok"] is ok and f["sure"], (mm, f)

    # With the red light on its frame would be taken for dots: the check says so and reads nothing.
    load_first(env, c)
    assert c.post("/api/preview/start", json={}).status_code == 200
    f = c.get("/api/camera/focus").json()
    assert f["problem"] == "red_light" and f["mm"] is None
    assert env["ctl"].status()["state"] == "Preview"          # ... and switches nothing
    assert c.post("/api/preview/stop").status_code == 200

    # No pointers in the picture.
    sc.focus_lights = False
    assert c.get("/api/camera/focus").json()["problem"] == "no_dots"
    sc.focus_lights = True

    # The focus check never touches the alignment, and the alignment never the focus.
    a = env["ctl"].status()["job"]["align"]
    assert a["dx"] == 0 and a["dy"] == 0 and a["angle"] == 0

    assert c.delete("/api/camera/focus").json()["problem"] == "not_calibrated"


def test_alignment_works_with_the_focus_dots_apart_on_the_part(env):
    c = login(env["client"])
    env["scene"].place_plate(PLATE[0], PLATE[1], cx=6, cy=-4, angle=-5)
    env["scene"].height_mm = 2.0
    load_first(env, c)
    assert calibrated(c)
    m = c.post("/api/camera/auto-align").json()
    assert m["converged"]
    a = env["ctl"].status()["job"]["align"]
    assert math.hypot(a["dx"] - 6, a["dy"] + 4) < 0.6 and abs(a["angle"] + 5) < 0.7


def test_who_may_teach_focus_and_parts_and_the_demo_controls(env):
    off = login(env["office"])
    assert off.get("/api/camera/focus").status_code == 200                 # reading is for everyone signed in
    for path, body in (("/api/camera/focus/teach", {"step": "focus"}), ("/api/camera/empty", None),
                       ("/api/camera/mock", {"action": "up"})):
        assert off.post(path, json=body).status_code == 403
    assert off.delete("/api/camera/focus").status_code == 403
    op = login(env["client"], "op", "operator-pass")
    assert op.post("/api/camera/focus/teach", json={"step": "focus"}).status_code == 403   # admins teach the focus
    # The drawn camera's hand: part out and in, column, gauge, another kind of part.
    assert c_json(op.post("/api/camera/mock", json={"action": "part_out"}))["part_in"] is False
    assert c_json(op.post("/api/camera/mock", json={"action": "part_in"}))["part_in"] is True
    assert c_json(op.post("/api/camera/mock", json={"action": "down"}))["height_mm"] == 0.5
    assert c_json(op.post("/api/camera/mock", json={"action": "up"}))["height_mm"] == 0.0
    assert c_json(op.post("/api/camera/mock", json={"action": "gauge"}))["gauge"] is True
    assert c_json(op.post("/api/camera/mock", json={"action": "next_shape"}))["shape"] == "pipe"
    assert op.post("/api/camera/mock", json={"action": "fly"}).status_code == 400
    assert op.get("/api/camera").json()["mock"]["shape"] == "pipe"


def c_json(r):
    assert r.status_code == 200, r.text
    return r.json()


def test_aligning_out_of_focus_says_so_but_still_aligns(env):
    c = login(env["client"])
    sc = env["scene"]
    sc.place_plate(PLATE[0], PLATE[1], cx=6, cy=-4, angle=-5)
    load_first(env, c)
    assert calibrated(c)
    # Focus not taught: the alignment has nothing to say about it.
    assert c.post("/api/camera/measure").json()["focus"] is None

    assert c.post("/api/camera/focus/teach", json={"step": "focus"}).status_code == 200
    sc.gauge_mm = 5.0
    assert c.post("/api/camera/focus/teach", json={"step": "gauge", "gauge_mm": 5}).status_code == 200
    sc.gauge_mm = 0.0
    m = c.post("/api/camera/measure").json()
    assert m["focus"]["ok"] and abs(m["focus"]["mm"]) < 0.1

    # The head stands 2.4 mm too low: the note says which way; the layout is put on the part all the same.
    sc.height_mm = 2.4
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200, r.text
    m = r.json()
    assert m["converged"] and m["focus"]["ok"] is False and m["focus"]["move"] == "up"
    assert m["focus"]["mm"] == pytest.approx(2.4, abs=0.1) and m["focus"]["tolerance_mm"] == 0.5
    a = env["ctl"].status()["job"]["align"]
    assert math.hypot(a["dx"] - 6, a["dy"] + 4) < 0.6 and abs(a["angle"] + 5) < 0.7
    assert c.get("/api/camera").json()["last"]["focus"]["move"] == "up"

    # A part that is not found while out of focus: the refusal names the focus as a likely reason.
    sc.part_in = False
    r = c.post("/api/camera/measure")
    assert r.status_code == 409 and "no part" in r.json()["error"] and "(focus: 2.4 mm off, set the focus first)" in r.json()["error"]
    sc.height_mm = 0.0
    r = c.post("/api/camera/measure")
    assert r.status_code == 409 and "focus" not in r.json()["error"]


# ------------------------------------------------------------------------------ a camera fixed to the housing

def housing_scene(state):
    sc = Scene(lambda: state, field=FIELD, seed=1, mount="housing")
    sc.place_plate(PLATE[0], PLATE[1], cx=8, cy=-5, angle=7)
    return sc


def test_a_moved_camera_is_noticed_and_a_moved_part_or_the_red_light_is_not():
    state = {"job": 1, "plate": PLATE, "red": False, "frames": []}
    sc = housing_scene(state)
    ref = sc.render()
    # Another part elsewhere, higher, with the red light on it: the camera has not moved.
    sc.place_plate(PLATE[0], PLATE[1], cx=-12, cy=7, angle=-6)
    sc.part_z = 30.0
    state.update(red=True, frames=[frame_corners(BOX, {"dx": -12, "dy": 7})])
    s = V.picture_shift(ref, sc.render())
    assert s["sure"] and s["px"] < 0.3 and s["patches"] >= 4
    # Knocked by a few pixels: seen, and by how much.
    for bump in ((3.0, -2.0), (-1.0, 0.0), (12.0, 8.0)):
        sc.bump_px = bump
        s = V.picture_shift(ref, sc.render())
        assert s["sure"] and abs(s["dx"] - bump[0]) < 0.2 and abs(s["dy"] - bump[1]) < 0.2, (bump, s)
    # A plain picture (nothing to recognise): no verdict rather than a wrong one.
    plain = np.full_like(ref, 60)
    assert V.picture_shift(plain, plain)["sure"] is False


def test_plates_are_found_against_the_empty_field_at_any_height():
    state = {"job": 1, "plate": PLATE, "red": False, "frames": []}
    sc = housing_scene(state)
    sc.part_in = False
    h = np.array(calibrate(sc, state)["h"])
    # A jig on the table: a light block of the plate's proportions, a little smaller. Part of the empty field.
    corners = sc._px([[-58, -20], [-13, -20], [-13, -38], [-58, -38]]).astype(np.int32)
    cv2.fillPoly(sc._table, [corners], (175, 178, 174), cv2.LINE_AA)
    empty = sc.render()
    sc.part_in = True
    for z in (0.0, 25.0, 60.0):
        sc.part_z = z
        frame = sc.render()
        found = V.find_plates(frame, h, PLATE, FIELD, empty=empty, scale=(1 / 1.5, 1.5))
        assert len(found) == 1, (z, found)
        p = found[0]
        assert p["scale"] == pytest.approx(380.0 / (380.0 - z), rel=0.03) and abs(p["angle"] - 7) < 0.7, (z, p)
    # By contrast alone the jig is taken for a plate too (it has the plate's proportions).
    sc.part_z = 25.0
    by_contrast = V.find_plates(sc.render(), h, PLATE, FIELD, scale=(1 / 1.5, 1.5))
    assert len(by_contrast) == 2
    # ... and a camera on the head (sizes as calibrated) does not take a raised plate for the plate.
    sc.part_z = 60.0
    assert V.find_plates(sc.render(), h, PLATE, FIELD, empty=empty) == []


def test_fixed_camera_aligns_a_part_lying_higher_and_shares_its_empty_field(fixed_env):
    env = fixed_env
    c = login(env["client"])
    sc = env["scene"]
    sc.place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    load_first(env, c)
    sc.part_in = False                       # calibrated on the table
    assert calibrated(c)
    st = c.get("/api/camera").json()
    assert st["mount"] == "housing" and st["position"] is None

    # The empty field, taken once: shared by every template without one of its own.
    r = c.post("/api/camera/empty")
    assert r.status_code == 200 and r.json()["empty"]["shared"] is False and r.json()["mount"] == "housing"

    # A plate 40 mm up (on a block): it looks 12 % larger, and shifted.
    sc.part_in = True
    sc.part_z = 40.0
    sc.place_plate(PLATE[0], PLATE[1], cx=7, cy=-5, angle=6)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200, r.text
    m = r.json()
    assert m["converged"] and m["steps"] <= 3 and m["plate"]["empty"] == "own"
    assert m["scale"] == pytest.approx(380.0 / 340.0, rel=0.03) and m["position"]["moved"] is False
    a = env["ctl"].status()["job"]["align"]
    assert math.hypot(a["dx"] - 7, a["dy"] + 5) < 0.6 and abs(a["angle"] - 6) < 0.7

    # The template's own empty field forgotten: the shared one still serves.
    t = c.delete("/api/camera/target", params={"template": "tag"}).json()
    assert t["empty"]["shared"] is True and t["empty"]["from"] == "tag"
    assert c.post("/api/camera/measure").json()["plate"]["empty"] == "shared"


def test_a_knock_in_the_middle_of_a_measurement_is_looked_at_again(fixed_env, caplog, monkeypatch):
    """The part seen before it, the red light after it: the one would be off from the other by the knock."""
    import logging
    caplog.set_level(logging.INFO, logger="laserportal.camera")
    c, sc, st = login(fixed_env["client"]), fixed_env["scene"], fixed_env["station"]
    sc.place_plate(PLATE[0], PLATE[1], cx=5, cy=3, angle=2)
    load_first(fixed_env, c)
    assert calibrated(c)
    grab, knocks = st._on_frames, [(9.0, -6.0), (2.0, 5.0)]

    def on_frames(*a, **k):
        if knocks:
            sc.bump_px = knocks.pop()
        return grab(*a, **k)

    monkeypatch.setattr(st, "_on_frames", on_frames)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200 and r.json()["converged"], r.text
    a = fixed_env["ctl"].status()["job"]["align"]
    assert math.hypot(a["dx"] - 5, a["dy"] - 3) < 0.6 and not knocks
    assert sum("during the measurement: looking again" in x for x in camera_lines(caplog)) == 2


@pytest.mark.parametrize("bump,turn", [((4.0, 3.0), 0.0), ((-23.0, 14.0), 0.4), ((45.0, -30.0), 2.0)])
def test_a_knocked_camera_is_allowed_for(fixed_env, env, bump, turn):
    """Parts, the door: the camera moves now and then. Nothing has to be calibrated again for it."""
    c = login(fixed_env["client"])
    sc = fixed_env["scene"]
    sc.place_plate(PLATE[0], PLATE[1], cx=5, cy=3, angle=2)
    load_first(fixed_env, c)
    assert calibrated(c)
    r = c.post("/api/camera/check-position")
    assert r.status_code == 200 and r.json()["moved"] is False and r.json()["px"] < 0.5
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    sc.part_in = True

    sc.bump_px, sc.bump_deg = bump, turn
    r = c.post("/api/camera/check-position").json()
    assert r["moved"] is True and r["sure"] and abs(r["dx"] - bump[0]) < 0.6 and abs(r["dy"] - bump[1]) < 0.6, r
    assert abs(r["turn"] + turn) < 0.05   # the picture's y points down
    assert c.get("/api/camera").json()["position"]["moved"] is True
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200, r.text
    assert r.json()["converged"] and r.json()["plate"]["empty"]
    a = fixed_env["ctl"].status()["job"]["align"]
    assert math.hypot(a["dx"] - 5, a["dy"] - 3) < 0.6 and abs(a["angle"] - 2) < 0.7
    assert math.hypot(r.json()["plate"]["cx"] - 5, r.json()["plate"]["cy"] - 3) < 0.6   # the mm follow as well
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200   # taken as it stands now

    # A camera on the head moves with the column: there is nothing to compare with.
    h = login(env["client"])
    env["scene"].place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    load_first(env, h)
    assert calibrated(h)
    env["scene"].bump_px = (4.0, 3.0)
    assert h.post("/api/camera/check-position").status_code == 409
    assert h.post("/api/camera/measure").status_code == 200


@pytest.mark.parametrize("bump,turn,slow,raised", [((45.0, -30.0), 2.0, False, 0.0), ((-23.0, 14.0), 0.4, True, 0.0),
                                                  ((60.0, 20.0), -2.5, False, 25.0), ((0.0, 0.0), 0.0, False, 0.0)])
def test_on_a_plain_table_the_red_light_shows_how_the_camera_was_knocked(fixed_env, caplog, bump, turn, slow, raised):
    """Nothing to recognise on the table: the laser draws its frame at places it knows. SLOW: each picture
    catches one side of it only."""
    c, sc, st = login(fixed_env["client"]), fixed_env["scene"], fixed_env["station"]
    sc.plain, sc.part_in = True, False
    sc.place_plate(PLATE[0], PLATE[1], cx=5, cy=3, angle=2)
    sc.part_in = False
    load_first(fixed_env, c)
    assert calibrated(c)
    assert c.post("/api/camera/empty").status_code == 200
    sc.part_in, sc.part_z = True, raised
    if slow:
        slow_red_light(fixed_env, 0.4)
    sc.bump_px, sc.bump_deg = bump, turn
    assert c.post("/api/camera/check-position").json()["sure"] is False
    caplog.set_level("INFO")
    caplog.clear()
    places = lambda: sum("red light at" in x for x in camera_lines(caplog))  # noqa: E731
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200 and r.json()["converged"], r.text
    a, p = fixed_env["ctl"].status()["job"]["align"], c.get("/api/camera").json()["position"]
    assert math.hypot(a["dx"] - 5, a["dy"] - 3) < 0.8 and abs(a["angle"] - 2) < 0.7
    assert p["sure"] and p["red"] and p["moved"] is any(bump)
    if not raised:
        assert math.hypot(p["dx"] - bump[0], p["dy"] - bump[1]) < 2.0 and abs(p["turn"] + turn) < 0.3, p
    assert (places() == 1) if not any(bump) else places() >= 5
    caplog.clear()
    assert c.post("/api/camera/auto-align").json()["converged"]
    if not raised:
        assert places() == 1                    # seen where it is expected: one look is enough from now on
    assert st._red_due is False
    c.post("/api/camera/placement")
    assert c.get("/api/camera").json()["position"]["red"]


def test_red_places_that_do_not_agree_leave_all_as_it_was(fixed_env, monkeypatch):
    c, sc, st = login(fixed_env["client"]), fixed_env["scene"], fixed_env["station"]
    sc.plain = True
    sc.place_plate(PLATE[0], PLATE[1], cx=5, cy=3, angle=2)
    load_first(fixed_env, c)
    assert calibrated(c)
    start = fixed_env["ctl"].status()["job"]["align"]
    sc.bump_px = (45.0, -30.0)
    real, n = V.find_outline, [0]

    def jumpy(on, off, h=None):
        o = real(on, off, h)
        n[0] += 1
        o["cx"] += 40 * (n[0] % 3) * (-1) ** n[0] if h is None else 0
        return o
    monkeypatch.setattr(V, "find_outline", jumpy)
    r = c.post("/api/camera/auto-align")
    assert not (st.position or {}).get("red")
    if r.status_code != 200:
        a = fixed_env["ctl"].status()["job"]["align"]
        assert [a[k] for k in ("dx", "dy", "angle")] == [start[k] for k in ("dx", "dy", "angle")]
    assert st._red_due is False


def test_move_from_takes_the_places_that_agree():
    frame = np.zeros((720, 960, 3), np.uint8)
    at = [[200, 150], [760, 150], [760, 570], [200, 570], [480, 150]]
    k = math.radians(1.5)
    seen = [[x * math.cos(k) - y * math.sin(k) + 30, x * math.sin(k) + y * math.cos(k) - 12] for x, y in at]
    s = V.move_from(at, seen, frame, 5)
    assert s["sure"] and s["points"] == 5 and abs(s["turn"] - 1.5) < 0.01
    seen[1][1] -= 40                                                  # one on a raised part
    s = V.move_from(at, seen, frame, 5)
    assert s["sure"] and s["points"] == 4 and abs(s["turn"] - 1.5) < 0.01
    assert not V.move_from(at[:2], seen[:2], frame, 5)["sure"]
    assert not V.move_from(at, [[300, 300], [500, 90], [120, 480], [800, 400], [60, 60]], frame, 5)["sure"]


def test_fixed_camera_focus_gives_the_direction_from_the_columns_movement(fixed_env):
    c = login(fixed_env["client"])
    sc = fixed_env["scene"]
    sc.place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    assert c.post("/api/camera/focus/teach", json={"step": "focus"}).status_code == 200
    sc.gauge_mm = 5.0
    assert c.post("/api/camera/focus/teach", json={"step": "gauge", "gauge_mm": 5}).status_code == 200
    sc.gauge_mm = 0.0

    def reading(height):
        sc.height_mm = height
        f = c.get("/api/camera/focus").json()
        time.sleep(0.35)
        return f

    # The two dots move apart alike: one picture gives how far, not which way.
    f = reading(3.0)
    assert f["mm"] is not None and abs(abs(f["mm"]) - 3.0) < 0.15 and f["sure"] is False and f["move"] is None
    assert f["trend"] is None and f["mount"] == "housing"
    # The column moves towards focus: right way.
    reading(2.4)
    f = reading(1.8)
    assert f["trend"] == "nearer", f
    # ... past it and on: wrong way now.
    reading(0.0)
    reading(-1.0)
    reading(-1.8)
    f = reading(-2.6)
    assert f["trend"] == "further", f
    # Standing still.
    for _ in range(5):
        f = reading(-2.6)
    assert f["trend"] == "still"
    # In focus: one dot.
    f = reading(0.0)
    assert f["ok"]


# ------------------------------------------------------------------------------ logging

def camera_lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "laserportal.camera"]


def test_every_camera_action_is_logged_with_its_numbers_and_timings(fixed_env, caplog):
    import logging
    caplog.set_level(logging.INFO, logger="laserportal.camera")
    c = login(fixed_env["client"])
    sc = fixed_env["scene"]
    sc.place_plate(PLATE[0], PLATE[1], cx=6, cy=-4, angle=5)
    load_first(fixed_env, c)
    assert calibrated(c)
    lines = camera_lines(caplog)
    cal = [x for x in lines if " calibrate: " in x]
    no = cal[0].split()[1]                                 # "#1"
    assert no.startswith("#") and all(x.split()[1] == no for x in cal)
    assert any("target 72 x 48 mm" in x and "5 x 4 crosses" in x for x in cal)
    assert any("crosses taken: 21 of 21" in x for x in cal)
    assert any("fit: 21 crosses, rms" in x for x in cal)
    assert cal[-1].split(": ", 1)[1].startswith("ok in ") and "pictures" in cal[-1] and "laser" in cal[-1]

    caplog.clear()
    assert c.post("/api/camera/auto-align").json()["converged"]
    lines = [x for x in camera_lines(caplog) if " auto-align: " in x]
    text = "\n".join(lines)
    assert "camera position: the view moved" in text and "not moved" in text
    assert "plate search: size 50.0 x 20.0 mm" in text and "TAKEN" in text
    assert "frame at (" in text and "correction dx" in text and "step 1: alignment" in text
    assert "within tolerance" in text and lines[-1].split(": ", 1)[1].startswith("ok in ")
    # A success keeps no pictures (camera.keep_pictures "failures").
    assert fixed_env["station"].pictures() == []


def test_a_refusal_keeps_its_pictures_and_numbers_for_later(fixed_env, caplog):
    import logging
    caplog.set_level(logging.INFO, logger="laserportal.camera")
    c = login(fixed_env["client"])
    sc = fixed_env["scene"]
    sc.place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    load_first(fixed_env, c)
    assert calibrated(c)
    sc.part_in = False
    caplog.clear()
    assert c.post("/api/camera/measure").status_code == 409
    last = [x for x in camera_lines(caplog) if " measure: " in x][-1]   # the capture thread logs under the same name
    assert " measure: refused in " in last and "pictures kept: " in last

    files = c.get("/api/camera/pictures").json()["files"]
    names = [f["name"] for f in files]
    assert any(n.endswith("-measure-refused-off.jpg") for n in names) and any(n.endswith("-measure-refused.json") for n in names)
    info = c.get("/api/camera/pictures/" + next(n for n in names if n.endswith(".json"))).json()
    assert info["outcome"] == "refused" and info["mount"] == "housing"
    assert any("camera position" in n for n in info["notes"])
    jpg = c.get("/api/camera/pictures/" + next(n for n in names if n.endswith(".jpg")))
    assert jpg.status_code == 200 and jpg.content[:2] == b"\xff\xd8"
    # Only admins; only the folder's own files.
    op = login(TestClient(fixed_env["client"].app), "op", "operator-pass")
    assert op.get("/api/camera/pictures").status_code == 403
    assert c.get("/api/camera/pictures/..%2Fportal.sqlite").status_code == 404
    assert c.get("/api/camera/pictures/portal.sqlite").status_code == 404

    # The position check that finds the camera moved keeps the two pictures it compared.
    sc.bump_px = (4.0, 3.0)
    assert c.post("/api/camera/check-position").json()["moved"] is True
    names = [f["name"] for f in c.get("/api/camera/pictures").json()["files"]]
    assert any("position-check-moved-now" in n for n in names) and any("position-check-moved-calibrated" in n for n in names)


def test_the_zip_to_send_can_carry_the_pictures(fixed_env, tmp_path, monkeypatch):
    import io
    import tempfile
    import zipfile

    import laserportal.backend.camera_station as CS
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    c, sc = login(fixed_env["client"]), fixed_env["scene"]
    load_first(fixed_env, c)
    assert calibrated(c)
    assert c.get("/api/reports").json()["pictures_bytes"] == 0               # nothing went wrong yet: no button
    sc.part_in = False
    assert c.post("/api/camera/measure").status_code == 409
    assert c.get("/api/reports").json()["pictures_bytes"] > 0
    read = lambda q: zipfile.ZipFile(io.BytesIO(c.get("/api/reports/logs.zip" + q).content))  # noqa: E731
    assert not [n for n in read("").namelist() if n.startswith("camera/")]
    z = read("?pictures=true")
    names = z.namelist()
    assert z.testzip() is None and any(n.endswith("-measure-refused-off.jpg") for n in names)
    assert "calibration" in json.loads(z.read("camera/camera-data.json"))
    assert list(tmp_path.glob("*.zip")) == []                                 # nothing is left behind
    monkeypatch.setattr(CS, "PICTURES_SENT_BYTES", 1)
    assert not [n for n in read("?pictures=true").namelist() if n.endswith(".jpg")]
    op = login(TestClient(fixed_env["client"].app), "op", "operator-pass")
    assert op.get("/api/reports/logs.zip?pictures=true").status_code == 403


def test_kept_pictures_are_limited(fixed_env, monkeypatch):
    import laserportal.backend.camera_station as CS
    monkeypatch.setattr(CS, "PICTURES_KEPT", 5)
    monkeypatch.setattr(CS, "PICTURES_KEPT_ALL", 5)
    st = fixed_env["station"]
    st.keep_pictures = "all"
    c = login(fixed_env["client"])
    fixed_env["scene"].place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    load_first(fixed_env, c)
    assert calibrated(c)
    for _ in range(3):
        assert c.post("/api/camera/measure").status_code == 200
    assert len(st.pictures()) == 5


def test_the_focus_check_logs_only_when_what_it_says_changes(fixed_env, caplog):
    import logging
    caplog.set_level(logging.INFO, logger="laserportal.camera")
    c = login(fixed_env["client"])
    sc = fixed_env["scene"]
    sc.height_mm = 2.0
    for _ in range(4):
        c.get("/api/camera/focus")
    sc.focus_lights = False
    c.get("/api/camera/focus")
    c.get("/api/camera/focus")
    lines = [x for x in camera_lines(caplog) if x.startswith("camera focus: ")]
    assert len(lines) == 2 and "not_calibrated" in lines[0] and "no_dots" in lines[1]


# -- taking the pictures of the red light quickly (0.8.18) ------------------------------------------


def test_the_red_light_is_gathered_until_its_outline_is_whole():
    """A galvo may draw only part of the frame while the camera exposes one picture: the pictures
    are added up until another adds nothing."""
    state = {"job": 1, "plate": PLATE}
    sc = scene_with(state)
    off = sc.render()
    corners = frame_corners(BOX, {})
    g = V.RedGathering(off)
    parts = []
    for side in range(4):   # each picture shows one side of the frame
        state.update(red=True, frames=[[corners[side], corners[(side + 1) % 4], corners[(side + 1) % 4], corners[side]]])
        parts.append(sc.render())
    state.update(red=False, frames=[])
    dark = sc.render()
    own, added = g.add(parts[0])
    assert own > 100 and added == 1.0
    for f in parts[1:]:
        own, added = g.add(f)
        assert added > 0.1     # a side not seen before
    own, added = g.add(parts[2])
    assert own > 100 and added < 0.02   # seen already: the outline is whole
    own, added = g.add(dark)
    assert own < 20 and added == 0.0    # between two passes: no red light at all
    whole = V.find_outline(parts, off)
    state.update(red=True, frames=[corners])
    assert abs(whole["cx"] - V.find_outline([sc.render()], off)["cx"]) < 1.0


def test_measuring_waits_for_the_red_light_not_a_fixed_time(fixed_env):
    """A slow red light (a pass of 0.25 s): the outline moves only with the pass after the move. The
    station waits for that pass to begin, not for SETTLE_S (0.08 s here, far too short): the frame
    is seen where it is, with few pictures."""
    c = login(fixed_env["client"])
    fixed_env["scene"].place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    load_first(fixed_env, c)
    calibrated(c)
    fixed_env["ctl"].driver.red_light_seconds = 0.25
    for dx in (0.0, 6.0):
        assert c.post("/api/align", json={"dx": dx, "dy": 0.0, "angle": 0.0}).status_code == 200
        r = c.post("/api/camera/measure")
        assert r.status_code == 200, r.text
        g = fixed_env["station"].gathered
        assert g["how"] == "drawn" and g["pictures"] <= 15 + 8, g   # a pass is 15 pictures here: to its end, not twice
        assert abs(r.json()["correction"]["dx"] + dx) < 0.5, r.json()["correction"]


def slow_red_light(env, seconds):
    """The laser needs SECONDS for the frame: each picture catches the side it is drawing just then."""
    driver, began = env["ctl"].driver, [0.0]
    once = driver.red_light_once

    def timed(*a, **k):
        began[0] = time.monotonic()
        return once(*a, **k)
    driver.red_light_once, driver.red_light_seconds = timed, seconds
    env["scene"].red_partial = True
    env["scene"].red_side = lambda: min(3, int((time.monotonic() - began[0]) / seconds * 4))


def test_a_slow_red_light_is_gathered_until_the_laser_has_drawn_it_to_the_end(fixed_env):
    """Half a second for one frame: many pictures in a row show the same side and look alike."""
    c, sc, st = login(fixed_env["client"]), fixed_env["scene"], fixed_env["station"]
    sc.place_plate(PLATE[0], PLATE[1], cx=5, cy=3, angle=2)
    load_first(fixed_env, c)
    calibrated(c)
    slow_red_light(fixed_env, 0.5)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200 and r.json()["converged"], r.text
    a = fixed_env["ctl"].status()["job"]["align"]
    assert math.hypot(a["dx"] - 5, a["dy"] - 3) < 0.6 and st.gathered["whole"]


def test_measuring_with_an_agent_that_does_not_tell_its_passes_waits_the_fixed_time(fixed_env, monkeypatch):
    c = login(fixed_env["client"])
    fixed_env["scene"].place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    load_first(fixed_env, c)
    calibrated(c)
    agent = fixed_env["portal"].agent
    real = agent.status

    def old_status():
        st = real()
        pv = st.get("preview") or {}
        pv.pop("drawing", None)
        pv.pop("shown", None)
        return st

    monkeypatch.setattr(agent, "status", old_status)
    r = c.post("/api/camera/measure")
    assert r.status_code == 200, r.text
    g = fixed_env["station"].gathered
    assert g["how"] == "fixed" and g["s"] >= 0.075   # SETTLE_S, 0.08 s (a sleep may last longer)


def test_the_red_light_takes_two_pictures_when_each_shows_it_whole_and_more_when_not(fixed_env):
    """Each picture catches the whole frame: two alike suffice. A galvo caught part-way (each picture
    one side): pictures are added up until the outline is whole, and the measurement is as good."""
    st = fixed_env["station"]
    st.frames = 8
    c = login(fixed_env["client"])
    fixed_env["scene"].place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    load_first(fixed_env, c)
    calibrated(c)
    r = c.post("/api/camera/measure")
    assert r.status_code == 200, r.text
    assert st.gathered["lit"] == 2 and st.gathered["whole"]
    whole = r.json()["outline"]

    fixed_env["scene"].red_partial = True
    r = c.post("/api/camera/measure")
    assert r.status_code == 200, r.text
    assert 5 <= st.gathered["lit"] <= 8 and st.gathered["whole"]   # four sides, then two that add nothing
    part = r.json()["outline"]
    assert all(abs(part[k] - whole[k]) < 0.3 for k in ("cx", "cy", "angle", "long", "short")), (part, whole)


def test_the_picture_without_red_light_uses_the_one_the_camera_holds_when_nothing_changed():
    state = {"job": 1, "plate": PLATE}
    cam = Camera(source="mock", fps=20, scene=scene_with(state))
    # The count is read under the camera's lock (reentrant; fresh() releases it while waiting), so no
    # picture comes in between. "Too old" is made by ageing the held picture, not by a short sleep:
    # time.monotonic() ticks every 15.6 ms on Windows, so a picture 1 ms old could read as 0 ms.
    try:
        cam.fresh(1)
        with cam._cond:
            seq0 = cam._seq
            frames = cam.fresh(3, skip=0, held_s=1.0)
            assert len(frames) == 3 and cam._seq - seq0 == 2   # the held one and two new
        with cam._cond:
            seq0 = cam._seq
            cam.fresh(3, skip=2, held_s=1.0)               # skipping: never the held one
            assert cam._seq - seq0 == 5
        with cam._cond:
            cam._frame_t -= 2.0
            seq0 = cam._seq
            cam.fresh(3, skip=0, held_s=1.0)               # too old
            assert cam._seq - seq0 == 3
    finally:
        cam.close()


# ------------------------------------------------------------------------------ the printed sheet

@pytest.mark.parametrize("dx,dy,angle", [(0, 0, 0), (3.5, -2.0, 6.0), (-2.0, 1.5, 178.0)])
def test_the_printed_sheet_and_the_red_light_calibrate(env, dx, dy, angle):
    """The other way to calibrate: the sheet laid under the red light's box (roughly: off by a few mm,
    turned, even the other way round), its markers read, the light's box and half box found on it."""
    c, sc = login(env["client"]), env["scene"]
    load_first(env, c)
    sc.part_in = False
    r = c.post("/api/camera/calibrate/light", json={"which": "sheet"})
    assert r.status_code == 200 and env["ctl"].status()["preview"]["box"] == r.json()["box"], r.text
    sc.lay_sheet(dx, dy, angle)
    r = c.post("/api/camera/calibrate", json={"printed": True})
    assert r.status_code == 200, r.text
    cal = r.json()["calibration"]
    p = cal["printed"]
    assert cal["rms_mm"] < 0.2 and abs(p["scale"] - 1) < 0.025 and p["half_off_mm"] < 1.0, cal
    assert abs((p["turn"] - angle + 180) % 360 - 180) < 0.5, p
    st = env["ctl"].status()
    assert st["state"] == "Loaded" and st["preview"]["box"] is None    # the red light off, the job back
    h, truth = np.array(env["station"]._get("calibration")["h"]), np.linalg.inv(camera_matrix(sc.size, FIELD))
    pts = [[480, 360], [800, 600], [300, 500], [620, 250]]
    assert np.abs(V.to_mm(h, pts) - V.to_mm(truth, pts)).max() < 0.35
    # The sheet out: aligning works with it as with the burnt target.
    sc.take_sheet_out()
    sc.part_in = True
    sc.place_plate(PLATE[0], PLATE[1], cx=9, cy=-6, angle=8)
    m = c.post("/api/camera/auto-align").json()
    a = env["ctl"].status()["job"]["align"]
    assert m["ok"] and math.hypot(a["dx"] - 9, a["dy"] + 6) < 0.6 and abs(a["angle"] - 8) < 0.7, m


def test_a_sheet_not_printed_at_100_percent_is_refused(env, monkeypatch):
    from laserportal.backend import camera_sheet as P

    c, sc = login(env["client"]), env["scene"]
    load_first(env, c)
    sc.part_in = False
    real = P.layout

    def shrunk(field):   # printed at 97 %: the markers lie nearer together than the sheet says
        lay = real(field)
        return dict(lay, markers={k: [[x * 0.97, y * 0.97] for x, y in v] for k, v in lay["markers"].items()})
    img_layout = P.layout
    monkeypatch.setattr(P, "layout", shrunk)
    sc.lay_sheet(1, 1, 2)                                      # drawn from the 97 % layout
    monkeypatch.setattr(P, "layout", img_layout)               # read as if printed 1:1
    r = c.post("/api/camera/calibrate", json={"printed": True})
    assert r.status_code == 409 and "printed at 100" in r.text, r.text


def test_a_red_light_smaller_than_the_beam_still_places_the_sheet():
    """Measured on the machine (22 Dec 2026), the sheet printed 1:1: the red light draws 96 % of the size
    asked for. It was refused as a sheet not printed at 100 %."""
    from laserportal.backend import camera_sheet as P

    lay = P.layout((100.0, 100.0))
    for whole, half in (((0.97, 0.21, 61.90, 32.02, 0.13), (-14.36, 0.42, 31.88, 31.75, 89.68)),
                        ((-0.24, -0.23, 61.49, 31.76, -0.21), (-15.78, -0.01, 31.87, 31.65, 89.55))):
        w, h = (dict(zip(("cx", "cy", "long", "short", "angle"), v)) for v in (whole, half))
        got = P.place(lay, w, h)
        assert 0.95 < got["scale"] < 0.965 and got["half_off_mm"] < 0.5 and abs(got["turn"]) < 0.3, got
        assert got["shift"] == [whole[0], whole[1]]
        with pytest.raises(V.VisionError):
            P.place(lay, dict(w, long=0.85 * 64.4), h)


def with_door(env, open_):
    ctl = env["ctl"]
    ctl.door_input_bit, ctl.door_open_level = 7, 1
    d = env["driver"] if "driver" in env else ctl.driver
    d.inputs = (d.inputs | 1 << 7) if open_ else (d.inputs & ~(1 << 7))
    ctl.inputs = d.inputs
    return d


def test_the_crosses_are_burnt_on_start_which_closes_the_door(env):
    c = login(env["client"])
    d = with_door(env, True)
    r = c.post("/api/camera/calibrate", json={"width_mm": 60, "height_mm": 40})
    assert r.status_code == 409 and "door is open" in r.text and not d.burns, r.text
    assert c.post("/api/camera/calibrate/ready", json={"ready": True}).status_code == 200

    def close():
        d.inputs &= ~(1 << 7)
        env["ctl"].inputs = d.inputs
    threading.Timer(0.5, close).start()   # the button box closes it after the press
    r = c.post("/api/camera/calibrate", json={"width_mm": 60, "height_mm": 40, "started": True})
    assert r.status_code == 200 and r.json()["calibration"]["burnt"]["width"] == 60, r.text


class ButtonBox(threading.Thread):
    """The XL-BOX in automatic mode: closes the door on START, and opens it again when it does not hear
    of a running cycle within WAIT_S, or once that has ended."""
    def __init__(self, env, d, bit, wait_s=0.4):
        super().__init__(daemon=True)
        self.env, self.d, self.bit, self.wait_s, self.opened, self.end = env, d, bit, wait_s, 0, threading.Event()

    def door(self, open_):
        self.d.inputs = (self.d.inputs | 1 << 7) if open_ else (self.d.inputs & ~(1 << 7))
        self.env["ctl"].inputs = self.d.inputs

    def run(self):
        time.sleep(0.3)
        self.door(False)
        heard = time.monotonic()
        while not self.end.is_set() and time.monotonic() - heard < self.wait_s:
            if self.d.outputs >> self.bit & 1:
                heard = time.monotonic() - self.wait_s + 0.05
            time.sleep(0.01)
        self.opened = time.monotonic()
        self.burns_then = len(self.d.burns)
        self.door(True)


def test_the_button_box_keeps_the_door_shut_until_the_crosses_are_seen(env, monkeypatch):
    """On site, 22 Dec 2026: START closed the door, and it opened again before anything was burnt."""
    real = env["station"]._cam

    def slow(*a, **kw):   # large pictures, 15 a second: the drawn camera is far quicker
        time.sleep(0.6)
        return real(*a, **kw)
    monkeypatch.setattr(env["station"], "_cam", slow)
    c = login(env["client"])
    d = with_door(env, True)
    env["ctl"].cycle_output_bit = 6
    assert c.post("/api/camera/calibrate/ready", json={"ready": True}).status_code == 200
    box = ButtonBox(env, d, 6)
    box.start()
    r = c.post("/api/camera/calibrate", json={"width_mm": 60, "height_mm": 40, "started": True})
    done = time.monotonic()
    assert r.status_code == 200, r.text
    box.join(3)
    assert box.burns_then == 1 and box.opened > done - 1.5 and not d.outputs >> 6 & 1   # open again afterwards


def test_a_box_that_hears_of_no_cycle_opens_the_door_and_that_is_said(env):
    c = login(env["client"])
    d = with_door(env, True)
    box = ButtonBox(env, d, 6, wait_s=0.0)
    box.start()
    r = c.post("/api/camera/calibrate", json={"width_mm": 60, "height_mm": 40, "started": True})
    assert r.status_code == 409 and not d.burns, r.text
    assert "door is open" in r.text or "opened the door again" in r.text and "cycle_output_bit is not set" in r.text


def test_stop_while_the_door_closes_burns_nothing(env):
    c = login(env["client"])
    d = with_door(env, True)

    def stop_then_close():
        env["ctl"].stop()
        d.inputs &= ~(1 << 7)
        env["ctl"].inputs = d.inputs
    threading.Timer(0.4, stop_then_close).start()
    r = c.post("/api/camera/calibrate", json={"width_mm": 60, "height_mm": 40, "started": True})
    assert r.status_code == 409 and "STOP was pressed" in r.text and not d.burns, r.text


def test_the_red_light_shows_where_the_target_goes(env):
    c = login(env["client"])
    load_first(env, c)
    r = c.post("/api/camera/calibrate/light", json={"which": "target", "width_mm": 60, "height_mm": 40})
    assert r.status_code == 200 and r.json()["box"] == [-30, -20, 30, 20], r.text
    assert env["ctl"].status()["state"] == "Preview"
    assert c.post("/api/camera/calibrate/light", json={"which": "target", "width_mm": 10, "height_mm": 40}).status_code == 422
    r = c.post("/api/camera/calibrate", json={"width_mm": 60, "height_mm": 40})   # burning ends the light first
    assert r.status_code == 200, r.text
    assert env["ctl"].status()["state"] == "Loaded" and env["ctl"].status()["preview"]["box"] is None
