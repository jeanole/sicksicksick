"""Variables: a value with its default and units, shared by all templates. A field whose source is
"@druck" takes source, default value and units from the variable druck; a change to it applies to
every template that uses it."""

import io
import json
import zipfile

import pytest

from laserportal.backend.service import Portal
from laserportal.common.fill import var_ref

from test_template_files import portal_client  # noqa: E402

PLATE = {"objects": [
    {"name": "PT", "text": "300 barg", "box": [0, 0, 16, 4], "pen": 0},
    {"name": "TAG", "text": "FT-101", "box": [0, 6, 12, 10], "pen": 0},
]}
OTHER = {"objects": [{"name": "DRUCK", "text": "16 bar", "box": [0, 0, 16, 4], "pen": 0}]}


def upload(a, name, plate, extra=b""):
    r = a.post("/api/templates", data={"name": name}, files={"file": (name + ".ezd", json.dumps(plate).encode() + extra)})
    assert r.status_code == 200, r.text
    return r.json()


def field(t, name):
    return next(f for f in t["fields"] if f["object_name"] == name)


@pytest.fixture
def portal(tmp_path):
    a, ctl = portal_client(tmp_path, "p")
    yield a, ctl
    ctl.shutdown()


@pytest.fixture
def two(tmp_path):
    a, ca = portal_client(tmp_path, "a")
    b, cb = portal_client(tmp_path, "b")
    yield a, b
    ca.shutdown()
    cb.shutdown()


def test_var_ref():
    assert var_ref("@druck") == "druck" and var_ref("@ druck") == "druck"
    assert var_ref("druck") is None and var_ref("=@{x}") is None and var_ref("@") is None and var_ref(None) is None


def test_create_change_and_check_a_variable(portal):
    a, _ = portal
    r = a.post("/api/variables", json={"name": "druck", "source_column": "pt", "units": "barg, bar", "default_value": " "})
    assert r.status_code == 200, r.text
    v = r.json()
    assert (v["name"], v["source_column"], v["units"], v["default_value"], v["used_by"]) == ("druck", "pt", "barg, bar", None, [])
    assert a.post("/api/variables", json={"name": "Druck", "source_column": "x"}).status_code == 409  # not case-sensitive
    for bad in ({"name": "1x", "source_column": "pt"}, {"name": "a-b", "source_column": "pt"},
                {"name": "x", "source_column": ""}, {"name": "x", "source_column": "@druck"},
                {"name": "x", "source_column": "=DN{dn"}, {"name": "x", "source_column": "pt", "default_value": "{mm"}):
        assert a.post("/api/variables", json=bad).status_code == 422, bad
    r = a.put("/api/variables/DRUCK", json={"units": "bar"})
    assert r.status_code == 200 and r.json()["name"] == "druck" and r.json()["units"] == "bar"
    assert r.json()["source_column"] == "pt"  # what was not sent stays
    assert a.put("/api/variables/nope", json={"units": "bar"}).status_code == 404
    log = [(c["area"], c["subject"], c["field"]) for c in a.get("/api/changes").json() if c["area"] == "variable"]
    assert ("variable", "druck", "create") in log and ("variable", "druck", "units") in log
    assert [x["name"] for x in a.get("/api/variables").json()] == ["druck"]
    src = a.get("/api/source").json()
    assert src["variables"] == [{"name": "druck", "source_column": "pt", "default_value": None, "units": "bar"}]
    assert "pt" in src["columns"] and "@druck" not in src["columns"]


