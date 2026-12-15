import json
import sqlite3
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
from laserportal.backend.source import SqliteSource

KEY = "k"
PLATE = json.dumps({"objects": [{"name": "SERIAL"}, {"name": "TAG"}]}).encode()


@pytest.fixture
def env(tmp_path):
    tdir = tmp_path / "templates"
    tdir.mkdir()
    src = tmp_path / "source.sqlite"
    c = sqlite3.connect(str(src))
    c.execute("CREATE TABLE marking_queue (ref TEXT, order_no TEXT, position TEXT, part_type TEXT,"
              " serial TEXT, tag TEXT, open INTEGER)")
    c.executemany("INSERT INTO marking_queue VALUES (?,?,?,?,?,?,1)", [
        ("V26-1/10", "V26-1", "10", "PLATE", "SN0001", "FT-101"),
        ("V26-1/20", "V26-1", "20", "PLATE", "SN0002", "FT-102"),
    ])
    c.commit()
    c.close()

    driver = MockDriver(mark_seconds=0.2, red_light_seconds=0.05)
    ctl = Controller(driver, str(tdir), door_input_bit=0, input_poll_seconds=0, call_timeout=5)
    agent_http = TestClient(create_agent_app(ctl, KEY))
    db = Database(str(tmp_path / "portal.sqlite"))
    auth = Auth(db, 12)
    portal = Portal(db, AgentClient(api_key=KEY, http=agent_http), SqliteSource(str(src)), str(tdir))
    auth.create_user("admin", "admin-pass", "admin")
    auth.create_user("op", "operator-pass", "operator")
    auth.create_user("view", "viewer-pass", "viewer")

    station = TestClient(create_app(portal, auth, ["testclient"]))
    office = TestClient(create_app(portal, auth, []))
    ctl.connect()
    yield {"ctl": ctl, "portal": portal, "db": db, "station": station, "office": office, "driver": driver, "auth": auth}
    portal.stop_background()
    ctl.shutdown()


def login(client, user, pw):
    r = client.post("/api/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return client


def setup_template(env):
    a = login(env["station"], "admin", "admin-pass")
    r = a.post("/api/templates", data={"name": "plate"}, files={"file": ("plate.ezd", PLATE)})
    assert r.status_code == 200, r.text
    t = r.json()
    assert [f["object_name"] for f in t["fields"]] == ["SERIAL", "TAG"]
    # Not mapped yet: both are fixed text from the .ezd, which is no reason to refuse activation.
    assert t["problems"] == {}
    r = a.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "SERIAL", "source_column": "serial", "max_length": 12},
        {"object_name": "TAG", "source_column": "tag", "max_length": 12},
    ])
    assert r.status_code == 200, r.text
    assert a.post("/api/templates/%d/activate" % t["id"]).status_code == 200
    assert a.put("/api/part-types/PLATE", json={"template_name": "plate"}).status_code == 200
    a.post("/api/logout")
    return t


