"""Local source (Orders screen), templates filled from it, and several plates in one run."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from laserportal.agent.api import create_app as create_agent_app
from laserportal.agent.controller import Controller
from laserportal.agent.drivers.mock import MockDriver
from laserportal.backend.agent_client import AgentClient
from laserportal.backend.app import create_app
from laserportal.backend.auth import Auth
from laserportal.backend.db import Database
from laserportal.backend.service import Portal
from laserportal.backend.source import LocalSource

KEY = "k"
PLATE = json.dumps({"objects": [{"name": "TAG"}, {"name": "RATING"}]}).encode()


@pytest.fixture
def env(tmp_path):
    tdir = tmp_path / "templates"
    tdir.mkdir()
    driver = MockDriver(mark_seconds=0.15, red_light_seconds=0.02)
    ctl = Controller(driver, str(tdir), input_poll_seconds=0, call_timeout=5)
    db = Database(str(tmp_path / "portal.sqlite"))
    auth = Auth(db, 12)
    portal = Portal(db, AgentClient(api_key=KEY, http=TestClient(create_agent_app(ctl, KEY))), LocalSource(db),
                    str(tdir), field_width_mm=100, field_height_mm=60)
    auth.create_user("admin", "admin-pass", "admin")
    auth.create_user("op", "operator-pass", "operator")
    c = TestClient(create_app(portal, auth, ["testclient"]))
    ctl.connect()
    yield {"c": c, "driver": driver, "portal": portal, "db": db, "ctl": ctl}
    portal.stop_background()
    ctl.shutdown()


def login(c, user="admin", pw="admin-pass"):
    assert c.post("/api/login", json={"username": user, "password": pw}).status_code == 200
    return c


def make_template(c, layout=True):
    t = c.post("/api/templates", data={"name": "tag_plate"}, files={"file": ("t.ezd", PLATE)}).json()
    r = c.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "TAG", "source_column": "tag", "max_length": 20},
        {"object_name": "RATING", "source_column": "=DN{dn} PN{pn}", "max_length": 20},
    ])
    assert r.status_code == 200, r.text
    if layout:
        r = c.put("/api/templates/%d/layout" % t["id"],
                  json={"plate_width_mm": 40, "plate_height_mm": 20, "gap_mm": 5})
        assert r.status_code == 200 and r.json()["layout"]["capacity"] == 4  # 2 x 2 in 100 x 60 mm
    assert c.post("/api/templates/%d/activate" % t["id"]).status_code == 200, r.text
    return t


def add_order(c, n=3, order="V26-9", part="TAG"):
    r = c.post("/api/source/orders", json={"order_no": order, "part_type": part, "positions": [
        {"position": str(10 * (i + 1)), "values": {"tag": "FT-%d" % (101 + i), "dn": str(50 * (i + 1)), "pn": "16"}}
        for i in range(n)]})
    assert r.status_code == 200, r.text


def wait_job(c, job_id, status, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        j = c.get("/api/jobs/%d" % job_id).json()
        if j["status"] == status:
            return j
        time.sleep(0.03)
    raise AssertionError("job %d is %s, expected %s" % (job_id, j["status"], status))


def test_entry_with_chosen_template_fills_from_database(env):
    c = login(env["c"])
    t = make_template(c)
    add_order(c, 1)
    q = c.get("/api/queue").json()
    assert q["source"] == "local" and [r["ref"] for r in q["records"]] == ["V26-9/10"]
    assert q["records"][0]["default_template_id"] is None  # part type not assigned: the user picks
    job = c.post("/api/jobs/from-source", json={"ref": "V26-9/10", "template_id": t["id"]}).json()
    assert job["values"] == {"TAG": "FT-101", "RATING": "DN50 PN16"}
    assert c.post("/api/jobs/%d/load" % job["id"]).status_code == 200
    assert c.post("/api/jobs/%d/mark" % job["id"], json={}).status_code == 200
    wait_job(c, job["id"], "Marked")
    assert env["driver"].marks[-1] == {"TAG": "FT-101", "RATING": "DN50 PN16"}
    # a marked entry leaves the queue, and stays listed with closed entries
    assert c.get("/api/queue").json()["records"] == []
    items = c.get("/api/source/items", params={"closed": True}).json()
    assert items[0]["open"] is False and items[0]["job_status"] == "Marked"


def test_part_type_assignment_is_the_default(env):
    c = login(env["c"])
    t = make_template(c)
    c.put("/api/part-types/TAG", json={"template_name": "tag_plate"})
    add_order(c, 1)
    assert c.get("/api/queue").json()["records"][0]["default_template_id"] == t["id"]
    job = c.post("/api/jobs/from-source", json={"ref": "V26-9/10"}).json()
    assert job["template"]["id"] == t["id"]


def test_several_plates_side_by_side_in_one_run(env):
    c = login(env["c"])
    t = make_template(c)
    add_order(c, 5)
    refs = [r["ref"] for r in c.get("/api/queue").json()["records"]]
    out = c.post("/api/batches", json={"refs": refs, "template_id": t["id"]}).json()
    assert out["capacity"] == 4 and len(out["batches"]) == 2  # 5 plates: a run of 4, then 1
    b = c.get("/api/batches/%d" % out["batches"][0]).json()
    assert [(j["slot"], j["dx"], j["dy"]) for j in b["jobs"]] == [(0, 0, 0), (1, 45, 0), (2, 0, -25), (3, 45, -25)]
    assert b["next_batch_id"] == out["batches"][1]

    st = c.post("/api/batches/%d/load" % b["id"]).json()
    assert st["state"] == "Loaded" and len(st["job"]["slots"]) == 4
    assert c.get("/api/batches/%d/preview" % b["id"]).headers["content-type"].startswith("image/svg")
    r = c.post("/api/batches/%d/mark" % b["id"], json={})
    assert r.status_code == 200 and r.json()["plates"] == 4
    for j in b["jobs"]:
        wait_job(c, j["id"], "Marked")
    d = env["driver"]
    assert [m["TAG"] for m in d.marks] == ["FT-101", "FT-102", "FT-103", "FT-104"]
    assert d.mark_offsets == [(0, 0), (45, 0), (0, -25), (45, -25)]
    # every plate has its own log entries under one run id
    hist = c.get("/api/history").json()
    assert len(hist) == 4 and len({h["attempt_id"].split(".")[0] for h in hist}) == 1
    assert c.get("/api/batches/%d" % b["id"]).json()["next_batch_id"] == out["batches"][1]
    # the second run holds the fifth plate
    b2 = c.get("/api/batches/%d" % out["batches"][1]).json()
    assert [j["values"]["TAG"] for j in b2["jobs"]] == ["FT-105"]


def test_stopped_run_keeps_unfired_plates_open_and_reloads_only_those(env):
    c = login(env["c"])
    t = make_template(c)
    add_order(c, 3)
    env["driver"].mark_seconds = 0.5
    refs = [r["ref"] for r in c.get("/api/queue").json()["records"]]
    bid = c.post("/api/batches", json={"refs": refs, "template_id": t["id"]}).json()["batches"][0]
    c.post("/api/batches/%d/load" % bid)
    c.post("/api/batches/%d/mark" % bid, json={})
    time.sleep(0.7)  # inside the second plate
    c.post("/api/stop")
    jobs = c.get("/api/batches/%d" % bid).json()["jobs"]
    wait_job(c, jobs[0]["id"], "Marked")
    wait_job(c, jobs[1]["id"], "Failed")  # stopped mid-mark
    j3 = wait_job(c, jobs[2]["id"], "Open")  # never fired
    end = time.time() + 5
    while not j3["attempts"] or j3["attempts"][0]["result"] is None:
        assert time.time() < end
        time.sleep(0.05)
        j3 = c.get("/api/jobs/%d" % jobs[2]["id"]).json()
    assert j3["attempts"][0]["note"].startswith("not fired")
    # reload: the marked plate stays out, the other two keep their places
    st = c.post("/api/batches/%d/load" % bid).json()
    assert [(s["key"], s["dx"]) for s in st["job"]["slots"]] == [(str(jobs[1]["id"]), 45), (str(jobs[2]["id"]), 0)]


def test_batch_needs_plate_size(env):
    c = login(env["c"])
    t = make_template(c, layout=False)
    add_order(c, 2)
    refs = [r["ref"] for r in c.get("/api/queue").json()["records"]]
    r = c.post("/api/batches", json={"refs": refs, "template_id": t["id"]})
    assert r.status_code == 409 and "plate size" in r.json()["error"]


def test_orders_screen_rules_and_csv(env):
    c = login(env["c"])
    t = make_template(c)
    c.put("/api/part-types/TAG", json={"template_name": "tag_plate"})
    assert c.get("/api/source/part-type-columns", params={"part_type": "TAG"}).json()["columns"] == ["dn", "pn", "tag"]
    csv_data = ("Auftrag;Pos;Teiletyp;tag;dn;pn\nV26-5;10;TAG;FT-501;80;40\nV26-5;20;TAG;FT-502;100;40\n"
                ";30;TAG;x;1;1\n").encode("cp1252")
    rep = c.post("/api/source/import", files={"file": ("o.csv", csv_data)}).json()
    assert rep["created"] == 2 and rep["skipped"][0]["line"] == 4
    # edit before marking: the open job takes the new values
    job = c.post("/api/jobs/from-source", json={"ref": "V26-5/10"}).json()
    c.put("/api/source/items", json={"order_no": "V26-5", "position": "10", "part_type": "TAG",
                                     "values": {"tag": "FT-501A", "dn": "80", "pn": "40"}})
    job = c.post("/api/jobs/from-source", json={"ref": "V26-5/10"}).json()
    assert job["values"]["TAG"] == "FT-501A"
    c.post("/api/jobs/%d/load" % job["id"])
    c.post("/api/jobs/%d/mark" % job["id"], json={})
    wait_job(c, job["id"], "Marked")
    # after marking the values are frozen and the entry cannot be deleted
    r = c.put("/api/source/items", json={"order_no": "V26-5", "position": "10", "part_type": "TAG",
                                         "values": {"tag": "CHANGED", "dn": "80", "pn": "40"}})
    assert r.status_code == 409
    assert c.delete("/api/source/items", params={"ref": "V26-5/10"}).status_code == 409
    assert c.delete("/api/source/items", params={"ref": "V26-5/20"}).status_code == 200
    out = c.get("/api/source/export").text
    assert "FT-501A" in out and "FT-502" not in out


def test_composed_value_rules(env):
    c = login(env["c"])
    t = c.post("/api/templates", data={"name": "x"}, files={"file": ("t.ezd", PLATE)}).json()
    c.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "TAG", "source_column": "=A{dn:>5}"}, {"object_name": "RATING", "source_column": "pn"}])
    r = c.post("/api/templates/%d/activate" % t["id"])
    assert r.status_code == 422 and "not supported" in r.json()["detail"]["TAG"]


def test_external_source_is_read_only(env, tmp_path):
    from laserportal.backend.source import SourceAdapter

    env["portal"].source = SourceAdapter()
    c = login(env["c"])
    r = c.put("/api/source/items", json={"order_no": "A", "position": "1", "part_type": "T", "values": {}})
    assert r.status_code == 409 and "read-only" in r.json()["error"]


def test_alignment_saved_for_template_used_at_load_and_logged(env):
    c = login(env["c"])
    t = make_template(c)
    add_order(c, 2)
    job = c.post("/api/jobs/from-source", json={"ref": "V26-9/10", "template_id": t["id"]}).json()
    c.post("/api/jobs/%d/load" % job["id"])
    st = c.post("/api/align", json={"dx": 0.3, "dy": -0.2, "angle": 1.5}).json()
    assert st["job"]["align"]["dx"] == 0.3
    assert c.put("/api/templates/%d/align" % t["id"], json=st["job"]["align"]).status_code == 200
    c.post("/api/jobs/%d/mark" % job["id"], json={})
    wait_job(c, job["id"], "Marked")
    assert env["driver"].mark_offsets[-1] == (0.3, -0.2) and env["driver"].mark_rotations[-1][0] == 1.5
    h = c.get("/api/history").json()[0]
    assert "aligned dx=+0.30 mm dy=-0.20 mm angle=+1.50 deg" in h["note"]
    # the next job of this template starts with the saved alignment
    job2 = c.post("/api/jobs/from-source", json={"ref": "V26-9/20", "template_id": t["id"]}).json()
    st = c.post("/api/jobs/%d/load" % job2["id"]).json()
    assert st["job"]["align"] == {"dx": 0.3, "dy": -0.2, "angle": 1.5, "cx": 0.0, "cy": 0.0}
    # and it travels with an exported template
    pkg = c.get("/api/templates/%d/export" % t["id"]).content
    import io, zipfile
    meta = json.loads(zipfile.ZipFile(io.BytesIO(pkg)).read("template.json"))
    assert meta["align"]["align_angle_deg"] == 1.5


def test_alignment_only_at_the_station(env, tmp_path):
    from laserportal.backend.app import create_app as mk
    from laserportal.backend.auth import Auth as A

    office = TestClient(mk(env["portal"], A(env["db"], 12), []))
    login(office)
    assert office.post("/api/align", json={"dx": 1}).status_code == 403
