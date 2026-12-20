"""Edge cases found in the stability review (2026-11-27): each test is one bug that is fixed."""

import json
import threading
import time

import pytest

from laserportal.agent.controller import AgentError, Controller
from laserportal.agent.drivers.base import DriverError
from laserportal.agent.drivers.mock import MockDriver
from laserportal.app_config import AppConfig
from laserportal.backend.plan import valid_date
from laserportal.common import fill
from laserportal.common import states as S
from laserportal.common.validation import FieldSpec, validate_fields

from test_agent import FIELDS, load, tdir, wait_state  # noqa: F401 - tdir is a fixture
from test_backend import env, login, setup_template, wait_status  # noqa: F401 - env is a fixture


@pytest.fixture
def ctl(tdir):  # noqa: F811
    driver = MockDriver(mark_seconds=0.3, red_light_seconds=0.05)
    driver.door_output_bit, driver.door_bit = 3, 2
    c = Controller(driver, str(tdir), door_input_bit=2, door_close_output_bit=3, door_close_pulse_ms=30,
                   input_poll_seconds=0, call_timeout=3)
    yield c
    c.shutdown()


# ------------------------------------------------------------------------------ agent


def test_two_marks_at_once_fire_only_once(ctl):
    ctl.connect()
    load(ctl)
    results = []

    def press(aid):
        try:
            ctl.mark(aid)
            results.append("ok")
        except AgentError as e:
            results.append(e.status_code)

    threads = [threading.Thread(target=press, args=("a%d" % i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("ok") == 1 and all(r == 409 for r in results if r != "ok")
    wait_state(ctl, S.IDLE)
    assert len(ctl.driver.marks) == 1


def test_close_door_during_red_light_does_not_wedge_the_agent(ctl):
    ctl.connect()
    load(ctl)
    ctl.preview_start()
    st = ctl.close_door()  # used to queue behind the red-light loop, time out and fault the agent
    assert ctl.state == S.PREVIEW and st["state"] == S.PREVIEW
    ctl.preview_stop()
    assert ctl.state == S.LOADED


def test_red_light_can_be_left_without_lmc1_stopmark(ctl):
    def no_stop():
        raise DriverError("lmc1_StopMark", -2, "this MarkEzd.dll has no lmc1_StopMark")

    ctl.connect()
    load(ctl)
    ctl.preview_start()
    ctl.driver.stop_mark = no_stop
    ctl.preview_stop()
    assert ctl.state == S.LOADED


def test_fault_during_red_light_stops_the_loop_so_reset_works(ctl):
    ctl.connect()
    load(ctl)
    ctl.preview_start()
    ctl.driver.disconnected = True  # USB unplugged: the red-light pass fails
    wait_state(ctl, S.ERROR)
    ctl.driver.disconnected = False
    ctl.reset()
    assert ctl.state == S.OFFLINE
    ctl.connect()
    assert ctl.state == S.IDLE


@pytest.mark.parametrize("align", [{"dx": float("nan")}, {"angle": float("inf")}])
def test_non_finite_alignment_is_refused(ctl, align):
    ctl.connect()
    with pytest.raises(AgentError) as e:
        ctl.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, FIELDS, align=align)
    assert e.value.status_code == 422
    load(ctl)
    with pytest.raises(AgentError) as e:
        ctl.set_align(align)
    assert e.value.status_code == 422


def test_plate_places_must_be_finite(ctl):
    ctl.connect()
    with pytest.raises(AgentError) as e:
        ctl.load_job("B1", "plate.ezd", fields=FIELDS, slots=[
            {"key": "J1", "values": {"SERIAL": "A1"}, "dx": float("nan"), "dy": 0}])
    assert e.value.status_code == 422


def test_nul_in_a_value_is_refused_not_truncated(ctl):
    ctl.connect()
    with pytest.raises(AgentError) as e:
        load(ctl, values={"SERIAL": "A1\x00B"})
    assert e.value.status_code == 422
    assert ctl.state == S.IDLE


def test_text_the_driver_cannot_take_is_a_field_error_not_a_fault(ctl):
    ctl.driver.check_text = lambda v: "not in the code page" if "Ω" in v else None
    ctl.connect()
    with pytest.raises(AgentError) as e:
        load(ctl, values={"SERIAL": "AΩ"})
    assert e.value.status_code == 422 and "SERIAL" in e.value.detail
    assert ctl.state == S.IDLE


def test_optional_value_of_one_plate_is_not_marked_on_the_next(ctl):
    ctl.connect()
    ctl.load_job("B1", "plate.ezd", fields=FIELDS, slots=[
        {"key": "J1", "values": {"SERIAL": "A1", "DM": "code-1"}, "dx": 0, "dy": 0},
        {"key": "J2", "values": {"SERIAL": "A2"}, "dx": 45, "dy": 0}])
    ctl.mark("b1")
    assert ctl.get_attempt("b1", wait=5)["result"] == S.RESULT_MARKED
    assert [(m["SERIAL"], m["DM"]) for m in ctl.driver.marks] == [("A1", "code-1"), ("A2", "")]


def test_attempt_always_finishes_even_if_the_state_change_fails(ctl, monkeypatch):
    ctl.connect()
    load(ctl)
    real = ctl._set_state

    def boom(state):
        if state == S.IDLE:
            raise RuntimeError("listener broke")
        real(state)

    monkeypatch.setattr(ctl, "_set_state", boom)
    ctl.mark("a1")
    att = ctl.get_attempt("a1", wait=3)
    assert att["finished"] and att["result"] == S.RESULT_MARKED


# ------------------------------------------------------------------------------ portal


def test_marked_position_on_a_new_template_version_needs_a_reason(env):  # noqa: F811
    from test_backend import PLATE

    setup_template(env)
    s = login(env["station"], "op", "operator-pass")
    jid = s.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()["id"]
    s.post("/api/jobs/%d/load" % jid)
    assert s.post("/api/jobs/%d/mark" % jid, json={}).status_code == 200
    wait_status(s, jid, "Marked")

    a = login(env["office"], "admin", "admin-pass")
    t2 = a.post("/api/templates", data={"name": "plate"}, files={"file": ("plate.ezd", PLATE + b" ")}).json()
    assert a.post("/api/templates/%d/activate" % t2["id"]).status_code == 200

    job2 = s.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()
    assert job2["id"] != jid and job2["already_marked"] is True
    s.post("/api/jobs/%d/load" % job2["id"])
    r = s.post("/api/jobs/%d/mark" % job2["id"], json={})
    assert r.status_code == 409 and r.json()["detail"] == {"already_marked": True}


def test_cancel_is_refused_while_the_job_is_being_marked(env):  # noqa: F811
    setup_template(env)
    env["driver"].mark_seconds = 1.0
    s = login(env["station"], "op", "operator-pass")
    jid = s.post("/api/jobs/from-source", json={"ref": "V26-1/10"}).json()["id"]
    s.post("/api/jobs/%d/load" % jid)
    assert s.post("/api/jobs/%d/mark" % jid, json={}).status_code == 200
    assert s.get("/api/jobs/%d" % jid).json()["marking"] is True
    assert s.post("/api/jobs/%d/cancel" % jid).status_code == 409
    assert wait_status(s, jid, "Marked")["marking"] is False


def test_history_with_a_german_date_is_a_clean_422(env):  # noqa: F811
    v = login(env["office"], "view", "viewer-pass")
    assert v.get("/api/history", params={"date_from": "27.11.2026"}).status_code == 422


def test_the_last_admin_cannot_demote_or_deactivate_themselves(env):  # noqa: F811
    a = login(env["office"], "admin", "admin-pass")
    me = a.get("/api/me").json()
    uid = me.get("id") or next(u["id"] for u in a.get("/api/users").json() if u["username"] == "admin")
    assert a.patch("/api/users/%d" % uid, json={"role": "viewer"}).status_code == 409
    assert a.patch("/api/users/%d" % uid, json={"active": False}).status_code == 409
    assert a.post("/api/users", json={"username": "admin2", "password": "second-admin", "role": "admin",
                                      "language": "de"}).status_code == 200
    assert a.patch("/api/users/%d" % uid, json={"role": "operator"}).status_code == 200


def test_bad_field_settings_are_refused_on_save(env):  # noqa: F811
    t = setup_template(env)
    a = login(env["office"], "admin", "admin-pass")
    url = "/api/templates/%d/fields" % t["id"]
    for bad in ({"charset": "[A-Z"}, {"kind": "barcode"}, {"required": None}, {"max_length": "x"}):
        r = a.put(url, json=[dict({"object_name": "SERIAL"}, **bad)])
        assert r.status_code == 422, (bad, r.text)
    # A composed value with unbalanced braces is not stored in the version jobs are marked with ...
    assert a.put(url, json=[{"object_name": "TAG", "source_column": "=FT{tag"}]).status_code == 422
    now = next(x for x in a.get("/api/templates").json()["templates"] if x["id"] == t["id"])
    assert now["active"] and all(f["source_column"] != "=FT{tag" for f in now["fields"])
    # ... but in any other (work in progress); the screens that read it still work.
    with env["portal"].db.connect() as conn:
        conn.execute("UPDATE template SET active = 0 WHERE id = ?", (t["id"],))
    assert a.put(url, json=[{"object_name": "TAG", "source_column": "=FT{tag"}]).status_code == 200
    assert a.get("/api/source").status_code == 200


def test_composed_value_with_unbalanced_braces_reads_nothing():
    assert fill.names_used("=FT{tag") == []
    assert fill.fill("=FT{tag", {"tag": "1"})[0] == "FT{tag"
    assert fill.check("=FT{tag") is not None


def test_invalid_charset_is_a_field_error():
    r = validate_fields({"A": "x"}, [FieldSpec.from_dict({"name": "A", "charset": "[A-Z"})])
    assert not r.ok and "charset" in r.errors["A"][0]


def test_laser_dates_are_stored_zero_padded():
    assert valid_date("2026-9-1") == "2026-09-01"
    assert valid_date(" ") is None
    with pytest.raises(ValueError):
        valid_date("1.9.2026")


# ------------------------------------------------------------------------------ settings file


def _settings(tmp_path, change):
    p = tmp_path / "sickshitserver.json"
    AppConfig.write_default(str(p))
    raw = json.loads(p.read_text(encoding="utf-8"))
    change(raw)
    p.write_text(json.dumps(raw), encoding="utf-8")
    return str(p)


@pytest.mark.parametrize("change", [
    lambda r: r["station"].update(port=87000),
    lambda r: r["station"].update(port=0),
    lambda r: r["station"].update(port=8701, agent_port=8701),
    lambda r: r["station"].update(port="abc"),
    lambda r: r.update(laser="x"),
])
def test_impossible_settings_are_refused_with_a_message(tmp_path, change):
    with pytest.raises(ValueError):
        AppConfig.load(_settings(tmp_path, change))


def test_settings_file_that_is_not_an_object(tmp_path):
    p = tmp_path / "s.json"
    p.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError):
        AppConfig.load(str(p))


def test_settings_file_saved_as_ansi_names_the_line(tmp_path):
    p = _settings(tmp_path, lambda r: None)
    with open(p, "ab") as f:
        f.write(b"\n\xfc")
    with pytest.raises(ValueError) as e:
        AppConfig.load(p)
    assert "UTF-8" in str(e.value)


def test_mdns_name_with_local_suffix(tmp_path):
    p = _settings(tmp_path, lambda r: r["station"].update(mdns_name="laser.local"))
    assert AppConfig.load(p).portal().mdns_name == "laser"