def wait_status(client, job_id, status, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        j = client.get("/api/jobs/%d" % job_id).json()
        if j["status"] == status:
            return j
        time.sleep(0.05)
    raise AssertionError("job status %s, expected %s" % (j["status"], status))


def test_mark_flow_and_log(env):
    setup_template(env)
    s = login(env["station"], "op", "operator-pass")
    q = s.get("/api/queue").json()
    assert q["source_ok"] and len(q["records"]) == 2
    job = s.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()
    assert job["values"] == {"SERIAL": "SN0001", "TAG": "FT-101"}
    assert job["next_ref"] == "V26-1/20"
    jid = job["id"]
    assert s.post("/api/jobs/%d/load" % jid).json()["state"] == "Loaded"
    assert s.get("/api/jobs/%d/preview" % jid).status_code == 200
    assert s.post("/api/preview/start").json()["state"] == "Preview"
    assert s.post("/api/preview/stop").json()["state"] == "Loaded"
    r = s.post("/api/jobs/%d/mark" % jid, json={})
    assert r.status_code == 200, r.text
    j = wait_status(s, jid, "Marked")
    assert env["driver"].marks[-1] == {"SERIAL": "SN0001", "TAG": "FT-101"}
    a = j["attempts"][0]
    assert a["result"] == "marked" and a["operator"] == "op" and a["values_marked"]["SERIAL"] == "SN0001"

    # Re-mark needs a reason, and both attempts stay in the log.
    s.post("/api/jobs/%d/load" % jid)
    r = s.post("/api/jobs/%d/mark" % jid, json={})
    assert r.status_code == 409 and r.json()["detail"] == {"already_marked": True}
    assert s.post("/api/jobs/%d/mark" % jid, json={"remark_reason": "smudged"}).status_code == 200
    end = time.time() + 5
    while len(s.get("/api/history").json()) < 2 or s.get("/api/history").json()[0]["result"] is None:
        assert time.time() < end
        time.sleep(0.05)
    hist = s.get("/api/history").json()
    assert [h["remark_reason"] for h in hist] == ["smudged", None]
    csv_text = s.get("/api/history", params={"format": "csv"}).text
    assert "smudged" in csv_text and "SN0001" in csv_text

    with env["db"].connect() as conn:
        entries = [r[0] for r in conn.execute("SELECT entry FROM mark_log ORDER BY id")]
    assert entries == ["started", "result", "started", "result"]


def test_mark_log_is_append_only(env):
    setup_template(env)
    s = login(env["station"], "op", "operator-pass")
    jid = s.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()["id"]
    s.post("/api/jobs/%d/load" % jid)
    s.post("/api/jobs/%d/mark" % jid, json={})
    wait_status(s, jid, "Marked")
    with pytest.raises(sqlite3.IntegrityError):
        with env["db"].connect() as conn:
            conn.execute("UPDATE mark_log SET operator = 'x'")
    with pytest.raises(sqlite3.IntegrityError):
        with env["db"].connect() as conn:
            conn.execute("DELETE FROM mark_log")


def test_only_station_can_fire(env):
    setup_template(env)
    o = login(env["office"], "op", "operator-pass")
    jid = o.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()["id"]  # preparing is fine
    assert o.post("/api/jobs/%d/load" % jid).status_code == 403
    assert o.post("/api/jobs/%d/mark" % jid, json={}).status_code == 403
    assert o.post("/api/preview/start").status_code == 403
    assert o.post("/api/stop").status_code == 200  # stop is always allowed
    v = login(env["station"], "view", "viewer-pass")
    assert v.post("/api/jobs/%d/mark" % jid, json={}).status_code == 403
    assert v.get("/api/history").status_code == 200


def test_door_open_refusal_is_logged_but_job_stays_open(env):
    setup_template(env)
    s = login(env["station"], "op", "operator-pass")
    jid = s.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()["id"]
    s.post("/api/jobs/%d/load" % jid)
    env["driver"].inputs = 1  # door bit 0 open
    r = s.post("/api/jobs/%d/mark" % jid, json={})
    assert r.status_code == 409 and "door" in r.json()["error"]
    j = s.get("/api/jobs/%d" % jid).json()
    assert j["status"] == "Open"
    assert j["attempts"][0]["result"] == "failed" and j["attempts"][0]["note"].startswith("not fired")


def test_crash_leaves_job_unknown_until_resolved(env):
    t = setup_template(env)
    s = login(env["station"], "op", "operator-pass")
    jid = s.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()["id"]
    # Simulate: Started entry written, then the agent restarted and lost the attempt.
    with env["db"].connect() as conn:
        conn.execute("INSERT INTO mark_log (job_id, attempt_id, entry, timestamp, operator, template_id,"
                     " template_version, values_marked, app_version) VALUES (?, 'lost1', 'started', ?, 'op', ?,"
                     " 1, '{}', 'test')", (jid, time.time(), t["id"]))
    env["portal"].recover()
    assert s.get("/api/jobs/%d" % jid).json()["status"] == "Unknown"
    s.post("/api/jobs/%d/load" % jid)
    assert s.post("/api/jobs/%d/mark" % jid, json={}).status_code == 409
    r = s.post("/api/jobs/%d/resolve" % jid, json={"result": "marked", "note": "mark is complete"})
    assert r.status_code == 200 and r.json()["status"] == "Marked"
    a = r.json()["attempts"][0]
    assert a["result"] == "marked" and "inspection by op" in a["note"]
    assert env["portal"].dangling_attempts() == []


def test_failed_mark_sets_error_and_failed(env):
    setup_template(env)
    s = login(env["station"], "op", "operator-pass")
    jid = s.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()["id"]
    s.post("/api/jobs/%d/load" % jid)
    env["driver"].fail_next_mark = 9
    s.post("/api/jobs/%d/mark" % jid, json={})
    j = wait_status(s, jid, "Failed")
    assert j["attempts"][0]["agent_error_code"] == 9
    assert s.get("/api/station").json()["agent"]["state"] == "Error"
    a = login(env["office"], "admin", "admin-pass")
    assert a.post("/api/station/reset").json()["state"] == "Offline"


def test_manual_entry_validation(env):
    t = setup_template(env)
    s = login(env["station"], "op", "operator-pass")
    r = s.post("/api/jobs/manual", json={"template_id": t["id"], "values": {"SERIAL": "X" * 20, "TAG": "T"}})
    assert r.status_code == 422 and "SERIAL" in r.json()["detail"]
    r = s.post("/api/jobs/manual", json={"template_id": t["id"], "values": {"SERIAL": "M1", "TAG": "T"}})
    assert r.status_code == 200 and r.json()["manual"] == 1


def test_variable_object_blocks_activation(env):
    a = login(env["station"], "admin", "admin-pass")
    data = json.dumps({"objects": [{"name": "DATE", "variable": True}]}).encode()
    t = a.post("/api/templates", data={"name": "dated"}, files={"file": ("d.ezd", data)}).json()
    a.put("/api/templates/%d/fields" % t["id"], json=[{"object_name": "DATE", "source_column": "x"}])
    r = a.post("/api/templates/%d/activate" % t["id"])
    assert r.status_code == 422 and "SIC Laser PC" in r.json()["detail"]["DATE"]


def test_template_changed_outside_portal(env):
    t = setup_template(env)
    with open(env["portal"].template_dir + "/" + t["ezd_file"], "ab") as f:
        f.write(b" ")
    s = login(env["station"], "op", "operator-pass")
    jid = s.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()["id"]
    r = s.post("/api/jobs/%d/load" % jid)
    assert r.status_code == 409 and "outside" in r.json()["error"]


def test_new_version_keeps_mapping_and_old_log(env):
    t1 = setup_template(env)
    a = login(env["station"], "admin", "admin-pass")
    t2 = a.post("/api/templates", data={"name": "plate"}, files={"file": ("plate.ezd", PLATE + b" ")}).json()
    assert t2["version"] == 2 and t2["ezd_file"] == "plate_v2.ezd"
    assert {f["object_name"]: f["source_column"] for f in t2["fields"]} == {"SERIAL": "serial", "TAG": "tag"}
    assert a.post("/api/templates/%d/activate" % t2["id"]).status_code == 200
    ts = {t["id"]: t["active"] for t in a.get("/api/templates").json()["templates"]}
    assert ts == {t1["id"]: 0, t2["id"]: 1}


def test_requires_login(env):
    assert env["station"].get("/api/queue").status_code == 401
    assert env["station"].post("/api/login", json={"username": "op", "password": "nope"}).status_code == 401


def test_page_and_scripts_are_revalidated(env):
    """After an update no browser may keep running the old app.js from its cache."""
    office = env["office"]
    assert office.get("/").headers["cache-control"] == "no-cache"
    js = office.get("/static/app.js")
    assert js.status_code == 200 and js.headers["cache-control"] == "no-cache" and js.headers.get("etag")
    assert office.get("/static/app.js", headers={"If-None-Match": js.headers["etag"]}).status_code == 304


def test_page_title_and_favicon_without_login(env):
    """SickShitServer in the tab, the FCK AFD icon for the browser, no login needed for either."""
    office = env["office"]
    page = office.get("/")
    assert "<title>SickShitLaser</title>" in page.text
    assert 'href="/favicon.ico"' in page.text and 'href="/static/favicon.svg"' in page.text
    ico = office.get("/favicon.ico")
    assert ico.status_code == 200 and ico.headers["content-type"] == "image/x-icon"
    assert ico.content[:4] == b"\x00\x00\x01\x00"  # ICO header
    svg = office.get("/static/favicon.svg")
    assert svg.status_code == 200 and "FCK" in svg.text and "AFD" in svg.text


def test_template_preview_shows_open_entries_or_examples(env):
    """Templates screen: the portal draws a run of plates itself; the laser is not touched."""
    t = setup_template(env)
    v = login(env["office"], "view", "viewer-pass")  # any signed-in user may look
    state_before = env["ctl"].state
    # No plate size yet: one plate, the first open PLATE entry filled through the mapping.
    svg = v.get("/api/templates/%d/preview" % t["id"])
    assert svg.status_code == 200 and svg.headers["content-type"].startswith("image/svg+xml")
    assert "SN0001" in svg.text and "FT-101" in svg.text and "V26-1" in svg.text
    assert "keine Plattengröße" in svg.text
    # With a plate size: one run laid out, both open entries side by side, the rest empty.
    a = login(env["station"], "admin", "admin-pass")
    assert a.put("/api/templates/%d/layout" % t["id"],
                 json={"plate_width_mm": 40, "plate_height_mm": 15, "gap_mm": 5}).status_code == 200
    svg = v.get("/api/templates/%d/preview" % t["id"]).text
    for text in ("SN0001", "FT-101", "SN0002", "FT-102"):
        assert text in svg
    assert svg.count("<rect") > 3 and "je Lauf" in svg
    # Without entries for its part types: the example texts from the .ezd.
    r = a.post("/api/templates", data={"name": "other"}, files={"file": ("other.ezd", PLATE + b" ")})
    assert r.status_code == 200, r.text
    r = a.put("/api/part-types/PLATE", json={"template_name": "other"})  # adds a pair now
    assert r.status_code == 200, r.text
    r = a.delete("/api/part-types/PLATE", params={"template_name": "plate"})
    assert r.status_code == 200, r.text
    svg = v.get("/api/templates/%d/preview" % t["id"]).text
    assert "SN0001" not in svg and "Beispieltexte" in svg
    assert env["ctl"].state == state_before  # nothing was loaded into the laser


def test_template_preview_shows_fixed_text_next_to_the_entries_values(env):
    """With open entries only mapped fields take their values: a fixed text still shows its .ezd text
    (it used to be an empty box, which looked as if the fields had not been read)."""
    t = setup_template(env)
    a = login(env["station"], "admin", "admin-pass")
    r = a.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "TAG", "source_column": None, "example": "Kamenzer Damm 85"}])
    assert r.status_code == 200, r.text
    svg = a.get("/api/templates/%d/preview" % t["id"]).text
    assert "SN0001" in svg and "Kamenzer Damm 85" in svg and "FT-101" not in svg


