"""Agent configuration, from environment variables (prefix LP_AGENT_) or a JSON file.

Example JSON (pass with --config):
    {"driver": "ezcad", "ezcad_dir": "C:/Program Files (x86)/SIC Laser PC",
     "template_dir": "D:/sickshitserver/templates", "api_key": "...", "door_input_bit": 3}
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, fields
from typing import List, Optional


@dataclass
class AgentConfig:
    driver: str = "mock"                     # mock | ezcad
    ezcad_dir: str = ""                      # SIC Laser PC installation folder
    dll_name: str = "MarkEzd.dll"
    owner_window: str = "desktop"            # desktop | none: owner HWND passed to lmc1_Initial
    calling_convention: str = "cdecl"        # cdecl | stdcall, per smoke_test.py --check-header
    string_encoding: str = "unicode"         # unicode | ansi, per smoke_test.py --check-header
    template_dir: str = "data/templates"     # shared with the back-end
    host: str = "127.0.0.1"                  # spec section 5: 127.0.0.1 only
    port: int = 8701
    api_key: str = ""                        # required; the back-end sends it as X-API-Key
    # Input bit that shows the door, found by the smoke test (section 4). None = unknown.
    door_input_bit: Optional[int] = None
    door_open_level: int = 1
    # Input bit of a start button / foot switch, if one is wired. None = no start button.
    start_input_bit: Optional[int] = None
    start_active_level: int = 1
    # Output bit that closes the motorized door, and how long it is switched on (0 = left on).
    door_close_output_bit: Optional[int] = None
    door_close_pulse_ms: int = 500
    # Image names of SIC Laser PC. TODO: confirm the real .exe name on site.
    board_owner_processes: List[str] = field(default_factory=lambda: ["SIC Laser PC.exe", "EzCad2.exe", "EzCad.exe"])
    auto_connect: bool = True
    call_timeout: float = 30.0               # a DLL call longer than this counts as a hang
    mark_timeout: float = 600.0              # longest single mark
    # Run the DLL in a child process that is killed when it hangs (risk table, section 11).
    isolate_driver: bool = True
    # Pen settings (power, speed, ...) may be changed for a run at the station. Only after the smoke
    # test's pen step said "the pen signatures are right" on this laser.
    pen_adjust: bool = False
    # Refuse to mark while the DLL reports the laser source not ready (lmc1_IsLaserReady). Only after
    # the smoke test's extras step showed the flag right on this laser.
    require_laser_ready: bool = False
    log_dir: str = "data/logs"
    mock_mark_seconds: float = 2.0

    @classmethod
    def load(cls, path: Optional[str] = None) -> "AgentConfig":
        cfg = cls()
        if path:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in data.items():
                if k.startswith("_"):  # comments
                    continue
                if not hasattr(cfg, k):
                    raise ValueError("unknown agent setting %r" % k)
                setattr(cfg, k, v)
        for f_ in fields(cls):
            env = os.environ.get("LP_AGENT_" + f_.name.upper())
            if env is None:
                continue
            current = getattr(cfg, f_.name)
            if isinstance(current, bool):
                value = env.lower() in ("1", "true", "yes")
            elif isinstance(current, int) or f_.name in ("door_input_bit", "start_input_bit", "door_close_output_bit"):
                value = int(env) if env != "" else None
            elif isinstance(current, float):
                value = float(env)
            elif isinstance(current, list):
                value = [x.strip() for x in env.split(",") if x.strip()]
            else:
                value = env
            setattr(cfg, f_.name, value)
        if not cfg.api_key:
            raise ValueError("LP_AGENT_API_KEY (api_key) must be set")
        return cfg
