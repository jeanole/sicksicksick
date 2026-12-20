"""Every write leaves its change-log rows (area, subject, field, old -> new, user); the changes API."""

import json
import time

from fastapi.testclient import TestClient

from laserportal.app_config import AppConfig
from laserportal.backend.app import create_app
from laserportal.backend.auth import Auth
from tests.test_local_and_batches import env, login, make_template  # noqa: F401

ORDER = json.dumps({"objects": [{"name": "NO"}, {"name": "MAT"}]}).encode()


def rows(env, area=None, subject=None, field=None):
    with env["db"].connect() as conn:
        out = [dict(r) for r in conn.execute("SELECT * FROM change_log ORDER BY id")]
    return [r for r in out if (area is None or r["area"] == area) and (subject is None or r["subject"] == subject)
            and (field is None or r["field"] == field)]


def one(env, area, subject, field):
    found = rows(env, area, subject, field)
    assert len(found) == 1, (area, subject, field, found)
    return found[0]


def test_order_writes_are_logged(env):
    c = login(env["c"])
    make_template(c)
    op = login(TestClient(c.app), "op", "operator-pass")
    r = op.post("/api/source/orders", json={"order_no": "L1", "part_type": "", "template_name": "tag_plate",
                                            "laser_date": "2026-12-03", "positions": [
                                                {"position": "10", "values": {"tag": "A", "dn": "50", "pn": "16"}},
                                                {"position": "20", "values": {"tag": "B", "dn": "65", "pn": "16"}}]})
    assert r.status_code == 200, r.text
    row = one(env, "order", "L1/10", "create")
    assert row["username"] == "op" and json.loads(row["new_value"])["values"]["tag"] == "A"
    assert json.loads(one(env, "order", "L1", "create")["new_value"])["positions"] == ["L1/10", "L1/20"]
    assert one(env, "order", "L1", "template_name")["new_value"] == "tag_plate"
    assert one(env, "order", "L1", "laser_date")["new_value"] == "2026-12-03"
    assert json.loads(one(env, "queue", "L1", "add")["new_value"]) == ["L1/10", "L1/20"]
    items = {x["ref"]: x for x in op.get("/api/source/items").json()}
    assert items["L1/10"]["laser_date"] == "2026-12-03" and items["L1/10"]["template_name"] == "tag_plate"
    assert items["L1/10"]["part_type"] == ""

    # edit values
    op.put("/api/source/items", json={"order_no": "L1", "position": "10", "values": {"tag": "A2", "dn": "50", "pn": "16"}})
    row = one(env, "order", "L1/10", "values")
    assert json.loads(row["old_value"])["tag"] == "A" and json.loads(row["new_value"])["tag"] == "A2"
    # laser date, template, part on the order
    assert op.put("/api/orders/L1/plan", json={"laser_date": "2026-12-10", "part_type": "TAG"}).status_code == 200
    row = one(env, "order", "L1", "part_type")
    assert row["old_value"] is None and row["new_value"] == "TAG" and row["username"] == "op"
    assert [x["part_type"] for x in op.get("/api/source/items").json()] == ["TAG", "TAG"]
    assert len(rows(env, "order", "L1/10", "part_type")) == 1
    dates = rows(env, "order", "L1", "laser_date")
    assert (dates[-1]["old_value"], dates[-1]["new_value"]) == ("2026-12-03", "2026-12-10")
    assert op.put("/api/orders/L1/plan", json={"laser_date": None}).status_code == 200
    assert rows(env, "order", "L1", "laser_date")[-1]["new_value"] is None
    assert op.put("/api/orders/L1/plan", json={"laser_date": "3.12.2026"}).status_code == 422
    assert op.put("/api/orders/L1/plan", json={"template_name": "nope"}).status_code == 422
    assert op.put("/api/orders/NOPE/plan", json={"laser_date": None}).status_code == 404
    # close / reopen / delete
    op.post("/api/source/items/open", params={"ref": "L1/20", "open": False})
    op.post("/api/source/items/open", params={"ref": "L1/20", "open": True})
    assert [(x["old_value"], x["new_value"]) for x in rows(env, "order", "L1/20", "open")] == [
        ("true", "false"), ("false", "true")]
    c.delete("/api/source/items", params={"ref": "L1/20"})
    row = one(env, "order", "L1/20", "delete")
    assert row["username"] == "admin" and json.loads(row["old_value"])["values"]["tag"] == "B"
    # CSV import: one summary row and one per item
    data = "Auftrag;Pos;tag;dn;pn\nL2;10;X;1;1\nL2;20;Y;2;2\n;30;Z;3;3\n".encode()
    rep = op.post("/api/source/import", files={"file": ("o.csv", data)}).json()
    assert rep["created"] == 2 and len(rep["skipped"]) == 1
    summary = one(env, "order", "import", "import")
    assert json.loads(summary["new_value"])["created"] == 2 and summary["username"] == "op"
    assert one(env, "order", "L2/10", "create")["note"] == "CSV import"
    assert json.loads(one(env, "queue", "L2", "add")["new_value"]) == ["L2/10", "L2/20"]