def test_job_preview_is_the_template_with_the_jobs_values_without_loading(env):
    """The job page shows the plate as the template lays it out, filled with the job's values, before
    and after loading; fixed texts as in the .ezd."""
    t = setup_template(env)
    a = login(env["station"], "admin", "admin-pass")
    assert a.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "TAG", "source_column": None, "example": "Kamenzer Damm 85"}]).status_code == 200
    with env["portal"].db.connect() as conn:
        conn.execute("UPDATE template SET inspection = ? WHERE id = ?", (json.dumps({"entities": [
            {"index": 0, "name": "SERIAL", "text": True, "box": [0, 0, 20, 5]},
            {"index": 1, "name": "TAG", "text": True, "box": [0, 7, 20, 12]}]}), t["id"]))
    jid = a.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()["id"]
    r = a.get("/api/jobs/%d/preview" % jid)  # not loaded: no laser needed
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert "SN0001" in r.text and "Kamenzer Damm 85" in r.text and "<rect" in r.text and "V26-1 / 10" in r.text
    assert a.post("/api/jobs/%d/load" % jid).status_code == 200
    r = a.get("/api/jobs/%d/preview" % jid)
    assert r.status_code == 200 and "SN0001" in r.text and "Kamenzer Damm 85" in r.text


def test_upload_without_laser_keeps_the_file_and_reads_fields_on_connect(env):
    a = login(env["station"], "admin", "admin-pass")
    assert a.post("/api/station/disconnect").status_code == 200
    r = a.post("/api/templates", data={"name": "plate"}, files={"file": ("plate.ezd", PLATE)})
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["fields_read"] == 0 and t["fields"] == [] and not t["file_missing"]
    assert "not been read" in t["problems"]["fields"]
    # Activating now is remembered: done once the fields are read (if nothing else is missing).
    r = a.post("/api/templates/%d/activate" % t["id"])
    assert r.status_code == 200 and r.json()["active"] == 0 and r.json()["activate_when_read"] == "admin"
    r = a.post("/api/templates/read-fields", params={"template_id": t["id"]})
    assert r.status_code == 409 and "Verbinden" in r.text
    # Connecting reads them.
    assert a.post("/api/station/connect").status_code == 200
    t = [x for x in a.get("/api/templates").json()["templates"] if x["id"] == t["id"]][0]
    assert t["fields_read"] == 1 and [f["object_name"] for f in t["fields"]] == ["SERIAL", "TAG"]
    assert a.post("/api/templates/read-fields").json() == {"read": [], "pending": 0}
    # Nothing else missing (unmapped texts are fixed text): activated as asked, and no longer waiting.
    assert t["active"] == 1 and t["activate_when_read"] is None and t["problems"] == {}


