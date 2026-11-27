"""One configuration file for the laser PC: sickshitserver.json next to sickshitserver.exe.

Everything that is not known yet about the machine is a setting here, with a comment that
says where its value comes from (mostly the milestone 1 smoke test, docs/milestone1-record.md).
`sickshitserver.exe check` lists the settings that are still unconfirmed.

Keys starting with "_" are comments and are ignored.
"""

from __future__ import annotations

import copy
import json
import os
import re
import secrets
from typing import Dict, List, Tuple

from .agent.config import AgentConfig
from .backend.config import PortalConfig

# Each entry: value, and a comment shown in the generated file.
DEFAULTS: Dict = {
    "_readme": "SickShitServer settings (laser marking portal). Edit with Notepad, then run 'sickshitserver.exe check'. "
               "Values marked UNCLEAR are not known yet: confirm them on site (docs/milestone1-record.md).",
    "data_dir": "data",
    "_data_dir": "Folder for the database, templates, logs. Relative paths are next to sickshitserver.exe.",
    "laser": {
        "driver": "ezcad",
        "_driver": "ezcad = the real laser through MarkEzd.dll; mock = simulated laser for trying the portal.",
        "ezcad_dir": "",
        "_ezcad_dir": "UNCLEAR: folder of SIC Laser PC that holds MarkEzd.dll. Empty = search the usual places "
                      "('sickshitserver.exe check' shows what it found).",
        "dll_name": "MarkEzd.dll",
        "calling_convention": "cdecl",
        "_calling_convention": "UNCLEAR (low risk): cdecl or stdcall, from 'sickshitserver.exe check-header'. "
                               "A wrong value still works through Python (tested).",
        "string_encoding": "unicode",
        "_string_encoding": "unicode (SDK manual) or ansi if loading .ezd files fails with code 12.",
        "owner_window": "desktop",
        "_owner_window": "desktop or none: window handle passed to lmc1_Initial (smoke test --owner-window).",
        "door_input_bit": None,
        "_door_input_bit": "UNCLEAR: input bit that shows the door (smoke test, door step). null = no door check "
                           "in software; the hardware interlock always applies.",
        "door_open_level": 1,
        "_door_open_level": "Value of that bit when the door is open (0 or 1).",
        "start_input_bit": None,
        "_start_input_bit": "UNCLEAR: input bit of a start button / foot switch, if one is wired. When set, "
                            "pressing it marks the job loaded on the station screen. null = off.",
        "start_active_level": 1,
        "door_close_output_bit": None,
        "_door_close_output_bit": "UNCLEAR: output bit that closes the motorized door (Station → Laser testen → "
                                  "Ausgang finden). null = no 'Close door' button.",
        "door_close_pulse_ms": 500,
        "_door_close_pulse_ms": "How long that output is switched on, in ms; 0 = leave it on.",
        "field_width_mm": 100.0,
        "field_height_mm": 100.0,
        "_field_mm": "UNCLEAR: marking field of the lens in mm (SIC Laser PC lens settings). Limits the plates "
                     "per run.",
        "board_owner_processes": ["SIC Laser PC.exe", "EzCad2.exe", "EzCad.exe"],
        "_board_owner_processes": "UNCLEAR: exact .exe name(s) of SIC Laser PC (Task Manager). The agent does not "
                                  "connect while one of them runs.",
        "isolate_driver": True,
        "_isolate_driver": "Run the DLL in its own process that is ended when it hangs or crashes.",
        "call_timeout_s": 30.0,
        "mark_timeout_s": 600.0,
        "_timeouts": "A DLL call longer than call_timeout_s counts as a hang; mark_timeout_s is the longest mark.",
        "auto_connect": True,
        "pen_adjust": False,
        "_pen_adjust": "UNCLEAR: true = power, speed, frequency and loops may be changed for a run at the station, "
                       "within the ranges set per template, and pens switched off for a run. Only after the smoke "
                       "test's pen step reported 'the pen signatures are right'.",
        "require_laser_ready": False,
        "_require_laser_ready": "UNCLEAR: true = no mark while the DLL reports the laser source not ready. Only after "
                                "the smoke test's extras step showed 'laser ready' right on this laser.",
    },
    "station": {
        "port": 80,
        "_port": "80 = addresses without a number (http://sickshitserver.local). If another program on this PC "
                 "already uses 80 (e.g. IIS), take another, e.g. 8700: addresses then end in :8700.",
        "agent_port": 8701,
        "station_hosts": ["127.0.0.1", "::1"],
        "_station_hosts": "Only these addresses can fire the laser: the browser on the laser PC must open "
                          "http://127.0.0.1 (with :port if the port is not 80).",
        "listen": "0.0.0.0",
        "_listen": "0.0.0.0 = office PCs on the LAN can open the portal (queue, history); 127.0.0.1 = station only.",
        "mdns_name": "sickshitserver",
        "_mdns_name": "Office PCs open http://sickshitserver.local (the program announces the name on the LAN; "
                      "Windows 10/11, Mac, phones; not Windows 7). Empty = off. The PC's own name works as well.",
        "open_browser": True,
        "session_hours": 12.0,
        "ssl_certfile": None,
        "ssl_keyfile": None,
    },
    "source": {
        "type": "local",
        "_type": "local = order list kept in the portal (Orders screen, CSV import); "
                 "sql = company database (fill in the sql_* settings).",
        "sql_connection": "",
        "sql_driver": "pyodbc",
        "sql_queries": {},
        "_sql": "See scripts/portal.sqlserver.example.json for the three queries (search, get, order).",
    },
    "backup": {
        "dir": "",
        "_dir": "UNCLEAR: network share for the nightly copy, e.g. \\\\server\\backup\\sickshitserver. Empty = off.",
        "time": "02:30",
    },
    "security": {
        "api_key": "",
        "_api_key": "Shared by agent and portal; generated by 'sickshitserver.exe init'. Keep it secret.",
    },
}

