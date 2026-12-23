"""Round parts with a handle (orifice plates and the like), of any size: found by colour as well as by
brightness, the handle measured, and a layout taught on one size put on another."""

import json
import math
import time

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from laserportal.backend import vision as V  # noqa: E402
from laserportal.backend.camera_scene import Scene, _round, frame_corners, shape_flange, shape_pipe, shape_ring  # noqa: E402

from test_camera import BOX, FIELD, calibrated, fixed_env, load_first, login  # noqa: E402,F401


def paddle(r, width, reach):
    """A disc of radius R with a handle WIDTH wide whose end is REACH from the disc's middle."""
    half = math.degrees(math.asin(width / 2 / r))
    return _round(r, 60, half, 360 - half) + [[reach, -width / 2], [reach, width / 2]]


def look(shape, cx, cy, angle, seed=3, holes=()):
    sc = Scene(lambda: {"job": None}, field=FIELD, seed=seed)
    sc.focus_lights = False
    sc.place_part(shape, cx, cy, angle, holes)
    sc.part_in = False
    empty = sc.render()
    sc.part_in = True
    return V.part_outline(sc.render(), empty, np.linalg.inv(sc.m), FIELD)


@pytest.mark.parametrize("r,width,reach", [(15, 10, 40), (25, 16, 60), (30, 24, 70), (12, 6, 30)])
@pytest.mark.parametrize("cx,cy,angle", [(0, 0, 0), (-20, 8, -28), (5, -3, 140)])
def test_the_handle_is_measured_whatever_its_size(r, width, reach, cx, cy, angle):
    g = V.handle_of(look(paddle(r, width, reach), cx, cy, angle))
    ex, ey = V.rotate(reach, 0, angle)
    assert math.hypot(g["x"] - cx - ex, g["y"] - cy - ey) < 0.6, g
    assert abs((g["angle"] - angle + 180) % 360 - 180) < 0.7, g
    assert abs(g["width"] - width) < 0.8 and abs(g["disc_mm"] - 2 * r) < 1.5, g


@pytest.mark.parametrize("shape", [shape_pipe(), shape_ring(), [[-20, -10], [20, -10], [20, 10], [-20, 10]]])
def test_a_part_without_a_handle_is_refused(shape):
    with pytest.raises(V.VisionError) as e:
        V.handle_of(look(shape, 3, 2, 20))
    assert e.value.code == "no_handle"


def test_the_bore_hole_near_the_end_is_found_and_not_the_one_in_the_disc():
    g = V.handle_of(look(paddle(25, 16, 60), -10, 4, -28, holes=[(0, 0, 9), (49, 0, 5)]))
    assert g["hole"]["d"] == pytest.approx(5, abs=0.6) and g["hole"]["from_end"] == pytest.approx(11, abs=0.5), g
    assert abs(g["hole"]["across"]) < 0.4
    assert V.handle_of(look(paddle(25, 16, 60), -10, 4, -28, holes=[(0, 0, 9)]))["hole"] is None


def coloured(part_bgr, table_bgr, shadow=0):
    """Straight from above, 5 px/mm: a paddle on a table, with a shadow beside it."""
    h = np.array([[0.2, 0, -100], [0, -0.2, 80], [0, 0, 1]])
    rng = np.random.default_rng(2)
    table = np.clip(np.full((800, 1000, 3), table_bgr, np.float64) + rng.normal(0, 12, (800, 1000, 1)), 0, 255)
    pts = V.to_px(h, [V.rotate(x, y, -30) for x, y in paddle(25, 16, 60)]).astype(np.int32)
    out = table.copy()
    if shadow:
        dark = np.zeros((800, 1000), np.uint8)
        cv2.fillPoly(dark, [pts + (9, -9)], 1)
        out[dark > 0] *= 1 - shadow
    own = np.zeros((800, 1000), np.uint8)
    cv2.fillPoly(own, [pts], 1)
    out[own > 0] = part_bgr
    noisy = lambda i: cv2.GaussianBlur(np.clip(i + rng.normal(0, 3, i.shape), 0, 255).astype(np.uint8), (5, 5), 0)  # noqa: E731
    return noisy(out), noisy(table), h


def test_steel_as_bright_as_the_wood_is_found_by_its_colour_without_its_shadow():
    steel, wood = (150, 140, 135), (105, 135, 155)
    assert abs(cv2.cvtColor(np.uint8([[steel, wood]]), cv2.COLOR_BGR2GRAY).astype(int)[0] @ [1, -1]) < V.PART_DIFF_LEVEL / 2
    img, empty, h = coloured(steel, wood, shadow=0.45)
    part = V.part_outline(img, empty, h, (100.0, 100.0))
    g = V.handle_of(part)
    ex, ey = V.rotate(60, 0, -30)
    assert math.hypot(g["x"] - ex, g["y"] - ey) < 0.3 and abs(g["angle"] + 30) < 0.3 and abs(g["width"] - 16) < 0.5, g


def test_a_disc_partly_out_of_the_picture_still_gives_the_handle_but_not_one_cut_off():
    img, empty, h = coloured((190, 190, 190), (60, 60, 60))
    left = 420   # the disc's left third is out of the picture
    cut = h @ np.array([[1, 0, left], [0, 1, 0], [0, 0, 1.0]])
    g = V.handle_of(V.part_outline(img[:, left:].copy(), empty[:, left:].copy(), cut, (100.0, 100.0)))
    assert abs(g["angle"] + 30) < 0.4 and abs(g["disc_mm"] - 50) < 1, g
    with pytest.raises(V.VisionError) as e:   # ... the handle's end is
        V.handle_of(V.part_outline(img[:, :720].copy(), empty[:, :720].copy(), h, (100.0, 100.0)))
    assert e.value.code in ("handle_cut", "no_handle")


