"""What becomes of a value's unit, default value and dates when the template, a variable or a name
changes: the text marked is the one chosen, or the position says what is missing."""

import datetime as dt
import json
import sqlite3

import pytest

from laserportal.backend.db import Database
from laserportal.backend.service import Portal
from laserportal.common import fill as F

from test_template_files import portal_client

fill, missing = Portal.fill_values, Portal.missing_of


def field(name, source, **kw):
    return dict({"object_name": name, "source_column": source, "units": "", "default_value": "", "required": 1}, **kw)


def test_the_unit_stays_with_the_value():
    pos = {"druck": "25", "druck_einheit": "psi"}
    for f in (field("P", "druck", units="barg, psi"), field("Q", "druck", units="psi, barg"),
              field("R", "=P {druck}", units="barg, psi"), field("P", "druck", units="barg, psi", var_name="druck")):
        assert fill([f], pos)[f["object_name"]].endswith("25 psi") and missing([f], pos) == []
    # As kept up to 0.8.28, under the text object's name; the new place wins.
    old = [field("P", "druck", units="barg, psi")]
    assert fill(old, {"druck": "25", "P_einheit": "psi"}) == {"P": "25 psi"}
    assert fill(old, {"druck": "25", "P_einheit": "psi", "druck_einheit": "barg"}) == {"P": "25 barg"}


def test_a_unit_the_field_does_not_have_is_asked_for():
    pos = {"druck": "10", "druck_einheit": "psi"}
    for units in ("barg", "bar, barg"):
        f = [field("P", "druck", units=units)]
        assert missing(f, pos) == missing(f, pos, unclear_only=True) == ["druck_einheit"]
        assert missing(f, {"druck": "", "druck_einheit": "psi"}, unclear_only=True) == []  # nothing to mark
    f = [field("P", "druck", units="bar, psi")]
    assert missing(f, {"druck": "10 bar", "druck_einheit": "psi"}) == ["druck_einheit"]   # which of the two?
    assert missing(f, {"druck": "10 bar", "druck_einheit": "bar"}) == [] == missing(f, {"druck": "10 bar"})


def test_two_fields_with_one_value_in_other_units():
    f = [field("A", "p", units="bar, psi"), field("B", "p", units="Pa, kPa")]
    assert Portal._columns_of(f) == ["p", "p_einheit", "B_einheit"]
    assert fill(f, {"p": "5", "p_einheit": "psi", "B_einheit": "kPa"}) == {"A": "5 psi", "B": "5 kPa"}


def test_a_text_of_several_values_is_whole_or_missing():
    f = [field("S", "=DN{dn} PN{pn}", default_value="DN50 PN16", units="mm")]
    assert fill(f, {"dn": "80", "pn": "40"}) == {"S": "DN80 PN40 mm"}
    assert fill(f, {}) == {"S": "DN50 PN16 mm"} and missing(f, {}) == []      # none there: the default
    assert missing(f, {"dn": "80"}) == missing(f, {"dn": "80"}, unclear_only=True) == ["pn"]


def test_a_variable_finds_its_value_whatever_the_case():
    f = [field("P", "druck", var_name="druck", units="barg, psi", default_value="16")]
    assert fill(f, {"Druck": "25", "Druck_einheit": "psi"}) == {"P": "25 psi"}
    assert missing([dict(f[0], default_value="")], {"DRUCK": "25"}) == []


def test_date_names_and_columns_of_that_name():
    day = dt.date(2026, 12, 15)
    f = [field("X", "=DN{dn} x {mm}")]
    assert Portal._columns_of(f) == ["dn", "mm"] and missing(f, {"dn": "50"}) == ["mm"]
    assert F.fill("=DN{dn} x {mm}", {"dn": "50", "mm": "25"}, day)[0] == "DN50 x 25"
    assert F.fill("={mm}/{yyyy}", {}, day)[0] == "12/2026"
    assert F.fill_default("{mm}/{yyyy}", {"mm": "25"}, day) == "12/2026"


@pytest.fixture
def portal(tmp_path):
    a, ctl = portal_client(tmp_path, "p")
    yield a, ctl
    ctl.shutdown()


EZD = {"objects": [{"name": "P", "text": "1", "box": [0, 0, 10, 4], "pen": 0}]}


def add(a, **f):
    t = a.post("/api/templates", data={"name": "t"}, files={"file": ("t.ezd", json.dumps(EZD).encode())}).json()
    r = a.put("/api/templates/%d/fields" % t["id"], json=[dict({"object_name": "P", "variable": False}, **f)])
    assert r.status_code == 200, r.text
    r = a.post("/api/templates/%d/activate" % t["id"])
    assert r.status_code == 200, r.text
    return t["id"]


