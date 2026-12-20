"""Field settings beyond the source column: a default value, units (one chosen per position), and a
fixed width the laser squeezes a longer text to."""

import json
import pytest

from laserportal.agent.controller import Controller
from laserportal.agent.drivers.mock import MockDriver
from laserportal.backend.service import Portal

from test_template_files import portal_client  # noqa: E402

PLATE = {"objects": [
    {"name": "PT", "text": "300 barg", "box": [0, 0, 16, 4], "pen": 0},     # 2 mm a letter, left-aligned
    {"name": "TAG", "text": "FT-101", "box": [0, 6, 12, 10], "pen": 0},
]}


# ------------------------------------------------------------------ filling (portal)

def test_default_value_and_unit_are_filled():
    f = [{"object_name": "PT", "source_column": "pt", "default_value": "", "units": "barg, bar, psi"},
         {"object_name": "TS", "source_column": "ts", "default_value": "-10", "units": "°C"},
         {"object_name": "FIX", "source_column": None, "default_value": "x", "units": "y"}]
    fill = Portal.fill_values
    assert fill(f, {"pt": "300", "ts": ""}) == {"PT": "300 barg", "TS": "-10 °C"}        # first unit, default
    assert fill(f, {"pt": "300", "pt_einheit": "psi", "ts": "5"}) == {"PT": "300 psi", "TS": "5 °C"}
    assert fill(f, {"pt": "300 barg", "ts": "5°C"}) == {"PT": "300 barg", "TS": "5°C"}  # unit there already
    assert fill(f, {"pt": "", "ts": "1"}) == {"PT": "", "TS": "1 °C"}                    # empty stays empty
    # the unit column is asked for only where there is a choice; a default is never missing
    f[1]["required"] = f[0]["required"] = 1
    assert Portal._columns_of(f) == ["pt", "pt_einheit", "ts"]
    assert Portal._columns_of(f, required_only=True) == ["pt"]


@pytest.fixture
def portal(tmp_path):
    a, ctl = portal_client(tmp_path, "p")
    yield a, ctl
    ctl.shutdown()


def test_a_unit_belongs_to_the_one_value_its_field_reads():
    def unit_of(*fields):
        return Portal._unit_of([dict({"units": "bar, barg"}, object_name=o, source_column=s, **kw) for o, s, kw in fields])

    assert unit_of(("PT", "pt", {}), ("TS", "ts", {"units": "°C"})) == {"pt_einheit": "pt"}  # one unit: nothing to choose
    assert unit_of(("RATING", "=PN{pn}", {})) == {"pn_einheit": "pn"}
    assert unit_of(("RATING", "=DN{dn} PN{pn}", {})) == {}  # of which value?
    # Two fields with the same value share its unit; in other units, each has its own.
    assert unit_of(("A", "pt", {}), ("B", "pt", {})) == {"pt_einheit": "pt"}
    assert unit_of(("A", "pt", {}), ("B", "pt", {"units": "psi, Pa"})) == {"pt_einheit": "pt"}
    # Linked to a variable: one unit column for all its fields.
    assert unit_of(("A", "druck", {"var_name": "druck"}), ("B", "druck", {"var_name": "druck"})) == {"druck_einheit": "druck"}


def test_settings_are_saved_checked_and_taken_to_the_next_version(portal):
    a, _ = portal
    t = a.post("/api/templates", data={"name": "ce"}, files={"file": ("ce.ezd", json.dumps(PLATE).encode())}).json()
    r = a.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "PT", "source_column": "pt", "default_value": "100", "units": "barg, bar", "fit_width": 14}])
    assert r.status_code == 200, r.text
    pt = next(f for f in r.json()["fields"] if f["object_name"] == "PT")
    assert (pt["default_value"], pt["units"], pt["fit_width"]) == ("100", "barg, bar", 14)
    bad = a.put("/api/templates/%d/fields" % t["id"], json=[{"object_name": "PT", "fit_width": 0}])
    assert bad.status_code == 422 and "width" in bad.text
    c = a.get("/api/template-columns", params={"name": "ce"}).json()
    assert c["columns"] == ["pt", "pt_einheit"] and c["choices"] == {"pt_einheit": ["barg", "bar"]}
    assert c["unit_of"] == {"pt_einheit": "pt"}  # asked for in one field
    v2 = a.post("/api/templates", data={"name": "ce"}, files={"file": ("ce2.ezd", json.dumps(PLATE).encode() + b" ")}).json()
    pt2 = next(f for f in v2["fields"] if f["object_name"] == "PT")
    assert (pt2["default_value"], pt2["units"], pt2["fit_width"]) == ("100", "barg, bar", 14)


