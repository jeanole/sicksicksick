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
import re
import shutil
import sys
import time
from typing import Optional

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


def build_camera(cfg: PortalConfig, portal: Portal, scene=None, picture_dir: Optional[str] = None):
    """The camera station from the "camera" settings; with source "off" it exists and says so.
    PICTURE_DIR: where the pictures of failed camera actions are kept (default: logs/camera next to
    the templates folder, i.e. in the data folder)."""
    from .camera import Camera
    from .camera_station import CameraStation

    c = dict(cfg.camera or {})
    cam = Camera(source=c.get("source", "off"), device=c.get("device", 0), width=c.get("width", 3264),
                 height=c.get("height", 2448), fps=c.get("fps", 15), rotate=c.get("rotate", 0),
                 mirror=c.get("mirror", False), exposure=c.get("exposure"), scene=scene,
                 fmt=c.get("format", "MJPG"))
    return CameraStation(portal, cam, settle_s=float(c.get("settle_ms", 600)) / 1000.0,
                         tol_mm=float(c.get("tolerance_mm", 0.15)), tol_deg=float(c.get("tolerance_deg", 0.2)),
                         focus_tol_mm=float(c.get("focus_tolerance_mm", 0.5)), mount=c.get("mount", "housing"),
                         picture_dir=picture_dir or os.path.join(os.path.dirname(os.path.abspath(cfg.template_dir)), "logs",
                                                                 "camera"),
                         keep_pictures=c.get("keep_pictures", "failures"),
                         photo_after_mark=bool(c.get("photo_after_mark", True)), focus=c.get("autofocus", "calibration"))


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
    new = copy_photos(os.path.join(os.path.dirname(os.path.abspath(cfg.template_dir)), "photos"),
                      os.path.join(target_root, "photos"))
    if new:
        print("photos copied: %d" % new)
    for old in prune_backups(target_root, cfg.backup_keep):
        print("old backup removed: %s" % old)


def copy_photos(source: str, target: str) -> int:
    """The photos of the markings not yet on the share; returns how many. One folder for all nights:
    a photo never changes, and a copy of all of them every night would fill the share. One that cannot
    be copied is tried again the next night: it must not stop the backup's other steps."""
    n, failed = 0, []
    try:
        if not os.path.isdir(source):
            return 0
        os.makedirs(target, exist_ok=True)
        have = set(os.listdir(target))
        names = sorted(x for x in os.listdir(source) if x.endswith(".jpg") and x not in have)
    except OSError as e:
        print("photos not copied: %s" % e, file=sys.stderr)
        return 0
    for name in names:
        part = os.path.join(target, name + ".part")
        try:
            shutil.copy2(os.path.join(source, name), part)
            os.replace(part, os.path.join(target, name))
            n += 1
        except OSError as e:
            failed.append("%s (%s)" % (name, e))
    if failed:
        print("photos not copied: %d, the first: %s" % (len(failed), failed[0]), file=sys.stderr)
    return n


def prune_backups(target_root: str, keep: int) -> list:
    """Remove all but the newest KEEP backups in TARGET_ROOT; returns the removed folders. Only
    folders this command made (named by date and time) are touched; 0 or less keeps all. Without
    this the share fills up, each copy holding the whole database and every template version."""
    try:
        keep = int(keep)
    except (TypeError, ValueError):
        keep = 0
    if keep <= 0:
        return []
    try:
        names = sorted(n for n in os.listdir(target_root)
                       if re.fullmatch(r"\d{8}-\d{6}", n) and os.path.isdir(os.path.join(target_root, n)))
    except OSError:
        return []
    removed = []
    for name in names[:-keep]:
        path = os.path.join(target_root, name)
        try:
            shutil.rmtree(path)
            removed.append(path)
        except OSError as e:  # a file held open on the share: tried again the next night
            print("old backup %s not removed: %s" % (path, e))
    return removed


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
