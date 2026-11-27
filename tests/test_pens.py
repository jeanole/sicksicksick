"""Pens of a template version: read from the .ezd, shown, compared with the previous version.

Against the mock driver; the same calls against the stand-in DLL are in tests/test_ezcad_fake_dll.py,
the argument layout against the laser's own DLL in tests/test_vendor_dll.py.
"""

import json

import pytest

from laserportal.agent.drivers.base import PEN_FIELDS
from laserportal.agent.drivers import ezcad
from laserportal.backend import pens as pen_tools

from test_template_files import portal_client


def tpl(power=80.0, speed=1000.0, disabled=False, extra_pen=False) -> bytes:
    objects = [{"name": "TAG", "text": "{tag}", "box": [-20, 0, 20, 6], "pen": 1},
               {"name": "", "kind": "curve", "box": [5, -8, 15, -2], "pen": 2}]
    pens = {"1": {"power": power, "speed": speed, "freq": 30000, "name": "Stahl"},
            "2": {"power": 20.0, "disabled": disabled}}
    if extra_pen:
        objects.append({"name": "DN", "text": "DN50", "box": [-20, -8, 0, -2], "pen": 3})
    return json.dumps({"objects": objects, "pens": pens}).encode()


@pytest.fixture
def portal(tmp_path):
    c, ctl = portal_client(tmp_path, "p")
    ctl.pen_adjust = True  # as after the smoke test's pen step (laser.pen_adjust)
    yield c
    ctl.shutdown()


def upload(c, name, data):
    r = c.post("/api/templates", data={"name": name}, files={"file": ("t.ezd", data)})
    assert r.status_code == 200, r.text
    return r.json()


def test_pens_read_on_upload_with_their_objects(portal):
    t = upload(portal, "plate", tpl())
    rows = {r["no"]: r for r in t["pen_table"]}
    assert sorted(rows) == [1, 2]
    assert rows[1]["params"]["power"] == 80.0 and rows[1]["params"]["freq"] == 30000
    assert rows[1]["name"] == "Stahl" and rows[1]["objects"] == ["TAG"]
    assert rows[2]["unnamed"] == 1 and rows[2]["objects"] == []
    assert set(rows[1]["params"]) == {f for f, _ in PEN_FIELDS}
    assert t["pen_prev_version"] is None and not rows[1]["changed"]
    assert t["pen_warnings"] == []


def test_new_version_shows_and_logs_what_changed(portal):
    upload(portal, "plate", tpl())
    t = upload(portal, "plate", tpl(power=85.0, extra_pen=True))
    rows = {r["no"]: r for r in t["pen_table"]}
    assert t["pen_prev_version"] == 1
    assert rows[1]["changed"] == {"power": [80.0, 85.0]}
    assert rows[2]["changed"] == {} and not rows[2]["new"]
    assert rows[3]["new"]
    note = [x for x in portal.get("/api/changes").json() if x["field"] == "new version"][0]["note"]
    assert "pens against v1: pen 1 power 80 % -> 85 %, pen 3 new" in note


def test_same_pens_log_nothing(portal):
    upload(portal, "plate", tpl())
    t = upload(portal, "plate", tpl())
    assert all(not r["changed"] and not r["new"] for r in t["pen_table"])
    note = [x for x in portal.get("/api/changes").json() if x["field"] == "new version"][0]["note"]
    assert "pens against" not in note


def test_switched_off_pen_is_a_warning(portal):
    t = upload(portal, "plate", tpl(disabled=True))
    assert t["pen_warnings"] == [{"code": "pen_disabled", "pen": 2, "objects": [], "unnamed": 1}]
    assert not t["problems"].get("pens")  # a note, not a reason to refuse activation


def test_changes_compares_settings_name_and_state():
    old = {"no": 1, "name": "A", "disabled": False, "params": {"power": 50.0, "freq": 20000}}
    new = {"no": 1, "name": "B", "disabled": True, "params": {"power": 50.0 + 1e-12, "freq": 25000}}
    assert pen_tools.changes(old, new) == {"freq": [20000, 25000], "name": ["A", "B"], "disabled": [False, True]}
    assert pen_tools.changes(None, new) == {}


def test_pen_signatures_follow_the_field_order():
    """GetPenParam: the pen number, then one pointer per PEN_FIELDS entry; SetPenParam: the same as values."""
    star = {"int": "int*", "double": "double*", "BOOL": "BOOL*"}
    assert ezcad.C_SIGS["lmc1_GetPenParam"][1] == ["int"] + [star[k] for _, k in PEN_FIELDS]
    assert ezcad.C_SIGS["lmc1_SetPenParam"][1] == ["int"] + [k for _, k in PEN_FIELDS]


