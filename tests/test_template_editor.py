"""The template editor: changes to an .ezd through the DLL, checked after saving, as a new version."""

import json
import os

import pytest
from fastapi.testclient import TestClient

from laserportal.agent.controller import AgentError, Controller
from laserportal.agent.drivers.mock import MockDriver
from laserportal.common import ezd_edit
from laserportal.common.ezd_edit import EditError

from test_template_files import portal_client  # noqa: E402

BASE = {"objects": [
    {"name": "TITLE", "text": "Griffschild", "box": [-10, 2, 10, 6], "pen": 0},
    {"name": "", "kind": "curve", "box": [-20, -20, -10, -10], "pen": 1},
    {"name": "SN", "text": "{serial}", "box": [-8, -4, 8, -1], "pen": 0},
], "pens": {"1": {"power": 80}}}

ENTS = [{"index": 0, "name": "TITLE", "text": True, "box": [-10, 2, 10, 6], "pen": 0},
        {"index": 1, "name": "", "text": False, "box": [-20, -20, -10, -10], "pen": 1},
        {"index": 2, "name": "SN", "text": True, "box": [-8, -4, 8, -1], "pen": 0}]
TEXTS = {"TITLE": "Griffschild", "SN": "SN:1"}


# ------------------------------------------------------------------ the rules (no driver)

def test_ops_are_checked_and_naming_comes_first():
    ops = ezd_edit.normalise([{"op": "move", "name": "LOGO", "dx": "1.5"}, {"op": "name", "index": 1, "to": "LOGO"}])
    assert ops == [{"op": "name", "index": 1, "to": "LOGO"}, {"op": "move", "name": "LOGO", "dx": 1.5, "dy": 0.0}]
    for bad, why in [([], "no changes"), ([{"op": "explode", "name": "X"}], "unknown"),
                     ([{"op": "move", "name": "X", "dx": "nan"}], "finite"),
                     ([{"op": "scale", "name": "X", "sx": 0}], "factor"),
                     ([{"op": "pen", "name": "X", "pen": 256}], "pen"),
                     ([{"op": "rename", "name": "X", "to": "a b"}], "letters"),
                     ([{"op": "text", "name": "X", "text": ""}], "text"),
                     ([{"op": "add_text", "name": "N", "text": "x", "height": 0}], "height")]:
        with pytest.raises(EditError, match=why):
            ezd_edit.normalise(bad)


def test_expected_result_of_the_changes():
    ops = ezd_edit.normalise([
        {"op": "move", "name": "SN", "dx": 1, "dy": 2}, {"op": "pen", "name": "SN", "pen": 3},
        {"op": "name", "index": 1, "to": "LOGO"}, {"op": "scale", "name": "LOGO", "sx": 2},
        {"op": "rotate", "name": "LOGO", "angle": 90}, {"op": "text", "name": "TITLE", "text": "Typenschild"},
        {"op": "add_text", "name": "NOTE", "text": "Made in Germany", "x": 0, "y": -20},
        {"op": "rename", "name": "SN", "to": "SERIAL"}])
    exp = {x["name"]: x for x in ezd_edit.expect(ENTS, TEXTS, ops)}
    assert list(exp) == ["TITLE", "LOGO", "SERIAL", "NOTE"]
    assert exp["SERIAL"]["box"] == [-7, -2, 9, 1] and exp["SERIAL"]["pen"] == 3 and exp["SERIAL"]["was"] == "SN"
    assert exp["LOGO"]["box"] == [-25, -25, -5, -5]            # scaled about its centre, square: turned the same
    assert exp["TITLE"]["box"] is None and exp["TITLE"]["text"] == "Typenschild"  # new text: size not foretold
    assert exp["NOTE"]["box"] is None and exp["NOTE"]["new"]
    # the preview guesses what cannot be foretold, and says so
    est = {x["name"]: x for x in ezd_edit.expect(ENTS, TEXTS, ops, estimate=True)}
    assert est["TITLE"]["approx"] and est["NOTE"]["approx"] and est["NOTE"]["box"][1] < -20 < est["NOTE"]["box"][3]
    assert ezd_edit.renames(ops) == {"SERIAL": "SN"}


@pytest.mark.parametrize("ops, why", [
    ([{"op": "move", "name": "NOPE"}], "no object NOPE"),
    ([{"op": "rename", "name": "SN", "to": "TITLE"}], "taken"),
    ([{"op": "name", "index": 0, "to": "X"}], "already has the name"),
    ([{"op": "name", "index": 9, "to": "X"}], "no object number"),
    ([{"op": "text", "name": "LOGO", "text": "x"}], "no object LOGO"),
    ([{"op": "add_text", "name": "SN", "text": "x"}], "taken"),
])
def test_changes_that_do_not_fit_the_file(ops, why):
    with pytest.raises(EditError, match=why):
        ezd_edit.expect(ENTS, TEXTS, ezd_edit.normalise(ops))