def where_on_handle(env, reach):
    """The layout's frame in the handle's own axes, from the truth: (from its end, across, turn)."""
    p, a = env["scene"].plate, env["ctl"].status()["job"]["align"]
    f = np.array(frame_corners(BOX, a)).mean(axis=0)
    ex, ey = V.rotate(reach, 0, p["angle"])
    x, y = V.rotate(f[0] - p["cx"] - ex, f[1] - p["cy"] - ey, -p["angle"])
    return x, y, a["angle"] - p["angle"]


def test_taught_on_one_size_and_put_on_another(fixed_env):
    env, sc = fixed_env, fixed_env["scene"]
    c = login(env["client"])
    load_first(env, c)
    assert calibrated(c)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    sc.place_part(paddle(14, 18, 52), -27, 2, 5)     # the frame is 40 x 14 mm
    c.post("/api/align", json={"dx": 1.0, "dy": 4.0, "angle": 5.0})
    r = c.post("/api/camera/teach", json={"handle": True})
    assert r.status_code == 200, r.text
    assert r.json()["target"]["kind"] == "handle" and abs(r.json()["target"]["width_mm"] - 18) < 0.8
    want = where_on_handle(env, 52)
    sc.place_part(paddle(22, 24, 64), -36, -3, -14)  # larger in every measure, lying elsewhere
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200 and r.json()["ok"], r.text
    assert r.json()["handle"]["width"] == pytest.approx(24, abs=0.8)
    got = where_on_handle(env, 64)
    assert math.hypot(got[0] - want[0], got[1] - want[1]) < 0.7 and abs(got[2] - want[2]) < 0.8, (want, got)
    # A handle narrower than the layout: refused, and the alignment is as it was.
    before = env["ctl"].status()["job"]["align"]
    sc.place_part(paddle(14, 11, 52), -27, 2, 5)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 409 and "does not fit on this part's handle" in r.text
    assert env["ctl"].status()["job"]["align"] == before


def test_the_layout_goes_with_the_bore_hole_and_does_without_one(fixed_env):
    env, sc = fixed_env, fixed_env["scene"]
    c = login(env["client"])
    load_first(env, c)
    assert calibrated(c)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    part = paddle(14, 18, 58)
    sc.place_part(part, -27, 2, 5, holes=[(52, 0, 4)])      # 6 mm from the end
    c.post("/api/align", json={"dx": 1.0, "dy": 4.0, "angle": 5.0})
    r = c.post("/api/camera/teach", json={"handle": True})
    assert r.status_code == 200 and r.json()["target"]["hole"]["from_end"] == pytest.approx(6, abs=0.5), r.text
    want = where_on_handle(env, 58)
    for holes, farther in (([(48, 0, 4)], 4.0), ([], 0.0)):  # the hole 4 mm farther from the end; none at all
        sc.place_part(part, -30, -2, -8, holes=holes)
        r = c.post("/api/camera/auto-align")
        assert r.status_code == 200 and r.json()["ok"], r.text
        assert bool(r.json()["handle"]["hole"]) == bool(holes)
        got = where_on_handle(env, 58)
        assert abs(got[0] - (want[0] - farther)) < 0.8 and abs(got[1] - want[1]) < 0.7, (holes, want, got)


def test_teaching_the_handle_needs_one(fixed_env):
    env, sc = fixed_env, fixed_env["scene"]
    c = login(env["client"])
    load_first(env, c)
    assert calibrated(c)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    sc.place_part(shape_pipe(), 0, 0, 5)
    r = c.post("/api/camera/teach", json={"handle": True})
    assert r.status_code == 409 and "no handle" in r.text
    sc.place_part(shape_flange(), 0, 0, 5)           # the demo's own part with a handle
    assert c.post("/api/camera/teach", json={"handle": True}).status_code == 200


def test_which_of_the_taught_parts_lies_there(fixed_env):
    """Three parts, each taught once with its own template; then recognised however they lie."""
    env, sc = fixed_env, fixed_env["scene"]
    c = login(env["client"])
    admin = {"username": "admin", "role": "admin"}
    load_first(env, c)
    assert calibrated(c)
    assert c.post("/api/camera/recognise").status_code == 409          # nothing was taught
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    from test_camera import EZD
    parts = {"tag": (paddle(14, 18, 52), {"handle": True}), "pipe": (shape_pipe(), {"shape": True}),
             "flange": (shape_flange(), {"shape": True})}
    for name, (part, how) in parts.items():
        if name != "tag":
            t = env["portal"].upload_template(name, EZD, admin)
            env["portal"].activate_template(t["id"], admin)
            r = c.post("/api/jobs/from-source", json={"ref": "V1/10", "template_id": t["id"]})
            assert r.status_code == 200, r.text
            own_part_type(env, r.json()["id"], name.upper())
            assert c.post("/api/jobs/%d/load" % r.json()["id"]).status_code == 200
        sc.place_part(part, -20 if name == "tag" else 0, 2, 5)
        c.post("/api/align", json={"dx": 1.0, "dy": 4.0, "angle": 5.0})
        r = c.post("/api/camera/teach", json=how)
        assert r.status_code == 200 and r.json()["alike"] == [], r.text
    for name, cx, cy, angle in (("pipe", 6, -5, -20), ("flange", -4, 6, 70), ("tag", -10, 5, -30)):
        sc.place_part(parts[name][0], cx, cy, angle)
        r = c.post("/api/camera/recognise")
        assert r.status_code == 200 and r.json()["template"] == name and r.json()["loaded"] == "flange", (name, r.text)
    sc.place_part([[-20, -20], [20, -20], [20, 20], [-20, 20]], 0, 0, 10)   # a square: none of them
    r = c.post("/api/camera/recognise").json()
    assert r["template"] is None and not r["unsure"], r
    sc.part_in = False
    assert "no part is seen" in c.post("/api/camera/recognise").text
    # The same part taught for a second template: said when teaching, and not guessed afterwards.
    sc.place_part(shape_pipe(), 0, 2, 5)
    r = c.post("/api/camera/teach", json={"shape": True})                   # flange is loaded: now taught as the pipe
    assert r.status_code == 200 and r.json()["alike"] == ["PIPE"], r.text
    r = c.post("/api/camera/recognise").json()
    assert r["template"] is None and r["unsure"] and sorted(r["alike"]) == ["FLANGE", "PIPE"], r


