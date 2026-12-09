"""Template upload: names for unnamed text objects, layout warnings, object boxes; DXF -> template.

Runs against the mock driver (laserportal/agent/drivers/mock.py); the same calls against the
stand-in DLL are in tests/test_ezcad_fake_dll.py.
"""

import io
import json
import os

import pytest

from laserportal.backend import dxf as dxf_tools
from laserportal.common import states as S

from test_template_files import portal_client

ezdxf = pytest.importorskip("ezdxf")

# Designed in SIC Laser PC: T1 is taken, two text objects without a name, an unnamed logo.
UNNAMED = json.dumps({"objects": [
    {"name": "T1", "text": "{tag}", "box": [-20, 0, 20, 6], "pen": 1},
    {"name": "", "text": "DN50", "box": [-20, -8, 0, -2], "pen": 1},
    {"name": "", "kind": "curve", "box": [5, -8, 15, -2], "pen": 2},
    {"name": "", "text": "Made in Germany", "box": [-20, -14, 20, -10], "pen": 1},
]}).encode()


@pytest.fixture
def portal(tmp_path):
    c, ctl = portal_client(tmp_path, "p")
    c.tdir = ctl.template_dir
    yield c, ctl
    ctl.shutdown()


def upload(c, name, data):
    r = c.post("/api/templates", data={"name": name}, files={"file": ("t.ezd", data)})
    assert r.status_code == 200, r.text
    return r.json()


def stored(c, t):
    with open(os.path.join(c.tdir, t["ezd_file"]), "rb") as f:
        return json.loads(f.read().decode("utf-8"))


def changes(c):
    return c.get("/api/changes").json()


def make_dxf(units=4, text=False, spline=False, size=(30.0, 10.0)) -> bytes:
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = units
    m = doc.modelspace()
    w, h = size
    m.add_lwpolyline([(0, 0), (w, 0), (w, h), (0, h)], close=True)
    m.add_circle((w / 2, h / 2), h / 4)
    if text:
        m.add_text("LOGO", dxfattribs={"height": 2}).set_placement((1, 1))
    if spline:
        m.add_spline([(0, 0), (5, 5), (10, 0), (15, 5)])
    s = io.StringIO()
    doc.write(s)
    return s.getvalue().encode("utf-8")


# -------------------------------------------------------------------- naming on upload


def test_upload_names_unnamed_text_objects_and_keeps_the_named_file(portal):
    c, _ = portal
    t = upload(c, "plate", UNNAMED)
    assert t["renamed"] == ["T2", "T3"]  # T1 was taken; the logo is not text and stays unnamed
    assert sorted(f["object_name"] for f in t["fields"]) == ["T1", "T2", "T3"]
    assert {f["object_name"]: f["example"] for f in t["fields"]}["T3"] == "Made in Germany"
    names = [o["name"] for o in stored(c, t)["objects"]]
    assert names == ["T1", "T2", "", "T3"]  # the version's file carries the names
    assert not t["changed_on_disk"]  # its hash is the named file's
    assert t["inspection"]["renamed"] == ["T2", "T3"]
    entry = [x for x in changes(c) if x["field"] == "upload"][0]
    assert "unnamed text objects named T2, T3" in entry["note"]


def test_nothing_unnamed_leaves_the_file_as_uploaded(portal):
    c, _ = portal
    data = json.dumps({"objects": [{"name": "TAG", "text": "{tag}"}]}).encode()
    t = upload(c, "plain", data)
    assert t["renamed"] == []
    with open(os.path.join(c.tdir, t["ezd_file"]), "rb") as f:
        assert f.read() == data


