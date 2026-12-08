"""Portal back-end commands.

    python -m laserportal.backend serve        [--config portal.json]
    python -m laserportal.backend create-user  NAME --role admin
    python -m laserportal.backend backup       [--to \\\\server\\share\\laserportal]
"""

from __future__ import annotations

import argparse
import getpass
import logging
import os
import shutil
import sys
import time

from .agent_client import AgentClient
from .auth import ROLES, Auth
from .config import PortalConfig
from .db import Database
from .service import Portal
from .source import make_source


def build(cfg: PortalConfig, agent: AgentClient = None):
    db = Database(cfg.db_path)
    auth = Auth(db, cfg.session_hours)
    agent = agent or AgentClient(cfg.agent_url, cfg.agent_api_key)
    portal = Portal(db, agent, make_source(cfg.source, cfg.source_table, cfg.source_driver, cfg.source_queries,
                                             cfg.source_connect_kwargs, db=db), cfg.template_dir,
                    cfg.field_width_mm, cfg.field_height_mm)
    return db, auth, portal


def build_camera(cfg: PortalConfig, portal: Portal, scene=None):
    """The camera station from the "camera" settings; with source "off" it exists and says so."""
    from .camera import Camera
    from .camera_station import CameraStation

    c = dict(cfg.camera or {})
    cam = Camera(source=c.get("source", "off"), device=c.get("device", 0), width=c.get("width", 1280),
                 height=c.get("height", 720), fps=c.get("fps", 15), rotate=c.get("rotate", 0),
                 mirror=c.get("mirror", False), exposure=c.get("exposure"), scene=scene)
    return CameraStation(portal, cam, settle_s=float(c.get("settle_ms", 600)) / 1000.0,
                         tol_mm=float(c.get("tolerance_mm", 0.15)), tol_deg=float(c.get("tolerance_deg", 0.2)),
                         focus_tol_mm=float(c.get("focus_tolerance_mm", 0.5)))


def cmd_serve(cfg: PortalConfig) -> None:
    import uvicorn

    from .app import create_app

    if not cfg.agent_api_key:
        sys.exit("LP_AGENT_API_KEY (agent_api_key) must be set")
    _db, auth, portal = build(cfg)
    portal.start_background()
    app = create_app(portal, auth, cfg.station_hosts, secure_cookie=bool(cfg.ssl_certfile),
                     camera=build_camera(cfg, portal))
    uvicorn.run(app, host=cfg.host, port=cfg.port, ssl_certfile=cfg.ssl_certfile, ssl_keyfile=cfg.ssl_keyfile)


def cmd_create_user(cfg: PortalConfig, args) -> None:
    _db, auth, _p = build(cfg)
    password = args.password or getpass.getpass("Password for %s: " % args.username)
    auth.create_user(args.username, password, args.role, args.language)
    print("created %s (%s)" % (args.username, args.role))


def cmd_backup(cfg: PortalConfig, args) -> None:
    """Nightly copy of the SQLite file and the template folder (spec section 9)."""
    target_root = args.to or cfg.backup_dir
    if not target_root:
        sys.exit("give --to or set backup_dir")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = os.path.join(target_root, stamp)
    os.makedirs(target)
    db = Database(cfg.db_path)
    db.backup_to(os.path.join(target, os.path.basename(cfg.db_path)))
    shutil.copytree(cfg.template_dir, os.path.join(target, "templates"))
    print("backup written to %s" % target)


def main() -> None:
    parser = argparse.ArgumentParser(description="SickShitServer back-end")
    parser.add_argument("--config", help="JSON settings file")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve")
    p = sub.add_parser("create-user")
    p.add_argument("username")
    p.add_argument("--role", choices=ROLES, required=True)
    p.add_argument("--language", choices=("de", "en"), default="de")
    p.add_argument("--password", help="omit to be prompted")
    p = sub.add_parser("backup")
    p.add_argument("--to")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    cfg = PortalConfig.load(args.config)
    if args.cmd == "serve":
        cmd_serve(cfg)
    elif args.cmd == "create-user":
        cmd_create_user(cfg, args)
    elif args.cmd == "backup":
        cmd_backup(cfg, args)


if __name__ == "__main__":
    main()
