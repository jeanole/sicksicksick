"""Layouts that come with the program: written by the laser's DLL, placed by the camera."""

import json
import os

import pytest

from laserportal.agent.controller import AgentError
from laserportal.backend.service import Portal, PortalError

pytest.importorskip("cv2")
from test_camera import env, fixed_env, login  # noqa: E402,F401

LAYOUTS = sorted(n[:-5] for n in os.listdir(Portal.SHIPPED_DIR))


def layout(name):
    with open(os.path.join(Portal.SHIPPED_DIR, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


@pytest.mark.parametrize("name", LAYOUTS)
def test_a_shipped_layout_becomes_a_template(fixed_env, name):
    c = login(fixed_env["client"])
    assert {"name": name, "exists": False} in c.get("/api/templates/shipped").json()
    r = c.post("/api/templates/shipped/" + name)
    assert r.status_code == 200, r.text
    t = r.json()
    spec = layout(name)
    assert t["name"] == name and t["version"] == 1 and not t["active"] and t["fields_read"]
    boxes = Portal.object_boxes(t)
    frame = spec["camera"]["box"]
    for o in spec["texts"]:   # each starts where it was measured, whatever its placeholder's length
        b = boxes[o["name"]]
        assert b[3] == pytest.approx(o["y"], abs=0.01) and (b[0] + b[2]) / 2 == pytest.approx(o["x"], abs=0.01)
        assert b[2] - b[0] == pytest.approx(o["height"], abs=0.01)
        assert frame[0] - 0.01 <= b[0] and b[2] <= frame[2] + 0.01 and b[3] <= frame[3] + 0.01
    fields = {f["object_name"]: f["source_column"] for f in t["fields"]}
    assert fields["AUFTRAG"] == "={order_no}-{position}" and fields["MAT"] == "material" and fields["DN"] == "=DN {dn}"
    assert fixed_env["station"].target(name)["f"] == spec["camera"]["f"]
    assert {"name": name, "exists": True} in c.get("/api/templates/shipped").json()
    assert c.post("/api/templates/shipped/" + name).status_code == 409   # never over one's own


def test_what_was_taught_stays(fixed_env):
    st, admin = fixed_env["station"], {"username": "admin"}
    st._put("target:Griffschild", {"kind": "handle", "f": [1, 2], "a": 0}, admin)
    fixed_env["portal"].create_shipped("Griffschild", admin)
    assert st.target("Griffschild")["f"] == [1, 2]


def test_only_admins_and_only_shipped_names(fixed_env):
    c = login(fixed_env["client"], "op", "operator-pass")
    assert c.get("/api/templates/shipped").status_code == 403
    assert c.post("/api/templates/shipped/Griffschild").status_code == 403
    with pytest.raises(PortalError) as e:
        fixed_env["portal"].create_shipped("../portal", {"username": "admin"})
    assert e.value.status_code == 404


def test_a_dll_that_draws_it_elsewhere_is_not_believed(fixed_env, monkeypatch):
    ctl = fixed_env["ctl"]
    monkeypatch.setattr(ctl.driver, "scale_entity", lambda *a: None)
    with pytest.raises(AgentError) as e:
        ctl.lay_template("x_v1.ezd", layout("Griffschild")["texts"])
    assert e.value.status_code == 422 and "AUFTRAG" in str(e.value.detail)
    assert not os.path.exists(os.path.join(ctl.template_dir, "x_v1.ezd"))


def test_the_frame_s_middle_follows_the_length_of_the_texts(fixed_env):
    portal, st = fixed_env["portal"], fixed_env["station"]
    admin = {"username": "admin"}
    t = portal.create_shipped("Griffschild", admin)
    target = st.target("Griffschild")

    def job(order, material):
        values = {"AUFTRAG": order, "DN": "DN 15", "PN": "PN 100", "D": "D 13,84", "BOHRUNG": "d 8,30", "MAT": material}
        s = fixed_env["ctl"].load_job("1", t["ezd_file"], values, [{"name": n} for n in values])
        fixed_env["ctl"].unload_job()
        return s

    # The place of the layout on the part is the same for all: the frame's middle less that of its box.
    places = []
    for s in (job("V26-0412-002A", "1.4401/1.4404/316/316L"), job("V26-1", "1.4571")):
        box = portal.loaded_box(s, t)
        f = st._frame_place(target, s, t)
        places.append((f[0] - (box[0] + box[2]) / 2, f[1] - (box[1] + box[3]) / 2, box[1]))
    assert places[0][2] < places[1][2] - 3   # the frame is shorter with the shorter texts
    for p in places:
        assert p[:2] == pytest.approx((-25.15, 0.0), abs=0.02)


def test_another_layout_of_that_name_is_refused_or_taken_by_its_size(fixed_env):
    portal, st = fixed_env["portal"], fixed_env["station"]
    target = dict(layout("Griffschild")["camera"], objects={"AUFTRAG": [-2.45, -10.5, 0.75, 10.1]})
    s = {"job": {"slots": [{}]}}

    def t(*boxes):
        return {"name": "Griffschild", "inspection": {"entities": [
            {"index": i, "name": "X%d" % i, "text": False, "box": list(b)} for i, b in enumerate(boxes)]}}

    assert st._frame_place(target, s, t((0, 0, 45.5, 22.3))) == (-25.15, -0.75)   # the original with its logo
    with pytest.raises(PortalError) as e:
        st._frame_place(target, s, t((0, 0, 30, 22.3)))
    assert e.value.status_code == 409 and "another layout" in e.value.message
