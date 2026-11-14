"""Run agent (mock laser) and portal together with sample data, for trying the portal out.

    python scripts/run_demo.py            then open http://127.0.0.1:8700
    users: admin / admin-demo, op / operator-demo

Everything is written to ./demo-data (deleted and rebuilt on each start).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import uvicorn  # noqa: E402

from laserportal.agent.api import create_app as create_agent_app  # noqa: E402
from laserportal.agent.controller import Controller  # noqa: E402
from laserportal.agent.driver_host import ProcessDriver  # noqa: E402
from laserportal.backend.agent_client import AgentClient  # noqa: E402
from laserportal.backend.app import create_app  # noqa: E402
from laserportal.backend.auth import Auth  # noqa: E402
from laserportal.backend.db import Database  # noqa: E402
from laserportal.backend.service import Portal  # noqa: E402
from laserportal.backend.source import LocalSource  # noqa: E402

ROOT = os.path.abspath("demo-data")
KEY = "demo-key"


def main() -> None:
    shutil.rmtree(ROOT, ignore_errors=True)
    tdir = os.path.join(ROOT, "templates")
    os.makedirs(tdir)

    # Like production: the (mock) DLL runs in a child process the agent can kill.
    driver = ProcessDriver("mock", {"mark_seconds": 3, "red_light_seconds": 0.3})
    ctl = Controller(driver, tdir, door_input_bit=0, call_timeout=40)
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
    portal.start_background()

    app = create_app(portal, auth, ["127.0.0.1", "::1"])
    print("\nPortal: http://127.0.0.1:8700   users: admin / admin-demo, op / operator-demo\n")
    uvicorn.run(app, host="127.0.0.1", port=8700, log_level="warning")


if __name__ == "__main__":
    main()  # spawn-safe: the driver child re-imports this module without running main()
