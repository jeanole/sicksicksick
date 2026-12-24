"""Findings of the reliability review in the portal."""

import sqlite3
import threading
import time

import pytest
from fastapi.testclient import TestClient

from laserportal.backend.agent_client import AgentRefused
from laserportal.backend.service import PortalError
from test_local_and_batches import PLATE, add_order, env, login, make_template, wait_job  # noqa: F401

U = {"username": "admin"}
REF = "V26-9/10"


def prep(env, n=3):  # noqa: F811
    c = login(env["c"])
    t = make_template(c)
    c.put("/api/part-types/TAG", json={"template_name": "tag_plate"})
    add_order(c, n=n)
    return c, t


def job(c, ref=REF):
    return c.post("/api/jobs/from-source", json={"ref": ref}).json()


def mark(c, jid, **body):
    assert c.post("/api/jobs/%d/load" % jid).status_code == 200
    return c.post("/api/jobs/%d/mark" % jid, json=body)


def test_stop_while_the_portal_prepares_the_mark_keeps_it_from_firing(env):  # noqa: F811
    c, _t = prep(env)
    j, p = job(c), env["portal"]
    assert c.post("/api/jobs/%d/load" % j["id"]).status_code == 200
    k = sqlite3.connect(p.db.path, isolation_level=None)
    k.execute("BEGIN IMMEDIATE")   # somebody's long write: the mark waits for it
    out = []

    def go():
        try:
            out.append(p.mark(j["id"], U))
        except PortalError as e:
            out.append(e)

    th = threading.Thread(target=go)
    th.start()
    time.sleep(0.6)
    p.stop()
    k.execute("ROLLBACK")
    k.close()
    th.join()
    assert isinstance(out[0], PortalError) and "stopped before" in out[0].message
    time.sleep(0.3)
    assert not env["driver"].marks and p.get_job(j["id"])["status"] == "Open"
    # The next Mark is a new one.
    assert c.post("/api/jobs/%d/mark" % j["id"], json={}).status_code == 200
    wait_job(c, j["id"], "Marked")


def test_a_failed_second_mark_leaves_the_position_marked(env, monkeypatch):  # noqa: F811
    c, _t = prep(env)
    jid, p = job(c)["id"], env["portal"]
    assert mark(c, jid).status_code == 200
    wait_job(c, jid, "Marked")
    time.sleep(0.2)
    env["driver"].mark_seconds = 3
    assert mark(c, jid, remark_reason="faint").status_code == 200
    time.sleep(0.2)
    c.post("/api/stop")
    end = time.time() + 5
    while p.get_job(jid)["marking"] and time.time() < end:
        time.sleep(0.05)
    j = p.get_job(jid)
    assert {a["result"] for a in j["attempts"]} == {"marked", "stopped"}
    assert j["status"] == "Marked" and p._ref_state(REF)["marked"]
    r = c.patch("/api/source/items/values", json={"ref": REF, "values": {"tag": "OTHER"}})
    assert r.status_code == 409
    assert c.delete("/api/source/items", params={"ref": REF}).status_code == 409


def test_a_new_template_for_the_order_cancels_the_loaded_job(env):  # noqa: F811
    c, _t = prep(env)
    t2 = c.post("/api/templates", data={"name": "other"}, files={"file": ("t.ezd", PLATE)}).json()
    c.put("/api/templates/%d/fields" % t2["id"], json=[{"object_name": "TAG", "source_column": "tag"}])
    assert c.post("/api/templates/%d/activate" % t2["id"]).status_code == 200
    jid = job(c)["id"]
    assert c.post("/api/jobs/%d/load" % jid).status_code == 200
    assert c.put("/api/orders/V26-9/plan", json={"template_name": "other"}).status_code == 200
    r = c.post("/api/jobs/%d/mark" % jid, json={})
    assert r.status_code == 409 and "cancelled" in r.json()["error"] and not env["driver"].marks
    assert job(c)["template"]["name"] == "other"


def test_a_position_set_aside_is_not_marked(env):  # noqa: F811
    c, _t = prep(env)
    jid = job(c)["id"]
    assert c.post("/api/jobs/%d/load" % jid).status_code == 200
    assert c.post("/api/source/items/open", params={"ref": REF, "open": False}).status_code == 200
    r = c.post("/api/jobs/%d/mark" % jid, json={})
    assert r.status_code == 409 and "set aside" in r.json()["error"] and not env["driver"].marks


def test_an_attempt_that_could_not_be_logged_is_not_watched_for_ever(env, monkeypatch):  # noqa: F811
    c, _t = prep(env)
    jid, p = job(c)["id"], env["portal"]
    assert c.post("/api/jobs/%d/load" % jid).status_code == 200

    def refuse(*a, **k):
        raise AgentRefused(409, {"error": "door open"})

    def locked(*a, **k):
        raise sqlite3.OperationalError("database is locked")

    with monkeypatch.context() as m:
        m.setattr(p.agent, "mark", refuse)
        m.setattr(p, "_record_result", locked)
        with pytest.raises(sqlite3.OperationalError):
            p.mark(jid, U)
    assert not p._watching


def test_two_people_adding_the_same_position_at_once(env):  # noqa: F811
    prep(env)
    p, out, gate = env["portal"], [], threading.Barrier(2)

    def go(v):
        gate.wait()
        try:
            p.source_order("NEW", [{"position": "1", "values": {"tag": v}}], U, "TAG")
            out.append(v)
        except PortalError as e:
            assert e.message == "positions_exist"

    ts = [threading.Thread(target=go, args=(v,)) for v in ("A", "B")]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len(out) == 1 and p.source.get("NEW/1").values["tag"] == out[0]


def test_numbers_and_shapes_that_cannot_be_are_refused(env):  # noqa: F811
    c, t = prep(env)
    c2 = login(TestClient(c.app, raise_server_exceptions=False))

    def send(method, url, raw):
        return c2.request(method, url, content=raw, headers={"Content-Type": "application/json"}).status_code

    tid = t["id"]
    assert send("GET", "/api/jobs/99999999999999999999", b"") == 422
    assert send("POST", "/api/source/orders", b'{"order_no":"Z","positions":[{"position":"1","values":["a"]}]}') == 422
    for raw in (b'{"dx":NaN}', b'{"dx":1e999}', b'{"dx":60}'):
        assert send("PUT", "/api/templates/%d/align" % tid, raw) == 422
    assert send("POST", "/api/align", b'{"dx":NaN}') == 422
    for raw in (b'{"plate_width_mm":1e999,"plate_height_mm":20}', b'{"max_cols":99999999999999999999}'):
        assert send("PUT", "/api/templates/%d/layout" % tid, raw) == 422
    assert send("GET", "/api/templates", b"") == 200


def test_a_run_does_not_ask_the_order_source_for_the_next_position_of_every_plate(env):  # noqa: F811
    c, t = prep(env, 3)
    p, n = env["portal"], []
    b = c.post("/api/batches", json={"refs": ["V26-9/%d" % (10 * i) for i in (1, 2, 3)],
                                     "template_id": t["id"]}).json()["batches"][0]
    real = p.source.order_records
    p.source.order_records = lambda *a, **k: (n.append(1), real(*a, **k))[1]
    assert c.get("/api/batches/%d" % b).status_code == 200 and not n


def test_stop_needs_a_sign_in_and_answers(env):  # noqa: F811
    c, _t = prep(env)
    assert c.post("/api/stop").status_code == 200
    assert TestClient(c.app).post("/api/stop").status_code == 401