def test_version_saved_while_offline_is_activated_once_its_fields_are_read(env):
    """The new version used to stay inactive without a word once its fields were read later."""
    setup_template(env)
    a = login(env["station"], "admin", "admin-pass")
    a.post("/api/station/disconnect")
    t = a.post("/api/templates", data={"name": "plate"}, files={"file": ("plate.ezd", PLATE)}).json()
    assert t["version"] == 2 and t["fields_read"] == 0
    r = a.post("/api/templates/%d/activate" % t["id"])
    assert r.status_code == 200 and r.json()["active"] == 0
    a.post("/api/station/connect")  # reads the fields, takes v1's mapping, activates v2
    tpls = {x["version"]: x for x in a.get("/api/templates").json()["templates"] if x["name"] == "plate"}
    assert tpls[2]["active"] == 1 and tpls[1]["active"] == 0 and tpls[2]["activate_when_read"] is None
    rows = [c for c in a.get("/api/changes", params={"subject": "plate"}).json() if c["field"] == "active"]
    assert rows and rows[0]["new_value"] == "v2" and "by itself" in (rows[0]["note"] or "")


def test_pending_fields_keep_the_mapping_of_the_previous_version(env):
    setup_template(env)
    a = login(env["station"], "admin", "admin-pass")
    a.post("/api/station/disconnect")
    t = a.post("/api/templates", data={"name": "plate"}, files={"file": ("plate.ezd", PLATE)}).json()
    assert t["version"] == 2 and t["fields_read"] == 0
    a.post("/api/station/connect")
    r = env["portal"].read_template_fields()
    t = [x for x in a.get("/api/templates").json()["templates"] if x["id"] == t["id"]][0]
    assert {f["object_name"]: f["source_column"] for f in t["fields"]} == {"SERIAL": "serial", "TAG": "tag"}
    assert r["pending"] == 0


