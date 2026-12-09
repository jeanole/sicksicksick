"""Templates designed with placeholders, and templates saved to / loaded from files."""

import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from laserportal.agent.api import create_app as create_agent_app
from laserportal.agent.controller import Controller
from laserportal.agent.drivers.mock import MockDriver
from laserportal.backend.agent_client import AgentClient
from laserportal.backend.app import create_app
from laserportal.backend.auth import Auth
from laserportal.backend.db import Database
from laserportal.backend.service import Portal
from laserportal.backend.source import LocalSource
from laserportal.common.fill import from_placeholder_text

KEY = "k"
# Designed in SIC Laser PC: named text objects whose text is the placeholder.
DESIGNED = json.dumps({"objects": [
    {"name": "TAG", "text": "{tag}"},
    {"name": "RATING", "text": "DN{dn} PN{pn}"},
    {"name": "FIXED", "text": "Made in Germany"},
]}).encode()


def portal_client(tmp_path, name):
    tdir = tmp_path / name / "templates"
    tdir.mkdir(parents=True)
    ctl = Controller(MockDriver(mark_seconds=0.1), str(tdir), input_poll_seconds=0, call_timeout=5)
    db = Database(str(tmp_path / name / "portal.sqlite"))
    auth = Auth(db, 12)
    auth.create_user("admin", "admin-pass", "admin")
    portal = Portal(db, AgentClient(api_key=KEY, http=TestClient(create_agent_app(ctl, KEY))), LocalSource(db),
                    str(tdir))
    c = TestClient(create_app(portal, auth, ["testclient"]))
    ctl.connect()
    assert c.post("/api/login", json={"username": "admin", "password": "admin-pass"}).status_code == 200
    return c, ctl


@pytest.fixture
def two(tmp_path):
    a, ca = portal_client(tmp_path, "a")
    b, cb = portal_client(tmp_path, "b")
    yield a, b
    ca.shutdown()
    cb.shutdown()


def test_placeholder_rules():
    assert from_placeholder_text("{tag}") == "tag"
    assert from_placeholder_text("DN{dn} PN{pn}") == "=DN{dn} PN{pn}"
    assert from_placeholder_text("{a}{b}") == "={a}{b}"
    assert from_placeholder_text("Made in Germany") is None
    assert from_placeholder_text("") is None
    assert from_placeholder_text("{unclosed") is None


def test_placeholders_in_ezd_become_the_mapping(two):
    a, _ = two
    t = a.post("/api/templates", data={"name": "tag_plate"}, files={"file": ("t.ezd", DESIGNED)}).json()
    m = {f["object_name"]: f["source_column"] for f in t["fields"]}
    assert m == {"TAG": "tag", "RATING": "=DN{dn} PN{pn}", "FIXED": None}
    # an object without a placeholder is fixed text: marked as designed, no reason to refuse activation
    r = a.post("/api/templates/%d/activate" % t["id"])
    assert r.status_code == 200 and r.json()["active"]


def test_new_version_placeholder_wins_over_old_mapping(two):
    a, _ = two
    t1 = a.post("/api/templates", data={"name": "p"}, files={"file": ("t.ezd", DESIGNED)}).json()
    a.put("/api/templates/%d/fields" % t1["id"], json=[{"object_name": "FIXED", "source_column": "origin"}])
    redesigned = json.dumps({"objects": [{"name": "TAG", "text": "TAG {tag}"}, {"name": "RATING", "text": "x"},
                                         {"name": "FIXED", "text": "Made in Germany"}]}).encode()
    t2 = a.post("/api/templates", data={"name": "p"}, files={"file": ("t.ezd", redesigned)}).json()
    m = {f["object_name"]: f["source_column"] for f in t2["fields"]}
    assert m == {"TAG": "=TAG {tag}", "RATING": "=DN{dn} PN{pn}", "FIXED": "origin"}


