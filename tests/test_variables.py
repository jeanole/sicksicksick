"""Variables: a name with its type (units, default value), shared by all templates. A field whose
source is "@druck" is filled from the position's value druck, with the units and default value of the
variable druck; a change to it applies to every template that uses it."""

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


def field_list(a, tid):
    return next(t for t in a.get("/api/templates").json()["templates"] if t["id"] == tid)["fields"]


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
    r = a.post("/api/variables", json={"name": "druck", "units": "barg, bar", "default_value": " "})
    assert r.status_code == 200, r.text
    v = r.json()
    assert v == {"name": "druck", "units": "barg, bar", "default_value": None, "note": None, "used_by": [],
                 "updated_at": v["updated_at"], "updated_by": "admin"}
    assert a.post("/api/variables", json={"name": "Druck"}).status_code == 409  # not case-sensitive
    for bad in ({"name": "1x"}, {"name": "a-b"}, {"name": ""}, {"name": "x", "default_value": "{mm"}):
        assert a.post("/api/variables", json=bad).status_code == 422, bad
    r = a.put("/api/variables/DRUCK", json={"units": "bar"})
    assert r.status_code == 200 and r.json()["name"] == "druck" and r.json()["units"] == "bar"
    assert a.put("/api/variables/druck", json={"default_value": "0"}).json()["units"] == "bar"  # what was not sent stays
    assert a.put("/api/variables/nope", json={"units": "bar"}).status_code == 404
    log = [(c["area"], c["subject"], c["field"]) for c in a.get("/api/changes").json() if c["area"] == "variable"]
    assert ("variable", "druck", "create") in log and ("variable", "druck", "units") in log
    assert [x["name"] for x in a.get("/api/variables").json()] == ["druck"]
    assert a.get("/api/source").json()["variables"] == [{"name": "druck", "default_value": "0", "units": "bar"}]


def test_templates_share_a_variable_with_its_units(portal):
    a, _ = portal
    a.post("/api/variables", json={"name": "druck", "units": "barg, bar", "default_value": "0"})
    t1 = upload(a, "ce", PLATE)
    t2 = upload(a, "flansch", OTHER)
    r = a.put("/api/templates/%d/fields" % t1["id"], json=[
        {"object_name": "PT", "source_column": "@druck", "units": None, "default_value": None, "variable": False},
        {"object_name": "TAG", "source_column": "tag", "variable": False}])
    assert r.status_code == 200, r.text
    pt = field(r.json(), "PT")
    # The position gives the value under the variable's name; units and default are the variable's.
    assert (pt["var_name"], pt["source_column"], pt["units"], pt["default_value"]) == ("druck", "druck", "barg, bar", "0")
    assert pt["own"]["source_column"] == "@druck" and not r.json()["problems"]
    t2 = a.put("/api/templates/%d/fields" % t2["id"], json=[
        {"object_name": "DRUCK", "source_column": "@Druck", "variable": False}]).json()
    # One value and one unit column for the variable: a position gives them once for every template.
    for name in ("ce", "flansch"):
        c = a.get("/api/template-columns", params={"name": name}).json()
        assert "druck" in c["columns"] and "druck_einheit" in c["columns"], c
        assert c["choices"] == {"druck_einheit": ["barg", "bar"]}
    assert Portal.fill_values(t2["fields"], {"druck": "16", "druck_einheit": "bar"}) == {"DRUCK": "16 bar"}
    assert Portal.fill_values(field_list(a, t1["id"]), {"druck": "", "tag": "x"}) == {"PT": "0 barg", "TAG": "x"}
    # A change to the variable applies to both templates at once.
    a.put("/api/variables/druck", json={"units": "psi"})
    for tid, obj in ((t1["id"], "PT"), (t2["id"], "DRUCK")):
        assert Portal.fill_values(field_list(a, tid), {"druck": "5", "tag": "x"})[obj] == "5 psi"
    used = a.get("/api/variables").json()[0]["used_by"]
    assert sorted((u["template"], u["object_name"]) for u in used) == [("ce", "PT"), ("flansch", "DRUCK")]
    assert a.post("/api/templates/%d/activate" % t1["id"]).status_code == 200
    assert a.post("/api/templates/%d/activate" % t2["id"]).status_code == 200