def test_order_form_contract(env):
    c = login(env["c"])
    make_template(c)
    base = {"order_no": "F1", "positions": [{"position": "1", "values": {"tag": "T"}}]}
    assert c.post("/api/source/orders", json=dict(base, template_name="nope")).status_code == 422
    assert c.post("/api/source/orders", json=dict(base, template_name="")).status_code == 422
    assert c.post("/api/source/orders", json=dict(base, template_name="tag_plate", laser_date="x")).status_code == 422
    assert c.get("/api/source/items").json() == []  # nothing half saved
    assert c.post("/api/source/orders", json=dict(base, template_name="tag_plate")).status_code == 200
    assert c.get("/api/template-columns", params={"name": "tag_plate"}).json() == {"columns": ["dn", "pn", "tag"], "choices": {}, "unit_of": {}, "unit_old": {},
        "units": {}, "defaults": []}
    assert c.get("/api/template-columns", params={"name": "nope"}).status_code == 404
    t = c.post("/api/templates", data={"name": "order_plate"}, files={"file": ("o.ezd", ORDER)}).json()
    c.put("/api/templates/%d/fields" % t["id"], json=[{"object_name": "NO", "source_column": "={order_no}-{position} {yy}"},
                                                       {"object_name": "MAT", "source_column": "material"}])
    # order number, position and dates are never asked for
    assert c.get("/api/template-columns", params={"name": "order_plate"}).json() == {"columns": ["material"], "choices": {}, "unit_of": {}, "unit_old": {},
        "units": {}, "defaults": []}
    assert c.get("/api/templates/%d/columns" % t["id"]).json() == {"columns": ["material"]}


def test_template_writes_are_logged(env):
    c = login(env["c"])
    t = make_template(c)  # upload, fields, layout, activate
    subject = "tag_plate v1"
    assert one(env, "template", "tag_plate", "upload")["new_value"] == "v1"
    row = one(env, "template", subject, "TAG.source_column")
    assert row["old_value"] is None and row["new_value"] == "tag" and row["username"] == "admin"
    assert one(env, "template", subject, "layout.plate_width_mm")["new_value"] == "40.0"
    assert one(env, "template", "tag_plate", "active")["new_value"] == "v1"
    t2 = c.post("/api/templates", data={"name": "tag_plate"}, files={"file": ("t.ezd", b'{"objects": [{"name": "TAG"}]}')}).json()
    row = one(env, "template", "tag_plate", "new version")
    assert (row["old_value"], row["new_value"]) == ("v1", "v2")
    c.post("/api/templates/%d/activate" % t2["id"])
    assert rows(env, "template", "tag_plate", "active")[-1]["old_value"] == "v1"
    assert c.put("/api/templates/%d/align" % t["id"], json={"dx": 0.5}).status_code == 200
    assert json.loads(one(env, "template", subject, "align")["new_value"]) == {"align_dx_mm": 0.5}
    # part pairs: add, several per part and per template, remove
    assert c.put("/api/part-types/TAG", json={"template_name": "tag_plate"}).status_code == 200
    c.put("/api/part-types/TAG", json={"template_name": "tag_plate"})  # already there: no second row
    t3 = c.post("/api/templates", data={"name": "other"}, files={"file": ("o.ezd", b'{"objects": [{"name": "TAG"}]}')})
    assert t3.status_code == 200
    c.put("/api/part-types/TAG", json={"template_name": "other"})
    c.put("/api/part-types/FLANSCH", json={"template_name": "other"})
    assert c.get("/api/templates").json()["part_types"] == [
        {"part_type": "FLANSCH", "template_name": "other"}, {"part_type": "TAG", "template_name": "other"},
        {"part_type": "TAG", "template_name": "tag_plate"}]
    assert c.get("/api/parts").json() == [{"part_type": "FLANSCH", "templates": ["other"]},
                                          {"part_type": "TAG", "templates": ["other", "tag_plate"]}]
    added = rows(env, "template", "tag_plate", "part_type")
    assert len(added) == 1 and added[0]["new_value"] == "TAG"
    assert c.delete("/api/part-types/TAG", params={"template_name": "tag_plate"}).status_code == 200
    assert c.delete("/api/part-types/TAG", params={"template_name": "tag_plate"}).status_code == 404
    removed = rows(env, "template", "tag_plate", "part_type")[-1]
    assert (removed["old_value"], removed["new_value"]) == ("TAG", None)
    # part types and template writes stay admin
    op = login(TestClient(c.app), "op", "operator-pass")
    assert op.put("/api/part-types/TAG", json={"template_name": "other"}).status_code == 403
    assert op.delete("/api/part-types/TAG", params={"template_name": "other"}).status_code == 403