def test_test_template_is_written_through_the_driver(env):
    a = login(env["station"], "admin", "admin-pass")
    r = a.post("/api/templates/test")
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["name"] == "test" and t["version"] == 1 and t["fields_read"] == 1
    fields = {f["object_name"]: f for f in t["fields"]}
    assert set(fields) == {"TAG", "DN"} and fields["TAG"]["source_column"] == "tag"
    assert fields["DN"]["example"] == "DN{dn} PN{pn}"
    assert a.post("/api/templates/test").json()["version"] == 2
    # Needs the laser.
    a.post("/api/station/disconnect")
    r = a.post("/api/templates/test")
    assert r.status_code == 409 and "Verbinden" in r.text
    assert env["ctl"].state == "Offline"


def test_reconnect_from_error_in_one_step(env):
    a = login(env["station"], "admin", "admin-pass")
    env["ctl"].disconnect()
    env["driver"].disconnected = True  # simulated USB unplug: connect fails, agent in Error
    with pytest.raises(Exception):
        env["ctl"].connect()
    assert env["ctl"].state == "Error"
    env["driver"].disconnected = False
    r = a.post("/api/station/reconnect")
    assert r.status_code == 200, r.text
    assert env["ctl"].state == "Idle"
    # Operators may reconnect at the machine, not from the office.
    op = login(env["office"], "op", "operator-pass")
    assert op.post("/api/station/reconnect").status_code == 403


def test_door_close_and_output_test_need_the_station(env):
    a = login(env["station"], "admin", "admin-pass")
    r = a.post("/api/door/close")
    assert r.status_code == 409 and "door_close_output_bit" in r.text
    assert a.post("/api/station/outputs/4/pulse", params={"ms": 60}).status_code == 200
    office = login(env["office"], "admin", "admin-pass")
    assert office.post("/api/station/outputs/4/pulse").status_code == 403


def test_test_job_uses_or_creates_the_test_template(env):
    a = login(env["station"], "admin", "admin-pass")
    r = a.post("/api/station/test-job")
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["order_no"] == "TEST" and job["values"] == {"TAG": "TEST", "DN": "DN50 PN40"}
    assert job["template"]["name"] == "test" and not job["template"]["active"]
    assert a.post("/api/jobs/%d/load" % job["id"]).status_code == 200
    job2 = a.post("/api/station/test-job").json()
    assert job2["template"]["id"] == job["template"]["id"]  # reused, not a new version
    assert login(env["office"], "op", "operator-pass").post("/api/station/test-job").status_code == 403


def test_reread_keeps_mapping_and_reports_changes(env):
    setup_template(env)
    a = login(env["station"], "admin", "admin-pass")
    t = [x for x in a.get("/api/templates").json()["templates"] if x["name"] == "plate"][0]
    assert t["active"] and t["problems"] == {}
    r = a.post("/api/templates/%d/reread" % t["id"])
    assert r.status_code == 200, r.text
    t2 = r.json()
    assert t2["reread"] == {"added": [], "removed": []} and t2["active"]
    assert {f["object_name"]: f["source_column"] for f in t2["fields"]} == {"SERIAL": "serial", "TAG": "tag"}
    a.post("/api/station/disconnect")
    assert a.post("/api/templates/%d/reread" % t["id"]).status_code == 409


def test_builtin_test_template_needs_no_laser(env, tmp_path, monkeypatch):
    from laserportal.backend.service import Portal

    ezd = tmp_path / "test.ezd"
    ezd.write_bytes(b"EZCADUNI-built-in")  # stands for the real file made in SIC Laser PC
    monkeypatch.setattr(Portal, "BUILTIN_TEST_EZD", str(ezd))
    a = login(env["station"], "admin", "admin-pass")
    a.post("/api/station/disconnect")
    r = a.post("/api/templates/test")
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["fields_read"] == 1 and {f["object_name"]: f["source_column"] for f in t["fields"]} == {"TAG": "tag", "DN": "=DN{dn} PN{pn}"}
    assert t["problems"] == {}  # plain texts, confirmed: ready to use