def test_an_unclear_unit_is_never_loaded(portal):
    a, _ = portal
    tid = add(a, source_column="druck", units="barg, psi")
    r = a.post("/api/source/orders", json={"order_no": "A1", "part_type": "", "template_name": "t", "positions": [
        {"position": "001", "values": {"druck": "10", "druck_einheit": "psi"}}]})
    assert r.status_code == 200, r.text
    ref = a.get("/api/source/items", params={"q": "A1"}).json()[0]["ref"]
    job = a.post("/api/jobs/from-source", json={"ref": ref}).json()
    assert job["values"] == {"P": "10 psi"}
    assert a.put("/api/templates/%d/fields" % tid, json=[{"object_name": "P", "units": "barg"}]).status_code == 200
    item = a.get("/api/plan").json()["groups"][0]["runs"][0]["items"][0]
    assert item["missing"] == ["druck_einheit"]
    r = a.post("/api/jobs/%d/load" % job["id"])
    assert r.status_code == 422 and "druck_einheit" in r.text
    a.patch("/api/source/items/values", json={"ref": ref, "values": {"druck_einheit": "barg"}})
    r = a.post("/api/jobs/%d/load" % job["id"])
    assert r.status_code == 200, r.text
    assert a.get("/api/jobs/%d" % job["id"]).json()["values"] == {"P": "10 barg"}


def test_a_manual_job_gets_default_and_unit(portal):
    a, _ = portal
    tid = add(a, source_column="druck", units="barg, psi", default_value="16", required=True)

    def made(v):
        r = a.post("/api/jobs/manual", json={"template_id": tid, "values": {"P": v}, "order_no": "M"})
        assert r.status_code == 200, r.text
        return r.json()["values"]["P"]

    assert [made(v) for v in ("300", "300 psi", "")] == ["300 barg", "300 psi", "16 barg"]


def test_a_version_in_use_keeps_a_source_that_can_be_filled(portal):
    a, _ = portal
    tid = add(a, source_column="druck")
    for bad in ("=PN {druck", "@nope"):
        assert a.put("/api/templates/%d/fields" % tid, json=[{"object_name": "P", "source_column": bad}]).status_code == 422
    t = next(x for x in a.get("/api/templates").json()["templates"] if x["id"] == tid)
    assert t["active"] and t["fields"][0]["source_column"] == "druck"
    for name in ("week", "MM", "order_no"):
        assert a.post("/api/variables", json={"name": name}).status_code == 422


def test_the_upgrade_keeps_units_and_variables_as_they_were_marked(tmp_path):
    path = str(tmp_path / "p.db")
    Database(path)
    c = sqlite3.connect(path)
    c.execute("INSERT INTO template (id, name, version, ezd_file, file_hash, created_at) VALUES (1, 't', 1, 't.ezd', 'x', 1)")
    for name, src, units in (("P", "druck", "barg, psi"), ("V", "@pmax", None)):
        c.execute("INSERT INTO template_field (template_id, object_name, source_column, units) VALUES (1, ?, ?, ?)", (name, src, units))
    c.execute("INSERT INTO variable_def (name, source_column, default_value, units, updated_at) VALUES ('pmax', 'betriebsdruck', '16', 'bar', 1)")
    c.execute("INSERT INTO source_item (ref, order_no, position, part_type, item_values, created_at, updated_at)"
              " VALUES ('A/1', 'A', '1', '', ?, 1, 1)", (json.dumps({"druck": "25", "P_einheit": "psi"}),))
    c.execute("PRAGMA user_version = 0")
    c.commit()
    c.close()
    for _ in range(2):
        with Database(path).connect() as conn:
            values = json.loads(conn.execute("SELECT item_values FROM source_item").fetchone()[0])
            v = dict(conn.execute("SELECT * FROM template_field WHERE object_name = 'V'").fetchone())
        assert values == {"druck": "25", "P_einheit": "psi", "druck_einheit": "psi"}
        assert (v["source_column"], v["default_value"], v["units"]) == ("betriebsdruck", "16", "bar")


