"""The template editor changes a pen's own settings (power, speed, frequency, loops) and saves them
in the new version: op "pen_set" (common/ezd_edit.py), written with lmc1_SetPenParam and checked
by reading the saved file back, like every other change of the editor."""

import json
import os
import struct
import sys

import pytest

from laserportal.agent.controller import AgentError, Controller
from laserportal.agent.drivers.mock import MockDriver
from laserportal.common import ezd_edit
from laserportal.common.ezd_edit import EditError

from test_template_files import portal_client  # noqa: E402

BASE = {"objects": [
    {"name": "TITLE", "text": "Griffschild", "box": [-10, 2, 10, 6], "pen": 0},
    {"name": "", "kind": "curve", "box": [-20, -20, -10, -10], "pen": 1},
    {"name": "SN", "text": "{serial}", "box": [-8, -4, 8, -1], "pen": 0},
], "pens": {"0": {"power": 50, "speed": 1000, "name": "Gravur"}, "1": {"power": 80, "disabled": True}}}

ENTS = [{"index": 0, "name": "TITLE", "text": True, "box": [-10, 2, 10, 6], "pen": 0},
        {"index": 1, "name": "", "text": False, "box": [-20, -20, -10, -10], "pen": 1},
        {"index": 2, "name": "SN", "text": True, "box": [-8, -4, 8, -1], "pen": 0}]
TEXTS = {"TITLE": "Griffschild", "SN": "SN:1"}


# ------------------------------------------------------------------ the rules (no driver)

def test_pen_settings_are_checked_and_go_last():
    ops = ezd_edit.normalise([{"op": "pen_set", "pen": "0", "values": {"power": "60", "freq": 30000}},
                              {"op": "pen", "name": "SN", "pen": 4}, {"op": "name", "index": 1, "to": "LOGO"}])
    assert [o["op"] for o in ops] == ["name", "pen", "pen_set"]
    assert ops[-1] == {"op": "pen_set", "pen": 0, "values": {"power": 60.0, "freq": 30000}}
    for bad, why in [({"pen": 0, "values": {}}, "which settings"),
                     ({"pen": 0, "values": {"power": 120}}, "power must be 0..100"),
                     ({"pen": 0, "values": {"loops": 1.5}}, "whole number"),
                     ({"pen": 0, "values": {"q_pulse": 5}}, "cannot be adjusted"),
                     ({"pen": 256, "values": {"power": 5}}, "pen must be 0-255")]:
        with pytest.raises(EditError, match=why):
            ezd_edit.normalise([dict(bad, op="pen_set")])
    with pytest.raises(EditError, match="changed twice"):
        ezd_edit.normalise([{"op": "pen_set", "pen": 1, "values": {"power": 5}},
                            {"op": "pen_set", "pen": 1, "values": {"speed": 5}}])


def test_only_a_pen_an_object_uses_after_the_changes():
    unused = ezd_edit.normalise([{"op": "pen_set", "pen": 7, "values": {"power": 30}}])
    with pytest.raises(EditError, match="no object uses pen 7"):
        ezd_edit.pen_changes(ezd_edit.expect(ENTS, TEXTS, unused), unused)
    # a pen of its own for one object, set in the same save ("adding a pen")
    ops = ezd_edit.normalise([{"op": "pen_set", "pen": 7, "values": {"power": 30}},
                              {"op": "pen", "name": "SN", "pen": 7}])
    assert ezd_edit.pen_changes(ezd_edit.expect(ENTS, TEXTS, ops), ops) == {7: {"power": 30.0}}
    assert ezd_edit.summary(ops) == "SN pen 7; pen 7 set to power 30"


def test_differences_expect_the_new_values_and_nothing_else():
    exp = ezd_edit.expect(ENTS, TEXTS, ezd_edit.normalise([{"op": "pen_set", "pen": 0, "values": {"power": 60}}]))
    before = {0: {"power": 50.0, "speed": 1000.0}, 1: {"power": 80.0}}
    args = (exp, ENTS, TEXTS, TEXTS, {}, {})
    assert ezd_edit.differences(*args, before, {0: {"power": 60.0, "speed": 1000.0}, 1: {"power": 80.0}},
                                {0: {"power": 60.0}}) == []
    # the DLL did not write it, or changed another setting with it
    assert ezd_edit.differences(*args, before, before, {0: {"power": 60.0}}) == ["pen 0: power 50, expected 60"]
    assert ezd_edit.differences(*args, before, {0: {"power": 60.0, "speed": 900.0}, 1: {"power": 80.0}},
                                {0: {"power": 60.0}}) == ["pen 0: settings changed (speed)"]


# ------------------------------------------------------------------ the agent

@pytest.fixture
def ctl(tmp_path):
    with open(tmp_path / "base.ezd", "w") as f:
        json.dump(BASE, f)
    c = Controller(MockDriver(), str(tmp_path), input_poll_seconds=0, call_timeout=5, pen_adjust=True)
    c.connect()
    yield c
    c.shutdown()


def pens_of(r):
    return {p["no"]: p for p in r["pens"]}


def test_agent_saves_the_pen_settings_in_the_new_file(ctl, tmp_path):
    r = ctl.edit_template("base.ezd", "out.ezd", [{"op": "pen_set", "pen": 0, "values": {"power": 60, "freq": 30000}}])
    p0 = pens_of(r)[0]
    assert p0["params"]["power"] == 60 and p0["params"]["freq"] == 30000
    assert p0["params"]["speed"] == 1000 and p0["name"] == "Gravur"        # the rest as it was
    saved = json.load(open(tmp_path / "out.ezd"))["pens"]["0"]
    assert saved["power"] == 60 and saved["name"] == "Gravur"
    assert json.load(open(tmp_path / "base.ezd")) == BASE                  # the base file is not touched
    assert ctl.state == "Idle"


