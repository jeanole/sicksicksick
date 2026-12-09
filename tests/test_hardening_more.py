"""Edge cases of the stability review, second part (2026-11-27): each test is one fixed bug."""

import io
import json
import types
import zipfile

import pytest

from laserportal import mdns
from laserportal.agent.controller import Controller
from laserportal.agent.drivers.mock import MockDriver
from laserportal.backend.source import SourceUnavailable, SqlSource
from laserportal.common import states as S

from test_agent import FIELDS, load, tdir, wait_state  # noqa: F401 - tdir is a fixture
from test_local_and_batches import env, login, make_template  # noqa: F401 - env is a fixture


# ------------------------------------------------------------------------------ agent


def test_hung_mark_without_driver_process_ends_with_a_fault(tdir):  # noqa: F811
    driver = MockDriver(mark_seconds=30, red_light_seconds=0.05)
    c = Controller(driver, str(tdir), input_poll_seconds=0, call_timeout=3, mark_timeout=0.3)
    try:
        c.connect()
        load(c)
        c.mark("a1")
        att = c.get_attempt("a1", wait=10)  # limit: 0.3 s per plate + 5 s
        assert att["finished"] and att["result"] == S.RESULT_FAILED and "did not end" in att["error_message"]
        wait_state(c, S.ERROR)
    finally:
        c.shutdown()


# ------------------------------------------------------------------------------ portal


def test_unconfirmed_field_can_still_be_saved(env):  # noqa: F811
    c = login(env["c"])
    t = make_template(c)
    r = c.put("/api/templates/%d/fields" % t["id"], json=[{"object_name": "TAG", "variable": None}])
    assert r.status_code == 200, r.text  # null = "not confirmed yet", as the template screen sends it


def test_after_a_portal_restart_a_loaded_job_is_not_replaced_silently(env):  # noqa: F811
    c = login(env["c"])
    make_template(c)
    r = c.post("/api/source/orders", json={"order_no": "R1", "part_type": "TAG", "template_name": "tag_plate",
                                           "status": "ready", "positions": [
                                               {"position": "10", "values": {"tag": "A", "dn": "50", "pn": "16"}},
                                               {"position": "20", "values": {"tag": "B", "dn": "50", "pn": "16"}}]})
    assert r.status_code == 200, r.text
    j1 = c.post("/api/jobs/from-source", json={"ref": "R1/10"}).json()["id"]
    j2 = c.post("/api/jobs/from-source", json={"ref": "R1/20"}).json()["id"]
    assert c.post("/api/jobs/%d/load" % j1).status_code == 200
    env["portal"].loaded_by = None  # as after a restart of the portal: the agent still has job 1
    r = c.post("/api/jobs/%d/load" % j2)
    assert r.status_code == 409 and r.json() == {"error": "loaded_by_other", "job_id": str(j1), "by": None, "at": None}
    assert c.post("/api/jobs/%d/load?force=true" % j2).status_code == 200


def test_order_form_does_not_reset_the_status_of_an_existing_order(env):  # noqa: F811
    c = login(env["c"])
    make_template(c)
    base = {"order_no": "S1", "part_type": "TAG", "template_name": "tag_plate", "status": "hold",
            "positions": [{"position": "10", "values": {"tag": "A", "dn": "50", "pn": "16"}}]}
    assert c.post("/api/source/orders", json=base).status_code == 200
    more = dict(base, status="review", positions=[{"position": "20", "values": {"tag": "B", "dn": "50", "pn": "16"}}])
    assert c.post("/api/source/orders", json=more).status_code == 200
    statuses = {it["ref"]: it["status"] for it in c.get("/api/source/items").json()}
    assert statuses == {"S1/10": "hold", "S1/20": "hold"}


def test_cancel_is_logged_and_seen_by_other_browsers(env):  # noqa: F811
    c = login(env["c"])
    make_template(c)
    c.post("/api/source/orders", json={"order_no": "C1", "part_type": "TAG", "template_name": "tag_plate",
                                       "status": "ready", "positions": [
                                           {"position": "10", "values": {"tag": "A", "dn": "50", "pn": "16"}}]})
    jid = c.post("/api/jobs/from-source", json={"ref": "C1/10"}).json()["id"]
    rev = c.get("/api/rev").json()["rev"]
    assert c.post("/api/jobs/%d/cancel" % jid).status_code == 200
    assert c.get("/api/rev").json()["rev"] > rev
    rows = [r for r in c.get("/api/changes").json() if r["area"] == "job"]
    assert rows and rows[0]["new_value"] == "Cancelled" and rows[0]["subject"] == "C1/10"


