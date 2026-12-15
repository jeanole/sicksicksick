"""Local source (Orders screen), templates filled from it, and several plates in one run."""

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


def test_exported_orders_import_again_unchanged(env):
    """The export's "open" column is the open flag, not a value: importing the file again changes
    nothing, and a set-aside position stays set aside."""
    c = login(env["c"])
    add_order(c, 3)
    assert c.post("/api/source/items/open", params={"ref": "V26-9/20", "open": "false"}).status_code == 200
    before = {r["ref"]: r for r in c.get("/api/source/items", params={"closed": "true"}).json()}
    data = c.get("/api/source/export").content
    assert b"open" in data.splitlines()[0]
    r = c.post("/api/source/import", files={"file": ("orders.csv", data)}).json()
    assert r["skipped"] == [] and r["updated"] == 3, r
    after = {r["ref"]: r for r in c.get("/api/source/items", params={"closed": "true"}).json()}
    assert after == before
    assert all("open" not in rec["values"] for rec in after.values())
    # a file without the column leaves the open state alone; 0 / 1 set it
    r = c.post("/api/source/import", files={"file": ("o.csv", b"order_no;position;tag\nV26-9;20;FT-102\n")}).json()
    assert r["updated"] == 1 and env["portal"].source.is_open("V26-9/20") is False
    r = c.post("/api/source/import", files={"file": ("o.csv", b"order_no;position;tag;open\nV26-9;20;FT-102;1\n")}).json()
    assert r["updated"] == 1 and env["portal"].source.is_open("V26-9/20") is True
    r = c.post("/api/source/import", files={"file": ("o.csv", b"order_no;position;tag;open\nV26-9;20;FT-102;vielleicht\n")})
    assert r.json()["skipped"][0]["line"] == 2


def test_order_number_with_a_slash_can_be_planned(env):
    c = login(env["c"])
    make_template(c)
    add_order(c, 1, order="2026/17")
    r = c.put("/api/orders/2026%2F17/plan", json={"laser_date": "2026-12-24"})
    assert r.status_code == 200, r.text
    r = c.put("/api/part-types/A%2FB", json={"template_name": "tag_plate"})
    assert r.status_code == 200, r.text
    r = c.delete("/api/part-types/A%2FB", params={"template_name": "tag_plate"})
    assert r.status_code == 200, r.text


def test_values_changed_after_loading_are_never_marked_stale(env):
    """The office changes a position after the station loaded it: Markieren refuses, loading again
    takes the new value, and that is what the laser marks (one plate and a run)."""
    c = login(env["c"])
    t = make_template(c)
    add_order(c, 3)
    refs = [r["ref"] for r in c.get("/api/queue").json()["records"]]
    # one plate
    jid = c.post("/api/jobs/from-source", json={"ref": refs[0], "template_id": t["id"]}).json()["id"]
    assert c.post("/api/jobs/%d/load" % jid).status_code == 200
    assert c.patch("/api/source/items/values", json={"ref": refs[0], "values": {"tag": "FT-NEW"}}).status_code == 200
    r = c.post("/api/jobs/%d/mark" % jid, json={})
    assert r.status_code == 409 and r.json()["error"] == "values_changed" and r.json()["fields"] == ["TAG"], r.text
    assert env["driver"].marks == [] and c.get("/api/history").json() == []
    assert c.get("/api/jobs/%d" % jid).json()["values"]["TAG"] == "FT-NEW"  # the page shows the new one
    assert c.post("/api/jobs/%d/load" % jid).json()["job"]["values"]["TAG"] == "FT-NEW"
    assert c.post("/api/jobs/%d/mark" % jid, json={}).status_code == 200
    wait_job(c, jid, "Marked")
    assert [m["TAG"] for m in env["driver"].marks] == ["FT-NEW"]
    # a run
    b = c.post("/api/batches", json={"refs": refs[1:], "template_id": t["id"]}).json()["batches"][0]
    assert c.post("/api/batches/%d/load" % b).status_code == 200
    assert c.patch("/api/source/items/values", json={"ref": refs[2], "values": {"dn": "999"}}).status_code == 200
    r = c.post("/api/batches/%d/mark" % b, json={})
    assert r.status_code == 409 and r.json()["refs"] == [refs[2]], r.text
    assert c.post("/api/batches/%d/load" % b).status_code == 200
    assert c.post("/api/batches/%d/mark" % b, json={}).status_code == 200
    for j in c.get("/api/batches/%d" % b).json()["jobs"]:
        wait_job(c, j["id"], "Marked")
    assert [m["RATING"] for m in env["driver"].marks[1:]] == ["DN100 PN16", "DN999 PN16"]


def test_signing_in_never_waits_for_a_write(env):
    """Every request checks the session: that must not queue behind someone else's long write."""
    c = login(env["c"])
    with env["db"].connect() as conn:  # the session last seen long ago: its time is due to be written
        conn.execute("UPDATE sessions SET last_seen = ?", (time.time() - 3600,))
    hold = sqlite3.connect(env["db"].path, timeout=1)
    hold.execute("BEGIN IMMEDIATE")  # someone holds the write lock (a big import)
    try:
        t0 = time.time()
        r = c.get("/api/rev")
        assert r.status_code == 200 and time.time() - t0 < 2, (r.status_code, time.time() - t0)
    finally:
        hold.rollback()
        hold.close()