def test_half_a_text_is_never_marked_without_asking():
    size = field("S", "={dn} {more}", units="mm", required=0)
    assert missing([size], {"dn": "50"}) == missing([size], {"dn": "50"}, unclear_only=True) == ["more"]   # its unit is left out
    assert missing([size], {}, unclear_only=True) == []
    f = [field("S", "=DN{dn} PN{pn}")]
    assert missing(f, {"dn": "80"}, unclear_only=True) == ["pn"]
    assert missing(f, {}, unclear_only=True) == ["dn", "pn"]                        # "DN PN"
    assert missing([field("S", "dn")], {}, unclear_only=True) == []                 # empty: the field check refuses it
    assert missing([field("S", "={a} {b}", required=0)], {"a": "1"}, unclear_only=True) == []


def test_a_unit_given_with_the_value_counts_for_every_field_of_it():
    f = [field("A", "p", units="psi, bar"), field("P", "p", units="bar, psi, kPa")]
    assert fill(f, {"p": "5", "p_einheit": "psi"}) == {"A": "5 psi", "P": "5 psi"}
    f = [field("A", "p", units="psi, bar"), field("P", "p", units="bar, kPa")]
    assert missing(f, {"p": "5", "p_einheit": "psi"}, unclear_only=True) == ["P_einheit"]


def test_a_value_emptied_beside_the_other_spelling_is_asked_for():
    f = [field("P", "druck", var_name="druck", default_value="16")]
    assert missing(f, {"Druck": "25", "druck": ""}, unclear_only=True) == ["druck"]
    assert missing(f, {"Druck": "", "druck": ""}) == [] and fill(f, {"druck": ""}) == {"P": "16"}


def test_the_unit_chosen_beside_an_empty_value_counts(portal):
    a, _ = portal
    tid = add(a, source_column="druck", units="bar, psi", default_value="16")
    body = {"template_id": tid, "values": {"P": ""}, "order_no": "M"}
    assert a.post("/api/jobs/manual", json=dict(body, units={"P": "psi"})).json()["values"] == {"P": "16 psi"}
    assert a.post("/api/jobs/manual", json=dict(body, units={"P": "MPa"})).status_code == 422


def upgraded(tmp_path, fields, values, variables=()):
    path = str(tmp_path / "u.db")
    Database(path)
    c = sqlite3.connect(path)
    c.execute("INSERT INTO template (id, name, version, ezd_file, file_hash, created_at) VALUES (1, 't', 1, 't.ezd', 'x', 1)")
    for f in fields:
        c.execute("INSERT INTO template_field (template_id, object_name, source_column, units) VALUES (1, ?, ?, ?)", f)
    for v in variables:
        c.execute("INSERT INTO variable_def (name, source_column, default_value, units, updated_at) VALUES (?, ?, ?, ?, 1)", v)
    c.execute("INSERT INTO source_item (ref, order_no, position, part_type, item_values, created_at, updated_at)"
              " VALUES ('A/1', 'A', '1', '', ?, 1, 1)", (json.dumps(values),))
    c.execute("PRAGMA user_version = 0")
    c.commit()
    c.close()
    with Database(path).connect() as conn:
        got = json.loads(conn.execute("SELECT item_values FROM source_item").fetchone()[0])
        rows = [dict(r, var_name=None) for r in conn.execute("SELECT * FROM template_field")]
    return fill(rows, got), missing(rows, got, unclear_only=True)


@pytest.mark.parametrize("values,want", [
    ({"pmax": "40", "pmax_einheit": "psi"}, "40 psi"), ({"betriebsdruck": "40", "pmax_einheit": "psi"}, "40 psi"),
    ({"betriebsdruck": "40"}, "40 bar"), ({"betriebsdruck": "30", "pmax": "40"}, "40 bar"), ({}, "16 bar")])
def test_the_upgrade_takes_what_was_entered_for_a_variable(tmp_path, values, want):
    assert upgraded(tmp_path, [("V", "@pmax", None)], values, [("pmax", "betriebsdruck", "16", "bar, psi")]) == ({"V": want}, [])


@pytest.mark.parametrize("fields,values,want", [
    ([("A", "druck", "barg"), ("P", "druck", "barg, psi")], {"druck": "5", "P_einheit": "psi"}, {"A": "5 barg", "P": "5 psi"}),
    ([("P", "druck", "bar, psi"), ("Q", "druck", "bar, psi")], {"druck": "5", "Q_einheit": "psi"}, {"P": "5 bar", "Q": "5 psi"}),
    ([("druck", "pmax", "bar, psi"), ("N", "druck", "bar, psi")], {"pmax": "7", "druck": "10", "druck_einheit": "psi"},
     {"druck": "7 psi", "N": "10 bar"})])
def test_the_upgrade_gives_no_field_another_one_s_unit(tmp_path, fields, values, want):
    assert upgraded(tmp_path, fields, values) == (want, [])
