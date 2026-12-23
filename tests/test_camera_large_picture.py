"""Calibrating at a high camera resolution: burnt crosses in pieces, a camera that shook, and the picture format."""
import cv2
import numpy as np
import pytest

from laserportal.backend import vision as V
from laserportal.backend.camera import Camera, UsbSource
from laserportal.common.target import burn_target

SIZE = (3264, 2448)
PX_PER_MM = 14.0
TARGET = burn_target(100, 80)


def pictures(gaps=0.0, shake=(0.0, 0.0)):
    """Brushed metal before and after burning. GAPS: this share of each line did not take. SHAKE: px."""
    rng = np.random.default_rng(4)
    w, h = SIZE
    steel = cv2.GaussianBlur(rng.normal(0, 1, (h // 2, w // 2)).astype(np.float32), (0, 0), sigmaX=0.8, sigmaY=9)
    steel = cv2.resize(110 + steel * (16 / steel.std()), SIZE, interpolation=cv2.INTER_CUBIC)
    burnt, arm = np.zeros((h, w), np.uint8), TARGET["arm"] * PX_PER_MM
    for x, y in TARGET["points"]:
        c = np.array([w / 2 + x * PX_PER_MM, h / 2 - y * PX_PER_MM])
        for d in (np.array([arm, 0.0]), np.array([0.0, arm])):
            for i in range(12):
                if rng.random() >= gaps:
                    a, b = (c - d + 2 * d * k / 12 for k in (i, i + 1))
                    cv2.line(burnt, tuple(int(v * 16) for v in a), tuple(int(v * 16) for v in b), 255, 2, cv2.LINE_AA, 4)
    out = []
    for img, (dx, dy) in ((steel, (0, 0)), (steel - 60 * (burnt / np.float32(255)), shake)):
        img = cv2.warpAffine(cv2.GaussianBlur(img, (0, 0), 0.8), np.float32([[1, 0, dx], [0, 1, dy]]), SIZE,
                             flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        img = np.clip(img + rng.normal(0, 1.5, img.shape), 0, 255).astype(np.uint8)
        out.append(cv2.cvtColor(img, cv2.COLOR_GRAY2BGR))
    return out


def off_px(m):
    """How far the crosses were read from where they were burnt (pixels of the picture before), at most."""
    want = np.array(m["mm"]) * [PX_PER_MM, -PX_PER_MM] + [SIZE[0] / 2, SIZE[1] / 2]
    return float(np.linalg.norm(np.array(m["px"]) - want, axis=1).max())


def test_crosses_in_pieces_are_put_together():
    before, after = pictures(gaps=0.3)
    alone = V.match_target(V.find_crosses(before, after), TARGET)
    assert alone["found"] < alone["of"]                # in pieces: some not made out at all
    seen, m = V.read_target(before, after, TARGET)
    assert m["found"] == m["of"] == len(seen) and m["join"] > 0 and off_px(m) < 12, m


def test_a_shake_between_the_pictures_is_taken_out():
    before, after = pictures(shake=(1.6, -1.1))
    seen, m = V.read_target(before, after, TARGET)
    assert m["found"] == m["of"] and off_px(m) < 0.6, m


def test_nothing_burnt_is_still_refused():
    before, _ = pictures()
    with pytest.raises(V.VisionError):
        V.read_target(before, before.copy(), TARGET)


class Cap:
    """A camera that takes the compressed format only when it is asked for before the size (NEVER: not even then)."""

    def __init__(self, never=False):
        self.never, self.fourcc, self.asked, self.sizes = never, "YUY2", 0, 0

    def isOpened(self):
        return True

    def set(self, k, v):
        if k == cv2.CAP_PROP_FOURCC:
            self.asked += 1
        if k == cv2.CAP_PROP_FRAME_HEIGHT:
            self.sizes += 1
            self.fourcc = "MJPG" if self.asked and not self.never else "YUY2"
        return True

    def get(self, k):
        return float(cv2.VideoWriter_fourcc(*self.fourcc)) if k == cv2.CAP_PROP_FOURCC else 0.0

    def release(self):
        pass


@pytest.mark.parametrize("never", [False, True])
def test_the_compressed_format_is_checked(monkeypatch, caplog, never):
    cap = Cap(never)
    monkeypatch.setattr(cv2, "VideoCapture", lambda *a: cap)
    with caplog.at_level("INFO", logger="laserportal.camera"):
        UsbSource(0, 3264, 2448, 15, focus_first=False).open()
    assert cap.asked == cap.sizes == 2
    assert ("format YUY2, not MJPG" in caplog.text) == never and ("format MJPG" in caplog.text) != never


def test_the_uncompressed_format_can_be_chosen(monkeypatch, caplog):
    """YUY2: asked for, no rate that it cannot reach, more time for the pictures, and told in the status."""
    cap = Cap(never=True)
    cap.keys = []
    ask = cap.set
    cap.set = lambda k, v: (cap.keys.append((k, v)), ask(k, v))[1]
    cap.read = lambda: (True, np.full((48, 64, 3), 90, np.uint8))
    monkeypatch.setattr(cv2, "VideoCapture", lambda *a: cap)
    cam = Camera(source="usb", width=3264, height=2448, fmt="YUY2")
    cam.focus_first = False
    try:
        with caplog.at_level("INFO", logger="laserportal.camera"):
            cam.fresh(1)
        assert cam.status()["format"] == "YUY2" and cam.patience > 1
    finally:
        cam.close()
    assert (cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"YUY2")) in cap.keys
    assert cv2.CAP_PROP_FPS not in [k for k, _v in cap.keys]
    assert "format YUY2: large pictures come slowly" in caplog.text and "not YUY2" not in caplog.text
    with pytest.raises(ValueError):
        Camera(source="usb", fmt="H264")