def test_reread_names_them_too_and_keeps_the_version(portal):
    c, ctl = portal
    # Uploaded while the laser was off: kept as it is, named once the fields are read.
    assert c.post("/api/station/disconnect").status_code == 200
    t = upload(c, "late", UNNAMED)
    assert t["fields_read"] == 0 and t["renamed"] == []
    assert c.post("/api/station/connect").status_code == 200
    t = [x for x in c.get("/api/templates").json()["templates"] if x["id"] == t["id"]][0]
    assert t["fields_read"] == 1 and sorted(f["object_name"] for f in t["fields"]) == ["T1", "T2", "T3"]
    assert not t["changed_on_disk"]
    # A file that has unnamed objects again (as if saved over by hand, hash brought along) on "read again".
    path = os.path.join(c.tdir, t["ezd_file"])
    with open(path, "wb") as f:
        f.write(UNNAMED)
    from laserportal.backend.service import file_hash

    with ctl_db(c) as conn:
        conn.execute("UPDATE template SET file_hash = ? WHERE id = ?", (file_hash(path), t["id"]))
    out = c.post("/api/templates/%d/reread" % t["id"]).json()
    assert out["renamed"] == ["T2", "T3"] and out["version"] == t["version"] and not out["changed_on_disk"]
    assert any("named T2, T3" in (x["note"] or "") for x in changes(c) if x["field"] == "fields")


def test_the_file_as_uploaded_is_kept_before_the_dll_saves_over_it(portal):
    c, ctl = portal
    t = upload(c, "plate", UNNAMED)
    orig = os.path.join(c.tdir, t["ezd_file"] + ".orig")
    with open(orig, "rb") as f:
        assert f.read() == UNNAMED  # byte for byte what SIC Laser PC wrote
    assert t["inspection"]["original"] == t["ezd_file"] + ".orig"
    assert ctl.list_template_files() == [t["ezd_file"]]  # the .orig is never offered as a template


def test_reread_of_a_version_marked_with_leaves_its_file_alone(portal):
    c, ctl = portal
    assert c.post("/api/station/disconnect").status_code == 200
    t = upload(c, "used", UNNAMED)  # not read yet: the file is still as uploaded
    path = os.path.join(c.tdir, t["ezd_file"])
    with ctl_db(c) as conn:  # as if a part had been marked with this version
        conn.execute("INSERT INTO job (template_id, field_values, status, created_at) VALUES (?, '{}', 'Marked', 0)",
                     (t["id"],))
        jid = conn.execute("SELECT max(id) FROM job").fetchone()[0]
        conn.execute("INSERT INTO mark_log (job_id, attempt_id, entry, timestamp, operator, template_id,"
                     " template_version, values_marked, app_version) VALUES (?, 'a.0', 'started', 0, 'op', ?, ?, '{}', 't')",
                     (jid, t["id"], t["version"]))
    ctl.connect()
    out = c.post("/api/templates/%d/reread" % t["id"])
    assert out.status_code == 200, out.text
    out = out.json()
    with open(path, "rb") as f:
        assert f.read() == UNNAMED  # not saved through the DLL
    assert out["renamed"] == [] and not out["changed_on_disk"]
    assert "2 unnamed text object(s) not named" in out["inspection"]["naming"]
    assert not os.path.exists(path + ".orig")


def ctl_db(c):
    return c.app.state.portal.db.connect()


# -------------------------------------------------------------------- layout checks


def test_layout_warnings_field_and_plate(portal):
    c, _ = portal  # lens field 100 x 100 mm, centred on 0, 0
    data = json.dumps({"objects": [
        {"name": "TAG", "text": "x", "box": [-10, 0, 10, 5]},
        {"name": "FAR", "text": "y", "box": [40, 0, 60, 5]},
    ]}).encode()
    t = upload(c, "warn", data)
    codes = [(w["code"], w.get("object")) for w in t["layout_warnings"]]
    assert codes == [("outside_field", "FAR")]
    t = c.put("/api/templates/%d/layout" % t["id"], json={"plate_width_mm": 30, "plate_height_mm": 10}).json()
    codes = [w["code"] for w in t["layout_warnings"]]
    assert "larger_than_plate" in codes  # 70 mm wide altogether
    w = [x for x in t["layout_warnings"] if x["code"] == "larger_than_plate"][0]
    assert w["size"] == [70.0, 5.0] and w["plate"] == [30, 10]
    # Warnings only: the template can still be activated.
    c.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "TAG", "source_column": "tag", "variable": False},
        {"object_name": "FAR", "source_column": "dn", "variable": False}])
    assert c.post("/api/templates/%d/activate" % t["id"]).status_code == 200


