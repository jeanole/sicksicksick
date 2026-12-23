"""Trying the camera without a laser: calibrated from the printed sheet, the simulated laser's red
light drawn into the pictures of a (here: drawn) real camera that shows none itself."""

import re
import threading
import time

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from laserportal.backend import camera_desk as D  # noqa: E402
from laserportal.backend import vision as V  # noqa: E402
from laserportal.backend.app import create_app  # noqa: E402
from laserportal.backend.camera import Camera, MockSource  # noqa: E402
from laserportal.backend.camera_scene import Scene, frame_corners  # noqa: E402
from laserportal.backend.camera_station import CameraStation  # noqa: E402


from test_camera import BOX, FIELD, PLATE, SteadyClient, load_first, login, make_env  # noqa: E402

S = 10.0   # pixels per mm of the printed sheet


def printed(field):
    """The sheet as printed, drawn from the page itself (its rects), field middle in the middle."""
    img = np.full((int(D.PAGE[1] * S), int(D.PAGE[0] * S), 3), 235, np.uint8)
    for x, y, w, h, white in re.findall(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"( fill="#fff")?/>',
                                        D.sheet_html(field)):
        x, y, w, h = (float(v) * S for v in (x, y, w, h))
        cv2.rectangle(img, (round(x), round(y)), (round(x + w) - 1, round(y + h) - 1), (235,) * 3 if white else (25,) * 3, -1)
    return img


def lay_sheet(img, scene, field):
    """The sheet on the scene's table, as the camera sees it."""
    cx, cy = D.PAGE[0] / 2, 10 + D.USABLE[1] / 2
    page_to_mm = np.array([[1 / S, 0, -cx], [0, -1 / S, cy], [0, 0, 1]])
    to_pic = scene.m @ page_to_mm   # scene.m: mm -> pixels
    sheet = cv2.warpPerspective(printed(field), to_pic, (img.shape[1], img.shape[0]), flags=cv2.INTER_AREA)
    there = cv2.warpPerspective(np.full((int(D.PAGE[1] * S), int(D.PAGE[0] * S)), 255, np.uint8), to_pic,
                                (img.shape[1], img.shape[0]))
    return np.where(there[:, :, None] > 127, sheet, img)


class Desk:
    """A camera over a desk: the table, a part, the sheet. It shows no red light of its own."""

    def __init__(self):
        self.scene = Scene(lambda: {"job": "x"}, field=FIELD, seed=5, mount="housing")
        self.scene.focus_lights = False
        self.scene.place_plate(PLATE[0], PLATE[1], 6.0, -4.0, 8.0)
        self.scene.part_in = False
        self.sheet = False

    def render(self):
        img = self.scene.render()
        return lay_sheet(img, self.scene, FIELD) if self.sheet else img


@pytest.fixture
def desk(tmp_path):
    env, close = make_env(tmp_path, "housing")
    d = Desk()
    cam = Camera(source="usb", make_source=lambda: MockSource(d, 60))
    station = CameraStation(env["portal"], cam, settle_s=0.08, frames=3, tol_deg=0.3, mount="housing",
                            hands_wait_s=0)
    from laserportal.backend.auth import Auth

    client = login(SteadyClient(create_app(env["portal"], Auth(env["db"], 12), ["testclient"], camera=station)))
    client.cam = cam
    yield {**env, "desk": d, "cam": cam, "station": station, "client": client}
    cam.close()
    close()


