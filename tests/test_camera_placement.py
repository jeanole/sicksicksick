"""The placement preview: the loaded layout drawn into the camera's picture where the laser marks it."""

import base64
import math

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from laserportal.backend import vision as V  # noqa: E402
from laserportal.backend.camera_scene import frame_corners  # noqa: E402
from laserportal.backend.service import text_turn  # noqa: E402

from test_camera import BOX, env, fixed_env, load_first, login  # noqa: E402,F401


def far(px, mm, scene):
    """Farthest corner, in pixels, from where the red light really draws these corners."""
    true = scene._px(np.array(mm), scene.part_z if scene.part_in else 0.0).reshape(-1, 2)
    return max(min(math.hypot(*(np.array(p) - q)) for q in true) for p in px)


def test_the_layout_is_drawn_where_the_laser_marks(fixed_env):
    env, sc = fixed_env, fixed_env["scene"]
    c = login(env["client"])
    assert c.get("/api/camera/placement").status_code == 409            # nothing loaded
    sc.place_plate(50.0, 20.0, cx=9, cy=-6, angle=8)
    load_first(env, c)
    assert "not calibrated" in c.get("/api/camera/placement").text
    assert c.post("/api/camera/calibrate").status_code == 200
    c.post("/api/align", json={"dx": 12.0, "dy": -3.0, "angle": 20.0})
    r = c.get("/api/camera/placement").json()
    assert r["checked"] is None and r["part"] is None                   # computed only
    assert far(r["frame"], frame_corners(BOX, {"dx": 12.0, "dy": -3.0, "angle": 20.0}), sc) < 4
    assert [x["v"] for x in r["slots"][0]["texts"]] == ["FT-1", "DN50"]
    # The text reads the way it lies: its first corner is the template's top left. It is as long as
    # FT-1 is, not as the file's own FT-000.
    tag = r["slots"][0]["texts"][0]["q"]
    assert far(tag, frame_corners([-20, 1, -20 + 40 * 4 / 6, 7], {"dx": 12.0, "dy": -3.0, "angle": 20.0}), sc) < 4
    assert tag[1][0] > tag[0][0] and tag[3][1] > tag[0][1]
    x, y, w, h = r["crop"]
    assert all(x <= p[0] <= x + w and y <= p[1] <= y + h for p in r["frame"])
    img = cv2.imdecode(np.frombuffer(base64.b64decode(r["jpg"]), np.uint8), cv2.IMREAD_COLOR)
    assert abs(img.shape[1] / img.shape[0] - w / h) < 0.02
    assert "jpg" not in c.get("/api/camera/placement?picture=false").json()


def test_after_aligning_it_says_how_far_off_and_moving_ends_that(fixed_env):
    env, sc = fixed_env, fixed_env["scene"]
    c = login(env["client"])
    sc.place_plate(50.0, 20.0, cx=9, cy=-6, angle=8)
    load_first(env, c)
    assert c.post("/api/camera/calibrate").status_code == 200
    assert c.post("/api/camera/auto-align").json()["ok"]
    r = c.get("/api/camera/placement").json()
    assert r["checked"]["ok"] and r["over_mm"] < 0.3
    a = env["ctl"].status()["job"]["align"]
    assert far(r["frame"], frame_corners(BOX, a), sc) < 3
    c.post("/api/align", json={"dx": a["dx"] + 9, "dy": a["dy"], "angle": a["angle"]})
    assert c.get("/api/camera/placement").json()["checked"] is None
    m = c.post("/api/camera/measure").json()                            # measured at the new place: off the part
    r = c.get("/api/camera/placement").json()
    assert not m["ok"] and not r["checked"]["ok"] and r["over_mm"] > 2


def test_a_run_of_several_plates_shows_each_with_its_own_values(fixed_env):
    env, sc = fixed_env, fixed_env["scene"]
    c = login(env["client"])
    load_first(env, c)
    assert c.post("/api/camera/calibrate").status_code == 200
    b = c.post("/api/batches", json={"refs": ["V1/10", "V1/20"], "template_id": env["template"]["id"]}).json()["batches"][0]
    assert c.post("/api/batches/%d/load" % b).status_code == 200
    c.post("/api/align", json={"dx": 2.0, "dy": 1.0, "angle": 5.0})
    r = c.get("/api/camera/placement").json()
    assert [s["texts"][0]["v"] for s in r["slots"]] == ["FT-1", "FT-2"]
    job = env["ctl"].status()["job"]
    for drawn, sl in zip(r["slots"], job["slots"]):
        mm = frame_corners([-20, 1, 20, 7], job["align"], (sl["dx"], sl["dy"]))
        # Beside the part the picture shows the table: the same plane here.
        assert far(drawn["texts"][0]["q"], mm, sc) < 5


def test_it_goes_on_while_the_laser_marks(fixed_env):
    env = fixed_env
    c = login(env["client"])
    load_first(env, c)
    assert c.post("/api/camera/calibrate").status_code == 200
    st = env["ctl"].status()
    env["station"]._agent = lambda fn, *a: dict(st, state="Marking")
    assert env["station"].placement()["slots"]