def test_run_of_several_plates_leaving_the_field(portal):
    c, _ = portal
    data = json.dumps({"objects": [{"name": "TAG", "text": "x", "box": [-45, 30, -25, 40]}]}).encode()
    t = upload(c, "run", data)
    # 2 x 7 plates of 22 x 12 mm fit the field by size, but the layout sits near the top: the
    # 7th row (84 mm further down) leaves the field at the bottom.
    t = c.put("/api/templates/%d/layout" % t["id"], json={"plate_width_mm": 22, "plate_height_mm": 12,
                                                         "gap_mm": 2, "max_cols": 2, "max_rows": 8}).json()
    assert [w["code"] for w in t["layout_warnings"]] == ["run_outside_field"]


def test_preview_draws_object_boxes(portal):
    c, _ = portal
    t = upload(c, "plate", UNNAMED)
    c.put("/api/templates/%d/layout" % t["id"], json={"plate_width_mm": 50, "plate_height_mm": 25})
    svg = c.get("/api/templates/%d/preview" % t["id"]).text
    assert svg.startswith("<svg") and "100 × 100 mm" in svg
    assert ">T2<" in svg and ">DN50<" in svg  # name above, example text inside its box
    assert "stroke-dasharray" in svg  # the plate outline


def test_pens_of_the_template(portal):
    c, _ = portal
    t = upload(c, "plate", UNNAMED)
    assert t["pens"] == [1, 2]


# -------------------------------------------------------------------- DXF reading (no laser)


def test_read_dxf_units_extents_and_risky_types():
    info = dxf_tools.read_dxf(make_dxf(units=1, text=True, spline=True))
    assert info["units"] == "inch" and info["unit_mm"] == 25.4
    assert info["size"][0] == pytest.approx(30.0, abs=0.01)
    codes = {w["code"] for w in info["warnings"]}
    assert {"units", "text", "spline"} <= codes
    assert dxf_tools.suggested_ratio(info) == 25.4
    assert info["paths"]  # flattened geometry for the preview
    info = dxf_tools.read_dxf(make_dxf(units=0))
    assert [w["code"] for w in info["warnings"]] == ["no_units"]
    with pytest.raises(dxf_tools.DxfError):
        dxf_tools.read_dxf(b"this is not a drawing")
    with pytest.raises(dxf_tools.DxfError):
        dxf_tools.read_dxf(b"")


def test_placement_by_alignment():
    info = dxf_tools.read_dxf(make_dxf())
    assert dxf_tools.placement(info, 0, 0, 8, 1.0)["box"] == pytest.approx([-15, -5, 15, 5], abs=0.01)
    assert dxf_tools.placement(info, 10, 20, 0, 2.0)["box"] == pytest.approx([10, 20, 70, 40], abs=0.01)
    assert dxf_tools.placement(info, 0, 0, 4, 1.0)["box"] == pytest.approx([-30, -10, 0, 0], abs=0.01)


def dxf_form(base_id, **kw):
    d = {"base_id": str(base_id), "x": "0", "y": "-20", "align": "8", "ratio": "", "pen": "1", "hatch": ""}
    d.update({k: str(v) for k, v in kw.items()})
    return d