def test_door_opened_during_a_mark_is_logged_as_failed_not_marked(env):
    """XL-Box manual, Use 2.1.3: an open door powers the laser source off, the DLL still ends the mark."""
    setup_template(env)
    s = login(env["station"], "op", "operator-pass")
    jid = s.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()["id"]
    assert s.post("/api/jobs/%d/load" % jid).json()["state"] == "Loaded"
    env["driver"].mark_seconds = 0.5
    assert s.post("/api/jobs/%d/mark" % jid, json={}).status_code == 200
    time.sleep(0.1)
    env["driver"].inputs |= 1  # the door (input 0) opens while the laser runs
    j = wait_status(s, jid, "Failed")
    a = j["attempts"][0]
    assert a["result"] == "failed" and "door" in a["agent_error"]
    assert s.get("/api/station").json()["agent"]["state"] == "Idle"  # no board fault: no Reset needed


def test_station_screen_reports_what_it_did_with_a_start_press(env, caplog):
    s = login(env["station"], "op", "operator-pass")
    with caplog.at_level("INFO", logger="laserportal.backend"):
        r = s.post("/api/station/button-seen", json={"seq": 7, "button": "start", "action": "none",
                                                     "reason": "No job is loaded.", "page": "#/queue"})
    assert r.status_code == 200
    assert "press #7" in caplog.text and "NOT marked: No job is loaded." in caplog.text and "user op" in caplog.text


def test_mark_waits_longer_than_the_agent_may_before_firing():
    """The agent may wait for its command lock, the door and the start condition before it fires:
    the default 15 s would report "not reachable" for a mark that then happens."""
    seen = {}

    class Http:
        def request(self, method, path, headers=None, **kw):
            seen.update(kw, path=path)

            class R:
                status_code = 200

                @staticmethod
                def json():
                    return {"attempt_id": "a1"}
            return R()

    AgentClient(http=Http()).mark("a1")
    assert seen["path"] == "/mark" and seen["timeout"] >= 90


def test_one_object_found_on_inspection_leaves_the_plate_open(env):
    """Resolving an Unknown attempt that marked one object only says nothing about the rest of the plate."""
    t = setup_template(env)
    s = login(env["station"], "op", "operator-pass")
    jid = s.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()["id"]
    with env["db"].connect() as conn:
        conn.execute("INSERT INTO mark_log (job_id, attempt_id, entry, timestamp, operator, template_id,"
                     " template_version, values_marked, app_version, entity) VALUES (?, 'lost2', 'started', ?,"
                     " 'op', ?, 1, '{}', 'test', 'TAG')", (jid, time.time(), t["id"]))
    env["portal"].recover()
    assert s.get("/api/jobs/%d" % jid).json()["status"] == "Unknown"
    r = s.post("/api/jobs/%d/resolve" % jid, json={"result": "marked"})
    assert r.status_code == 200 and r.json()["status"] == "Open", r.text
    assert r.json()["attempts"][0]["result"] == "marked"


def test_dates_out_of_range_are_refused_not_crashed(env):
    a = login(env["office"], "admin", "admin-pass")
    for url in ("/api/history", "/api/changes"):
        r = a.get(url, params={"date_to": "9999-12-31"})
        assert r.status_code == 422, (url, r.status_code, r.text)


def test_user_language_is_de_or_en(env):
    a = login(env["office"], "admin", "admin-pass")
    uid = [u for u in a.get("/api/users").json() if u["username"] == "op"][0]["id"]
    assert a.patch("/api/users/%d" % uid, json={"language": "fr"}).status_code == 422
    assert a.patch("/api/users/%d" % uid, json={"language": "en"}).status_code == 200


def test_button_report_from_the_browser_is_one_log_line(env, caplog):
    s = login(env["station"], "op", "operator-pass")
    with caplog.at_level("INFO", logger="laserportal.backend"):
        r = s.post("/api/station/button-seen", json={"seq": 1, "button": "start", "action": "none",
                                                      "reason": "x\nERROR forged line", "page": "#/a\r\nb"})
    assert r.status_code == 200
    lines = [m for m in caplog.messages if "press #1" in m]
    assert lines and all("\n" not in m and "\r" not in m for m in lines)


def test_saved_io_signals_are_on_record_when_the_agent_is_away(env):
    saved = []
    env["portal"].agent.set_io_signals = lambda signals: (_ for _ in ()).throw(
        __import__("laserportal.backend.agent_client", fromlist=["AgentUnavailable"]).AgentUnavailable("down"))
    with pytest.raises(Exception):
        env["portal"].set_io_signals({"start": {"bit": 3}}, {"username": "admin"}, save=saved.append)
    assert saved
    with env["db"].connect() as conn:
        rows = conn.execute("SELECT * FROM change_log WHERE field = 'io_signals'").fetchall()
    assert len(rows) == 1