# Settings to confirm on site, with what still counts as "not confirmed".
UNCLEAR: List[Tuple[str, str]] = [
    ("laser.ezcad_dir", "empty: searched automatically"),
    ("laser.door_input_bit", "null: no door check in software"),
    ("laser.start_input_bit", "null: no start button"),
    ("laser.door_close_output_bit", "null: no 'Close door' button"),
    ("laser.field_width_mm", "default 100 mm"),
    ("laser.field_height_mm", "default 100 mm"),
    ("laser.board_owner_processes", "default program names"),
    ("backup.dir", "empty: no nightly backup"),
    ("laser.pen_adjust", "false: no pen changes at the station"),
    ("laser.require_laser_ready", "false: marks even when the DLL says the laser source is not ready"),
]

COMMON_EZCAD_DIRS = [
    r"C:\Program Files (x86)\SIC Laser PC", r"C:\Program Files\SIC Laser PC", r"C:\SIC Laser PC",
    r"C:\Program Files (x86)\SIC Marking", r"C:\Program Files\SIC Marking", r"C:\SIC",
    r"C:\Program Files (x86)\EzCad2", r"C:\EzCad2", r"C:\Program Files (x86)\EZCAD2", r"D:\SIC Laser PC",
]


def _strip_comments(d):
    if isinstance(d, dict):
        return {k: _strip_comments(v) for k, v in d.items() if not k.startswith("_")}
    return d


def _merge(base: Dict, over: Dict) -> Dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k != "sql_queries":
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


# A backslash that is not a JSON escape we keep: \\ (already doubled), \" , \/ and \uXXXX.
_BACKSLASH = re.compile(r'\\(\\|"|/|u[0-9a-fA-F]{4})|\\')