def test_dxf_check_shows_where_it_lands(portal):
    c, _ = portal
    base = upload(c, "plate", UNNAMED)
    r = c.post("/api/templates/dxf/check", data=dxf_form(base["id"]), files={"file": ("logo.dxf", make_dxf(text=True))})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["box"] == [-15.0, -25.0, 15.0, -15.0] and out["params"]["object_name"] == "DXF1"
    assert out["pens"] == [1, 2] and out["dxf"]["units"] == "mm"
    assert [w["code"] for w in out["warnings"]] == ["text"] and "message" in out["warnings"][0]
    assert out["svg"].startswith("<svg") and "<polyline" in out["svg"] and ">DXF1<" in out["svg"]
    # Off the field, a pen the template does not use, an inch drawing: warnings, scale suggested.
    out = c.post("/api/templates/dxf/check", data=dxf_form(base["id"], x=45, pen=9),
                 files={"file": ("logo.dxf", make_dxf(units=1))}).json()
    codes = [w["code"] for w in out["warnings"]]
    assert "units" in codes and "pen_unused" in codes and "outside_field" in codes
    assert out["params"]["ratio"] == 25.4 and out["suggested_ratio"] == 25.4
    # Bad input
    r = c.post("/api/templates/dxf/check", data=dxf_form(base["id"]), files={"file": ("x.dxf", b"nonsense")})
    assert r.status_code == 422
    r = c.post("/api/templates/dxf/check", data=dxf_form(base["id"], align=9), files={"file": ("x.dxf", make_dxf())})
    assert r.status_code == 422
    r = c.post("/api/templates/dxf/check", data=dxf_form(base["id"], object_name="T1"),
               files={"file": ("x.dxf", make_dxf())})
    assert r.status_code == 409  # that name is taken


def test_dxf_check_needs_no_laser(portal):
    c, _ = portal
    base = upload(c, "plate", UNNAMED)
    c.post("/api/station/disconnect")
    r = c.post("/api/templates/dxf/check", data=dxf_form(base["id"]), files={"file": ("l.dxf", make_dxf())})
    assert r.status_code == 200
    r = c.post("/api/templates/dxf", data=dxf_form(base["id"]), files={"file": ("l.dxf", make_dxf())})
    assert r.status_code == 409 and "Idle" in r.json()["error"]
    assert not [f for f in os.listdir(c.tdir) if f.endswith(".dxf")]  # nothing left behind


# -------------------------------------------------------------------- DXF -> new template version


def test_dxf_import_makes_a_new_version_with_the_base_settings(portal):
    c, ctl = portal
    base = upload(c, "plate", UNNAMED)
    c.put("/api/templates/%d/fields" % base["id"], json=[{"object_name": "T1", "max_length": 12}])
    c.put("/api/templates/%d/layout" % base["id"], json={"plate_width_mm": 50, "plate_height_mm": 40})
    r = c.post("/api/templates/dxf", data=dxf_form(base["id"], x=-5, y=-30, align=0, ratio=0.5, pen=2, hatch="true"),
               files={"file": ("logo.dxf", make_dxf())})
    assert r.status_code == 200, r.text
    t = r.json()
    assert t["name"] == "plate" and t["version"] == 2 and t["active"] == 0
    assert t["plate_width_mm"] == 50 and {f["object_name"]: f["max_length"] for f in t["fields"]}["T1"] == 12
    assert ctl.driver.added_files[-1]["hatch"] is True and ctl.driver.added_files[-1]["pen"] == 2
    ent = [e for e in t["inspection"]["entities"] if e["name"] == "DXF1"][0]
    assert ent["box"] == pytest.approx([-5, -30, 10, -25], abs=0.01) and ent["pen"] == 2
    assert os.path.isfile(os.path.join(c.tdir, "plate_v2.dxf"))  # the source is kept next to the .ezd
    assert stored(c, t)["objects"][-1]["name"] == "DXF1"
    entry = [x for x in changes(c) if x["field"] == "dxf import"][0]
    assert "from plate v1 + plate_v2.dxf" in entry["note"] and "scale 0.5, pen 2, hatched" in entry["note"]
    # Under another name: a new template with the base version's settings.
    t3 = c.post("/api/templates/dxf", data=dict(dxf_form(base["id"]), name="plate_logo"),
                files={"file": ("logo.dxf", make_dxf())}).json()
    assert t3["name"] == "plate_logo" and t3["version"] == 1 and t3["plate_width_mm"] == 50