# ------------------------------------------------------------------ squeezing (agent)

@pytest.fixture
def ctl(tmp_path):
    with open(tmp_path / "ce.ezd", "w") as f:
        json.dump(PLATE, f)
    c = Controller(MockDriver(), str(tmp_path), input_poll_seconds=0, call_timeout=5)
    c.connect()
    yield c
    c.shutdown()


def width(ctl, name):
    b = ctl.driver.entity_box(name)
    return round(b[2] - b[0], 3), round(b[0], 3)


def test_a_text_wider_than_its_field_is_squeezed_to_it(ctl):
    fields = [{"name": "PT", "fit_mm": 16}, {"name": "TAG"}]
    ctl.load_job("1", "ce.ezd", {"PT": "1000 barg x", "TAG": "FT-1001-ABCDEF"}, fields)
    assert width(ctl, "PT") == (16.0, 0.0)        # 22 mm of letters into 16, left edge kept
    assert width(ctl, "TAG") == (28.0, 0.0)       # no fixed width: as wide as it comes


def test_each_plate_of_a_run_is_squeezed_afresh(ctl):
    fields = [{"name": "PT", "fit_mm": 16}]
    slots = [{"key": "a", "values": {"PT": "1000 barg x"}, "dx": 0, "dy": 0},
             {"key": "b", "values": {"PT": "1 bar"}, "dx": 30, "dy": 0}]
    ctl.load_job("B1", "ce.ezd", fields=fields, slots=slots)
    job = ctl.job
    assert width(ctl, "PT") == (16.0, 0.0)
    ctl._set_texts(job, job.texts_of(job.slots[1]))  # as the mark of plate 2 does
    assert width(ctl, "PT") == (10.0, 0.0)          # short: its own width, the squeeze undone
    ctl._set_texts(job, job.texts_of(job.slots[0]))
    assert width(ctl, "PT") == (16.0, 0.0)


def test_squeeze_works_whether_or_not_the_dll_keeps_the_scale_with_a_new_text(ctl):
    """If the DLL starts a changed text afresh (scale gone), the agent squeezes again, never undoes."""
    d = ctl.driver
    plain = d.set_text

    def fresh(name, value):  # a DLL that drops an object's scale when its text changes
        for e in d._ents:
            if e["name"] == name:
                e["sx"] = 1.0
        plain(name, value)
    d.set_text = fresh
    fields = [{"name": "PT", "fit_mm": 16}]
    slots = [{"key": "a", "values": {"PT": "1000 barg x"}, "dx": 0, "dy": 0},
             {"key": "b", "values": {"PT": "1 bar"}, "dx": 30, "dy": 0}]
    ctl.load_job("B1", "ce.ezd", fields=fields, slots=slots)
    job = ctl.job
    assert job.scale_kept is False and width(ctl, "PT") == (16.0, 0.0)
    ctl._set_texts(job, job.texts_of(job.slots[1]))
    assert width(ctl, "PT") == (10.0, 0.0)
    ctl._set_texts(job, job.texts_of(job.slots[0]))
    assert width(ctl, "PT") == (16.0, 0.0)


def test_default_value_with_the_date_of_marking():
    import datetime as dt
    import re

    from laserportal.common import fill as fill_rules
    day = dt.date(2026, 12, 15)
    assert fill_rules.fill_default("{mm}/{yyyy}", {}, day) == "12/2026"
    assert fill_rules.fill_default("{dd}.{mm}.{yy} KW{week}", {}, day) == "15.12.26 KW51"
    assert fill_rules.fill_default("Made in Germany", {}, day) == "Made in Germany"   # no braces: as written
    f = [{"object_name": "DATUM", "source_column": "datum", "default_value": "{mm}/{yyyy}", "required": 1}]
    assert re.fullmatch(r"\d\d/20\d\d", Portal.fill_values(f, {})["DATUM"])
    assert Portal.fill_values(f, {"datum": "06/2025"})["DATUM"] == "06/2025"          # the position's own wins
    assert Portal._columns_of(f, required_only=True) == []                             # never missing


def test_a_broken_date_default_is_refused(portal):
    a, _ = portal
    t = a.post("/api/templates", data={"name": "ce"}, files={"file": ("ce.ezd", json.dumps(PLATE).encode())}).json()
    r = a.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "PT", "source_column": "pt", "default_value": "{mm/{yyyy}"}])
    assert r.status_code == 422 and "default value" in r.text
    r = a.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "PT", "source_column": "pt", "default_value": "{mm}/{yyyy}"}])
    assert r.status_code == 200, r.text
