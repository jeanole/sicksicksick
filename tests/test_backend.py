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
    assert "<title>SickShitServer</title>" in page.text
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


def test_upload_without_laser_keeps_the_file_and_reads_fields_on_connect(env):
    a = login(env["station"], "admin", "admin-pass")
    assert a.post("/api/station/disconnect").status_code == 200
    r = a.post("/api/templates", data={"name": "plate"}, files={"file": ("plate.ezd", PLATE)})
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["fields_read"] == 0 and t["fields"] == [] and not t["file_missing"]
    r = a.post("/api/templates/%d/activate" % t["id"])
    assert r.status_code == 422 and "not been read" in r.text
    r = a.post("/api/templates/read-fields", params={"template_id": t["id"]})
    assert r.status_code == 409 and "Verbinden" in r.text
    # Connecting reads them.
    assert a.post("/api/station/connect").status_code == 200
    t = [x for x in a.get("/api/templates").json()["templates"] if x["id"] == t["id"]][0]
    assert t["fields_read"] == 1 and [f["object_name"] for f in t["fields"]] == ["SERIAL", "TAG"]
    assert a.post("/api/templates/read-fields").json() == {"read": [], "pending": 0}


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