# ---------------------------------------------------------------- metal that hardly differs from the table

def pale_plate(end_colour, noise=2.5):
    """A plate with a handle whose colour fades towards its end, as bare metal mirrors the room: at the
    disc clearly bluer than the table, at the end by END_COLOUR only; as bright as the table all over."""
    rng = np.random.default_rng(3)
    size, mm = (1100, 1300), 0.1                      # 0.1 mm per pixel, the field's middle in the picture's
    h = np.array([[mm, 0, -65.0], [0, -mm, 55.0], [0, 0, 1.0]])
    grain = cv2.GaussianBlur(rng.normal(0, 30, size), (0, 0), 3)[..., None]
    empty = np.array([112.0, 124.0, 134.0]) + grain
    part = np.zeros(size, np.uint8)
    cv2.circle(part, (330, 550), 200, 1, -1)
    cv2.rectangle(part, (330, 450), (1050, 650), 1, -1)
    cv2.circle(part, (930, 550), 28, 0, -1)
    fade = np.clip((np.arange(size[1]) - 500) / 450.0, 0, 1)[None, :, None]
    blue = (19.0 * (1 - fade) + end_colour * fade)
    metal = np.array([112.0, 124.0, 134.0]) + blue * np.array([1.0, 0.0, -1.0])
    frame = np.where(part[..., None] > 0, metal, empty)
    pic = lambda i: np.clip(cv2.GaussianBlur(i, (0, 0), 1.2) + rng.normal(0, noise, i.shape), 0, 255).astype(np.uint8)  # noqa: E731
    return pic(frame), pic(empty), h


def test_a_handle_paler_towards_its_end_is_followed_to_the_end():
    frame, empty, h = pale_plate(9.0)
    g = V.handle_of(V.part_outline(frame, empty, h, (100.0, 80.0)))
    assert g["x"] == pytest.approx(40.0, abs=0.4) and abs(g["y"]) < 0.3 and abs(g["angle"]) < 0.3
    assert g["hole"] and g["hole"]["from_end"] == pytest.approx(12.0, abs=0.5)


def test_an_end_that_melts_into_the_table_is_refused_not_guessed():
    for seen in (1.0, 3.0, 5.0, 6.0, 7.0):
        frame, empty, h = pale_plate(seen)
        try:
            g = V.handle_of(V.part_outline(frame, empty, h, (100.0, 80.0)))
        except V.VisionError as e:
            assert e.code in ("handle_unclear", "no_handle")
        else:
            assert g["x"] == pytest.approx(40.0, abs=0.5), seen


def test_a_layout_turned_about_another_point_than_its_middle_aligns_at_once(tmp_path, monkeypatch):
    import test_camera

    monkeypatch.setattr(test_camera, "BOX", [-20.0, -12.0, 20.0, 2.0])
    monkeypatch.setattr(test_camera, "EZD", json.dumps({"objects": [
        {"name": "TAG", "text": "FT-000", "box": [-20, -4, 20, 2], "pen": 1},
        {"name": "RATING", "text": "DN50", "box": [-20, -12, 20, -7], "pen": 1}]}).encode())
    env, close = test_camera.make_env(tmp_path, "housing")
    try:
        monkeypatch.setattr(env["ctl"].driver, "layout_center", lambda: (0.0, 0.0))
        c = login(env["client"])
        env["scene"].place_plate(50.0, 20.0, cx=8, cy=-2, angle=28)
        load_first(env, c)
        assert calibrated(c)
        r = c.post("/api/camera/auto-align").json()
        assert r["ok"] and r["steps"] <= 2 and r["scale"] == pytest.approx(1.0, abs=0.02), r
    finally:
        close()


def test_the_outline_shown_for_loading_is_where_the_part_then_lies(fixed_env):
    env, sc = fixed_env, fixed_env["scene"]
    c = login(env["client"])
    load_first(env, c)
    assert calibrated(c)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    sc.place_part(paddle(14, 18, 52), -27, 2, 5)
    c.post("/api/align", json={"dx": 1.0, "dy": 4.0, "angle": 5.0})
    assert c.post("/api/camera/teach", json={"handle": True}).status_code == 200
    c.post("/api/align", json={"dx": 4.0, "dy": 0.0, "angle": -8.0})
    guide = np.array(c.get("/api/camera/placement").json()["guide"][0])
    c.post("/api/align", json={"dx": 1.0, "dy": 4.0, "angle": 5.0})     # back where the part was taught
    taught = np.array(c.get("/api/camera/placement").json()["guide"][0])
    off, h = env["cam"].fresh(1)[0], np.array(env["station"].calibration()["h"])
    part = V.part_outline(off, env["station"]._empty_picture("tag", off)[0], h, FIELD)
    line = V.to_px(h, part["contour"]).astype(np.float32).reshape(-1, 1, 2)
    d = [abs(cv2.pointPolygonTest(line, (float(x), float(y)), True)) for x, y in taught]
    assert max(d) < 12 and np.median(d) < 4, d
    assert np.abs(guide - taught).max() > 20                            # it goes with the alignment


