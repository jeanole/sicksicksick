"""Office work next to a running laser: nothing the office does disturbs a mark, and what is refused
says why (review 0.8.3, step 2)."""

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
    driver = MockDriver(mark_seconds=0.8, red_light_seconds=0.02)
    ctl = Controller(driver, str(tdir), input_poll_seconds=0, call_timeout=5)
    db = Database(str(tmp_path / "portal.sqlite"))
    auth = Auth(db, 12)
    portal = Portal(db, AgentClient(api_key=KEY, http=TestClient(create_agent_app(ctl, KEY))), LocalSource(db),
                    str(tdir), field_width_mm=100, field_height_mm=60)
    auth.create_user("admin", "admin-pass", "admin")
    station = TestClient(create_app(portal, auth, ["testclient"]))
    office = TestClient(create_app(portal, auth, []))
    for c in (station, office):
        assert c.post("/api/login", json={"username": "admin", "password": "admin-pass"}).status_code == 200
    ctl.connect()
    yield {"c": station, "o": office, "driver": driver, "portal": portal, "ctl": ctl}
    portal.stop_background()
    ctl.shutdown()


def make_template(c, name="tag_plate"):
    t = c.post("/api/templates", data={"name": name}, files={"file": ("t.ezd", PLATE)}).json()
    assert c.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "TAG", "source_column": "tag", "max_length": 20},
        {"object_name": "RATING", "source_column": "=DN{dn} PN{pn}", "max_length": 20},
    ]).status_code == 200
    assert c.put("/api/templates/%d/layout" % t["id"],
                 json={"plate_width_mm": 40, "plate_height_mm": 20, "gap_mm": 5}).status_code == 200
    assert c.post("/api/templates/%d/activate" % t["id"]).status_code == 200
    return t


def add_order(c, n=3, order="V26-9"):
    assert c.post("/api/source/orders", json={"order_no": order, "part_type": "TAG", "positions": [
        {"position": str(10 * (i + 1)), "values": {"tag": "FT-%d" % (101 + i), "dn": "50", "pn": "16"}}
        for i in range(n)]}).status_code == 200
    return [r["ref"] for r in c.get("/api/queue").json()["records"]]


def wait_state(ctl, state, timeout=5):
    end = time.time() + timeout
    while time.time() < end and ctl.state != state:
        time.sleep(0.02)
    assert ctl.state == state


def wait_mark_done(ctl, timeout=5):
    end = time.time() + timeout
    while time.time() < end and ctl.state == "Marking":
        time.sleep(0.02)
    assert ctl.state != "Marking"


def start_mark(env, ref, template_id):
    c = env["c"]
    jid = c.post("/api/jobs/from-source", json={"ref": ref, "template_id": template_id}).json()["id"]
    assert c.post("/api/jobs/%d/load" % jid).status_code == 200
    assert c.post("/api/jobs/%d/mark" % jid, json={}).status_code == 200
    wait_state(env["ctl"], "Marking")
    return jid


def test_edit_during_a_mark_says_it_is_being_marked(env):
    """It used to say 'attempt without result: resolve it first', which sent people to the wrong place."""
    c, o = env["c"], env["o"]
    t = make_template(c)
    refs = add_order(o)
    start_mark(env, refs[0], t["id"])
    r = o.patch("/api/source/items/values", json={"ref": refs[0], "values": {"tag": "FT-X"}})
    assert r.status_code == 409 and "being marked right now" in r.text, r.text
    wait_mark_done(env["ctl"])
    assert [m["TAG"] for m in env["driver"].marks] == ["FT-101"]


def test_values_changed_between_check_and_firing_are_not_marked(env, monkeypatch):
    """The last check sits in the same write as the mark's 'started' rows: an office change that
    slipped in after the first check still stops the run."""
    c, o, portal = env["c"], env["o"], env["portal"]
    t = make_template(c)
    refs = add_order(o)
    jid = c.post("/api/jobs/from-source", json={"ref": refs[0], "template_id": t["id"]}).json()["id"]
    assert c.post("/api/jobs/%d/load" % jid).status_code == 200
    assert o.patch("/api/source/items/values", json={"ref": refs[0], "values": {"tag": "FT-X"}}).status_code == 200
    monkeypatch.setattr(portal, "_stale", lambda loaded, job: [])  # the change comes after the first check
    r = c.post("/api/jobs/%d/mark" % jid, json={})
    assert r.status_code == 409 and r.json()["error"] == "values_changed" and r.json()["refs"] == [refs[0]], r.text
    assert env["driver"].marks == [] and c.get("/api/history").json() == []
    assert env["ctl"].state == "Loaded"


def test_planning_a_run_never_takes_plates_from_the_run_on_the_laser(env):
    c, o = env["c"], env["o"]
    t = make_template(c)
    refs = add_order(o)
    b = c.post("/api/batches", json={"refs": refs[:2], "template_id": t["id"]}).json()["batches"][0]
    assert c.post("/api/batches/%d/load" % b).status_code == 200
    r = o.post("/api/batches", json={"refs": refs[1:], "template_id": t["id"]})
    assert r.status_code == 409 and "in run %d loaded at the laser" % b in r.text, r.text
    assert [j["source_ref"] for j in c.get("/api/batches/%d" % b).json()["jobs"]] == refs[:2]
    # A position not on the laser can be planned meanwhile.
    assert o.post("/api/batches", json={"refs": refs[2:], "template_id": t["id"]}).status_code == 200
    assert c.post("/api/batches/%d/mark" % b, json={}).status_code == 200