@pytest.mark.parametrize("field", [(100.0, 100.0), (120.0, 80.0), (300.0, 300.0), (60.0, 60.0)])
def test_the_sheet_fits_the_page_and_is_read_back(field):
    marks = D.sheet_markers(field)
    assert len(marks) == D.COLS * D.ROWS
    pts = np.array(list(marks.values())).reshape(-1, 2)
    assert abs(pts[:, 0]).max() <= min(field[0], D.USABLE[0]) / 2 + 1e-6
    assert abs(pts[:, 1]).max() <= min(field[1], D.USABLE[1]) / 2 + 1e-6
    s = D.find_sheet(printed(field), field)
    assert s["markers"] == 20
    cal = V.fit_calibration(s["px"], s["mm"])
    assert cal["rms_mm"] < 0.1
    # One pixel of the print is 0.1 mm, up is up and right is right.
    mid = V.to_mm(np.array(cal["h"]), [[D.PAGE[0] / 2 * S, (10 + D.USABLE[1] / 2) * S]])[0]
    assert np.linalg.norm(mid) < 0.15
    assert abs(V.mm_per_px(np.array(cal["h"])) - 0.1) < 0.001


def test_calibrated_from_the_sheet_the_frame_is_put_on_the_part(desk):
    c, d = desk["client"], desk["desk"]
    page = c.get("/api/camera/sheet")
    assert page.status_code == 200 and "100 mm" in page.text
    r = c.post("/api/camera/calibrate")             # no sheet there: refused, nothing kept
    assert r.status_code == 409 and "0 of 20 markers" in r.text
    d.sheet = True
    r = c.post("/api/camera/calibrate")             # no job is needed for it
    assert r.status_code == 200, r.text
    cal = r.json()["calibration"]
    assert r.json()["desk"] and cal["sheet"] and cal["points_used"] == 20 and cal["rms_mm"] < 0.2
    d.sheet = False

    load_first(desk, c)
    assert "take the empty field first" in c.post("/api/camera/check-position").text
    assert c.post("/api/camera/empty").status_code == 200
    r = c.post("/api/camera/check-position")        # the empty field is what it is compared with
    assert r.status_code == 200 and not r.json()["moved"]
    d.scene.part_in = True
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200, r.text
    assert r.json()["ok"], r.json()
    st = desk["ctl"].status()
    f = np.array(frame_corners(BOX, st["job"]["align"]))
    assert np.linalg.norm(f.mean(axis=0) - (6.0, -4.0)) < 0.6
    assert abs(st["job"]["align"]["angle"] - 8.0) < 0.8


def test_a_moved_camera_is_noticed_after_the_empty_field(desk):
    c, d = desk["client"], desk["desk"]
    d.sheet = True
    assert c.post("/api/camera/calibrate").status_code == 200
    d.sheet = False
    load_first(desk, c)
    assert c.post("/api/camera/empty").status_code == 200
    d.scene.bump_px = (6.0, 3.0)
    assert c.post("/api/camera/check-position").json()["moved"]


def test_with_a_real_laser_the_desk_sheet_is_neither_offered_nor_believed(desk, monkeypatch):
    c, d, st = desk["client"], desk["desk"], desk["station"]
    d.sheet = True
    assert c.post("/api/camera/calibrate").status_code == 200
    monkeypatch.setattr(desk["ctl"].driver, "name", "ezcad")
    s = c.get("/api/camera").json()
    assert not s["desk"] and s["calibration"] is None
    page = c.get("/api/camera/sheet")               # the printed sheet for the red light, not the desk's
    assert page.status_code == 200 and "Kamera-Einmessblatt" in page.text and "100 mm (cm)" in page.text
    img = np.full((720, 960, 3), 200, np.uint8)
    end = time.monotonic() + 2.0                    # the light asks the laser every 50 ms, in a thread of its own
    while st.desk_light(img) is not img and time.monotonic() < end:
        time.sleep(0.05)
    assert st.desk_light(img) is img                # the pictures are left alone
    load_first(desk, c)
    assert "not calibrated yet" in c.post("/api/camera/measure").text


def test_the_demos_drawn_camera_has_no_desk_test(desk, tmp_path):
    sc = Scene(lambda: {}, field=FIELD)
    cam = Camera(source="mock", scene=sc)
    assert CameraStation(desk["portal"], cam).desk is False and cam.overlay is None