def test_which_way_a_text_reads():
    def letters(points):
        return [[[x, y], [x + 1, y + 1]] for x, y in points]

    assert text_turn([0, 0, 20, 4], []) == (0, True)
    assert text_turn([0, 0, 4, 20], []) == (270, False)                 # turned, but which way is a guess
    assert text_turn([0, 0, 4, 20], letters([(0, 0), (0, 9), (0, 18)])) == (90, True)
    assert text_turn([0, 0, 4, 20], letters([(0, 18), (0, 9), (0, 0)])) == (270, True)
    assert text_turn([0, 0, 20, 4], letters([(18, 0), (9, 0), (0, 0)])) == (180, True)


def test_the_layout_is_laid_onto_the_frame_seen():
    own = [(-20, 7), (20, 7), (20, -7), (-20, -7)]
    seen = [V.rotate(1.1 * x, 1.1 * y, 12) for x, y in own]
    seen = [(x + 3, y - 2) for x, y in seen]
    for q in (seen, seen[2:] + seen[:2], seen[::-1]):                   # whichever corner comes first
        got = V.similarity(own, q)([(20, 7)])[0]
        assert np.allclose(got, seen[1], atol=1e-6)
    assert V.similarity(own, [(0, 0), (50, 0), (50, 30), (0, 30)]) is None
    assert V.sticks_out([(0, 0), (12, 0)], [(-10, -5), (10, -5), (10, 5), (-10, 5)]) == pytest.approx(2, abs=0.01)


def test_before_aligning_it_shows_where_the_plate_goes(fixed_env):
    env, sc = fixed_env, fixed_env["scene"]
    c = login(env["client"])
    sc.place_plate(50.0, 20.0, cx=9, cy=-6, angle=8)
    load_first(env, c)
    assert c.post("/api/camera/calibrate").status_code == 200
    c.post("/api/align", json={"dx": 4.0, "dy": -3.0, "angle": 10.0})
    r = c.get("/api/camera/placement").json()
    mx, my = (BOX[0] + BOX[2]) / 2, (BOX[1] + BOX[3]) / 2
    plate = [mx - 25, my - 10, mx + 25, my + 10]                        # centred on the layout
    assert len(r["guide"]) == 1
    assert far(r["guide"][0], frame_corners(plate, {"dx": 4.0, "dy": -3.0, "angle": 10.0}), sc) < 4
    assert c.post("/api/camera/auto-align").json()["ok"]
    assert "guide" not in c.get("/api/camera/placement").json()         # measured: the part itself is shown


def test_a_measurement_counts_only_for_the_part_and_the_loading_it_was_made_of(fixed_env):
    env, sc = fixed_env, fixed_env["scene"]
    c = login(env["client"])
    sc.place_plate(50.0, 20.0, cx=9, cy=-6, angle=8)
    load_first(env, c)
    assert c.post("/api/camera/calibrate").status_code == 200

    def checked():
        return c.get("/api/camera/placement").json()["checked"]

    assert c.post("/api/camera/auto-align").json()["ok"]
    assert checked() and checked()                                      # the red light in the picture changes nothing
    sc.place_plate(50.0, 20.0, cx=-6, cy=4, angle=-12)
    assert checked() is None                                            # another part, or moved
    assert c.post("/api/camera/auto-align").json()["ok"] and checked()
    a = env["ctl"].status()["job"]["align"]
    env["ctl"].preview_stop()
    env["ctl"].unload_job()
    load_first(env, c)
    c.post("/api/align", json={k: a[k] for k in ("dx", "dy", "angle")})
    assert checked() is None                                            # loaded again: not measured


def test_calibrating_takes_the_frame_s_middle_not_the_turning_point(fixed_env, monkeypatch):
    env = fixed_env
    c = login(env["client"])
    monkeypatch.setattr(env["ctl"].driver, "layout_center", lambda: (3.0, 5.0))
    load_first(env, c)
    assert c.post("/api/camera/calibrate").status_code == 200
    h = np.array(env["station"].calibration()["h"])
    seen = V.to_mm(h, cv2.perspectiveTransform(np.array([[[0.0, 0.0]]]), np.array(env["scene"].m))[0])
    assert np.abs(seen).max() < 0.3, seen


@pytest.mark.parametrize("grey", [None, 150])
def test_a_part_moved_a_little_or_taken_away_is_no_longer_measured(fixed_env, monkeypatch, grey):
    """Also a part hardly lighter than the table (GREY: its colour)."""
    env, sc = fixed_env, fixed_env["scene"]
    if grey:
        fill = cv2.fillPoly
        monkeypatch.setattr(cv2, "fillPoly", lambda img, pts, colour, *a: fill(
            img, pts, (grey,) * 3 if colour == (188, 190, 186) else colour, *a))
    c = login(env["client"])
    load_first(env, c)
    assert c.post("/api/camera/calibrate").status_code == 200
    sc.place_plate(50.0, 20.0, cx=6, cy=-2, angle=8)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200 and r.json()["ok"], r.text
    checked = lambda: c.get("/api/camera/placement").json()["checked"]  # noqa: E731
    for _ in range(3):
        assert checked()
    put = dict(sc.plate)
    for change in ({"cx": put["cx"] + 1.5}, {"cy": put["cy"] - 1.5}, {"angle": put["angle"] + 4}):
        sc.plate = dict(put, **change)
        env["cam"].fresh(1)
        assert checked() is None, change
        sc.plate = dict(put)
        env["cam"].fresh(1)
        assert checked()
    sc.part_in = False
    env["cam"].fresh(1)
    assert checked() is None