@pytest.mark.parametrize("meta", [[], {"format": 1, "name": 5}, {"format": 1, "name": "x", "fields": [{"a": 1}]},
                                  {"format": 1, "name": "x", "part_types": "TAG"}])
def test_damaged_template_package_is_a_clean_422(env, meta):  # noqa: F811
    c = login(env["c"])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("template.json", json.dumps(meta))
        z.writestr("template.ezd", b"{}")
    r = c.post("/api/templates", files={"file": ("x.zip", buf.getvalue())})
    assert r.status_code == 422, r.text
    assert c.get("/api/templates").json()["templates"] == []  # nothing half imported


def test_too_many_wrong_passwords_wait_a_minute(env):  # noqa: F811
    c = env["c"]
    for _ in range(5):
        assert c.post("/api/login", json={"username": "op", "password": "wrong-pass"}).status_code == 401
    assert c.post("/api/login", json={"username": "op", "password": "operator-pass"}).status_code == 429
    assert c.post("/api/login", json={"username": "admin", "password": "admin-pass"}).status_code == 200


def test_unknown_user_costs_a_password_check(env, monkeypatch):  # noqa: F811
    from laserportal.backend import auth as auth_mod

    calls = []
    real = auth_mod.verify_password
    monkeypatch.setattr(auth_mod, "verify_password", lambda p, h: calls.append(h) or real(p, h))
    assert env["c"].post("/api/login", json={"username": "nobody", "password": "whatever1"}).status_code == 401
    assert calls == [auth_mod._DUMMY_HASH]


# ------------------------------------------------------------------------------ company database


def _sql(paramstyle):
    s = SqlSource.__new__(SqlSource)
    s.module = types.SimpleNamespace(paramstyle=paramstyle, __name__="fake")
    return s


def test_percent_in_a_query_is_kept_for_format_drivers():
    sql, args = _sql("pyformat")._convert("SELECT * FROM t WHERE a LIKE 'X%' AND ref = :ref", {"ref": "R"})
    assert sql == "SELECT * FROM t WHERE a LIKE 'X%%' AND ref = %(ref)s" and args == {"ref": "R"}
    sql, args = _sql("qmark")._convert("SELECT * FROM t WHERE a LIKE 'X%' AND ref = :ref", {"ref": "R"})
    assert sql == "SELECT * FROM t WHERE a LIKE 'X%' AND ref = ?" and args == ("R",)


def test_unknown_placeholder_is_source_unavailable_not_a_crash():
    with pytest.raises(SourceUnavailable):
        _sql("qmark")._convert("SELECT * FROM t WHERE ref = :reference", {"ref": "R"})


# ------------------------------------------------------------------------------ launcher pieces


def test_mdns_joins_cards_that_got_an_address_later(monkeypatch):
    class FakeSock:
        def __init__(self):
            self.joined = []

        def setsockopt(self, level, opt, value):
            self.joined.append(value)

    r = mdns.Responder("laser")
    r._sock = FakeSock()
    r.joined = {"10.0.0.5"}
    sent = []
    monkeypatch.setattr(r, "_send_multicast", lambda packet, ip: sent.append(ip))
    monkeypatch.setattr(mdns, "local_ipv4", lambda: ["10.0.0.5", "192.168.1.20"])
    assert r.rejoin() == ["192.168.1.20"]
    assert r.joined == {"10.0.0.5", "192.168.1.20"} and sent == ["192.168.1.20"]
    assert r.rejoin() == []


def test_demo_never_deletes_a_folder_it_did_not_make(tmp_path):
    from laserportal import demo

    keep = tmp_path / "important.txt"
    keep.write_text("keep me", encoding="utf-8")
    with pytest.raises(SystemExit):
        demo.main(str(tmp_path))
    assert keep.read_text(encoding="utf-8") == "keep me"


def test_demo_never_deletes_a_real_data_folder(tmp_path):
    """The real data folder holds just what the demo makes (portal.sqlite, templates, logs): only the
    demo's marker file may make a folder the demo's to delete."""
    from laserportal import demo

    (tmp_path / "templates").mkdir()
    (tmp_path / "templates" / "typenschild_v3.ezd").write_bytes(b"ezd")
    (tmp_path / "logs").mkdir()
    (tmp_path / "portal.sqlite").write_bytes(b"db")
    with pytest.raises(SystemExit, match="not a demo folder"):
        demo.main(str(tmp_path))
    assert (tmp_path / "portal.sqlite").read_bytes() == b"db"
    assert (tmp_path / "templates" / "typenschild_v3.ezd").exists()