def test_another_hole_than_the_taught_one_moves_nothing(fixed_env):
    """A reflection or an old marking further in, beside the middle: the handle's end counts."""
    env, sc = fixed_env, fixed_env["scene"]
    c = login(env["client"])
    load_first(env, c)
    assert calibrated(c)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    part = paddle(14, 18, 58)
    sc.place_part(part, -27, 2, 5, holes=[(52, 0, 6)])
    c.post("/api/align", json={"dx": 1.0, "dy": 4.0, "angle": 5.0})
    assert c.post("/api/camera/teach", json={"handle": True}).status_code == 200
    want = where_on_handle(env, 58)
    for holes in ([(40, 5, 3)], [(52, 0, 6), (55.5, 5, 3)]):   # only a wrong one; a wrong one nearer to the end
        sc.place_part(part, -30, -2, -8, holes=holes)
        r = c.post("/api/camera/auto-align")
        assert r.status_code == 200 and r.json()["ok"], r.text
        got = where_on_handle(env, 58)
        assert math.hypot(got[0] - want[0], got[1] - want[1]) < 0.8, (holes, want, got)
    # A handle of quite another width is not called this part; no job of the portal's need be loaded.
    t = env["station"].target("tag")
    assert c.post("/api/camera/recognise").json()["template"] == "tag"
    env["station"]._put("target:tag", dict(t, width_mm=30.0), None)
    assert c.post("/api/camera/recognise").json()["template"] is None


def taught_paddle(env, c):
    """A paddle taught by its handle, as the tests above do it. Returns where the layout is on it."""
    sc = env["scene"]
    load_first(env, c)
    assert calibrated(c)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    sc.place_part(paddle(14, 18, 52), -27, 2, 5)
    c.post("/api/align", json={"dx": 1.0, "dy": 4.0, "angle": 5.0})
    assert c.post("/api/camera/teach", json={"handle": True}).status_code == 200
    return where_on_handle(env, 52)


@pytest.mark.parametrize("cx,cy,angle", [(22, -20, 135), (25, 4, 180), (0, 27, -100)])
def test_a_handle_may_point_any_way(fixed_env, cx, cy, angle):
    c = login(fixed_env["client"])
    want = taught_paddle(fixed_env, c)
    fixed_env["scene"].place_part(paddle(14, 18, 52), cx, cy, angle)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200 and r.json()["ok"], r.text
    got = where_on_handle(fixed_env, 52)
    turn = (got[2] - want[2] + 180) % 360 - 180
    assert math.hypot(got[0] - want[0], got[1] - want[1]) < 0.8 and abs(turn) < 0.8, (want, got)


@pytest.mark.parametrize("taught", [False, True])
@pytest.mark.parametrize("angle", [70, 89, 91, -89, -130, 180])
def test_a_plate_may_lie_any_way_round(fixed_env, angle, taught):
    """It looks the same turned by 180 degrees: the nearest turn; just across always the same one."""
    c = login(fixed_env["client"])
    sc = fixed_env["scene"]
    load_first(fixed_env, c)
    assert calibrated(c)
    if taught:
        sc.part_in = False
        assert c.post("/api/camera/empty").status_code == 200
        sc.part_in = True
        sc.place_plate(50.0, 20.0, cx=0, cy=0, angle=0)
        assert c.post("/api/camera/teach", json={"shape": True}).status_code == 200
    sc.place_plate(50.0, 20.0, cx=6, cy=-4, angle=angle)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200 and r.json()["ok"], r.text
    a = fixed_env["ctl"].status()["job"]["align"]
    want = (angle + 87.5) % 180 - 87.5
    assert abs(a["angle"] - want) < 1.0 and math.hypot(a["dx"] - 6, a["dy"] + 4) < 0.8, a


BLANK = [[-25, -12], [25, -12], [25, 12], [-25, 12]]


@pytest.mark.parametrize("shape,holes", [(BLANK, [(20, 7, 3.4)]), (BLANK[:2] + [[25, 5], [18, 12]] + BLANK[3:], [])],
                         ids=["hole", "corner"])
def test_a_hole_or_a_cut_corner_tells_which_way_round_a_plate_lies(fixed_env, shape, holes):
    c = login(fixed_env["client"])
    sc = fixed_env["scene"]
    sc.focus_lights = False
    load_first(fixed_env, c)
    assert calibrated(c)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    sc.place_part(shape, 0, 0, 0, holes)
    assert c.post("/api/camera/teach", json={"shape": True}).status_code == 200
    assert fixed_env["station"].target("tag")["turns"] == "any"
    for angle in (10, -170, 95, -85):
        sc.place_part(shape, 4, -3, angle, holes)
        r = c.post("/api/camera/auto-align")
        assert r.status_code == 200 and r.json()["ok"], (angle, r.text)
        a = fixed_env["ctl"].status()["job"]["align"]["angle"]
        assert abs((a - angle + 180) % 360 - 180) < 1.0, (angle, a)
    if holes:   # the hole covered: not guessed
        before = fixed_env["ctl"].status()["job"]["align"]
        sc.place_part(shape, 4, -3, 20)
        r = c.post("/api/camera/auto-align")
        assert r.status_code == 409 and "which way round" in r.json()["error"], r.text
        assert fixed_env["ctl"].status()["job"]["align"] == before