def test_order_part_change_leaves_a_position_being_marked_alone(env):
    c, o = env["c"], env["o"]
    t = make_template(c)
    refs = add_order(o)
    start_mark(env, refs[0], t["id"])
    r = o.put("/api/orders/V26-9/plan", json={"part_type": "OTHER"})
    assert r.status_code == 200 and r.json()["skipped"] == [refs[0]], r.text
    parts = {x["ref"]: x["part_type"] for x in o.get("/api/source/items").json()}
    assert parts == {refs[0]: "TAG", refs[1]: "OTHER", refs[2]: "OTHER"}


def test_cancelled_jobs_are_in_the_change_log(env):
    c, o = env["c"], env["o"]
    t = make_template(c)
    make_template(c, "other")
    refs = add_order(o)
    j1 = c.post("/api/jobs/from-source", json={"ref": refs[0], "template_id": t["id"]}).json()["id"]
    j2 = c.post("/api/jobs/from-source", json={"ref": refs[1], "template_id": t["id"]}).json()["id"]
    assert o.put("/api/source/items/template", json={"ref": refs[0], "template_name": "other"}).status_code == 200
    assert o.delete("/api/source/items", params={"ref": refs[1]}).status_code == 200
    assert [c.get("/api/jobs/%d" % j).json()["status"] for j in (j1, j2)] == ["Cancelled", "Cancelled"]
    rows = o.get("/api/changes", params={"subject": "V26-9"}).json()
    cancel = [r for r in rows if r["field"] == "cancel_jobs"]
    assert cancel and json.loads(cancel[0]["new_value"]) == [j1], rows
    delete = [r for r in rows if r["field"] == "delete"]
    assert delete and "#%d" % j2 in delete[0]["note"]


def test_restart_waits_for_the_mark(env):
    c = env["c"]
    t = make_template(c)
    refs = add_order(c)
    asked = []
    c.app.state.request_restart = lambda: asked.append(1)
    start_mark(env, refs[0], t["id"])
    r = c.post("/api/restart")
    assert r.status_code == 409 and "marking" in r.text
    wait_mark_done(env["ctl"])
    assert c.post("/api/restart").status_code == 200


def test_office_release_asks_first_and_the_station_is_told(env):
    c, o = env["c"], env["o"]
    t = make_template(c)
    refs = add_order(c)
    jid = c.post("/api/jobs/from-source", json={"ref": refs[0], "template_id": t["id"]}).json()["id"]
    assert c.post("/api/jobs/%d/load" % jid).status_code == 200
    r = o.post("/api/station/disconnect")
    assert r.status_code == 409 and r.json()["error"] == "laser_in_use", r.text
    assert r.json()["label"] == "V26-9 / 10" and r.json()["by"] == "admin"
    assert env["ctl"].state == "Loaded"  # nothing happened
    assert o.post("/api/station/disconnect", params={"force": True}).status_code == 200
    st = c.get("/api/station").json()
    assert st["agent"]["state"] == "Offline"
    rel = st["released"]
    assert rel["by"] == "admin" and rel["at_station"] is False and rel["action"] == "disconnect"
    assert rel["job"] == "V26-9 / 10"
    # Connecting again clears it; at the station, Freigeben needs no question.
    assert c.post("/api/station/connect").status_code == 200
    assert c.get("/api/station").json()["released"] is None
    assert c.post("/api/jobs/%d/load" % jid).status_code == 200
    assert c.post("/api/station/disconnect").status_code == 200
    assert c.get("/api/station").json()["released"]["at_station"] is True


def test_job_and_run_say_what_the_values_are_now(env):
    """The station page compares these with the values on the laser and offers to load again."""
    c, o = env["c"], env["o"]
    t = make_template(c)
    refs = add_order(o)
    jid = c.post("/api/jobs/from-source", json={"ref": refs[0], "template_id": t["id"]}).json()["id"]
    assert c.post("/api/jobs/%d/load" % jid).status_code == 200
    assert o.patch("/api/source/items/values", json={"ref": refs[0], "values": {"tag": "FT-X"}}).status_code == 200
    j = c.get("/api/jobs/%d" % jid).json()
    assert j["values"]["TAG"] == "FT-101" and j["current_values"]["TAG"] == "FT-X"
    b = c.post("/api/batches", json={"refs": refs[1:], "template_id": t["id"]}).json()["batches"][0]
    assert o.patch("/api/source/items/values", json={"ref": refs[2], "values": {"dn": "80"}}).status_code == 200
    jobs = c.get("/api/batches/%d" % b).json()["jobs"]
    assert [x["current_values"]["RATING"] for x in jobs] == ["DN50 PN16", "DN80 PN16"]


def test_user_with_an_unknown_language_is_refused(env):
    r = env["o"].post("/api/users", json={"username": "x", "password": "long-enough", "role": "operator",
                                          "language": "fr"})
    assert r.status_code == 422 and "language" in r.text