def test_dxf_import_puts_the_loaded_job_back(portal):
    c, ctl = portal
    base = upload(c, "plate", UNNAMED)
    ctl.load_job("J1", base["ezd_file"], {"T1": "FE-100"}, [{"name": "T1"}])
    assert ctl.state == S.LOADED
    r = c.post("/api/templates/dxf", data=dxf_form(base["id"]), files={"file": ("logo.dxf", make_dxf())})
    assert r.status_code == 200, r.text
    assert ctl.state == S.LOADED and ctl.job.job_id == "J1"
    assert ctl.driver._texts["T1"] == "FE-100" and "DXF1" not in {e.name for e in ctl.driver.entities()}


def test_dxf_import_refused_while_marking(portal):
    c, ctl = portal
    base = upload(c, "plate", UNNAMED)
    ctl.driver.mark_seconds = 2
    ctl.load_job("J1", base["ezd_file"], {"T1": "x"}, [{"name": "T1"}])
    ctl.mark("a1")
    r = c.post("/api/templates/dxf", data=dxf_form(base["id"]), files={"file": ("logo.dxf", make_dxf())})
    assert r.status_code == 409
    ctl.stop()


def test_dxf_position_must_be_a_finite_number(portal):
    c, ctl = portal
    base = upload(c, "plate", UNNAMED)
    for bad in ({"x": "nan"}, {"y": "NaN"}, {"ratio": "nan"}, {"x": "inf"}):
        r = c.post("/api/templates/dxf/check", data=dxf_form(base["id"], **bad), files={"file": ("l.dxf", make_dxf())})
        assert r.status_code == 422, (bad, r.text)
        r = c.post("/api/templates/dxf", data=dxf_form(base["id"], **bad), files={"file": ("l.dxf", make_dxf())})
        assert r.status_code == 422, (bad, r.text)
    assert ctl.driver.added_files == []
    # The agent refuses it too (its API takes JSON NaN).
    from laserportal.agent.controller import AgentError

    with pytest.raises(AgentError) as e:
        ctl.import_file(base["ezd_file"], base["ezd_file"], "x.ezd", "DXF1", float("nan"), 0.0)
    assert e.value.status_code == 422


def test_failed_dxf_import_leaves_no_file_that_blocks_the_next(portal, monkeypatch):
    c, ctl = portal
    base = upload(c, "plate", UNNAMED)
    from laserportal.agent.drivers.base import DriverError

    real_load = ctl.driver.load_ezd

    def load(path):
        if path.endswith("plate_v2.ezd"):
            raise DriverError("load_ezd", 3, "cannot read the new file")
        return real_load(path)

    monkeypatch.setattr(ctl.driver, "load_ezd", load)
    r = c.post("/api/templates/dxf", data=dxf_form(base["id"]), files={"file": ("l.dxf", make_dxf())})
    # The new file's error, not a laser fault: the laser stays ready.
    assert r.status_code == 422 and ctl.status()["state"] == "Idle", r.text
    assert not os.path.exists(os.path.join(c.tdir, "plate_v2.ezd"))  # saved by the DLL, removed again
    monkeypatch.setattr(ctl.driver, "load_ezd", real_load)
    # A file left behind anyway (e.g. the DLL saved it after a hang): the portal clears it first.
    with open(os.path.join(c.tdir, "plate_v2.ezd"), "wb") as f:
        f.write(b"half")
    r = c.post("/api/templates/dxf", data=dxf_form(base["id"]), files={"file": ("l.dxf", make_dxf())})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 2 and stored(c, r.json())["objects"][-1]["name"] == "DXF1"