def test_text_of_a_curve_and_duplicate_names_are_refused():
    with pytest.raises(EditError, match="not a text object"):
        ezd_edit.expect(ENTS, TEXTS, ezd_edit.normalise([{"op": "name", "index": 1, "to": "C"},
                                                        {"op": "text", "name": "C", "text": "x"}]))
    twins = ENTS + [{"index": 3, "name": "SN", "text": True, "box": [0, 0, 1, 1], "pen": 0}]
    with pytest.raises(EditError, match="2 objects are named SN"):
        ezd_edit.expect(twins, TEXTS, ezd_edit.normalise([{"op": "delete", "name": "SN"}]))


def test_differences_find_what_the_dll_changed_on_its_own():
    ops = ezd_edit.normalise([{"op": "move", "name": "SN", "dx": 1, "dy": 0}])
    exp = ezd_edit.expect(ENTS, TEXTS, ops)
    fonts = {"TITLE": {"font": "Arial", "height": 3.0}, "SN": {"font": "Arial", "height": 2.0}}
    pens = {0: {"power": 50.0}, 1: {"power": 80.0}}
    after = [dict(e) for e in ENTS]
    after[2]["box"] = [-7, -4, 9, -1]
    same = ezd_edit.differences(exp, after, TEXTS, TEXTS, fonts, fonts, pens, pens)
    assert same == []
    after[1]["pen"] = 9                                       # the unnamed curve got another pen
    bad_fonts = dict(fonts, TITLE={"font": "Romans", "height": 3.0})
    diffs = ezd_edit.differences(exp, after, TEXTS, dict(TEXTS, TITLE="Griff"), fonts, bad_fonts, pens,
                                 {0: {"power": 50.0}, 1: {"power": 70.0}})
    assert any("unnamed" in d and "pen 9" in d for d in diffs)
    assert any("TITLE: text 'Griff'" in d for d in diffs)
    assert any("font settings changed (font)" in d for d in diffs)
    assert any("pen 1: settings changed (power)" in d for d in diffs)
    assert "2 objects in the saved file" in ezd_edit.differences(exp, after[:2], TEXTS, TEXTS, {}, {}, {}, {})[0]


# ------------------------------------------------------------------ the agent

@pytest.fixture
def ctl(tmp_path):
    with open(tmp_path / "base.ezd", "w") as f:
        json.dump(BASE, f)
    c = Controller(MockDriver(), str(tmp_path), input_poll_seconds=0, call_timeout=5)
    c.connect()
    yield c
    c.shutdown()


def test_agent_saves_the_changes_as_a_new_file(ctl, tmp_path):
    r = ctl.edit_template("base.ezd", "out.ezd", [
        {"op": "name", "index": 1, "to": "LOGO"}, {"op": "rotate", "name": "LOGO", "angle": 90},
        {"op": "text", "name": "TITLE", "text": "Typenschild"}, {"op": "pen", "name": "SN", "pen": 2},
        {"op": "add_text", "name": "NOTE", "text": "Made in Germany", "x": 0, "y": -30, "height": 5},
        {"op": "delete", "name": "TITLE"}])
    assert r["template"] == "out.ezd"
    ents = {e["name"]: e for e in r["entities"]}
    assert list(ents) == ["LOGO", "SN", "NOTE"] and ents["SN"]["pen"] == 2
    assert ents["NOTE"]["box"][3] - ents["NOTE"]["box"][1] == pytest.approx(5)
    assert json.load(open(tmp_path / "base.ezd")) == BASE            # the base file is not touched
    assert ctl.state == "Idle"


def test_agent_drops_a_file_the_dll_did_not_save_as_asked(ctl, tmp_path):
    save = ctl.driver.save_ezd

    def careless_save(path):
        ctl.driver._ents[0]["pen"] = 9  # e.g. a pen the DLL "forgets" on saving
        save(path)

    ctl.driver.save_ezd = careless_save
    with pytest.raises(AgentError) as e:
        ctl.edit_template("base.ezd", "out.ezd", [{"op": "move", "name": "SN", "dx": 1, "dy": 0}])
    assert e.value.status_code == 422 and e.value.detail == {"differences": ["TITLE: pen 9, expected 0"]}
    assert not os.path.exists(tmp_path / "out.ezd")