def test_history_says_when_it_is_cut_and_the_csv_has_everything(env):
    t = setup_template(env)
    s = login(env["office"], "op", "operator-pass")
    job_id = s.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()["id"]
    with env["db"].connect() as conn:
        conn.executemany("INSERT INTO mark_log (job_id, attempt_id, entry, timestamp, operator, template_id,"
                         " template_version, values_marked, app_version) VALUES (?, ?, 'started', ?, 'Meier', ?,"
                         " 1, '{}', 'test')", [(job_id, "h%d" % i, time.time() - i, t["id"]) for i in range(502)])
    r = s.get("/api/history")
    assert r.status_code == 200 and len(r.json()) == 500 and r.headers.get("X-More-Rows") == "1"
    assert s.get("/api/history", params={"operator": "eie"}).headers.get("X-More-Rows") == "1"  # part of the name
    assert s.get("/api/history", params={"operator": "Schulz"}).json() == []
    csv = s.get("/api/history", params={"format": "csv"}).text
    assert len(csv.strip().splitlines()) == 503  # header + every entry
    r = s.get("/api/history", params={"order": "nothing"})
    assert r.json() == [] and "X-More-Rows" not in r.headers


def _unreadable(env, marker="broken"):
    """The DLL refuses files whose name contains MARKER (as with a damaged or newer-format .ezd)."""
    from laserportal.agent.drivers.base import DriverError
    drv, orig = env["driver"], env["driver"].load_ezd

    def load(path):
        if marker in path:
            raise DriverError("load_ezd", 12, "lmc1_LoadEzdFile returned 12")
        return orig(path)
    drv.load_ezd = load


def test_unreadable_upload_leaves_the_loaded_job_and_the_laser_alone(env):
    setup_template(env)
    s = login(env["station"], "op", "operator-pass")
    jid = s.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()["id"]
    assert s.post("/api/jobs/%d/load" % jid).status_code == 200
    _unreadable(env)
    a = login(env["office"], "admin", "admin-pass")
    r = a.post("/api/templates", data={"name": "broken"}, files={"file": ("broken.ezd", b"\x00garbage")})
    assert r.status_code == 200, r.text
    t = r.json()
    assert not t["fields_read"] and "cannot process this file" in t["read_error"]
    assert "cannot read this .ezd" in t["problems"]["fields"]
    st = env["ctl"].status()
    assert st["state"] == "Loaded" and st["job"]["job_id"] == str(jid) and st["last_error"] is None
    # The 30 s loop leaves it alone: every try would reload the station's job in the DLL.
    calls = []
    real = env["portal"].agent.inspect_template
    env["portal"].agent.inspect_template = lambda *a, **k: calls.append(a) or real(*a, **k)
    assert env["portal"].read_template_fields() == {"read": [], "pending": 1}
    assert calls == []
    # Asked for on the screen: tried, and refused as the file's error, not the laser's.
    r = a.post("/api/templates/read-fields", params={"template_id": t["id"]})
    assert r.status_code == 422 and calls, r.text
    assert env["ctl"].status()["state"] == "Loaded"
    # The job is still the one loaded: it marks.
    assert s.post("/api/jobs/%d/mark" % jid, json={}).status_code == 200
    assert wait_status(s, jid, "Marked")["status"] == "Marked"


def test_editor_on_an_unreadable_base_is_refused_without_a_fault(env):
    ctl = env["ctl"]
    path = ctl.template_dir + "/broken_base.ezd"
    open(path, "w").write(PLATE.decode())
    _unreadable(env)
    from laserportal.agent.controller import AgentError
    for call in (lambda: ctl.edit_template("broken_base.ezd", "out1.ezd", [{"op": "move", "name": "TAG", "dx": 1, "dy": 0}]),
                 lambda: ctl.inspect_template("broken_base.ezd")):
        with pytest.raises(AgentError) as e:
            call()
        assert e.value.status_code == 422
        assert ctl.status()["state"] == "Idle" and ctl.status()["last_error"] is None


def test_io_signals_are_not_saved_during_a_mark(env):
    saved = []
    real = env["portal"].agent.status
    env["portal"].agent.status = lambda: dict(real(), state="Marking")
    with pytest.raises(Exception) as e:
        env["portal"].set_io_signals({"start": {"bit": 3}}, {"username": "admin"}, save=saved.append)
    assert getattr(e.value, "status_code", None) == 409 and saved == []