def read_settings_file(path: str) -> Tuple[Dict, bool]:
    r"""The settings file as a dict, and whether single backslashes had to be read as path separators.

    Notepad users write C:\Users\... with single backslashes, which JSON rejects ("Invalid \escape").
    Then every backslash that is not \\, \" or \uXXXX is taken literally. Any other mistake is
    reported with its line, so it can be found in Notepad.
    """
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):  # Notepad's "Unicode"
        text = raw.decode("utf-16")
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as e:
            line = raw[:e.start].count(b"\n") + 1
            raise ValueError("line %d: not UTF-8 text (an umlaut saved as ANSI?). In Notepad: Save as, "
                             "Encoding UTF-8. Or use the settings screen in the portal." % line)
    try:
        return json.loads(text), False
    except json.JSONDecodeError as e:
        err = e
    if "escape" in err.msg:
        # Written by hand: a value starting with exactly \\ is a network path (\\server\share), not one \.
        text = re.sub(r'"\\\\(?=[^\\"])', lambda m: '"' + "\\" * 4, text)
        text = _BACKSLASH.sub(lambda m: m.group(0) if m.group(1) else "\\\\", text)
        try:
            return json.loads(text), True
        except json.JSONDecodeError as e:
            err = e
    lines = text.splitlines()
    shown = lines[err.lineno - 1].strip() if 0 < err.lineno <= len(lines) else ""
    raise ValueError("line %d: %s\n    %s\n  Check that line: every value in \"quotes\", a comma after it, "
                     "paths as C:\\\\folder or C:/folder. Or use the settings screen in the portal."
                     % (err.lineno, err.msg, shown))