def test_a_switched_off_pen_stays_off(ctl):
    """lmc1_SetPenParam switches a pen on: the file's 'off' is set again before saving."""
    r = ctl.edit_template("base.ezd", "out.ezd", [{"op": "name", "index": 1, "to": "LOGO"},
                                                  {"op": "pen_set", "pen": 1, "values": {"power": 40}}])
    p1 = pens_of(r)[1]
    assert p1["params"]["power"] == 40 and p1["disabled"] is True


def test_a_new_pen_for_one_object(ctl):
    r = ctl.edit_template("base.ezd", "out.ezd", [{"op": "pen", "name": "SN", "pen": 5},
                                                  {"op": "pen_set", "pen": 5, "values": {"power": 25, "loops": 2}}])
    assert {e["name"]: e["pen"] for e in r["entities"]}["SN"] == 5
    p = pens_of(r)
    assert p[5]["params"]["power"] == 25 and p[5]["params"]["loops"] == 2
    assert p[0]["params"]["power"] == 50                                    # TITLE's pen unchanged


def test_agent_drops_the_file_when_the_dll_does_not_write_the_pen(ctl, tmp_path):
    ctl.driver.set_pen = lambda no, params: None  # e.g. a DLL whose SetPenParam does nothing
    with pytest.raises(AgentError) as e:
        ctl.edit_template("base.ezd", "out.ezd", [{"op": "pen_set", "pen": 0, "values": {"power": 60}}])
    assert e.value.status_code == 422 and e.value.detail["differences"] == ["pen 0: power 50, expected 60"]
    assert not os.path.exists(tmp_path / "out.ezd")


def test_only_with_pen_adjust(ctl, tmp_path):
    ctl.pen_adjust = False
    ctl.driver.pen_writes.clear()
    with pytest.raises(AgentError, match="laser.pen_adjust") as e:
        ctl.edit_template("base.ezd", "out.ezd", [{"op": "pen_set", "pen": 0, "values": {"power": 60}}])
    assert e.value.status_code == 409 and ctl.driver.pen_writes == [] and not os.path.exists(tmp_path / "out.ezd")
    # other changes still work without it
    ctl.edit_template("base.ezd", "out.ezd", [{"op": "move", "name": "SN", "dx": 1}])


# ------------------------------------------------------------------ the portal

@pytest.fixture
def portal(tmp_path):
    a, ctl = portal_client(tmp_path, "p")
    ctl.pen_adjust = True
    yield a, ctl
    ctl.shutdown()


def test_portal_new_version_with_changed_pen(portal):
    a, _ = portal
    t = a.post("/api/templates", data={"name": "griff"}, files={"file": ("g.ezd", json.dumps(BASE).encode())}).json()
    assert a.post("/api/templates/%d/activate" % t["id"]).status_code == 200
    ops = [{"op": "pen_set", "pen": 0, "values": {"power": 60}}]
    c = a.post("/api/templates/%d/edit/check" % t["id"], json={"ops": ops}).json()
    assert c["pen_sets"] == {"0": {"power": 60.0}} and c["pens_used"] == [0, 1]
    assert c["summary"] == "pen 0 set to power 60"
    r = a.post("/api/templates/%d/edit/check" % t["id"], json={"ops": [{"op": "pen_set", "pen": 9, "values": {"power": 5}}]})
    assert r.status_code == 422 and "no object uses pen 9" in r.text
    r = a.post("/api/templates/%d/edit" % t["id"], json={"ops": ops})
    assert r.status_code == 200, r.text
    v2 = r.json()
    row = next(x for x in v2["pen_table"] if x["no"] == 0)
    assert row["params"]["power"] == 60 and row["changed"]["power"] == [50, 60]
    entry = next(x for x in a.get("/api/changes").json() if x["field"] == "edit")
    assert "pen 0 set to power 60" in entry["note"]


# ------------------------------------------------------------------ through the real driver (stand-in DLL)

@pytest.mark.skipif(sys.platform != "win32" or struct.calcsize("P") != 4 or not os.environ.get("FAKE_EZCAD_DIR"),
                    reason="needs 32-bit Windows Python and the stand-in DLL (FAKE_EZCAD_DIR)")
def test_stand_in_dll_that_does_not_save_pens_is_caught(tmp_path):
    """SetPenParam reaches the DLL through the driver process, but the stand-in's file format keeps
    no pens, so the saved file has the old values: the check must find that and drop the file."""
    from laserportal.agent.driver_host import ProcessDriver

    cwd = os.getcwd()  # EzCadDriver changes into the EzCad folder
    (tmp_path / "base.ezd").write_text("SERIAL=1\n~\n", encoding="utf-8")
    drv = ProcessDriver("ezcad", {"ezcad_dir": os.environ["FAKE_EZCAD_DIR"], "owner_window": "none"},
                        call_timeout=3, mark_timeout=20)
    c = Controller(drv, str(tmp_path), input_poll_seconds=0, call_timeout=15, pen_adjust=True)
    try:
        c.connect()
        with pytest.raises(AgentError) as e:
            c.edit_template("base.ezd", "out.ezd", [{"op": "pen_set", "pen": 0, "values": {"power": 42}}])
        assert e.value.status_code == 422 and e.value.detail["differences"] == ["pen 0: power 10, expected 42"]
        assert not os.path.exists(tmp_path / "out.ezd")
    finally:
        c.shutdown()
        os.chdir(cwd)