def test_export_and_import_on_another_portal(two):
    a, b = two
    t = a.post("/api/templates", data={"name": "tag_plate"}, files={"file": ("t.ezd", DESIGNED)}).json()
    a.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "FIXED", "source_column": "=Made in Germany", "variable": False},
        {"object_name": "TAG", "max_length": 12, "variable": False},
        {"object_name": "RATING", "kind": "text", "variable": False}])
    a.put("/api/templates/%d/layout" % t["id"], json={"plate_width_mm": 40, "plate_height_mm": 15, "gap_mm": 4})
    a.put("/api/part-types/TAG", json={"template_name": "tag_plate"})
    r = a.get("/api/templates/%d/export" % t["id"])
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert "tag_plate_v1.zip" in r.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        meta = json.loads(z.read("template.json"))
        assert sorted(z.namelist()) == ["template.ezd", "template.json"]
    assert meta["part_types"] == ["TAG"] and meta["layout"]["plate_width_mm"] == 40

    out = b.post("/api/templates", files={"file": ("tag_plate_v1.zip", r.content)},
                 data={"assign_part_types": "true"}).json()
    assert out["name"] == "tag_plate" and out["version"] == 1 and out["active"] == 0
    f = {x["object_name"]: x for x in out["fields"]}
    assert f["TAG"]["max_length"] == 12 and f["FIXED"]["source_column"] == "=Made in Germany"
    assert out["plate_width_mm"] == 40 and out["import_report"]["part_types_assigned"] == ["TAG"]
    assert b.post("/api/templates/%d/activate" % out["id"]).status_code == 200
    pts = b.get("/api/templates").json()["part_types"]
    assert pts == [{"part_type": "TAG", "template_name": "tag_plate"}]


def test_import_under_another_name_and_bad_packages(two):
    a, b = two
    t = a.post("/api/templates", data={"name": "tag_plate"}, files={"file": ("t.ezd", DESIGNED)}).json()
    pkg = a.get("/api/templates/%d/export" % t["id"]).content
    out = b.post("/api/templates", files={"file": ("x.zip", pkg)}, data={"name": "copy_plate"}).json()
    assert out["name"] == "copy_plate" and out["import_report"]["part_types_assigned"] == []
    # tampered .ezd
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(pkg)) as zin, zipfile.ZipFile(buf, "w") as zout:
        zout.writestr("template.json", zin.read("template.json"))
        zout.writestr("template.ezd", zin.read("template.ezd") + b" ")
    r = b.post("/api/templates", files={"file": ("x.zip", buf.getvalue())})
    assert r.status_code == 422 and "checksum" in r.json()["error"]
    r = b.post("/api/templates", files={"file": ("x.zip", b"not a zip")})
    assert r.status_code == 422
    r = b.post("/api/templates", files={"file": ("x.ezd", DESIGNED)})
    assert r.status_code == 422  # an .ezd needs a name


def test_text_without_a_source_is_fixed_and_never_asked_for(two):
    a, _ = two
    t = a.post("/api/templates", data={"name": "p"}, files={"file": ("t.ezd", DESIGNED)}).json()
    assert a.post("/api/templates/%d/activate" % t["id"]).status_code == 200
    # an order asks only for what the template fills; FIXED keeps its text from the .ezd
    assert a.get("/api/template-columns", params={"name": "p"}).json()["columns"] == ["dn", "pn", "tag"]
    r = a.post("/api/jobs/manual", json={"template_id": t["id"], "values": {"TAG": "T1", "RATING": "DN50 PN16"}})
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["values"] == {"TAG": "T1", "RATING": "DN50 PN16"} and job["validation"] == {}
    # a value for it is refused rather than quietly overwriting the design
    r = a.post("/api/jobs/manual", json={"template_id": t["id"], "values": {"TAG": "T1", "FIXED": "x"}})
    assert r.status_code == 422 and "FIXED" in r.json()["detail"]


def test_the_test_templates_columns_are_not_suggested(two):
    a, _ = two
    a.post("/api/templates", data={"name": "test"}, files={"file": ("t.ezd", DESIGNED)})
    assert a.get("/api/source").json()["columns"] == []
    a.post("/api/templates", data={"name": "p"}, files={"file": ("t.ezd", DESIGNED)})
    assert a.get("/api/source").json()["columns"] == ["dn", "pn", "tag"]


def test_package_imported_without_laser_gets_its_mapping_on_connect(two):
    a, b = two
    t = a.post("/api/templates", data={"name": "tag_plate"}, files={"file": ("t.ezd", DESIGNED)}).json()
    a.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "FIXED", "source_column": "origin", "variable": True},
        {"object_name": "TAG", "max_length": 12}])
    pkg = a.get("/api/templates/%d/export" % t["id"]).content
    assert b.post("/api/station/disconnect").status_code == 200
    out = b.post("/api/templates", files={"file": ("p.zip", pkg)}).json()
    assert out["fields_read"] == 0 and out["import_report"]["fields_pending"]
    assert out["import_report"]["package_fields_not_in_ezd"] == []  # not known yet: not "missing"
    assert b.post("/api/station/connect").status_code == 200  # reads the fields, then the mapping
    tpl = [x for x in b.get("/api/templates").json()["templates"] if x["id"] == out["id"]][0]
    assert tpl["fields_read"] == 1
    got = {f["object_name"]: f for f in tpl["fields"]}
    assert got["TAG"]["max_length"] == 12 and got["FIXED"]["source_column"] == "origin"