def test_objects_of_one_name_are_one_field(env):
    """CE-Schild: 'Tag Nr:', DN and PN several times over. The DLL fills every object of a name
    (lmc1_ChangeTextByName), so they are one field; the upload used to fail with a 500."""
    a = login(env["station"], "admin", "admin-pass")
    data = json.dumps({"objects": [{"name": "Tag Nr:", "text": "first"}, {"name": "DN"},
                                   {"name": "Tag Nr:", "text": "second"}, {"name": "DN"}, {"name": "PN"},
                                   {"name": "Tag Nr:"}]}).encode()
    r = a.post("/api/templates", data={"name": "CE-Schild"}, files={"file": ("CE-Schild.ezd", data)})
    assert r.status_code == 200, r.text
    fields = {f["object_name"]: f for f in r.json()["fields"]}
    assert sorted(fields) == ["DN", "PN", "Tag Nr:"]
    assert fields["Tag Nr:"]["example"] == "first"
    r = a.post("/api/templates/%d/reread" % r.json()["id"])  # reading again: one field per name too
    assert r.status_code == 200, r.text
    assert sorted(f["object_name"] for f in r.json()["fields"]) == ["DN", "PN", "Tag Nr:"]


def test_store_fields_skips_a_repeated_name_from_an_older_agent(env):
    portal = env["portal"]
    t = portal.upload_template("older", PLATE, {"username": "admin"})
    with portal.db.connect() as conn:
        conn.execute("DELETE FROM template_field WHERE template_id = ?", (t["id"],))
        portal._store_fields(conn, t["id"], [{"name": "A", "text": "1"}, {"name": "A", "text": "2"}], None)
        rows = conn.execute("SELECT object_name, example FROM template_field WHERE template_id = ?",
                            (t["id"],)).fetchall()
    assert [tuple(r) for r in rows] == [("A", "1")]


def test_template_preview_shows_the_files_own_picture(env, tmp_path):
    """Fixed marking that is not a text object (logo, text on an arc) shows in the preview: the
    .ezd's picture is drawn under the object boxes, over the box around all objects."""
    from test_ezd_thumb import make_ezd
    t = setup_template(env)
    a = login(env["station"], "admin", "admin-pass")
    portal = env["portal"]
    with portal.db.connect() as conn:
        conn.execute("UPDATE template SET inspection = ? WHERE id = ?", (json.dumps({"entities": [
            {"index": 0, "name": "SERIAL", "text": True, "box": [0, 0, 20, 5]},
            {"index": 1, "name": "", "text": False, "box": [0, 7, 20, 12]}]}), t["id"]))  # 20 x 12 mm
    r = a.get("/api/templates/%d/preview" % t["id"])
    assert r.status_code == 200 and "<image" not in r.text  # the mock's file has no picture
    path = tmp_path / "templates" / t["ezd_file"]
    make_ezd(str(path), dots=((2, 1), (11, 6)))  # drawn: 10 x 6 px, the objects' shape
    from laserportal.backend.service import file_hash
    with portal.db.connect() as conn:
        conn.execute("UPDATE template SET file_hash = ? WHERE id = ?", (file_hash(str(path)), t["id"]))
    r = a.get("/api/templates/%d/preview" % t["id"])
    assert r.status_code == 200 and "data:image/png;base64," in r.text
    make_ezd(str(path), dots=((2, 1), (5, 6)))  # 4 x 6 px: not the objects' shape, so left out
    with portal.db.connect() as conn:
        conn.execute("UPDATE template SET file_hash = ? WHERE id = ?", (file_hash(str(path)), t["id"]))
    r = a.get("/api/templates/%d/preview" % t["id"])
    assert r.status_code == 200 and "<image" not in r.text


def test_template_preview_draws_the_objects_lines(env, tmp_path):
    """The agent reads every object as lines (lmc1_GetAllCurveFromLib) when it reads the file; the
    preview draws them as vectors, so a fixed marking shows as it is."""
    a = login(env["station"], "admin", "admin-pass")
    data = json.dumps({"objects": [{"name": "T8", "text": "406488", "box": [0, 0, 10, 3]},
                                   {"name": "", "kind": "other", "box": [12, 0, 14, 2]}],
                       "curves": [[0, [[1, 1], [9, 2]]], [0, [[12, 0], [14, 2], [12, 2]]]]}).encode()
    r = a.post("/api/templates", data={"name": "ring"}, files={"file": ("ring.ezd", data)})
    assert r.status_code == 200, r.text
    t = r.json()
    assert (tmp_path / "templates" / (t["ezd_file"] + ".lines.json")).is_file()
    svg = a.get("/api/templates/%d/preview" % t["id"]).text
    assert 'stroke="#111"' in svg and "406488" in svg
    # The file changed outside the portal: its lines are not the file's any more, so not drawn.
    with open(str(tmp_path / "templates" / t["ezd_file"]), "ab") as f:
        f.write(b" ")
    with env["portal"].db.connect() as conn:
        conn.execute("UPDATE template SET file_hash = 'x' WHERE id = ?", (t["id"],))
    assert 'stroke="#111"' not in a.get("/api/templates/%d/preview" % t["id"]).text