def test_smoke_test_has_the_same_pen_fields():
    import importlib.util
    import os

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location("smoke_test", os.path.join(root, "tools", "smoke_test.py"))
    smoke = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(smoke)
    assert smoke.PEN_FIELDS == PEN_FIELDS and smoke.PEN_CALLS == ezcad.PEN_CALLS


# -------------------------------------------------------------------- adjusting a run at the station

import time  # noqa: E402

from laserportal.agent.controller import AgentError, Controller  # noqa: E402
from laserportal.agent.drivers.mock import MockDriver  # noqa: E402
from laserportal.common import states as S  # noqa: E402


@pytest.fixture
def agent(tmp_path):
    (tmp_path / "plate.ezd").write_bytes(tpl(disabled=True))
    (tmp_path / "other.ezd").write_bytes(tpl(power=50.0))
    driver = MockDriver(mark_seconds=0.05, red_light_seconds=0.02)
    c = Controller(driver, str(tmp_path), input_poll_seconds=0, call_timeout=5, pen_adjust=True)
    c.connect()
    c.load_job("J1", "plate.ezd", {"TAG": "A1"}, [{"name": "TAG", "max_length": 10}])
    yield c, driver
    c.shutdown()


def test_agent_writes_the_run_values_in_memory_only(agent):
    c, d = agent
    st = c.set_pens({"1": {"power": 85, "loops": 2}})
    assert st["job"]["pens"] == {"1": {"loops": [1, 2], "power": [80.0, 85.0]}}
    assert d.pen(1).params["power"] == 85.0 and d.pen(1).params["speed"] == 1000.0  # the rest as in the file
    # Settings left out go back to the file's own.
    st = c.set_pens({"1": {"power": 82}})
    assert st["job"]["pens"] == {"1": {"power": [80.0, 82.0]}} and d.pen(1).params["loops"] == 1
    st = c.set_pens({})
    assert st["job"]["pens"] == {} and d.pen(1).params["power"] == 80.0


def test_the_attempt_records_the_values_used(agent):
    c, d = agent
    c.set_pens({"1": {"power": 85}})
    out = c.mark("a1")
    a = c.get_attempt(out["attempt_id"], wait=3)
    assert a["result"] == S.RESULT_MARKED and a["pens"] == {"1": {"power": [80.0, 85.0]}}


def test_a_new_load_starts_from_the_template(agent):
    c, d = agent
    c.set_pens({"1": {"power": 85}})
    c.unload_job()
    c.load_job("J2", "plate.ezd", {"TAG": "A2"}, [{"name": "TAG", "max_length": 10}])
    assert c.status()["job"]["pens"] == {} and d.pen(1).params["power"] == 80.0


def test_reading_another_template_puts_the_run_values_back(agent):
    c, d = agent
    c.set_pens({"1": {"power": 85}})
    c.inspect_template("other.ezd")  # loads another file, then the job again
    assert d.pen(1).params["power"] == 85.0


def test_agent_refusals(agent, tmp_path):
    c, d = agent
    with pytest.raises(AgentError) as e:
        c.set_pens({"2": {"power": 30}})  # switched off in the file: writing would switch it on
    assert e.value.status_code == 409 and "switched off" in str(e.value)
    assert d.pen_writes == []  # refused before anything was written
    for bad in ({"1": {"power": 120}}, {"1": {"freq": 30000.5}}, {"1": {"current": 5}}, {"x": {"power": 5}}):
        with pytest.raises(AgentError) as e:
            c.set_pens(bad)
        assert e.value.status_code == 422
    c.preview_start()
    with pytest.raises(AgentError) as e:
        c.set_pens({"1": {"power": 85}})
    assert e.value.status_code == 409
    c.preview_stop()
    c.pen_adjust = False
    with pytest.raises(AgentError) as e:
        c.set_pens({"1": {"power": 85}})
    assert e.value.status_code == 409 and "pen_adjust" in str(e.value)


def setup_job(c, data=None):
    t = upload(c, "plate", data or tpl())
    c.put("/api/templates/%d/fields" % t["id"], json=[{"object_name": "TAG", "source_column": "tag", "variable": False}])
    assert c.post("/api/templates/%d/activate" % t["id"]).status_code == 200
    r = c.post("/api/jobs/manual", json={"template_id": t["id"], "values": {"TAG": "FT-1"}})
    assert r.status_code == 200, r.text
    return t, r.json()["id"]


