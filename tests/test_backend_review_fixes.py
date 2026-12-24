"""Back-end findings of the stability review (2026-12-11): each test is one fixed defect."""

import io
import json
import os
import threading
import time
import zipfile

import pytest

from laserportal.backend import app as app_module
from laserportal.backend import service
from laserportal.backend.__main__ import prune_backups
from laserportal.backend.agent_client import AgentClient, AgentRefused

from test_local_and_batches import add_order, env, login, make_template, wait_job  # noqa: F401 - env is a fixture


def test_agent_client_does_not_take_the_system_proxy():
    # The agent is on 127.0.0.1: a proxy from the environment or the Windows settings must not get its calls.
    assert AgentClient("http://127.0.0.1:1", "k").http.trust_env is False


def test_file_hash_is_kept_until_the_file_changes(tmp_path):
    p = tmp_path / "a.ezd"
    p.write_bytes(b"one")
    h1 = service.file_hash(str(p))
    assert service.file_hash(str(p)) == h1 and service._hash_cache[str(p)][2] == h1
    p.write_bytes(b"other content")
    assert service.file_hash(str(p)) != h1


def _template_and_order(c, n=3):
    make_template(c)
    assert c.put("/api/part-types/TAG", json={"template_name": "tag_plate"}).status_code == 200
    add_order(c, n=n)


def _first_job(c, ref="V26-9/10"):
    r = c.post("/api/jobs/from-source", json={"ref": ref})
    assert r.status_code == 200, r.text
    return r.json()


def test_agent_error_after_it_took_the_mark_is_not_logged_as_not_fired(env, monkeypatch):  # noqa: F811
    c = login(env["c"])
    _template_and_order(c)
    job = _first_job(c)
    assert c.post("/api/jobs/%d/load" % job["id"]).status_code == 200
    real = env["portal"].agent.mark

    def mark_then_500(attempt_id, *a, **kw):
        real(attempt_id, *a, **kw)  # the agent has the attempt and fires
        raise AgentRefused(500, {"error": "Internal Server Error"})

    monkeypatch.setattr(env["portal"].agent, "mark", mark_then_500)
    r = c.post("/api/jobs/%d/mark" % job["id"], json={})
    assert r.status_code == 503, r.text
    j = wait_job(c, job["id"], "Marked")  # the real result is taken, not "not fired"
    assert [a["result"] for a in j["attempts"]] == ["marked"]


def test_agent_error_before_it_took_the_mark_is_still_not_fired(env, monkeypatch):  # noqa: F811
    c = login(env["c"])
    _template_and_order(c)
    job = _first_job(c)
    assert c.post("/api/jobs/%d/load" % job["id"]).status_code == 200

    def refuse(attempt_id, *a, **kw):
        raise AgentRefused(502, {"error": "laser driver error"})

    monkeypatch.setattr(env["portal"].agent, "mark", refuse)
    r = c.post("/api/jobs/%d/mark" % job["id"], json={})
    assert r.status_code == 409, r.text
    j = c.get("/api/jobs/%d" % job["id"]).json()
    assert j["status"] == "Open" and [a["result"] for a in j["attempts"]] == ["failed"]
    assert "not fired" in j["attempts"][0]["note"]


def test_package_with_bad_values_leaves_no_version_behind(env):  # noqa: F811
    c = login(env["c"])
    t = make_template(c)
    pkg = c.get("/api/templates/%d/export" % t["id"]).content
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(pkg)) as zin, zipfile.ZipFile(buf, "w") as zout:
        meta = json.loads(zin.read("template.json").decode("utf-8"))
        meta["layout"] = dict(meta.get("layout") or {}, plate_width_mm=-5)
        zout.writestr("template.json", json.dumps(meta))
        zout.writestr("template.ezd", zin.read("template.ezd"))
    files_before = sorted(os.listdir(env["portal"].template_dir))
    for _ in range(2):  # a second try makes no second version either
        r = c.post("/api/templates", files={"file": ("x.zip", buf.getvalue())})
        assert r.status_code == 422, r.text
    ts = c.get("/api/templates").json()["templates"]
    assert [(x["name"], x["version"]) for x in ts] == [("tag_plate", 1)]
    assert sorted(os.listdir(env["portal"].template_dir)) == files_before
    # The good package still imports, as version 2.
    out = c.post("/api/templates", files={"file": ("x.zip", pkg)}).json()
    assert out["version"] == 2