def test_a_measurement_outlasts_a_knocked_camera(fixed_env):
    """The laser and the part stand where they stood: the layout is drawn where both are seen now."""
    env, sc = fixed_env, fixed_env["scene"]
    c = login(env["client"])
    sc.place_plate(50.0, 20.0, cx=9, cy=-6, angle=8)
    load_first(env, c)
    assert c.post("/api/camera/calibrate").status_code == 200
    assert c.post("/api/camera/auto-align").json()["ok"]
    r = c.get("/api/camera/placement").json()
    sc.bump_px, sc.bump_deg = (21.0, -13.0), 0.5
    import time
    time.sleep(0.3)
    q = c.get("/api/camera/placement").json()
    assert q["checked"] and q["checked"]["ok"] and q["over_mm"] < 0.3
    turn = cv2.getRotationMatrix2D((q["size"][0] / 2, q["size"][1] / 2), 0.5, 1.0)
    turn[:, 2] += sc.bump_px
    for what in ("frame", "part"):
        want = np.array(r[what]) @ turn[:, :2].T + turn[:, 2]
        assert np.abs(want - q[what]).max() < 1.5, what
    sc.place_plate(50.0, 20.0, cx=12, cy=-6, angle=8)                         # now the part is moved as well
    time.sleep(0.3)
    assert c.get("/api/camera/placement").json()["checked"] is None


def test_a_part_put_there_is_found_without_a_button(fixed_env):
    """While nothing moves and the red light is off; the layout and the laser stay as they are."""
    import time

    from laserportal.backend.camera_scene import shape_flange, shape_pipe
    from test_camera_handle import teach_for

    env, sc, c = fixed_env, fixed_env["scene"], login(fixed_env["client"])
    plate_job = load_first(env, c)
    assert c.post("/api/camera/calibrate").status_code == 200

    def looked(n=3):
        for _ in range(n):
            time.sleep(0.9)
            r = c.get("/api/camera/placement").json()
            if r["found"]:
                break
        return r

    c.post("/api/preview/stop")
    assert looked()["found"] is None                                          # no empty field was taken yet
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    assert looked()["found"] is None                                          # nothing lies there
    sc.place_plate(50.0, 20.0, cx=30, cy=-20, angle=12)
    r = looked()
    assert r["found"] and r["recognised"] is None and r["checked"] is None, r  # a plate of the template's size: no name
    teach_for(env, c, "pipe", shape_pipe(), {"shape": True})
    teach_for(env, c, "flange", shape_flange(), {"shape": True})              # loaded from here on
    c.post("/api/preview/stop")
    was, seen = env["ctl"].status()["job"]["align"], []
    for name, part in (("flange", shape_flange()), ("pipe", shape_pipe())):
        sc.place_part(part, 28, -16, 100)
        r = looked()
        assert r["recognised"] == name and r["template"] == "flange", r
        x, y, w, h = r["crop"]                                                # the picture shows the part and the layout
        assert all(x <= p[0] <= x + w and y <= p[1] <= y + h for p in r["found"] + r["frame"])
        mid = sc._px(np.array([[28.0, -16.0]]), sc.part_z).reshape(2)
        assert math.hypot(*(np.mean(r["found"], axis=0) - mid)) < 60
        assert looked(1)["look"] == r["look"]                                 # the same picture is looked at once
        grab = env["station"]._small
        env["station"]._small = lambda f: grab(np.clip(f.astype(np.float32) * 1.25, 0, 255).astype(np.uint8))
        assert looked()["look"] == r["look"]                                  # another light is not another part
        env["station"]._small = grab
        seen.append(r["look"])
    assert seen[0] != seen[1] and env["ctl"].status()["state"] == "Loaded" and env["ctl"].status()["job"]["align"] == was
    # A plate job: the taught part that lies there is named as well.
    assert c.post("/api/jobs/%d/load" % plate_job["id"], json={"force": True}).status_code == 200
    r = looked()
    assert r["recognised"] == "pipe" and r["template"] == "tag", r
    # The red light would be taken for a part: not looked for while it is on, nor while something is measured.
    assert c.post("/api/preview/start", json={}).status_code == 200
    assert looked(2)["found"] is None
    c.post("/api/preview/stop")
    assert looked()["found"]
    with env["station"]._busy:
        assert looked(1)["found"] is None
    sc.part_in = False
    assert looked()["found"] is None