def test_big_csv_import_leaves_room_for_other_writes(env, monkeypatch):
    import threading
    from laserportal.backend import service
    monkeypatch.setattr(service, "IMPORT_CHUNK_S", 0.1)
    c = login(env["c"])
    make_template(c)
    rows = ["order_no;position;tag;dn;pn"] + ["B%d;%d;T%d;50;16" % (i // 50, i % 50 + 1, i) for i in range(3000)]
    out = {}
    th = threading.Thread(target=lambda: out.update(r=c.post("/api/source/import",
                                                             files={"file": ("o.csv", "\n".join(rows).encode())})))
    th.start()
    time.sleep(0.3)
    t0 = time.time()
    with env["db"].connect() as conn:  # e.g. a mark's 'started' entry
        conn.execute("UPDATE users SET language = 'de' WHERE username = 'op'")
    waited = time.time() - t0
    th.join()
    assert out["r"].status_code == 200 and out["r"].json()["created"] == 3000
    assert waited < 2, waited


def test_csv_with_some_columns_changes_only_those(env):
    c = login(env["c"])
    make_template(c)
    add_order(c, 2)
    before = {r["ref"]: r for r in c.get("/api/source/items").json()}
    r = c.post("/api/source/import", files={"file": ("o.csv", b"order_no;position;tag\nV26-9;10;FT-NEW\n")})
    assert r.status_code == 200 and r.json()["updated"] == 1, r.text
    after = {r["ref"]: r for r in c.get("/api/source/items").json()}
    a = after["V26-9/10"]
    assert a["part_type"] == "TAG" and a["values"]["tag"] == "FT-NEW"
    assert (a["values"]["dn"], a["values"]["pn"]) == (before["V26-9/10"]["values"]["dn"], "16")
    assert after["V26-9/20"] == before["V26-9/20"]
    # An empty cell for a column the position never had adds nothing; a new position gets no empty values.
    r = c.post("/api/source/import", files={"file": ("o.csv", b"order_no;position;tag;extra\nV26-9;20;FT-102;\nV26-9;30;FT-9;\n")})
    assert r.json() == {"created": 1, "updated": 1, "skipped": []}, r.text
    items = {r["ref"]: r for r in c.get("/api/source/items").json()}
    assert "extra" not in items["V26-9/20"]["values"] and "extra" not in items["V26-9/30"]["values"]
    rows = [x for x in c.get("/api/changes").json() if x["subject"] == "V26-9/20" and x["field"] == "values"]
    assert rows == []  # nothing changed, nothing logged


def test_duplicate_a_position_as_the_next_one_of_its_order(env):
    c = login(env["c"])
    add_order(c, 2, order="52151")  # positions 10 and 20
    r = c.post("/api/source/items/duplicate?ref=" + "52151/10")
    assert r.status_code == 200, r.text
    assert r.json() == {"ref": "52151/021", "position": "021"}  # after the highest, 3 digits at least
    items = {x["ref"]: x for x in c.get("/api/source/items?q=52151").json()}
    copy = items["52151/021"]
    assert copy["values"] == items["52151/10"]["values"] and copy["part_type"] == "TAG" and copy["open"]
    assert c.post("/api/source/items/duplicate?ref=52151/nope").status_code == 404


def test_next_position():
    from laserportal.backend.service import Portal
    assert Portal.next_position([]) == "001"
    assert Portal.next_position(["001", "002"]) == "003"
    assert Portal.next_position(["9", "A"]) == "010"
    assert Portal.next_position(["0999"]) == "1000"


def test_run_preview_is_the_template_with_every_plates_values_without_loading(env):
    """The run page draws the template on each plate of the run, each with its own position's values,
    before loading too; the plates the run leaves empty show the objects' outlines only."""
    c = login(env["c"])
    t = make_template(c)
    with env["portal"].db.connect() as conn:
        conn.execute("UPDATE template SET inspection = ? WHERE id = ?", (json.dumps({"entities": [
            {"index": 0, "name": "TAG", "text": True, "box": [-30, 10, -10, 14]},
            {"index": 1, "name": "RATING", "text": True, "box": [-30, 4, -10, 8]}]}), t["id"]))
    add_order(c, 3)
    refs = [r["ref"] for r in c.get("/api/queue").json()["records"]]
    bid = c.post("/api/batches", json={"refs": refs, "template_id": t["id"]}).json()["batches"][0]
    r = c.get("/api/batches/%d/preview" % bid)  # not loaded: no laser needed
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    for text in ("FT-101", "FT-102", "FT-103", "DN50 PN16", "DN150 PN16", "Lauf %d" % bid):
        assert text in r.text
    assert r.text.count('stroke-dasharray="5 3"') == 4  # four plate outlines, the fourth empty
    assert c.post("/api/batches/%d/load" % bid).status_code == 200
    r = c.get("/api/batches/%d/preview" % bid)
    assert r.status_code == 200 and "FT-103" in r.text