def test_an_order_position_gives_the_value_once_for_its_templates(portal):
    a, _ = portal
    a.post("/api/variables", json={"name": "druck", "units": "barg, bar"})
    t = upload(a, "ce", PLATE)
    a.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "PT", "source_column": "@druck", "variable": False},
        {"object_name": "TAG", "source_column": "tag", "variable": False}])
    assert a.post("/api/templates/%d/activate" % t["id"]).status_code == 200
    r = a.put("/api/source/items", json={"order_no": "V1", "position": "10", "values": {
        "druck": "300", "druck_einheit": "bar", "tag": "FT-1"}})
    assert r.status_code == 200, r.text
    ref = r.json()["ref"]
    job = a.post("/api/jobs/from-source", json={"ref": ref, "template_id": t["id"]})
    assert job.status_code == 200, job.text
    assert job.json()["values"] == {"PT": "300 bar", "TAG": "FT-1"}
    # Without a value: the variable's default (none here) leaves the field empty, without a lone unit.
    r = a.put("/api/source/items", json={"order_no": "V1", "position": "20", "values": {"druck": "", "tag": "FT-2"}})
    assert a.post("/api/jobs/from-source", json={"ref": r.json()["ref"], "template_id": t["id"]}).json()["values"]["PT"] == ""


def test_link_is_kept_in_a_new_version_and_a_missing_variable_stops_activation(portal):
    a, _ = portal
    a.post("/api/variables", json={"name": "druck", "units": "bar"})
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
    a.post("/api/variables", json={"name": "druck", "units": "bar"})
    t = upload(a, "ce", PLATE)
    a.put("/api/templates/%d/fields" % t["id"], json=[{"object_name": "PT", "source_column": "@druck"}])
    before = len(a.get("/api/changes").json())
    a.put("/api/templates/%d/fields" % t["id"], json=[{"object_name": "PT", "source_column": "@druck", "units": None}])
    assert len(a.get("/api/changes").json()) == before


def test_export_takes_the_variables_along(two):
    a, b = two
    a.post("/api/variables", json={"name": "druck", "units": "barg, bar", "note": "PS"})
    a.post("/api/variables", json={"name": "unused"})
    t = upload(a, "ce", PLATE)
    a.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "PT", "source_column": "@druck", "variable": False},
        {"object_name": "TAG", "source_column": "tag", "variable": False}])
    pkg = a.get("/api/templates/%d/export" % t["id"]).content
    with zipfile.ZipFile(io.BytesIO(pkg)) as z:
        meta = json.loads(z.read("template.json"))
    # source_column (the name) only for a 0.8.25 portal reading the package
    assert meta["variables"] == [{"name": "druck", "default_value": None, "units": "barg, bar", "note": "PS",
                                  "source_column": "druck"}]
    assert next(f for f in meta["fields"] if f["object_name"] == "PT")["source_column"] == "@druck"
    out = b.post("/api/templates", files={"file": ("ce_v1.zip", pkg)}).json()
    assert out["import_report"]["variables_created"] == ["druck"] and out["import_report"]["variables_differ"] == []
    pt = field(out, "PT")
    assert (pt["var_name"], pt["source_column"], pt["units"]) == ("druck", "druck", "barg, bar")
    assert b.post("/api/templates/%d/activate" % out["id"]).status_code == 200
    # Imported again where the variable differs: the local one is kept and reported.
    b.put("/api/variables/druck", json={"units": "psi"})
    out = b.post("/api/templates", files={"file": ("ce_v1.zip", pkg)}).json()
    assert out["import_report"]["variables_created"] == [] and out["import_report"]["variables_differ"] == ["druck"]
    assert field(out, "PT")["units"] == "psi"


def repack(pkg, variables):
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(pkg)) as z, zipfile.ZipFile(buf, "w") as out:
        meta = json.loads(z.read("template.json"))
        meta["variables"] = variables
        out.writestr("template.json", json.dumps(meta))
        out.writestr("template.ezd", z.read("template.ezd"))
    return buf.getvalue()


def test_packages_with_broken_or_older_variables(two):
    a, b = two
    t = upload(a, "ce", PLATE)
    pkg = a.get("/api/templates/%d/export" % t["id"]).content
    for bad in ([{"name": 5}], [{"name": "1x"}], [{"name": "x", "units": 3}], "x"):
        r = b.post("/api/templates", files={"file": ("ce.zip", repack(pkg, bad))})
        assert r.status_code == 422, bad
    assert b.get("/api/templates").json()["templates"] == [] and b.get("/api/variables").json() == []
    # A 0.8.25 package: its variable's own source column is no longer used (the name is the value).
    r = b.post("/api/templates", files={"file": ("ce.zip", repack(pkg, [{"name": "druck", "source_column": "pt",
                                                                         "units": "bar"}]))})
    assert r.status_code == 200 and r.json()["import_report"]["variables_created"] == ["druck"]
    assert b.get("/api/variables").json()[0]["units"] == "bar"


def test_only_admins_change_variables(tmp_path):
    a, ctl = portal_client(tmp_path, "r")
    try:
        assert a.post("/api/users", json={"username": "op", "password": "op-pass-123", "role": "operator"}).status_code == 200
        a.post("/api/logout")
        assert a.post("/api/login", json={"username": "op", "password": "op-pass-123"}).status_code == 200
        assert a.get("/api/variables").status_code == 200
        assert a.post("/api/variables", json={"name": "x"}).status_code == 403
    finally:
        ctl.shutdown()