# ------------------------------------------------------------------------------ the autofocus lens

class FakeCap:
    """A USB camera with an autofocus lens, as DirectShow shows it: 0 = far end; autofocus finds 114."""

    def __init__(self, autofocus=True):
        self.p, self.calls, self.af, self.grey = {}, [], autofocus, 90

    def isOpened(self):
        return True

    def set(self, k, v):
        self.calls.append(k)
        if k == cv2.CAP_PROP_AUTOFOCUS:
            if self.af and v:
                self.p[cv2.CAP_PROP_FOCUS] = 114.0
            self.p[k] = v
            return self.af
        self.p[k] = v
        return True

    def get(self, k):
        return self.p.get(k, 0.0) if self.af or k != cv2.CAP_PROP_FOCUS else -1.0

    def read(self):
        import time
        time.sleep(0.005)
        return True, np.full((48, 64, 3), self.grey, np.uint8)

    def release(self):
        pass


@pytest.fixture
def usb(monkeypatch):
    from laserportal.backend import camera as C

    cap = FakeCap()
    monkeypatch.setattr(cv2, "VideoCapture", lambda *a: cap)
    monkeypatch.setattr(C, "FOCUS_S", 0.1)
    monkeypatch.setattr(C, "LENS_S", 0.02)
    cams = []

    def make():
        cams.append(Camera(source="usb", width=64, height=48))
        return cams[-1]
    yield make, cap
    for c in cams:
        c.close()


def test_the_lens_focuses_once_and_is_locked_there(usb):
    make, cap = usb
    cam = make()
    assert cam.focus_lens() == 114.0
    assert cap.p[cv2.CAP_PROP_AUTOFOCUS] == 0 and cap.p[cv2.CAP_PROP_FOCUS] == 114.0
    # The compressed format is asked for after the size: setting the size puts it back on some cameras.
    assert cap.calls.index(cv2.CAP_PROP_FOURCC) > cap.calls.index(cv2.CAP_PROP_FRAME_HEIGHT)


def test_a_calibrated_lens_goes_back_to_its_place(usb):
    make, cap = usb
    cam = make()
    cam.lens = 87.0                                # as the calibration says
    cam.frame()
    assert cap.p[cv2.CAP_PROP_FOCUS] == 87.0 and cap.p[cv2.CAP_PROP_AUTOFOCUS] == 0
    assert cam.focus_lens() == 114.0               # a new calibration ...
    cam.lock_lens(87.0)                            # ... failed: the old one counts
    cam.fresh(2)
    assert cap.p[cv2.CAP_PROP_FOCUS] == 87.0 and cam.lens == 87.0


def test_a_lens_that_tells_no_place_is_focused_for_calibrating_only(usb):
    make, cap = usb
    cap.get = lambda k: 0.0                        # the driver does not say where the lens is
    cam = make()
    cam.focus_first = False                        # calibrated
    cam.frame()
    assert cap.p[cv2.CAP_PROP_AUTOFOCUS] == 0
    assert cam.focus_lens() is None and cap.p[cv2.CAP_PROP_AUTOFOCUS] == 0 and not cam.focus_first


def test_a_slow_laser_never_holds_up_the_camera():
    import threading
    import time

    calls, go, hangs = [], threading.Event(), threading.Event()

    def status():
        calls.append(1)
        if len(calls) > 1:
            hangs.set()
            go.wait(5)
        return {"driver": "ezcad", "state": "Idle"}

    light = D.DeskLight(status, lambda: None, ".")
    frame = np.zeros((4, 4, 3), np.uint8)
    t0 = time.monotonic()
    for _ in range(200):
        light(frame)
    took = time.monotonic() - t0
    light._asking.join(5)                          # answered, however late a busy machine runs its thread
    light._ask_at = 0.0                            # time to ask again: it hangs now
    light(frame)
    assert hangs.wait(5)
    t0 = time.monotonic()
    for _ in range(200):
        assert light(frame) is frame
    took += time.monotonic() - t0
    go.set()
    assert took < 1.0 and len(calls) == 2


