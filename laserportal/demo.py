"""Demo: agent with a simulated laser and the portal with sample orders, in one process.

    sickshitserver.exe demo        or        python scripts/run_demo.py
    then open http://127.0.0.1:8700 - users: admin / admin-demo, op / operator-demo
"""

from __future__ import annotations

import json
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


def main(root: str = "demo-data", open_browser: bool = False) -> None:
    ROOT = os.path.abspath(root)
    shutil.rmtree(ROOT, ignore_errors=True)
    tdir = os.path.join(ROOT, "templates")
    os.makedirs(tdir)

    # Like production: the (mock) DLL runs in a child process the agent can kill.
    driver = ProcessDriver("mock", {"mark_seconds": 3, "red_light_seconds": 0.3, "door_output_bit": 1, "door_bit": 0})
    ctl = Controller(driver, tdir, door_input_bit=0, door_close_output_bit=1, door_close_pulse_ms=400, call_timeout=40)
    threading.Thread(target=uvicorn.run, args=(create_agent_app(ctl, KEY),),
                     kwargs={"host": "127.0.0.1", "port": 8701, "log_level": "warning"}, daemon=True).start()
    time.sleep(1)
    ctl.connect()

    db = Database(os.path.join(ROOT, "portal.sqlite"))
    auth = Auth(db, 12)
    auth.create_user("admin", "admin-demo", "admin", "de")
    auth.create_user("op", "operator-demo", "operator", "de")
    source = LocalSource(db)  # orders kept in the portal; swap for the company database later
    portal = Portal(db, AgentClient("http://127.0.0.1:8701", KEY), source, tdir,
                    field_width_mm=120, field_height_mm=80)

    # Sample orders, as they would be entered on the Orders screen or imported from CSV.
    for order, n, part in (("V26-0412", 6, "TAG"), ("V26-0415", 3, "BLENDE")):
        for i in range(1, n + 1):
            source.upsert(order, "%d0" % i, part, {
                "tag": "FT-%s%02d" % (order[-3:], i), "dn": str(25 * (i + 1)), "pn": "40",
                "serial": "SN%s%02d" % (order[-3:], i), "material": "1.4571"}, "demo")

    # Mock .ezd files: the mock driver reads their text objects from JSON.
    admin = {"username": "admin"}
    tag = portal.upload_template("tag_schild", json.dumps({"objects": [
        {"name": "TAG", "text": "FT-000"}, {"name": "RATING", "text": "DN50 PN40"}]}).encode(), admin)
    portal.update_fields(tag["id"], [
        {"object_name": "TAG", "source_column": "tag", "max_length": 16},
        {"object_name": "RATING", "source_column": "=DN{dn} PN{pn} {material}", "max_length": 24},
    ])
    portal.update_layout(tag["id"], {"plate_width_mm": 50, "plate_height_mm": 20, "gap_mm": 5})
    portal.activate_template(tag["id"])
    portal.assign_part_type("TAG", "tag_schild")

    blende = portal.upload_template("blende_typenschild", json.dumps({"objects": [
        {"name": "SERIAL", "text": "SN000"}, {"name": "TAG", "text": "FE-000"}, {"name": "DN", "text": "DN50"}]}).encode(),
        admin)
    portal.update_fields(blende["id"], [
        {"object_name": "SERIAL", "source_column": "serial", "max_length": 12},
        {"object_name": "TAG", "source_column": "tag", "max_length": 16},
        {"object_name": "DN", "source_column": "=DN{dn} / {week}-{yy}", "max_length": 16, "required": 0},
    ])
    portal.activate_template(blende["id"])
    portal.assign_part_type("BLENDE", "blende_typenschild")
    portal.plan_add([r.ref for r in source.search("", limit=1000)], admin)  # into the Warteschlange
    portal.start_background()

    from .launcher import serve

    app = create_app(portal, auth, ["127.0.0.1", "::1"])
    print("\nPortal: http://127.0.0.1:8700   users: admin / admin-demo, op / operator-demo\n")
    restart = serve(app, "127.0.0.1", 8700, "http://127.0.0.1:8700", log_level="warning", open_browser=open_browser)
    driver.close()  # the mock DLL's child process ends with the demo
    return restart


if __name__ == "__main__":
    main()