def test_taught_before_the_hole_counted_a_plate_is_not_turned_far(fixed_env):
    c = login(fixed_env["client"])
    sc, st = fixed_env["scene"], fixed_env["station"]
    sc.focus_lights = False
    load_first(fixed_env, c)
    assert calibrated(c)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    sc.place_part(BLANK, 0, 0, 0)
    assert c.post("/api/camera/teach", json={"shape": True}).status_code == 200
    for key in ("part:TAG", "target:tag"):
        v = st._get(key)
        if v and "ref" in v:
            assert v["ref"]["spot"] is None   # nothing on it
            st._put(key, dict(v, ref={k: x for k, x in v["ref"].items() if k != "spot"}), None)
    sc.place_part(BLANK, 0, 0, 70)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 409 and "is not taught: teach" in r.json()["error"], r.text
    sc.place_part(BLANK, 0, 0, 30)
    assert c.post("/api/camera/auto-align").json()["ok"]


def test_the_lens_may_focus_before_each_measurement(fixed_env, monkeypatch):
    """camera.autofocus measurement: once per measurement, with the red light off; else only for the calibration."""
    c = login(fixed_env["client"])
    st, ctl = fixed_env["station"], fixed_env["ctl"]
    load_first(fixed_env, c)
    asked = []
    monkeypatch.setattr(st.camera, "focus_lens", lambda *a: asked.append(ctl.status()["state"]) or None)
    assert calibrated(c)
    n = len(asked)
    fixed_env["scene"].place_plate(50.0, 20.0, cx=4, cy=2, angle=6)
    assert c.post("/api/camera/auto-align").json()["ok"] and len(asked) == n
    st.focuses = "measurement"
    assert c.post("/api/camera/auto-align").json()["ok"] and asked[n:] == ["Loaded"]


def test_the_log_tells_where_the_time_goes(fixed_env, monkeypatch, caplog):
    c = login(fixed_env["client"])
    st, ctl = fixed_env["station"], fixed_env["ctl"]
    load_first(fixed_env, c)
    assert calibrated(c)
    kept, seen = [], []
    monkeypatch.setattr(st, "_keep", lambda act: kept.append(act) or None)
    real = st._find_part
    monkeypatch.setattr(st, "_find_part", lambda *a: seen.append(ctl.status()["state"]) or real(*a))
    fixed_env["scene"].place_plate(50.0, 20.0, cx=4, cy=2, angle=6)
    with caplog.at_level("INFO"):
        assert c.post("/api/camera/auto-align").json()["ok"]
    assert seen == ["Preview"]   # the red light draws while the part is looked for
    s = kept[-1]["seconds"]
    names = [w for w, _s in s["laps"]]
    assert names[:2] == ["picture without red light", "find the part"] and names.count("move the frame") >= 1
    assert names.count("measure the frame") == names.count("move the frame") + 1
    assert abs(sum(x for _w, x in s["laps"]) - s["all"]) < 0.1 and s["red_pass"] > 0
    assert "where the time went: picture without red light" in caplog.text
    # Not found: off again, as it was before.
    ctl.preview_stop()
    fixed_env["scene"].part_in = False
    assert c.post("/api/camera/auto-align").status_code == 409 and ctl.status()["state"] == "Loaded"