def test_agent_refuses_before_touching_anything(ctl, tmp_path):
    with pytest.raises(AgentError, match="no object NOPE"):
        ctl.edit_template("base.ezd", "out.ezd", [{"op": "delete", "name": "NOPE"}])
    with pytest.raises(AgentError, match="already exists"):
        ctl.edit_template("base.ezd", "base.ezd", [{"op": "delete", "name": "SN"}])
    ctl.driver.move_entity = lambda *a: (_ for _ in ()).throw(
        __import__("laserportal.agent.drivers.base", fromlist=["DriverError"]).DriverError("lmc1_MoveEnt", -2, "no"))
    with pytest.raises(AgentError) as e:
        ctl.edit_template("base.ezd", "out.ezd", [{"op": "move", "name": "SN", "dx": 1}])
    assert e.value.status_code == 501 and not os.path.exists(tmp_path / "out.ezd")


def test_text_check_runs_on_the_worker_and_refuses_outside_idle(ctl, tmp_path):
    """check_text goes to the driver process: from a request thread it would share the command pipe
    with a running mark or the input polling and mix up their replies."""
    import threading

    seen = []

    def check_text(v):
        seen.append(threading.current_thread().name)
        return "not in the code page" if "\u03a9" in v else None

    ctl.driver.check_text = check_text
    with pytest.raises(AgentError, match="not in the code page") as e:
        ctl.edit_template("base.ezd", "out.ezd", [{"op": "text", "name": "TITLE", "text": "5 \u03a9"}])
    assert e.value.status_code == 422 and seen == ["dll-worker"] and not os.path.exists(tmp_path / "out.ezd")
    ctl._set_state("Marking")  # e.g. a mark running: refused before any driver call
    seen.clear()
    with pytest.raises(AgentError) as e:
        ctl.edit_template("base.ezd", "out.ezd", [{"op": "text", "name": "TITLE", "text": "x"}])
    assert e.value.status_code == 409 and seen == []


# ------------------------------------------------------------------ the portal

@pytest.fixture
def portal(tmp_path):
    a, ctl = portal_client(tmp_path, "p")
    yield a, ctl
    ctl.shutdown()


def upload(a):
    t = a.post("/api/templates", data={"name": "griff"}, files={"file": ("g.ezd", json.dumps(BASE).encode())}).json()
    assert sorted(f["object_name"] for f in t["fields"]) == ["SN", "TITLE"]
    assert a.post("/api/templates/%d/activate" % t["id"]).status_code == 200
    return t


def test_check_draws_the_changes_without_saving(portal):
    a, _ = portal
    t = upload(a)
    r = a.post("/api/templates/%d/edit/check" % t["id"], json={"ops": [
        {"op": "move", "name": "SN", "dx": 100, "dy": 0}, {"op": "text", "name": "TITLE", "text": "Typenschild"}]})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["svg"].startswith("<svg") and "Typenschild" in c["svg"]
    assert [w["object"] for w in c["warnings"] if w["code"] == "outside_field"] == ["SN"]
    assert c["summary"] == "SN moved 100/0 mm; TITLE text 'Typenschild'"
    assert len(a.get("/api/templates").json()["templates"]) == 1  # nothing saved
    r = a.post("/api/templates/%d/edit/check" % t["id"], json={"ops": [{"op": "delete", "name": "NOPE"}]})
    assert r.status_code == 422 and "NOPE" in r.text


def test_edit_makes_a_new_inactive_version_that_keeps_the_mapping(portal):
    a, _ = portal
    t = upload(a)
    assert {f["object_name"]: f["source_column"] for f in t["fields"]} == {"TITLE": None, "SN": "serial"}
    r = a.post("/api/templates/%d/edit" % t["id"], json={"ops": [
        {"op": "text", "name": "TITLE", "text": "Typenschild"}, {"op": "rename", "name": "SN", "to": "SERIAL"},
        {"op": "add_text", "name": "NOTE", "text": "{batch}", "x": 0, "y": -20}]})
    assert r.status_code == 200, r.text
    v2 = r.json()
    assert v2["version"] == 2 and not v2["active"]
    m = {f["object_name"]: (f["source_column"], f["example"]) for f in v2["fields"]}
    # the renamed object keeps its mapping; a placeholder typed in the editor becomes one
    assert m == {"TITLE": (None, "Typenschild"), "SERIAL": ("serial", "{serial}"), "NOTE": ("batch", "{batch}")}
    log = a.get("/api/changes").json()
    entry = next(c for c in log if c["field"] == "edit")
    assert "edited from griff v1" in entry["note"] and "SN renamed SERIAL" in entry["note"]
    # v1 stays active until v2 is activated (Speichern in the editor of v2)
    assert a.post("/api/templates/%d/activate" % v2["id"]).status_code == 200


def test_edit_needs_the_laser(portal):
    a, ctl = portal
    t = upload(a)
    ctl.disconnect()
    r = a.post("/api/templates/%d/edit" % t["id"], json={"ops": [{"op": "move", "name": "SN", "dx": 1}]})
    assert r.status_code == 409 and "Verbinden" in r.json()["error"]
    assert len(a.get("/api/templates").json()["templates"]) == 1

