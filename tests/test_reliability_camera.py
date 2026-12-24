"""The camera at the station after the reliability review: disturbed pictures end in the right place or in a
refusal, never in a wrong place; and somebody presses Stop, Mark or Load while the camera measures."""

import math
import threading
import time

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from laserportal.backend import vision as V  # noqa: E402
from laserportal.backend.camera_scene import camera_matrix  # noqa: E402
from laserportal.backend.service import PortalError  # noqa: E402
from test_camera import FIELD, PLATE, calibrated, env, focus_scene, load_first, login  # noqa: E402,F401

H = np.linalg.inv(camera_matrix((960, 720), FIELD))   # the truth


def px(p):
    return V.to_px(H, p)


def poly(img, mm, colour):
    cv2.fillPoly(img, [px(mm).astype(np.int32)], colour, cv2.LINE_AA)
    return img


def on_plate(pose, mm):
    return [[pose[0] + u, pose[1] + v] for u, v in (V.rotate(x, y, pose[2]) for x, y in mm)]


def reflection(img, mm=(35, 25), r=5):
    cv2.circle(img, tuple(int(v) for v in px([mm])[0]), r, (60, 60, 255), -1, cv2.LINE_AA)
    return img


def gain(img, g):
    return np.clip(img.astype(np.float32) * g, 0, 255).astype(np.uint8)


def glare(img, mm, r=70):
    c = px([mm])[0]
    y, x = np.mgrid[:img.shape[0], :img.shape[1]]
    g = np.exp(-((x - c[0]) ** 2 + (y - c[1]) ** 2) / (2 * r * r)) * 200
    return np.clip(img + g[:, :, None], 0, 255).astype(np.uint8)


def shadow(img, a=-3, b=6, f=0.45):
    m = poly(np.zeros(img.shape[:2], np.uint8), [[a, 60], [b, 60], [b + 20, -60], [a + 20, -60]], 1)
    m = cv2.GaussianBlur(m.astype(np.float32), (9, 9), 0)
    return np.clip(img * (1 - (1 - f) * m[:, :, None]), 0, 255).astype(np.uint8)


def jig(img, pose):
    return poly(img, on_plate(pose, [[-60, -10], [60, -10], [60, -16], [-60, -16]]), (150, 150, 150))


def engraving(img, pose):
    for x in range(-18, 19, 6):
        poly(img, on_plate(pose, [[x - 2, -5], [x + 2, -5], [x + 2, 5], [x - 2, 5]]), (60, 60, 60))
    return img


def ready(env, pose=(9, -6, 8)):  # noqa: F811
    c = login(env["client"])
    env["scene"].place_plate(PLATE[0], PLATE[1], cx=pose[0], cy=pose[1], angle=pose[2])
    job = load_first(env, c)
    calibrated(c)
    return c, job


def align_of(env):  # noqa: F811
    a = env["ctl"].status()["job"]["align"]
    return a["dx"], a["dy"], a.get("angle", 0)


def in_background(fn):
    out = []

    def go():
        try:
            out.append(fn())
        except PortalError as e:
            out.append(e)

    th = threading.Thread(target=go)
    th.start()
    return th, out


def until(cond, seconds=8):
    end = time.time() + seconds
    while not cond() and time.time() < end:
        time.sleep(0.003)
    assert cond()


RED = {   # only while the red light is on
    "reflection": reflection, "reflection beside it": lambda i: reflection(i, (24, 12), 3),
    "two reflections": lambda i: reflection(reflection(i, (50, -30), 4), (-50, 30), 6),
    "brighter": lambda i: gain(i, 1.15), "darker": lambda i: gain(i, 0.85),
    "hand": lambda i: poly(i, [[-55, 38], [-15, 38], [-15, 12], [-55, 12]], (120, 150, 190))}
