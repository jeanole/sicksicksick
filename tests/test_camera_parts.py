"""Taught parts under Templates: which there are, which template is for which, and deleting one."""

import json

import pytest

pytest.importorskip("cv2")

from laserportal.backend.camera_scene import shape_pipe  # noqa: E402

from test_camera import EZD, PLATE, calibrated, env, load_first, login  # noqa: E402,F401

OTHER = json.dumps({"objects": [{"name": "TAG", "text": "FT-000", "box": [-15, -7, 15, 7], "pen": 1}]}).encode()
ADMIN = {"username": "admin", "role": "admin"}


def template(env, name, data):  # noqa: F811
    t = env["portal"].upload_template(name, data, ADMIN)
    env["portal"].activate_template(t["id"], ADMIN)
    return t


@pytest.fixture
def pipe(env):  # noqa: F811
    """Template "tag" with its part, a pipe, taught for the job's part type."""
    c, sc = login(env["client"]), env["scene"]
    sc.place_plate(PLATE[0], PLATE[1], cx=0, cy=0, angle=0)
    load_first(env, c)
    assert calibrated(c)
    sc.place_part(shape_pipe(), 0, 2, 5)
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    sc.part_in = True
    c.post("/api/align", json={"dx": 1.0, "dy": 4.0, "angle": 5.0})
    r = c.post("/api/camera/teach", json={"shape": True})
    assert r.status_code == 200, r.text
    assert r.json()["part_type"]
    return env, c, sc, r.json()["part_type"]


def connect(c, template, part):
    return c.put("/api/camera/connection", json={"template": template, "part": part})


def test_taught_parts_with_their_outline_and_templates(pipe):
    _env, c, _sc, pt = pipe
    got = c.get("/api/camera/parts").json()
    assert got["own"] == [] and [p["part"] for p in got["parts"]] == [pt]
    p = got["parts"][0]
    assert p["kind"] == "shape" and p["templates"] == [{"name": "tag", "placed": True}] and 20 <= len(p["points"]) <= 180
    xs = [x for x, _y in p["points"]]
    assert 60 < max(xs) - min(xs) < 68   # the pipe is 64 mm long


def test_a_template_with_the_same_layout_takes_the_place_over(pipe):
    env, c, _sc, pt = pipe  # noqa: F811
    template(env, "twin", EZD)
    r = connect(c, "twin", pt)
    assert r.status_code == 200 and r.json()["linked"] and not r.json()["place_missing"], r.text
    a, b = env["station"].target("tag"), env["station"].target("twin")
    assert (a["f"], a["a"], a["part"]) == (b["f"], b["a"], b["part"]) and "checks" not in b
    # Back to a plate: the part and the other template keep what they have.
    r = connect(c, "twin", None)
    assert r.status_code == 200 and r.json()["target"] is None and not r.json()["linked"]
    assert env["station"].target("tag") == a and c.get("/api/camera/parts").json()["parts"][0]["part"] == pt


def test_another_layout_is_connected_and_only_its_place_taught(pipe):
    env, c, sc, pt = pipe  # noqa: F811
    t = template(env, "other", OTHER)
    r = connect(c, "other", pt)
    assert r.status_code == 200 and r.json()["place_missing"] and r.json()["part_type"] == pt and not r.json()["linked"], r.text
    assert {"name": "other", "placed": False} in c.get("/api/camera/parts").json()["parts"][0]["templates"]
    job = c.post("/api/jobs/from-source", json={"ref": "V1/10", "template_id": t["id"]}).json()
    assert [j["id"] for j in c.get("/api/jobs?template_id=%d" % t["id"]).json()] == [job["id"]]
    with env["portal"].db.connect() as conn:   # the job's own part type is another one: the connection counts
        conn.execute("UPDATE job SET part_type = 'SOMETHING' WHERE id = ?", (job["id"],))
        conn.execute("UPDATE template SET plate_width_mm = 50, plate_height_mm = 20 WHERE id = ?", (t["id"],))
    assert c.post("/api/jobs/%d/load" % job["id"], json={"force": True}).status_code == 200
    sc.place_part(shape_pipe(), -6, -3, -25)
    c.post("/api/camera/empty")   # with the part in: taken again below
    sc.part_in = False
    assert c.post("/api/camera/empty").status_code == 200
    sc.part_in = True
    r = c.post("/api/camera/auto-align")       # never a plate meanwhile, though the template has a plate size
    assert r.status_code == 409 and "has no place on it yet" in r.text, r.text
    c.post("/api/align", json={"dx": -4.0, "dy": -1.0, "angle": -18.0})
    r = c.post("/api/camera/teach")
    assert r.status_code == 200 and r.json()["place_only"] and r.json()["part_type"] == pt, r.text
    th = c.get("/api/camera/teaching?template=other").json()
    assert th["linked"] and not th["place_missing"]
    r = c.post("/api/camera/auto-align")
    assert r.status_code == 200 and r.json()["ok"], r.text


def test_deleting_a_part_frees_its_templates(pipe):
    env, c, _sc, pt = pipe  # noqa: F811
    template(env, "twin", EZD)
    template(env, "other", OTHER)
    assert connect(c, "twin", pt).status_code == connect(c, "other", pt).status_code == 200
    r = c.delete("/api/camera/part", params={"part": pt})
    assert r.status_code == 200 and r.json() == {"parts": [], "own": []}
    for n in ("tag", "twin", "other"):
        assert env["station"].target(n) is None and not c.get("/api/camera/teaching?template=" + n).json()["place_missing"]
    assert c.delete("/api/camera/part", params={"part": pt}).status_code == 404


def test_what_cannot_be_connected_is_refused(pipe):
    _env, c, _sc, pt = pipe
    assert connect(c, "tag", "NO SUCH PART").status_code == 404
    assert connect(c, "no-such-template", pt).status_code == 404
    assert connect(c, "", pt).status_code == connect(c, "tag", 5).status_code == 422
    before = c.get("/api/camera/parts").json()
    assert connect(c, "tag", pt).status_code == 200 and c.get("/api/camera/parts").json() == before   # nothing to change
