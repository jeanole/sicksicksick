"""Back-end configuration, from environment variables (prefix LP_) or a JSON file."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, fields
from typing import Dict, List, Optional


@dataclass
class PortalConfig:
    db_path: str = "data/portal.sqlite"
    template_dir: str = "data/templates"      # shared with the agent
    agent_url: str = "http://127.0.0.1:8701"
    agent_api_key: str = ""
    # Spec section 8: only the browser on the laser PC itself may fire the laser.
    # It must open the portal as http(s)://127.0.0.1:<port>, not via the LAN address.
    station_hosts: List[str] = field(default_factory=lambda: ["127.0.0.1", "::1"])
    # Source of the values to mark (open question 1 in section 2):
    #   "local" (orders kept in the portal, entered or imported on the Orders screen; default)
    #   "sql:<connection string>" with source_driver + source_queries (company database, read-only)
    #   "sqlite:<path>" (read-only SQLite file) | "none" (manual entry only)
    source: str = "local"
    source_table: str = "marking_queue"
    source_driver: str = ""                   # DB-API module, e.g. "pyodbc"
    source_queries: Dict[str, str] = field(default_factory=dict)   # search, get, order
    source_connect_kwargs: Dict = field(default_factory=dict)      # e.g. {"readonly": true, "timeout": 5}
    host: str = "0.0.0.0"                     # company LAN; office PCs read queue and history
    port: int = 80                            # 80: addresses without a port number
    mdns_name: str = ""                       # e.g. "sickshitserver": announced as sickshitserver.local
    ssl_certfile: Optional[str] = None        # internal certificate, if office logins are used
    ssl_keyfile: Optional[str] = None
    session_hours: float = 12.0
    # Marking field of the lens in mm: limits how many plates fit in one run. TODO: confirm
    # the XLbox lens on site (SIC Laser PC: lens/field settings).
    field_width_mm: float = 100.0
    field_height_mm: float = 100.0
    backup_dir: str = ""                      # network share for the nightly copy
    backup_keep: int = 30                     # nightly copies kept there (the oldest go); 0 = all
    # Camera in the laser compartment (backend/camera.py): {"source": "off" | "usb" | "mock", "device": 0,
    # "mount": "housing" | "head", "keep_pictures": "failures" | "all" | "off",
    # "photo_after_mark", "width", "height", "fps", "rotate", "mirror", "settle_ms", "tolerance_mm",
    # "tolerance_deg", "focus_tolerance_mm"}.
    camera: Dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: Optional[str] = None) -> "PortalConfig":
        cfg = cls()
        if path:
            with open(path, "r", encoding="utf-8") as f:
                for k, v in json.load(f).items():
                    if k.startswith("_"):  # comments
                        continue
                    if not hasattr(cfg, k):
                        raise ValueError("unknown portal setting %r" % k)
                    setattr(cfg, k, v)
        for f_ in fields(cls):
            env = os.environ.get("LP_" + f_.name.upper())
            if env is None:
                continue
            current = getattr(cfg, f_.name)
            if isinstance(current, dict):
                setattr(cfg, f_.name, json.loads(env))
            elif isinstance(current, list):
                setattr(cfg, f_.name, [x.strip() for x in env.split(",") if x.strip()])
            elif isinstance(current, int) and not isinstance(current, bool):
                setattr(cfg, f_.name, int(env))
            elif isinstance(current, float):
                setattr(cfg, f_.name, float(env))
            else:
                setattr(cfg, f_.name, env or None if current is None else env)
        return cfg