def with_arm(env, monkeypatch, gone_after_s):
    """An arm across the part and the picture's edge, gone that long after the first picture."""
    sc, first = env["scene"], []
    render = type(sc).render   # the class's own: a second call starts anew

    def seen():
        first.append(time.monotonic())
        img = render(sc).copy()
        if time.monotonic() - first[0] < gone_after_s:
            h, w = img.shape[:2]
            # Over the handle too: with that in sight the part is, now and then and rightly, found by it alone.
            cv2.fillPoly(img, [np.array([[0, 0], [w * 9 // 10, 0], [w * 8 // 10, h * 6 // 10], [w // 4, h], [0, h]])], (90, 45, 20))
        return img
    monkeypatch.setattr(sc, "render", seen)


def test_an_arm_in_the_picture_is_waited_for(fixed_env, monkeypatch):
    env = fixed_env
    c = login(env["client"])
    want = taught_paddle(env, c)
    env["scene"].place_part(paddle(14, 18, 52), -20, -6, 20)
    with_arm(env, monkeypatch, 1e9)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 409, r.text            # without waiting: the arm is all it sees
    env["station"]._hands_wait_s = 60.0            # ends as soon as the arm is gone, however slow this computer is
    with_arm(env, monkeypatch, 1.5)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200 and r.json()["ok"], r.text
    got = where_on_handle(env, 52)
    assert math.hypot(got[0] - want[0], got[1] - want[1]) < 0.8, (want, got)


@pytest.mark.parametrize("cx,cy,angle", [(22, -20, 135), (0, 10, 180)])
def test_an_outline_that_fits_one_way_only_may_lie_any_way(fixed_env, cx, cy, angle):
    env, sc = fixed_env, fixed_env["scene"]
    c = login(env["client"])
    load_first(env, c)
    assert calibrated(c)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    odd = [[-26, -12], [26, -12], [26, 4], [0, 12], [-26, 12]]
    sc.place_part(odd, -5, 2, 5)
    c.post("/api/align", json={"dx": -5.0, "dy": 1.0, "angle": 5.0})
    assert c.post("/api/camera/teach", json={"shape": True}).status_code == 200
    want = where_on_handle(env, 0)
    sc.place_part(odd, cx, cy, angle)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200 and r.json()["ok"], r.text
    got = where_on_handle(env, 0)
    assert math.hypot(got[0] - want[0], got[1] - want[1]) < 0.8 and abs((got[2] - want[2] + 180) % 360 - 180) < 0.8, (want, got)


def grained(light, arm, seed=4):
    """A handle part on wood, straight from above (5 px/mm), and the empty table. LIGHT: the colour and slope
    of the light changed since; ARM: something dark across the disc and the picture's edge."""
    h = np.array([[0.2, 0, -100], [0, -0.2, 80], [0, 0, 1]])
    rng = np.random.default_rng(seed)
    wood = np.full((800, 1000, 3), (110, 140, 165), np.float64)
    wood += cv2.GaussianBlur(rng.normal(0, 60, (800, 1000)), (0, 0), sigmaX=12, sigmaY=1.2)[:, :, None]
    out = wood.copy()
    pts = V.to_px(h, [[x - 15, y - 5] for x, y in (V.rotate(x, y, 35) for x, y in paddle(25, 16, 85))]).astype(np.int32)
    cv2.fillPoly(out, [pts], (190, 180, 170))
    out[cv2.circle(np.zeros((800, 1000), np.uint8), tuple(int(q) for q in V.to_px(h, [[V.rotate(75, 0, 35)[0] - 15, V.rotate(75, 0, 35)[1] - 5]])[0]), 13, 1, -1) > 0] *= 0.6
    if arm:
        cv2.fillPoly(out, [np.array([[0, 250], [330, 330], [420, 480], [300, 800], [0, 800]])], (90, 50, 30))
    if light:
        slope = np.linspace(0.75, 1.15, 1000)[None, :, None]
        out = out * slope * np.array([0.85, 1.0, 1.2])
    noisy = lambda i: np.clip(i + rng.normal(0, 2, i.shape), 0, 255).astype(np.uint8)  # noqa: E731
    return noisy(out), noisy(wood), h


@pytest.mark.parametrize("light,arm", [(False, False), (False, True), (True, True)])
def test_a_handle_is_found_by_the_table_s_grain_beside_an_arm(light, arm):
    seen, empty, h = grained(light, arm)
    g = V.handle_like(seen, empty, h, (120.0, 80.0), 16.0, 60.0, 50.0)
    ex, ey = V.rotate(85, 0, 35)
    assert math.hypot(g["x"] - ex + 15, g["y"] - ey + 5) < 0.6 and abs(g["angle"] - 35) < 0.6, g
    assert abs(g["width"] - 16) < 0.7
    with pytest.raises(V.VisionError):
        V.handle_like(empty, empty, h, (120.0, 80.0), 16.0, 60.0, 50.0)          # nothing there
    with pytest.raises(V.VisionError):
        V.handle_like(seen, empty, h, (120.0, 80.0), 30.0, 60.0, 50.0)           # another width


def tried(c, good=True):
    """One place of the guided check: (what it answered, the answer's response)."""
    r = c.post("/api/camera/teach-check")
    assert r.status_code == 200 and r.json()["ok"], r.text
    return r.json()["check"]["step"], c.post("/api/camera/teach-check/answer", json={"good": good})


def test_what_was_taught_is_tried_out_in_three_places(fixed_env):
    c, sc = login(fixed_env["client"]), fixed_env["scene"]
    load_first(fixed_env, c)
    assert calibrated(c)
    assert c.post("/api/camera/teach-check").status_code == 409                 # nothing taught
    taught_paddle(fixed_env, c)
    check = lambda: c.get("/api/camera/teaching").json()["target"]["check"]  # noqa: E731
    assert check() == {"steps": ["shift", "turn", "round"], "done": []}
    step, r = tried(c)                                                          # not moved at all
    assert step is None and r.status_code == 409 and "as before" in r.json()["error"]
    sc.place_part(paddle(14, 18, 52), -12, 8, 8)
    assert c.post("/api/camera/teach-check/answer", json={"good": True}).status_code == 409   # nothing to answer
    step, r = tried(c)
    assert step == "shift" and r.status_code == 200 and r.json()["target"]["check"]["done"] == ["shift"]
    assert tried(c)[0] is None                                                  # the same place counts once
    sc.place_part(paddle(14, 18, 52), 22, -20, 150)
    assert tried(c)[1].json()["target"]["check"]["done"] == ["shift", "round"]
    sc.place_part(paddle(14, 18, 52), -20, -10, 40)
    assert c.post("/api/camera/teach-check").json()["check"]["step"] == "turn"
    c.post("/api/align", json={"dx": 0.0})                                      # moved by hand: not what was measured
    r = c.post("/api/camera/teach-check/answer", json={"good": True})
    assert r.status_code == 409 and "moved since" in r.json()["error"]
    assert tried(c)[1].json()["target"]["check"]["done"] == ["shift", "turn", "round"]
    assert tried(c, good=False)[1].json()["target"]["check"]["done"] == []      # wrong: all of it again
    assert c.post("/api/camera/teach-check/answer", json={"good": "yes"}).status_code == 422


@pytest.mark.parametrize("shape,steps", [
    ([[-26, -12], [26, -12], [26, 4], [0, 12], [-26, 12]], ["shift", "turn", "round"]),
    ([[-28, -8], [28, -8], [28, 8], [-28, 8]], ["shift", "turn"]),
    ([[16 * math.cos(a / 20 * math.pi), 16 * math.sin(a / 20 * math.pi)] for a in range(40)], ["shift", "again"])])
def test_only_turns_that_show_are_asked_for(fixed_env, shape, steps):
    c, sc = login(fixed_env["client"]), fixed_env["scene"]
    load_first(fixed_env, c)
    assert calibrated(c)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    sc.place_part(shape, -5, 2, 5)
    c.post("/api/align", json={"dx": -5.0, "dy": 1.0, "angle": 5.0})
    r = c.post("/api/camera/teach", json={"shape": True})
    assert r.status_code == 200 and r.json()["target"]["check"] == {"steps": steps, "done": []}, r.text
    sc.place_part(shape, 12, 2, 5)
    assert tried(c)[0] == "shift"
    if "again" in steps:
        sc.place_part(shape, -5, 18, 5)
        assert tried(c)[1].json()["target"]["check"]["done"] == steps


def test_a_place_counts_without_knowing_where_it_was_taught():
    from laserportal.backend.camera_station import CameraStation as C
    old = {"kind": "handle"}                                                    # a supplied template
    assert C._check_step(old, [0, 0, 0]) == "shift"
    old["checks"] = [{"step": "shift", "pose": [0, 0, 0]}]
    assert [C._check_step(old, p) for p in ([2, 0, 5], [2, 0, 30], [2, 0, -170], [15, 0, 0])] == [None, "turn", "round", None]


def test_the_demos_next_part_can_answer_every_step_of_the_check():
    """The demo's button stands for the operator's hands: move, turn, turn right round."""
    from laserportal.backend import camera_station as CS

    for _ in range(20):
        scene = Scene(lambda: {"job": None}, field=(120.0, 80.0))
        scene.demo("next_shape")
        was, seen = dict(scene.plate), []
        for _n in range(3):
            scene.demo("next_part")
            seen.append((math.hypot(scene.plate["cx"] - was["cx"], scene.plate["cy"] - was["cy"]),
                         abs((scene.plate["angle"] - was["angle"] + 180.0) % 360.0 - 180.0)))
        assert seen[0][0] >= CS.CHECK_MOVED_MM and seen[1][1] >= 10.0 and seen[2][1] >= CS.CHECK_ROUND_DEG, seen


# ---------------------------------------------------------------- the part recognised is said by itself

def own_part_type(env, job_id, part_type):
    """The job is for a part type of its own (the test source gives every job the same one)."""
    with env["portal"].db.connect() as conn:
        conn.execute("UPDATE job SET part_type = ? WHERE id = ?", (part_type, int(job_id)))


def teach_for(env, c, name, part, how):
    """One more template with a part of its own taught; its job stays loaded."""
    from test_camera import EZD
    admin = {"username": "admin", "role": "admin"}
    c.post("/api/preview/stop")                                               # the fields are read with the red light off
    t = env["portal"].upload_template(name, EZD, admin)
    env["portal"].activate_template(t["id"], admin)
    r = c.post("/api/jobs/from-source", json={"ref": "V1/10", "template_id": t["id"]})
    assert r.status_code == 200, r.text
    job = r.json()
    own_part_type(env, job["id"], name.upper())
    assert c.post("/api/jobs/%d/load" % job["id"]).status_code == 200
    env["scene"].place_part(part, 0, 2, 5)
    c.post("/api/align", json={"dx": 1.0, "dy": 4.0, "angle": 5.0})
    r = c.post("/api/camera/teach", json=how)
    assert r.status_code == 200, r.text
    return job


def test_aligning_says_which_part_was_found(fixed_env):
    env, sc, c = fixed_env, fixed_env["scene"], login(fixed_env["client"])
    taught_paddle(env, c)                                                     # template "tag", by its handle
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200, r.text
    r = r.json()
    assert r["ok"] and r["recognised"] == r["template"] == "tag", r
    p = c.get("/api/camera/placement").json()
    assert p["recognised"] == p["template"] == "tag", p
    teach_for(env, c, "pipe", shape_pipe(), {"shape": True})
    teach_for(env, c, "flange", shape_flange(), {"shape": True})              # loaded from here on
    sc.place_part(shape_flange(), -4, 6, 30)
    assert c.post("/api/camera/measure").json()["recognised"] == "flange"
    # Another taught part lies there: nothing is moved, and it is said which one it is.
    for name, part in (("pipe", shape_pipe()), ("tag", paddle(14, 18, 52))):
        sc.place_part(part, -8, 4, 10)
        before = env["portal"].agent.status()["job"]["align"]
        r = c.post("/api/camera/auto-align")
        assert r.status_code == 409 and r.json()["error"] == \
            "camera: this is part %s (templates %s), but flange is loaded" % (name.upper(), name), r.text
        assert env["portal"].agent.status()["job"]["align"] == before
        assert c.get("/api/camera/placement").json()["recognised"] is None
    sc.place_part([[-20, -20], [20, -20], [20, 20], [-20, 20]], 0, 0, 10)     # none of them: as before
    assert "does not look like the part taught" in c.post("/api/camera/auto-align").text


def test_a_plate_job_names_the_taught_part_that_lies_there_instead(fixed_env):
    env, sc, c = fixed_env, fixed_env["scene"], login(fixed_env["client"])
    plate_job = load_first(env, c)
    assert calibrated(c)
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200, r.text
    r = r.json()
    assert r["ok"] and r["recognised"] is None, r                             # a plate was never taught
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    teach_for(env, c, "flange", shape_flange(), {"shape": True})
    assert c.post("/api/jobs/%d/load" % plate_job["id"], json={"force": True}).status_code == 200
    assert "this is part FLANGE (templates flange), but tag is loaded" in c.post("/api/camera/auto-align").text


def test_a_part_that_fits_another_template_better_is_named_with_that_one(fixed_env):
    """Two parts alike enough to align on either: the marking would go on the wrong one unnoticed."""
    env, sc, c = fixed_env, fixed_env["scene"], login(fixed_env["client"])
    taught_paddle(env, c)
    tag_job = env["portal"].agent.status()["job"]["job_id"]
    wide = paddle(14, 22, 52)                                                 # 22 mm instead of 18: within "the same handle"
    teach_for(env, c, "wide", wide, {"handle": True})
    assert c.post("/api/jobs/%s/load" % tag_job, json={"force": True}).status_code == 200
    for part, name in ((wide, "wide"), (paddle(14, 18, 52), "tag")):
        sc.place_part(part, -20, 2, 5)
        r = c.post("/api/camera/auto-align")
        assert r.status_code == 200, r.text
        assert r.json()["ok"] and r.json()["template"] == "tag" and r.json()["recognised"] == name, r.text
    # The same part for two templates is usual: the loaded one's is named.
    env["station"]._put("target:wide", dict(env["station"].target("tag")), None)
    assert c.post("/api/camera/auto-align").json()["recognised"] == "tag"


# ---------------------------------------------------------------- one part type, several templates

def test_a_part_type_is_taught_once_and_each_template_keeps_only_its_place(fixed_env):
    """Two templates for the same part type: the part is taught with the first; the second only says where
    its layout sits on it. Recognised by part type; teaching the part anew keeps the second one's place."""
    env, sc = fixed_env, fixed_env["scene"]
    c = login(env["client"])
    admin = {"username": "admin", "role": "admin"}
    first = load_first(env, c)
    assert first["part_type"], first
    pt = first["part_type"]
    assert calibrated(c)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    from test_camera import EZD
    t2 = env["portal"].upload_template("second", EZD, admin)
    env["portal"].activate_template(t2["id"], admin)
    jobs = {"first": first["id"]}
    r = c.post("/api/jobs/from-source", json={"ref": "V1/10", "template_id": t2["id"]})
    assert r.status_code == 200 and r.json()["part_type"] == pt, r.text
    jobs["second"] = r.json()["id"]
    names = {"first": c.get("/api/camera/teaching").json()["template"], "second": "second"}

    def put(which, cx, cy, angle):
        """WHICH's job loaded, the pipe put down there (the drawn compartment puts a part of its own in for
        another job: ours goes in after that)."""
        assert c.post("/api/jobs/%d/load" % jobs[which]).status_code == 200
        sc.render()
        sc.place_part(shape_pipe(), cx, cy, angle)

    def aligned(which, cx, cy, angle):
        put(which, cx, cy, angle)
        r = c.post("/api/camera/auto-align")
        assert r.status_code == 200 and r.json()["ok"], r.text
        assert r.json()["recognised"] == names[which] and r.json()["recognised_part"] == pt, r.json()
        return r.json()["align"]

    def near(got, want):
        return abs(got["dx"] - want[0]) < 0.4 and abs(got["dy"] - want[1]) < 0.4 and abs(got["angle"] - want[2]) < 0.6

    # The part with the first template, at one place ...
    put("first", 0, 2, 5)
    c.post("/api/align", json={"dx": 1.0, "dy": 4.0, "angle": 5.0})
    r = c.post("/api/camera/teach", json={"shape": True})
    assert r.status_code == 200 and r.json()["part_type"] == pt and not r.json()["place_only"], r.text
    # ... the second only its place on it, with the part lying elsewhere and turned.
    put("second", -6, -3, -25)
    th = c.get("/api/camera/teaching").json()
    assert th["part_type"] == pt and th["part"]["kind"] == "shape" and not th["linked"], th
    r = c.post("/api/camera/auto-align")                                     # its part, but no place on it yet
    assert r.status_code == 409 and "part %s is taught, but template second has no place on it yet" % pt in r.text, r.text
    c.post("/api/align", json={"dx": -4.0, "dy": -1.0, "angle": -18.0})
    r = c.post("/api/camera/teach")
    assert r.status_code == 200 and r.json()["place_only"] and r.json()["part_type"] == pt, r.text
    th = c.get("/api/camera/teaching").json()
    assert th["linked"] and th["templates"] == sorted(names.values()), th
    # Each template's layout goes where it was taught, wherever the part lies.
    assert near(aligned("first", 0, 2, 5), (1.0, 4.0, 5.0))
    assert near(aligned("second", -6, -3, -25), (-4.0, -1.0, -18.0))
    a1, a2 = aligned("first", 8, 4, 30), aligned("second", 8, 4, 30)
    assert abs(a2["angle"] - a1["angle"] - 7.0) < 0.8, (a1, a2)              # 0° and 7° to the part
    # Recognised as the part type, with both templates.
    w = c.post("/api/camera/recognise").json()
    assert w["part"] == pt and w["templates"] == sorted(names.values()) and w["template"] == "second", w
    # A part unlike it is refused for the place only.
    put("second", 0, 0, 0)
    sc.place_part(shape_flange(), 0, 0, 0)
    r = c.post("/api/camera/teach")
    assert r.status_code == 409 and "does not look like part %s" % pt in r.text, r.text
    # The part taught anew with the first template (lying elsewhere): the second keeps its place on it.
    put("first", 5, -4, 40)
    c.post("/api/align", json={"dx": 2.0, "dy": -1.0, "angle": 40.0})
    assert c.post("/api/camera/teach", json={"shape": True}).status_code == 200
    assert near(aligned("second", -6, -3, -25), (-4.0, -1.0, -18.0))
    # Forgetting one template's teaching keeps the part for the other.
    assert c.delete("/api/camera/target?template=second").status_code == 200
    assert c.post("/api/camera/recognise").json()["templates"] == [names["first"]]