MUST = ("reflection", "brighter", "darker", "hand", "engraved")   # these are not refused
ALWAYS = {
    "glare": lambda i, p: glare(i, (p[0] + 8, p[1])), "shadow": lambda i, p: shadow(i), "jig": jig, "engraved": engraving,
    "dark": lambda i, p: gain(i, 0.25)}


@pytest.mark.parametrize("name", list(RED) + list(ALWAYS))
@pytest.mark.parametrize("pose", [(9, -6, 8), (-8, 5, -14)], ids=["right", "left"])
def test_a_disturbed_picture_is_aligned_right_or_refused(env, name, pose):  # noqa: F811
    c, _job = ready(env, pose)
    real, ctl = env["scene"].render, env["ctl"]

    def render():
        img = real()
        if name in ALWAYS:
            return ALWAYS[name](img, pose)
        return RED[name](img) if ctl.status()["state"] == "Preview" else img

    env["scene"].render = render
    time.sleep(0.1)
    r = c.post("/api/camera/auto-align")
    a = align_of(env)
    if name in MUST:
        assert r.status_code == 200 and r.json()["converged"], r.text
    if r.status_code == 200 and r.json()["converged"]:
        assert math.hypot(a[0] - pose[0], a[1] - pose[1]) < 0.8 and abs(a[2] - pose[2]) < 1.0, (r.json()["off"], a)
    elif r.status_code != 200:
        assert r.status_code == 409 and a == (0, 0, 0), r.text


def test_a_dot_missing_away_from_focus_height_is_not_called_in_focus():
    sc, cal = focus_scene()
    sc.height_mm = 6.0
    dots = V.find_red_dots(sc.render())
    assert len(dots) == 2
    for one in dots:   # the other one is hidden by the part
        assert V.focus_height([one], cal)["mm"] is None


def test_nothing_is_marked_or_loaded_while_the_camera_measures(env):  # noqa: F811
    """The alignment may be a temporary one meanwhile."""
    c, job = ready(env)
    th, out = in_background(env["station"].auto_align)
    until(lambda: env["portal"].camera_measuring)
    for url, body in (("/api/jobs/%d/mark" % job["id"], {}), ("/api/jobs/%d/load" % job["id"], None),
                      ("/api/align", {"dx": 1, "dy": 0, "angle": 0})):
        r = c.post(url, json=body)
        assert r.status_code == 409 and "camera" in r.json()["error"], (url, r.text)
    th.join()
    assert out[0]["converged"] and not env["portal"].camera_measuring
    c.post("/api/preview/stop")
    assert c.post("/api/jobs/%d/mark" % job["id"], json={}).status_code == 200


@pytest.mark.parametrize("where", ["portal", "machine"])
def test_stop_ends_a_measurement_and_leaves_all_as_it_was(env, where):  # noqa: F811
    c, _job = ready(env)
    c.post("/api/preview/start")   # it is not switched on again after a Stop
    th, out = in_background(env["station"].auto_align)
    until(lambda: align_of(env) != (0, 0, 0))
    if where == "portal":
        assert c.post("/api/stop").status_code == 200
    else:
        env["ctl"].stop()
    th.join(5)
    assert not th.is_alive() and isinstance(out[0], PortalError) and out[0].message == "camera: stopped"
    assert align_of(env) == (0, 0, 0) and env["ctl"].status()["state"] == "Loaded"
    assert not env["portal"].camera_measuring
    assert c.post("/api/camera/auto-align").json()["converged"]   # and the next one runs


def test_a_picture_turned_since_the_calibration_asks_for_a_new_one(env):  # noqa: F811
    c, _job = ready(env)
    assert c.get("/api/camera").json()["calibration_fits"] is True
    env["cam"].rotate = 180   # the same size: it was used as if nothing had changed
    time.sleep(0.1)
    assert c.get("/api/camera").json()["calibration_fits"] is False
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 409 and "calibrate again" in r.json()["error"] and align_of(env) == (0, 0, 0)