def test_a_camera_without_autofocus_is_left_alone(usb):
    make, cap = usb
    cap.af = False
    assert make().focus_lens() is None


def test_a_camera_that_sends_nothing_is_named(usb):
    """DirectShow then hands out empty pictures: they were shown as a black live picture."""
    import time

    make, cap = usb
    cam = make()
    cam.frame()
    cap.grey = 0
    end = time.monotonic() + 5
    while not (cam.status()["error"] or "").count("plug it in again") and time.monotonic() < end:
        cam._want()
        time.sleep(0.05)
    assert "sends no pictures" in (cam.status()["error"] or "")


def test_the_full_picture_is_the_default_and_a_size_set_before_stays(tmp_path):
    import json

    from laserportal.app_config import AppConfig

    for camera, size in (({"source": "usb"}, (3264, 2448)), ({"source": "usb", "width": 1280, "height": 720}, (1280, 720))):
        p = tmp_path / "settings.json"
        p.write_text(json.dumps({"camera": camera}))
        c = AppConfig.load(str(p)).portal().camera
        assert (c["width"], c["height"], c["fps"]) == (*size, 15)


def test_the_median_picture_is_the_same_as_before(desk):
    rng = np.random.default_rng(4)
    for n in (1, 3, 4, 5):
        frames = [rng.integers(0, 256, (20, 30, 3), np.uint8) for _ in range(n)]
        assert (desk["station"]._median(frames) == np.median(np.stack(frames), axis=0).astype(np.uint8)).all()


def test_what_was_taught_at_the_desk_is_not_used_with_the_real_laser(tmp_path, monkeypatch):
    env, close = make_env(tmp_path, "housing")
    try:
        st = env["station"]
        desk = {"on": True}
        monkeypatch.setattr(CameraStation, "desk", property(lambda self: desk["on"]))
        c = login(env["client"])
        env["scene"].place_plate(PLATE[0], PLATE[1], 6.0, -4.0, 8.0)
        load_first(env, c)
        st._put("target:tag", {"kind": "handle", "desk": True}, None)
        assert c.post("/api/camera/empty").status_code == 200
        assert st.target("tag") and st._empty_record("tag")[0]
        desk["on"] = False
        assert st.target("tag") is None and st._empty_record("tag") == (None, None)
    finally:
        close()


@pytest.mark.parametrize("tick_s", [0, 0.1])
def test_a_picture_with_the_light_from_before_is_not_taken_for_a_new_one(monkeypatch, tick_s):
    """On a busy computer the laser's answer comes late: a picture drawn meanwhile shows the light where
    it was, and does not count as taken after the change. TICK_S: a clock that moves in steps, as on
    Windows (16 ms), where before and after can read the same."""
    if tick_s:
        real = time.monotonic
        monkeypatch.setattr(time, "monotonic", lambda: real() // tick_s * tick_s)
    now = {"at": 0}

    class Light:
        as_of = None

        def __call__(self, frame):
            if late.is_set():      # still what was heard before the change
                return np.full_like(frame, 10)
            self.as_of = time.monotonic()
            return np.full_like(frame, 10 + now["at"])

    late = threading.Event()
    light = Light()
    cam = Camera(source="usb", make_source=lambda: MockSource(Desk(), 60))
    cam.overlay = light
    try:
        cam.fresh(1)
        late.set()
        now["at"] = 50
        threading.Timer(0.4, late.clear).start()
        t0 = time.monotonic()
        assert cam.fresh(1)[0][0, 0, 0] == 60 and time.monotonic() - t0 > 0.3
        light.as_of = None          # no simulated laser: never waited for
        late.set()
        t0 = time.monotonic()
        cam.fresh(1)
        assert time.monotonic() - t0 < 0.3
    finally:
        cam.close()