def test_templates_share_a_variable_with_its_units(portal):
    a, _ = portal
    a.post("/api/variables", json={"name": "druck", "source_column": "pt", "units": "barg, bar", "default_value": "0"})
    t1 = upload(a, "ce", PLATE)
    t2 = upload(a, "flansch", OTHER)
    r = a.put("/api/templates/%d/fields" % t1["id"], json=[
        {"object_name": "PT", "source_column": "@druck", "units": None, "default_value": None, "variable": False},
        {"object_name": "TAG", "source_column": "tag", "variable": False}])
    assert r.status_code == 200, r.text
    pt = field(r.json(), "PT")
    assert (pt["var_name"], pt["source_column"], pt["units"], pt["default_value"]) == ("druck", "pt", "barg, bar", "0")
    assert pt["own"]["source_column"] == "@druck"
    t2 = a.put("/api/templates/%d/fields" % t2["id"], json=[
        {"object_name": "DRUCK", "source_column": "@Druck", "variable": False}]).json()
    # One unit column for the variable: a position chooses once for every template using it.
    for name in ("ce", "flansch"):
        c = a.get("/api/template-columns", params={"name": name}).json()
        assert "pt" in c["columns"] and "druck_einheit" in c["columns"], c
        assert c["choices"] == {"druck_einheit": ["barg", "bar"]}
    rec = {"pt": "16", "tag": "FT-1", "druck_einheit": "bar"}
    assert Portal.fill_values(t2["fields"], rec) == {"DRUCK": "16 bar"}
    assert Portal.fill_values(field_list(a, t1["id"]), {"pt": "", "tag": "x"}) == {"PT": "0 barg", "TAG": "x"}
    # A change to the variable applies to both templates at once.
    a.put("/api/variables/druck", json={"units": "psi", "source_column": "=P{pt}"})
    for tid, obj in ((t1["id"], "PT"), (t2["id"], "DRUCK")):
        assert Portal.fill_values(field_list(a, tid), {"pt": "5", "tag": "x"})[obj] == "P5 psi"
    used = a.get("/api/variables").json()[0]["used_by"]
    assert sorted((u["template"], u["object_name"]) for u in used) == [("ce", "PT"), ("flansch", "DRUCK")]
    assert a.post("/api/templates/%d/activate" % t1["id"]).status_code == 200


def field_list(a, tid):
    return next(t for t in a.get("/api/templates").json()["templates"] if t["id"] == tid)["fields"]


def test_link_is_kept_in_a_new_version_and_a_missing_variable_stops_activation(portal):
    a, _ = portal
    a.post("/api/variables", json={"name": "druck", "source_column": "pt", "units": "bar"})
    t1 = upload(a, "ce", PLATE)
    a.put("/api/templates/%d/fields" % t1["id"], json=[
        {"object_name": "PT", "source_column": "@druck", "variable": False},
        {"object_name": "TAG", "source_column": "tag", "variable": False}])
    assert a.post("/api/templates/%d/activate" % t1["id"]).status_code == 200
    t2 = upload(a, "ce", PLATE, b" ")
    assert field(t2, "PT")["own"]["source_column"] == "@druck" and field(t2, "PT")["units"] == "bar"
    # Used by the active and the newest version: cannot be deleted.
    r = a.delete("/api/variables/druck")
    assert r.status_code == 409 and "ce v1" in r.text and "ce v2" in r.text
    # Unlinked everywhere that counts: it can go; the older version then cannot be activated.
    for t in (t1, t2):
        a.put("/api/templates/%d/fields" % t["id"], json=[{"object_name": "PT", "source_column": "pt"}])
    t3 = upload(a, "ce", PLATE, b"  ")
    a.put("/api/templates/%d/fields" % t3["id"], json=[{"object_name": "PT", "source_column": "@druck", "variable": False},
                                                       {"object_name": "TAG", "variable": False}])
    a.post("/api/templates/%d/activate" % t1["id"])  # v1 (no longer linked) active, v3 newest and linked
    assert a.delete("/api/variables/druck").status_code == 409
    a.put("/api/templates/%d/fields" % t3["id"], json=[{"object_name": "PT", "source_column": "pt"}])
    a.put("/api/templates/%d/fields" % t2["id"], json=[{"object_name": "PT", "source_column": "@druck"}])  # old version
    assert a.delete("/api/variables/druck").status_code == 200
    t2 = next(t for t in a.get("/api/templates").json()["templates"] if t["id"] == t2["id"])
    assert field(t2, "PT")["var_missing"] and "druck" in t2["problems"]["PT"]
    assert a.post("/api/templates/%d/activate" % t2["id"]).status_code == 422
    assert "@druck" not in a.get("/api/template-columns", params={"name": "ce"}).json()["columns"]