class AppConfig:
    def __init__(self, path: str, data: Dict):
        self.path = os.path.abspath(path)
        self.base = os.path.dirname(self.path)
        self.raw = data
        self.v = _merge(_strip_comments(DEFAULTS), _strip_comments(data))
        self.lone_backslashes = False  # set by load(): the file had C:\Users-style paths

    # -- files ---------------------------------------------------------------------------

    @classmethod
    def load(cls, path: str) -> "AppConfig":
        data, lone = read_settings_file(path)
        if not isinstance(data, dict):
            raise ValueError("%s must hold one JSON object: { \"station\": {...}, ... }" % path)
        unknown = []
        defaults = _strip_comments(DEFAULTS)
        for section, values in _strip_comments(data).items():
            if section not in defaults:
                unknown.append(section)
            elif isinstance(defaults[section], dict):
                if not isinstance(values, dict):
                    raise ValueError("%s: \"%s\" must be an object { ... }" % (path, section))
                unknown += ["%s.%s" % (section, k) for k in values if k not in defaults[section]]
        if unknown:
            raise ValueError("unknown setting(s) in %s: %s" % (path, ", ".join(unknown)))
        cfg = cls(path, data)
        cfg.lone_backslashes = lone
        cfg.check_values()
        return cfg

    def check_values(self) -> None:
        """Wrong value types and impossible ports, found now with the setting's name, instead of a
        traceback when the server starts (or an agent that crashes every few seconds)."""
        try:
            portal, agent = self.portal(), self.agent()
        except (TypeError, ValueError, KeyError, AttributeError) as e:
            raise ValueError("%s: a setting has a value of the wrong kind (%s)" % (self.path, e))
        for key, port in (("station.port", portal.port), ("station.agent_port", agent.port)):
            if not 1 <= port <= 65535:
                raise ValueError("%s: %s must be 1..65535, not %d" % (self.path, key, port))
        if portal.port == agent.port:
            raise ValueError("%s: station.port and station.agent_port must differ (both %d)"
                             % (self.path, portal.port))

    @staticmethod
    def write_default(path: str) -> Dict:
        data = copy.deepcopy(DEFAULTS)
        data["security"]["api_key"] = secrets.token_urlsafe(32)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return data

    def abspath(self, p: str) -> str:
        return p if os.path.isabs(p) else os.path.join(self.base, p)

    @property
    def data_dir(self) -> str:
        return self.abspath(self.v["data_dir"])

    def get(self, dotted: str):
        node = self.v
        for part in dotted.split("."):
            node = node[part]
        return node

    def unclear(self) -> List[Tuple[str, object, str]]:
        """Settings still at a value that only stands in until it is confirmed on site."""
        defaults = _strip_comments(DEFAULTS)
        out = []
        for key, why in UNCLEAR:
            sec, name = key.split(".")
            if self.v[sec][name] == defaults[sec][name]:
                out.append((key, self.v[sec][name], why))
        return out

    # -- the two processes' settings ---------------------------------------------------------

    def find_ezcad_dir(self) -> str:
        laser = self.v["laser"]
        if laser["ezcad_dir"]:
            return laser["ezcad_dir"]
        for d in COMMON_EZCAD_DIRS:
            if os.path.isfile(os.path.join(d, laser["dll_name"])):
                return d
        return ""

    def agent(self) -> AgentConfig:
        laser, st = self.v["laser"], self.v["station"]
        c = AgentConfig()
        c.driver = laser["driver"]
        c.ezcad_dir = self.find_ezcad_dir()
        c.dll_name = laser["dll_name"]
        c.owner_window = laser["owner_window"]
        c.calling_convention = laser["calling_convention"]
        c.string_encoding = laser["string_encoding"]
        c.template_dir = os.path.join(self.data_dir, "templates")
        c.log_dir = os.path.join(self.data_dir, "logs")
        c.host = "127.0.0.1"
        c.port = int(st["agent_port"])
        c.api_key = self.v["security"]["api_key"]
        c.door_input_bit = laser["door_input_bit"]
        c.door_open_level = int(laser["door_open_level"])
        c.start_input_bit = laser["start_input_bit"]
        c.start_active_level = int(laser["start_active_level"])
        c.door_close_output_bit = laser["door_close_output_bit"]
        c.door_close_pulse_ms = int(laser["door_close_pulse_ms"])
        c.board_owner_processes = list(laser["board_owner_processes"])
        c.auto_connect = bool(laser["auto_connect"])
        c.call_timeout = float(laser["call_timeout_s"])
        c.mark_timeout = float(laser["mark_timeout_s"])
        c.isolate_driver = bool(laser["isolate_driver"])
        c.pen_adjust = bool(laser.get("pen_adjust", False))
        c.require_laser_ready = bool(laser.get("require_laser_ready", False))
        return c

    def portal(self) -> PortalConfig:
        st, src, laser = self.v["station"], self.v["source"], self.v["laser"]
        c = PortalConfig()
        c.db_path = os.path.join(self.data_dir, "portal.sqlite")
        c.template_dir = os.path.join(self.data_dir, "templates")
        c.agent_url = "http://127.0.0.1:%d" % int(st["agent_port"])
        c.agent_api_key = self.v["security"]["api_key"]
        c.station_hosts = list(st["station_hosts"])
        c.host = st["listen"]
        c.port = int(st["port"])
        c.mdns_name = (st.get("mdns_name") or "").strip()
        if c.mdns_name.lower().endswith(".local"):  # "laser.local" means the name "laser"
            c.mdns_name = c.mdns_name[:-6]
        c.ssl_certfile = st["ssl_certfile"]
        c.ssl_keyfile = st["ssl_keyfile"]
        c.session_hours = float(st["session_hours"])
        c.field_width_mm = float(laser["field_width_mm"])
        c.field_height_mm = float(laser["field_height_mm"])
        c.backup_dir = self.v["backup"]["dir"]
        if src["type"] == "sql":
            c.source = "sql:" + src["sql_connection"]
            c.source_driver = src["sql_driver"]
            c.source_queries = dict(src["sql_queries"])
        elif src["type"] == "local":
            c.source = "local"
        else:
            raise ValueError("source.type must be local or sql")
        return c
