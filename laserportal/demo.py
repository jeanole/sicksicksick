"""Demo: agent with a simulated laser and the portal with sample orders, in one process.

    sickshitserver.exe demo        or        python scripts/run_demo.py
    then open http://127.0.0.1:8700 - users: admin / admin-demo, op / operator-demo
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time

import uvicorn

from .agent.api import create_app as create_agent_app
from .agent.controller import Controller
from .agent.driver_host import ProcessDriver
from .backend.agent_client import AgentClient
from .backend.app import create_app
from .backend.auth import Auth
from .backend.db import Database
from .backend.service import Portal
from .backend.source import LocalSource

KEY = "demo-key"
AGENT_PORT = 8701
MARKER = ".sickshitserver-demo"


def main(root: str = "demo-data", open_browser: bool = False) -> None:
    ROOT = os.path.abspath(root)
    marker = os.path.join(ROOT, MARKER)
    if os.path.isdir(ROOT) and not os.path.isfile(marker) and os.listdir(ROOT):
        # Rebuilt on every start: never delete a folder the demo did not make. Not even one that only
        # holds portal.sqlite, templates and logs: that is exactly what the real data folder holds.
        raise SystemExit("%s is not a demo folder (no %s in it): choose another --dir" % (ROOT, MARKER))
    shutil.rmtree(ROOT, ignore_errors=True)
    tdir = os.path.join(ROOT, "templates")
    os.makedirs(tdir, exist_ok=True)
    with open(marker, "w", encoding="utf-8") as f:
        f.write("Made by the SickShitServer demo; deleted and rebuilt on each start.\n")
    # A log as on the laser PC, for the Logs page.
    from .launcher import quiet_http_client_logs, rotating_log

    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s",
                        handlers=[logging.StreamHandler(), rotating_log(os.path.join(ROOT, "logs", "portal.log"))])
    quiet_http_client_logs()

    # Like production: the (mock) DLL runs in a child process the agent can kill.
    driver = ProcessDriver("mock", {"mark_seconds": 3, "red_light_seconds": 0.1, "door_output_bit": 1, "door_bit": 0})
    ctl = Controller(driver, tdir, door_input_bit=0, door_close_output_bit=1, door_close_pulse_ms=400, call_timeout=40,
                     pen_adjust=True)
    agent_server = uvicorn.Server(uvicorn.Config(create_agent_app(ctl, KEY), host="127.0.0.1", port=AGENT_PORT,
                                                 log_level="warning"))
    agent_thread = threading.Thread(target=agent_server.run, name="demo-agent", daemon=True)
    agent_thread.start()
    while not agent_server.started and agent_thread.is_alive():
        time.sleep(0.05)
    if not agent_server.started:
        # Otherwise the demo portal would talk to whatever holds the port (e.g. the real program).
        ctl.shutdown()
        driver.close()
        raise SystemExit("port %d is in use (is SickShitServer running?): end it before the demo" % AGENT_PORT)
    try:
        return _run(ROOT, tdir, ctl, driver, open_browser)
    finally:
        agent_server.should_exit = True
        agent_thread.join(10)
        driver.close()  # the mock DLL's child process ends with the demo


def _demo_dxf(path):
    """A small drawing for trying the DXF import: a frame with a circle, and a text (which the
    portal warns about)."""
    try:
        import ezdxf
    except ImportError:
        return
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 4  # mm
    m = doc.modelspace()
    m.add_lwpolyline([(0, 0), (24, 0), (24, 12), (0, 12)], close=True)
    m.add_circle((6, 6), 4)
    m.add_line((12, 2), (22, 10))
    m.add_text("CE", dxfattribs={"height": 4}).set_placement((14, 2))
    doc.saveas(path)


def _demo_camera(portal, ctl, tdir):
    """A drawn camera picture that follows the simulated laser: a plate lies somewhere in the field
    (a new place for every job loaded), the red light draws the layout's frame where the alignment
    puts it, a mark stays on the plate. None when OpenCV is not installed: the demo runs without."""
    from .backend.camera import Camera, opencv_problem

    if opencv_problem():
        return None
    from .backend.camera_scene import Scene, frame_corners, shown_align
    from .backend.camera_station import CameraStation
    from .common.target import burn_target

    boxes = {}  # template file -> its objects' names and boxes, from the mock .ezd (JSON)

    def frame_of(template, filled):
        """The box round the layout; FILLED: the texts' sizes with the job's values."""
        if template not in boxes:
            try:
                with open(os.path.join(tdir, template), "r", encoding="utf-8") as f:
                    boxes[template] = [(o.get("name"), o["box"]) for o in json.load(f).get("objects", []) if o.get("box")]
            except (OSError, ValueError, KeyError):
                boxes[template] = []
        bs = [filled.get(n) or b for n, b in boxes[template]] or [[-15.0, -5.0, 15.0, 5.0]]
        return [pick(b[i] for b in bs) for i, pick in enumerate((min, min, max, max))]

    plates = {}  # job id -> plate size of its template

    def plate_of(job_id):
        if job_id not in plates:
            try:
                t = (portal.get_batch(int(job_id[1:])) if job_id.startswith("B") else portal.get_job(int(job_id)))["template"]
                with portal.db.connect() as conn:
                    t = portal._template(conn, t["id"])
                plates[job_id] = (t["plate_width_mm"], t["plate_height_mm"]) if t.get("plate_width_mm") else None
            except Exception:  # noqa: BLE001 - a picture without a plate, never a camera that fails
                plates[job_id] = None
        return plates[job_id]

    def state():
        st = ctl.status()
        job = st.get("job")
        lit = (st.get("preview") or {}).get("box") if st["state"] == "Preview" else None   # the red light of a box
        if not job:
            return {"job": None, "red": bool(lit), "frames": [frame_corners(lit, {})] if lit else []}
        box = frame_of(job["template"], job.get("boxes") or {})
        return {"job": job["job_id"], "red": st["state"] == "Preview", "marking": st["state"] == "Marking" and bool(st.get("current_attempt")),   # a test burn marks no job
                "frames": [frame_corners(lit, {})] if lit else
                [frame_corners(box, shown_align(st), (sl["dx"], sl["dy"])) for sl in job["slots"]],
                "plate": plate_of(job["job_id"]) if len(job["slots"]) == 1 else None}

    # The camera's calibration target, as the laser burnt it (the driver runs in its own process).
    burns = []
    burn = ctl.test_burn

    def test_burn(kind, params=None):
        out = burn(kind, params)
        if kind == "target" and out.get("result") == "done":
            t = burn_target(params["width"], params["height"])
            burns.append(("crosses", t["points"], t["arm"]))
        return out
    ctl.test_burn = test_burn

    scene = Scene(state, field=(portal.field_width_mm, portal.field_height_mm), mount="housing", burns=lambda: burns)
    scene.height_mm = 1.5   # the column stands a little low: the focus check has something to say
    return CameraStation(portal, Camera(source="mock", fps=12, scene=scene), settle_s=0.5, mount="housing",
                         picture_dir=os.path.join(os.path.dirname(os.path.abspath(tdir)), "logs", "camera"))


def _run(ROOT, tdir, ctl, driver, open_browser):
    ctl.connect()

    db = Database(os.path.join(ROOT, "portal.sqlite"))
    auth = Auth(db, 12)
    auth.create_user("admin", "admin-demo", "admin", "de")
    auth.create_user("op", "operator-demo", "operator", "de")
    source = LocalSource(db)  # orders kept in the portal; swap for the company database later
    portal = Portal(db, AgentClient("http://127.0.0.1:%d" % AGENT_PORT, KEY), source, tdir,
                    field_width_mm=120, field_height_mm=80)

    # Sample orders, as they would be entered on the Orders screen or imported from CSV.
    for order, n, part in (("V26-0412", 6, "TAG"), ("V26-0415", 3, "BLENDE")):
        for i in range(1, n + 1):
            source.upsert(order, "%d0" % i, part, {
                "tag": "FT-%s%02d" % (order[-3:], i), "dn": str(25 * (i + 1)), "pn": "40",
                "serial": "SN%s%02d" % (order[-3:], i), "material": "1.4571"}, "demo")

    # Mock .ezd files: the mock driver reads their text objects from JSON ("box": size in the
    # lens field, as lmc1_GetEntSize gives it; "pen": the pen).
    admin = {"username": "admin"}
    tag = portal.upload_template("tag_schild", json.dumps({"objects": [
        {"name": "TAG", "text": "FT-000", "box": [-20, 1, 20, 7], "pen": 1},
        {"name": "RATING", "text": "DN50 PN40", "box": [-20, -7, 20, -2], "pen": 2}],
        "pens": {"1": {"power": 80.0, "speed": 800.0, "freq": 30000, "name": "Edelstahl tief"},
                 "2": {"power": 60.0, "speed": 1200.0, "freq": 40000, "name": "Edelstahl"}}}).encode(), admin)
    portal.update_fields(tag["id"], [
        {"object_name": "TAG", "source_column": "tag", "max_length": 16},
        {"object_name": "RATING", "source_column": "=DN{dn} PN{pn} {material}", "max_length": 24},
    ])
    portal.update_layout(tag["id"], {"plate_width_mm": 50, "plate_height_mm": 20, "gap_mm": 5})
    portal.activate_template(tag["id"])
    # The station may change these for a run (Laser button next to Ausrichten), within these ranges.
    portal.save_pen_limits(tag["id"], {"1": {"power": [60, 95], "speed": [500, 1500], "loops": [1, 3]},
                                       "2": {"power": [40, 80]}}, admin)
    portal.assign_part_type("TAG", "tag_schild")

    # One text object without a name (as often in files from SIC Laser PC): the upload names it T1.
    blende = portal.upload_template("blende_typenschild", json.dumps({"objects": [
        {"name": "SERIAL", "text": "SN000", "box": [-25, 8, 5, 14], "pen": 1},
        {"name": "TAG", "text": "FE-000", "box": [-25, 0, 5, 6], "pen": 1},
        {"name": "DN", "text": "DN50", "box": [-25, -8, 0, -2], "pen": 1},
        {"name": "", "text": "Made in Germany", "box": [-25, -14, 10, -10], "pen": 1},
        {"name": "", "kind": "curve", "box": [10, -8, 28, 14], "pen": 3}],
        "pens": {"1": {"power": 70.0, "speed": 1000.0, "freq": 30000, "name": "Edelstahl"},
                 "3": {"power": 35.0, "speed": 2000.0, "freq": 60000, "name": "Logo", "disabled": True}}}).encode(),
        admin)
    portal.update_fields(blende["id"], [
        {"object_name": "T1", "source_column": "=Made in Germany", "variable": False},
        {"object_name": "SERIAL", "source_column": "serial", "max_length": 12},
        {"object_name": "TAG", "source_column": "tag", "max_length": 16},
        {"object_name": "DN", "source_column": "=DN{dn} / {week}-{yy}", "max_length": 16, "required": 0},
    ])
    portal.update_layout(blende["id"], {"plate_width_mm": 60, "plate_height_mm": 32})
    portal.activate_template(blende["id"])
    _demo_dxf(os.path.join(ROOT, "demo_logo.dxf"))
    portal.assign_part_type("BLENDE", "blende_typenschild")
    portal.plan_add([r.ref for r in source.search("", limit=1000)], admin)  # into the Warteschlange
    portal.start_background()

    from .launcher import serve

    app = create_app(portal, auth, ["127.0.0.1", "::1"], camera=_demo_camera(portal, ctl, tdir))
    print("\nPortal: http://127.0.0.1:8700   users: admin / admin-demo, op / operator-demo")
    print("A DXF to try Vorlagen -> Aus DXF with: %s\n" % os.path.join(ROOT, "demo_logo.dxf"))
    try:
        return serve(app, "127.0.0.1", 8700, "http://127.0.0.1:8700", log_level="warning", open_browser=open_browser)
    finally:
        portal.stop_background()


if __name__ == "__main__":
    main()