def test_ranges_are_set_per_template_and_checked(portal):
    t, _ = setup_job(portal, tpl(disabled=True))
    r = portal.put("/api/templates/%d/pen-limits" % t["id"], json={"pens": {"1": {"power": [70, 90], "speed": [800, 1200]}}})
    assert r.status_code == 200, r.text
    adj = r.json()["pen_adjust"]
    assert adj == [{"no": 1, "name": "Stahl", "objects": ["TAG"], "unnamed": 0,
                    "params": {"power": 80.0, "speed": 1000.0, "freq": 30000, "loops": 1},
                    "limits": {"power": [70.0, 90.0], "speed": [800.0, 1200.0]}}]
    assert any(x["field"] == "pen ranges" for x in portal.get("/api/changes").json())
    for bad in ({"2": {"power": [10, 30]}},          # switched off
                {"7": {"power": [10, 30]}},          # not in the template
                {"1": {"power": [90, 70]}},          # upside down
                {"1": {"power": [50, 120]}},         # beyond the hard limit
                {"1": {"current": [1, 2]}}):         # not adjustable
        assert portal.put("/api/templates/%d/pen-limits" % t["id"], json={"pens": bad}).status_code == 422, bad


def test_station_changes_a_run_within_the_range_and_the_log_says_so(portal):
    t, jid = setup_job(portal)
    portal.put("/api/templates/%d/pen-limits" % t["id"], json={"pens": {"1": {"power": [70, 90]}}})
    assert portal.post("/api/jobs/%d/load" % jid).status_code == 200
    assert portal.post("/api/pens", json={"pens": {"1": {"power": 95}}}).status_code == 422  # outside the range
    assert portal.post("/api/pens", json={"pens": {"1": {"speed": 900}}}).status_code == 422  # no range set
    assert portal.post("/api/preview/start").json()["state"] == "Preview"
    r = portal.post("/api/pens", json={"pens": {"1": {"power": 85}}})  # switches the red light off first
    assert r.status_code == 200, r.text
    assert r.json()["state"] == "Loaded" and r.json()["job"]["pens"] == {"1": {"power": [80.0, 85.0]}}
    assert portal.post("/api/jobs/%d/mark" % jid, json={}).status_code == 200
    end = time.time() + 5
    while time.time() < end:
        j = portal.get("/api/jobs/%d" % jid).json()
        if j["status"] == "Marked":
            break
        time.sleep(0.05)
    assert j["status"] == "Marked"
    assert "pens changed for this run: pen 1 power 85 % (template 80 %)" in j["attempts"][0]["note"]


def test_template_value_is_no_change(portal):
    t, jid = setup_job(portal)
    portal.put("/api/templates/%d/pen-limits" % t["id"], json={"pens": {"1": {"power": [70, 90]}}})
    portal.post("/api/jobs/%d/load" % jid)
    r = portal.post("/api/pens", json={"pens": {"1": {"power": 80, "speed": 1000}}})  # the template's own values
    assert r.status_code == 200 and r.json()["job"]["pens"] == {}


def test_a_new_version_keeps_the_ranges_of_unchanged_settings(portal):
    t, _ = setup_job(portal)
    portal.put("/api/templates/%d/pen-limits" % t["id"],
               json={"pens": {"1": {"power": [70, 90], "speed": [800, 1200]}}})
    # Same speed, other power: the power range was set against 80 % and is not taken over.
    t2 = upload(portal, "plate", tpl(power=75.0))
    assert t2["pen_limits"] == {"1": {"speed": [800.0, 1200.0]}}
    assert t2["pen_adjust"][0]["limits"] == {"speed": [800.0, 1200.0]}
    note = [x for x in portal.get("/api/changes").json() if x["field"] == "new version"][0]["note"]
    assert "pen ranges taken over from v1" in note and "not taken over" in note and "pen 1 power" in note
    # Nothing changed at all: every range comes along.
    t3 = upload(portal, "plate", tpl(power=75.0))
    assert t3["pen_limits"] == {"1": {"speed": [800.0, 1200.0]}}


def test_ranges_not_taken_over_when_the_new_pens_are_not_known(portal):
    t, _ = setup_job(portal)
    portal.put("/api/templates/%d/pen-limits" % t["id"], json={"pens": {"1": {"power": [70, 90]}}})
    assert portal.post("/api/station/disconnect").status_code == 200
    t2 = upload(portal, "plate", tpl())  # fields (and pens) read later
    assert t2["pen_limits"] == {}


def test_carry_limits():
    old = [{"no": 1, "params": {"power": 80.0, "speed": 1000.0}}, {"no": 2, "params": {"power": 20.0}}]
    new = [{"no": 1, "params": {"power": 80.0, "speed": 900.0}},
           {"no": 2, "params": {"power": 20.0}, "disabled": True}]
    kept, dropped = pen_tools.carry_limits(
        {"1": {"power": [70, 90], "speed": [800, 1200]}, "2": {"power": [10, 30]}, "3": {"loops": [1, 2]}}, old, new)
    assert kept == {"1": {"power": [70, 90]}}
    assert dropped == ["pen 1 speed", "pen 2 power", "pen 3 loops"]
    assert pen_tools.carry_limits({"1": {"power": [70, 90]}}, None, new) == ({}, ["pen 1 power"])