def test_field_settings_saved_with_a_link_log_the_field_not_the_variable(portal):
    a, _ = portal
    a.post("/api/variables", json={"name": "druck", "source_column": "pt", "units": "bar"})
    t = upload(a, "ce", PLATE)
    a.put("/api/templates/%d/fields" % t["id"], json=[{"object_name": "PT", "source_column": "@druck"}])
    # Saving the same link again changes nothing (the field stores "@druck", not the variable's "pt").
    before = len(a.get("/api/changes").json())
    a.put("/api/templates/%d/fields" % t["id"], json=[{"object_name": "PT", "source_column": "@druck", "units": None}])
    assert len(a.get("/api/changes").json()) == before


def test_export_takes_the_variables_along(two):
    a, b = two
    a.post("/api/variables", json={"name": "druck", "source_column": "pt", "units": "barg, bar", "note": "PS"})
    a.post("/api/variables", json={"name": "unused", "source_column": "x"})
    t = upload(a, "ce", PLATE)
    a.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "PT", "source_column": "@druck", "variable": False},
        {"object_name": "TAG", "source_column": "tag", "variable": False}])
    pkg = a.get("/api/templates/%d/export" % t["id"]).content
    with zipfile.ZipFile(io.BytesIO(pkg)) as z:
        meta = json.loads(z.read("template.json"))
    assert meta["variables"] == [{"name": "druck", "source_column": "pt", "default_value": None, "units": "barg, bar",
                                  "note": "PS"}]
    assert next(f for f in meta["fields"] if f["object_name"] == "PT")["source_column"] == "@druck"
    out = b.post("/api/templates", files={"file": ("ce_v1.zip", pkg)}).json()
    assert out["import_report"]["variables_created"] == ["druck"] and out["import_report"]["variables_differ"] == []
    pt = field(out, "PT")
    assert (pt["var_name"], pt["units"]) == ("druck", "barg, bar")
    assert b.post("/api/templates/%d/activate" % out["id"]).status_code == 200
    # Imported again where the variable differs: the local one is kept and reported.
    b.put("/api/variables/druck", json={"units": "psi"})
    out = b.post("/api/templates", files={"file": ("ce_v1.zip", pkg)}).json()
    assert out["import_report"]["variables_created"] == [] and out["import_report"]["variables_differ"] == ["druck"]
    assert field(out, "PT")["units"] == "psi"


def test_a_package_with_a_broken_variable_is_refused(two):
    a, b = two
    t = upload(a, "ce", PLATE)
    pkg = a.get("/api/templates/%d/export" % t["id"]).content
    for bad in ([{"name": "x"}], [{"name": "1x", "source_column": "pt"}], [{"name": "x", "source_column": "@y"}], "x"):
        buf = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(pkg)) as z, zipfile.ZipFile(buf, "w") as out:
            meta = json.loads(z.read("template.json"))
            meta["variables"] = bad
            out.writestr("template.json", json.dumps(meta))
            out.writestr("template.ezd", z.read("template.ezd"))
        r = b.post("/api/templates", files={"file": ("ce.zip", buf.getvalue())})
        assert r.status_code == 422, bad
    assert b.get("/api/templates").json()["templates"] == [] and b.get("/api/variables").json() == []


def test_only_admins_change_variables(tmp_path):
    a, ctl = portal_client(tmp_path, "r")
    try:
        assert a.post("/api/users", json={"username": "op", "password": "op-pass-123", "role": "operator"}).status_code == 200
        a.post("/api/logout")
        assert a.post("/api/login", json={"username": "op", "password": "op-pass-123"}).status_code == 200
        assert a.get("/api/variables").status_code == 200
        assert a.post("/api/variables", json={"name": "x", "source_column": "y"}).status_code == 403
    finally:
        ctl.shutdown()