def test_user_writes_are_logged_without_password(env):
    c = login(env["c"])
    uid = c.post("/api/users", json={"username": "neu", "password": "geheim-123", "role": "viewer"}).json()["id"]
    row = one(env, "user", "neu", "create")
    assert row["username"] == "admin" and json.loads(row["new_value"])["role"] == "viewer"
    c.patch("/api/users/%d" % uid, json={"role": "operator"})
    c.patch("/api/users/%d" % uid, json={"active": False})
    c.patch("/api/users/%d" % uid, json={"password": "anderes-456"})
    assert (one(env, "user", "neu", "role")["old_value"], one(env, "user", "neu", "role")["new_value"]) == (
        "viewer", "operator")
    assert one(env, "user", "neu", "active")["new_value"] == "false"
    pw = one(env, "user", "neu", "password")
    assert pw["old_value"] is None and pw["new_value"] is None and pw["note"] == "password reset"
    text = json.dumps(rows(env))
    assert "geheim-123" not in text and "anderes-456" not in text and "pbkdf2" not in text
    assert c.post("/api/users", json={"username": "neu", "password": "geheim-123", "role": "viewer"}).status_code == 422


def test_settings_writes_are_logged(env, tmp_path):
    path = str(tmp_path / "sickshitserver.json")
    AppConfig.write_default(path)
    s = login(TestClient(create_app(env["portal"], Auth(env["db"], 12), ["testclient"], settings_path=path)))
    r = s.put("/api/settings", json={"changes": {"laser.field_width_mm": 150, "laser.field_height_mm": 100,
                                                 "station.open_browser": False}})
    assert r.status_code == 200, r.text
    row = one(env, "setting", "laser.field_width_mm", "value")
    assert row["username"] == "admin" and row["old_value"] == "100.0" and row["new_value"] == "150.0"
    # the default already was 100: unchanged keys get no row
    assert rows(env, "setting", "laser.field_height_mm") == []
    assert len(rows(env, "setting")) == 2


def test_changes_api_filters_and_csv(env):
    c = login(env["c"])
    make_template(c)
    t0 = time.time()
    op = login(TestClient(c.app), "op", "operator-pass")
    op.post("/api/source/orders", json={"order_no": "Q1", "template_name": "tag_plate",
                                        "positions": [{"position": "10", "values": {"tag": "A"}}]})
    c.post("/api/source/orders", json={"order_no": "Q2", "template_name": "tag_plate",
                                       "positions": [{"position": "10", "values": {"tag": "B"}}]})
    got = op.get("/api/changes", params={"subject": "Q1"}).json()
    assert got and {r["subject"][:2] for r in got} == {"Q1"} and {r["username"] for r in got} == {"op"}
    assert set(got[0]) == {"id", "ts", "username", "area", "subject", "field", "old_value", "new_value", "note"}
    assert [r["id"] for r in got] == sorted((r["id"] for r in got), reverse=True)  # newest first
    assert {r["subject"][:2] for r in op.get("/api/changes", params={"user": "admin", "date_from": t0}).json()} == {"Q2"}
    assert op.get("/api/changes", params={"date_to": t0 - 3600}).json() == [
        r for r in op.get("/api/changes").json() if r["ts"] <= t0 - 3600]
    today = time.strftime("%Y-%m-%d")
    assert len(op.get("/api/changes", params={"date_from": today, "date_to": today}).json()) == len(
        op.get("/api/changes").json())
    csv_text = op.get("/api/changes.csv", params={"subject": "Q2"}).text
    assert csv_text.lstrip("﻿").startswith("ts;username;area") and "Q2/10" in csv_text and "Q1/10" not in csv_text