def test_next_position_is_one_the_queue_shows(env):  # noqa: F811
    c = login(env["c"])
    _template_and_order(c, n=4)
    # 20 had a job that was cancelled: still to mark. 30 is set aside: not next.
    j20 = _first_job(c, "V26-9/20")
    assert c.post("/api/jobs/%d/cancel" % j20["id"]).status_code == 200
    assert c.post("/api/source/items/open?ref=V26-9/30&open=false").status_code == 200
    j10 = _first_job(c, "V26-9/10")
    assert j10["next_ref"] == "V26-9/20"
    j20 = _first_job(c, "V26-9/20")
    assert j20["next_ref"] == "V26-9/40"  # past the one set aside
    # Taken out of the queue by hand: not next either.
    assert c.post("/api/plan/remove", json={"refs": ["V26-9/40"]}).status_code == 200
    assert c.get("/api/jobs/%d" % j20["id"]).json()["next_ref"] is None


def test_csv_import_that_ends_half_way_leaves_its_positions_in_the_queue(env, monkeypatch):  # noqa: F811
    c = login(env["c"])
    make_template(c)
    portal = env["portal"]
    monkeypatch.setattr(service, "IMPORT_CHUNK_S", -1.0)  # a part after every line
    monkeypatch.setattr(service, "IMPORT_GAP_S", 0.0)
    real, seen = portal._save_item, []

    def save(conn, order_no, position, *a, **kw):
        seen.append(position)
        if len(seen) == 3:
            raise RuntimeError("database is locked")
        return real(conn, order_no, position, *a, **kw)

    monkeypatch.setattr(portal, "_save_item", save)
    data = b"order_no;position;part_type;tag;dn;pn\nC1;10;TAG;A;50;16\nC1;20;TAG;B;50;16\nC1;30;TAG;C;50;16\n"
    with pytest.raises(RuntimeError):
        portal.source_import(data, {"username": "admin"})
    stored = sorted(i["ref"] for i in c.get("/api/source/items").json())
    queued = sorted(i["ref"] for g in c.get("/api/plan").json()["groups"] for r in g["runs"] for i in r["items"])
    assert stored and queued == stored  # what was written is in the queue


def test_orders_list_says_when_it_is_cut(env, monkeypatch):  # noqa: F811
    c = login(env["c"])
    make_template(c)
    add_order(c, n=3)
    r = c.get("/api/source/items")
    assert len(r.json()) == 3 and "X-More-Rows" not in r.headers
    monkeypatch.setattr(app_module, "ORDER_ROWS", 2)
    r = c.get("/api/source/items")
    assert len(r.json()) == 2 and r.headers["X-More-Rows"] == "1"


def test_old_backups_are_removed_and_other_folders_left(tmp_path):
    for name in ("20261201-020000", "20261202-020000", "20261203-020000", "20261204-020000", "notes", "2026"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "f.txt").write_text("x")
    assert prune_backups(str(tmp_path), 0) == []  # 0: keep all
    removed = prune_backups(str(tmp_path), 2)
    assert [os.path.basename(p) for p in removed] == ["20261201-020000", "20261202-020000"]
    assert sorted(os.listdir(str(tmp_path))) == ["2026", "20261203-020000", "20261204-020000", "notes"]


def test_camera_whose_driver_hangs_is_opened_again(monkeypatch):
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    import laserportal.backend.camera as C

    monkeypatch.setattr(C, "STALL_S", 0.3)
    release = threading.Event()
    made = []

    class Source:
        def __init__(self, hang):
            self.hang, self.closed = hang, False

        def open(self):
            pass

        def read(self):
            if self.hang:
                release.wait(20)  # the driver does not come back
                raise C.CameraError("gone")
            time.sleep(0.01)
            return np.full((48, 64, 3), 7, np.uint8)

        def close(self):
            self.closed = True

    def make():
        made.append(Source(hang=not made))
        return made[-1]

    cam = C.Camera(source="usb", make_source=make)
    try:
        with pytest.raises(C.CameraError):
            cam.frame(timeout=0.2)  # the first thread hangs in read
        time.sleep(0.4)
        _seq, f = cam.frame(timeout=3)  # given up for hung: a new one has the camera
        assert f.shape == (48, 64, 3) and len(made) == 2
        release.set()  # the old call returns after all: its thread ends and changes nothing
        time.sleep(0.2)
        assert cam.frame(timeout=3)[1].shape == (48, 64, 3) and cam.status()["error"] is None
    finally:
        release.set()
        cam.close()
