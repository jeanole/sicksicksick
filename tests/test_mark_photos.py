"""A photo of the part after each marking, kept with the marking."""

import os
import time

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from laserportal.backend import photos  # noqa: E402
from laserportal.backend.__main__ import copy_photos  # noqa: E402
from laserportal.backend.camera import CameraError  # noqa: E402

from test_camera import fixed_env, load_first, login  # noqa: E402,F401


def mark(env, client):
    """Mark the first position; its attempt once the result and the photo are through."""
    job = load_first(env, client)
    r = client.post("/api/jobs/%d/mark" % job["id"], json={})
    assert r.status_code == 200, r.text
    seen, end = [], time.time() + 20
    while time.time() < end:
        a = client.get("/api/jobs/%d" % job["id"]).json()["attempts"][0]
        seen.append(a["photo"])
        if a["result"] and a["photo"] != "pending":
            return a, seen
        time.sleep(0.05)
    raise AssertionError("no result: %s" % a)


def test_a_marking_has_its_photo(fixed_env):
    c = login(fixed_env["client"])
    a, seen = mark(fixed_env, c)
    assert a["result"] == "marked" and a["photo"] is True and "pending" in seen
    r = c.get("/api/marks/%s/photo.jpg" % a["run"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
    assert img.shape == fixed_env["cam"].fresh(1)[0].shape
    assert c.get("/api/history").json()[0]["photo"] is True
    assert not [n for n in os.listdir(fixed_env["portal"].photos.folder) if not n.endswith(".jpg")]


def test_only_signed_in_and_only_photos(fixed_env):
    c = fixed_env["client"]
    assert c.get("/api/marks/abc/photo.jpg").status_code == 401
    login(c)
    for name in ("abc", "..%5Cportal", "a.b"):
        assert c.get("/api/marks/%s/photo.jpg" % name).status_code == 404


def test_a_camera_that_fails_never_disturbs_the_marking(fixed_env, monkeypatch):
    def broken(*a, **k):
        raise CameraError("no picture")

    monkeypatch.setattr(fixed_env["cam"], "fresh", broken)
    a, _seen = mark(fixed_env, login(fixed_env["client"]))
    assert a["result"] == "marked" and a["photo"] is False


def test_none_without_the_setting_or_with_the_disk_nearly_full(fixed_env, monkeypatch):
    c = login(fixed_env["client"])
    monkeypatch.setattr(photos, "MIN_FREE_BYTES", 1 << 62)
    assert mark(fixed_env, c)[0]["photo"] is False


def test_none_when_switched_off(fixed_env):
    fixed_env["portal"].photos.camera = None
    a, seen = mark(fixed_env, login(fixed_env["client"]))
    assert a["result"] == "marked" and set(seen) == {False}


class StillCamera:
    enabled = True

    def keep_on(self, seconds):
        pass

    def fresh(self, n, skip=0):
        return [np.zeros((8, 8, 3), np.uint8)]


@pytest.mark.parametrize("att, kept", [
    ({"result": "marked", "finished_at": None}, True),
    ({"result": "stopped", "slots": [{"result": "stopped"}, {"result": "not_fired"}]}, True),
    ({"result": "failed", "slots": [{"result": "not_fired"}]}, False),   # the laser never fired
    ({"result": "marked", "finished_at": 1000.0}, False),                # learnt long after: another part may lie there
])
def test_what_gets_a_photo(tmp_path, att, kept):
    p = photos.MarkPhotos(str(tmp_path / "photos"))
    p.camera = StillCamera()
    p.expect("run1")
    assert p.state("run1") == "pending"
    p.take("run1", att)
    end = time.time() + 5
    while p.state("run1") == "pending" and time.time() < end:
        time.sleep(0.01)
    assert p.state("run1") is kept


def test_the_share_gets_each_photo_once(tmp_path):
    src, dst = tmp_path / "photos", tmp_path / "share" / "photos"
    assert copy_photos(str(src), str(dst)) == 0
    src.mkdir()
    (src / "a.jpg").write_bytes(b"1")
    (src / "b.part").write_bytes(b"2")
    assert copy_photos(str(src), str(dst)) == 1
    (src / "c.jpg").write_bytes(b"3")
    assert copy_photos(str(src), str(dst)) == 1
    assert sorted(os.listdir(str(dst))) == ["a.jpg", "c.jpg"]


def test_a_photo_that_cannot_be_copied_stops_no_backup(tmp_path, monkeypatch, capsys):
    from laserportal.backend import __main__ as M

    src, dst = tmp_path / "photos", tmp_path / "share"
    src.mkdir()
    for n in ("a.jpg", "b.jpg"):
        (src / n).write_bytes(b"x")
    real = M.shutil.copy2

    def copy2(a, b):
        if a.endswith("a.jpg"):
            raise OSError("locked")
        return real(a, b)

    monkeypatch.setattr(M.shutil, "copy2", copy2)
    assert copy_photos(str(src), str(dst)) == 1
    assert "not copied: 1" in capsys.readouterr().err
