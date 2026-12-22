"""The library of detections: every one of them, with its picture and its numbers."""

import io
import json
import zipfile

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from laserportal.backend import camera_library as L  # noqa: E402
from laserportal.backend.camera_scene import shape_flange, shape_pipe  # noqa: E402

from test_camera import PLATE, calibrated, env, load_first, login  # noqa: E402,F401
from test_camera_parts import pipe  # noqa: E402,F401


def library(c, env, **q):  # noqa: F811
    env["station"].library.flush()
    r = c.get("/api/camera/detections", params=q)
    assert r.status_code == 200, r.text
    return r.json()


def test_good_and_failed_detections_of_a_part_are_kept_with_picture_and_numbers(pipe):  # noqa: F811
    env, c, sc, pt = pipe  # noqa: F811
    sc.place_part(shape_pipe(), 5, -3, 20)
    assert c.post("/api/camera/auto-align").json()["ok"]
    sc.place_part(shape_flange(), 0, 0, 0)
    assert c.post("/api/camera/auto-align").status_code == 409
    got = library(c, env, part=pt)
    assert [(r["action"], r["outcome"]) for r in got["rows"]] == [("auto-align", "refused"), ("auto-align", "ok"), ("teach", "ok")]
    assert got["counts"] == {"ok": 2, "refused": 1} and not got["more"]
    bad, good, _teach = got["rows"]
    d = good["data"]
    assert good["by"] == "admin" and good["template"] == "tag" and d["fit_mm"] < d["limits"]["fit_mm"] and 0.9 < d["area_share"] < 1.1
    assert d["measured"]["ok"] is True and d["steps"] >= 1 and d["first_off"]["mm"] > d["measured"]["off"]["mm"]
    assert d["calibration"]["rms_mm"] is not None and d["taught"]["kind"] == "shape" and d["notes"]
    assert "does not look like" in bad["message"] and "measured" not in bad["data"]
    assert bad["data"]["fit_mm"] > d["fit_mm"]       # what was different this time
    for r in got["rows"]:
        jpg = c.get("/api/camera/detections/%d.jpg" % r["id"])
        img = cv2.imdecode(np.frombuffer(jpg.content, np.uint8), cv2.IMREAD_COLOR)
        green = (img[:, :, 1] > 180) & (img[:, :, 0] < 90) & (img[:, :, 2] < 90)
        assert green.sum() > 100, r                      # the part made out is drawn in
    assert [r["outcome"] for r in library(c, env, part=pt, failed=True)["rows"]] == ["refused"]
    older = library(c, env, part=pt, before=good["id"], limit=1)
    assert [r["action"] for r in older["rows"]] == ["teach"]
    # What was taught, for the part's page.
    assert got["taught"]["outline_points"] > 20 and got["templates"][0]["name"] == "tag" and "f" in got["templates"][0]["place"]
    # In the zip to send as well.
    z = zipfile.ZipFile(io.BytesIO(c.get("/api/reports/logs.zip?pictures=true").content))
    assert len(json.loads(z.read("camera/detections.json"))) == 3
    assert len([n for n in z.namelist() if n.startswith("camera/library/")]) == 3


def test_a_plate_is_kept_under_its_template(env):  # noqa: F811
    c = login(env["client"])
    env["scene"].place_plate(PLATE[0], PLATE[1], cx=3, cy=-2, angle=4)
    load_first(env, c)
    assert c.post("/api/camera/measure").status_code == 409     # not calibrated yet
    assert calibrated(c)
    assert c.post("/api/camera/measure").status_code == 200
    got = library(c, env, template="tag")
    assert [(r["action"], r["part"]) for r in got["rows"]][:1] == [("measure", None)]
    d = got["rows"][0]["data"]
    assert d["looked_for"] == "plate" and d["expected"] == list(PLATE) and d["candidates"][0]["rejected"] is None
    assert abs(d["measured"]["plate"]["w"] - PLATE[0]) < 1.5


def test_only_the_newest_are_kept(env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(L, "KEPT", 3)
    lib = env["station"].library
    row = {"part": "A", "template": "t", "action": "measure", "outcome": "ok", "message": None, "by": None, "data": {"x": np.float64(1.5)}}
    for i in range(5):
        lib.add(dict(row, at=1000.0 + i), lambda: np.zeros((20, 2000, 3), np.uint8))
    lib.add(dict(row, part=None, at=2000.0))
    lib.flush()
    got = lib.rows("A")["rows"]
    assert [r["at"] for r in got] == [1004.0, 1003.0, 1002.0] and got[0]["data"] == {"x": 1.5}
    import os
    assert len(os.listdir(lib.folder)) == 3 and len(lib.rows()["rows"]) == 4
