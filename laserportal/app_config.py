"""One configuration file for the laser PC: sickshitserver.json next to sickshitserver.exe.

Everything that is not known yet about the machine is a setting here, with a comment that
says where its value comes from (mostly the milestone 1 smoke test, docs/milestone1-record.md).
`sickshitserver.exe check` lists the settings that are still unconfirmed.

Keys starting with "_" are comments and are ignored.
"""

from __future__ import annotations

import copy
import json
import math
import os
import re
import secrets
from typing import Dict, List, Tuple

from .agent.config import AgentConfig
from .common import io_signals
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
        "io_signals": {},
        "_io_signals": "Which input of the controller board is which button, switch or end switch on the machine "
                       "(door closed/open, Start, Stop, auto door, ...). Set at the machine: Station → Laser testen "
                       "→ Tasten und Schalter zuordnen. Replaces door_input_bit / start_input_bit where it names "
                       "the same signal.",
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
        "_auto_connect": "true = the agent connects to the laser board when it starts. Started with "
                         "'run --defensive' (menu 7, defensive autostart) it never does: the board is left "
                         "to SIC Laser PC until someone presses Verbinden at the station.",
        "pen_adjust": False,
        "_pen_adjust": "UNCLEAR: true = power, speed, frequency and loops may be changed for a run at the station, "
                       "within the ranges set per template, and pens switched off for a run. Only after the smoke "
                       "test's pen step reported 'the pen signatures are right'.",
        "inputs_while_marking": False,
        "_inputs_while_marking": "UNCLEAR: true = the inputs are also read while a mark runs: the Stop button "
                                 "(io_signals) stops the laser, and a door opened meanwhile ends the mark as failed. "
                                 "Reading the board during a mark is not confirmed on this laser: try on scrap and "
                                 "read the agent log's 'input watch ended' line.",
        "door_opens_after_mark": False,
        "_door_opens_after_mark": "true = the machine opens the door by itself when a mark ends (an output at the "
                                  "end of the .ezd or the door controller): a door open right after the mark does "
                                  "not make it fail. A door opened while the laser runs is still caught with "
                                  "inputs_while_marking. Without it, the door seen shut by the input watch up to "
                                  "the end of the mark also counts the mark.",
        "start_ack_after_fault": True,
        "_start_ack_after_fault": "true = after a fault the agent saw (door stuck, emergency stop, a mark cut off or "
                                  "failed) the next press of START is taken as the acknowledgement of that fault on "
                                  "the button box (flashing mode lamp) and marks nothing; the press after it marks. "
                                  "false = every press is a start. Not confirmed on the machine whether the box "
                                  "passes its acknowledge press on: the agent log says what each press was taken as.",
        "cycle_output_bit": None,
        "_cycle_output_bit": "UNCLEAR: output bit wired to the button box's 'cycle in progress' input (XL-Box J14 "
                             "pins 18/19). On while a mark runs, off at its end, so that the box re-opens the door "
                             "in auto mode. null = not wired, nothing is switched. Find the bit with Station → "
                             "Laser testen → Ausgang finden; the agent log shows the outputs before and after "
                             "every mark.",
        "cycle_output_level": 1,
        "_cycle_output_level": "Level of that output while a mark runs (1 or 0).",
        "mark_input_condition": None,
        "_mark_input_condition": "UNCLEAR: inputs that must match before a mark, as the template's 'IO Input' object "
                                 "in SIC Laser PC demands ('Wait IO input'; lmc1_Mark runs that object and does not "
                                 "return until the inputs match). 16 characters, input 15 first, input 0 last, as in "
                                 "the agent log: 1 = must be on, 0 = must be off, x = not checked (greyed tick); spaces "
                                 "allowed. From '30x Griffschild 180°.ezd' (8 Dec 2026), if the grey ticks mean 'not "
                                 "checked': \"00xx xx00 xxx0 0000\". The mark waits up to mark_input_wait_s for it, "
                                 "then is refused instead of hanging. null = no check.",
        "mark_input_wait_s": 5.0,
        "_mark_input_wait_s": "How long a mark waits for mark_input_condition (start pulse ending, door closing), in s.",
        "require_laser_ready": False,
        "_require_laser_ready": "UNCLEAR: true = no mark while the DLL reports the laser source not ready. Only after "
                                "the smoke test's extras step showed 'laser ready' right on this laser.",
        "test_mode": False,
        "_test_mode": "true = start MarkEzd.dll in the SDK's test mode (lmc1_Initial bTestMode), without a "
                      "controller board: to check .ezd templates (fields, preview, editor) on an office PC with "
                      "a copy of the whole SIC Laser PC folder. Nothing is marked: marks and test burns are "
                      "refused. Never on at the laser.",
    },
    "camera": {
        "source": "off",
        "_source": "off = no camera; usb = a USB camera in the laser compartment (live view, and with a "
                   "calibration: finding the part and putting the layout on it); mock = a drawn picture, for trying.",
        "device": 0,
        "_device": "Which USB camera: 0 = the first one Windows knows, 1 = the second, ... "
                   "(Station → Kamera → Kameras suchen lists them).",
        "keep_pictures": "failures",
        "_keep_pictures": "Pictures of camera actions, with their numbers, as files in the data folder's logs\\camera "
                          "(the newest 400): failures = of a calibration, measurement or alignment that was refused, "
                          "went wrong or did not reach the tolerance, of a moved camera and of teaching; all = of every action "
                          "(for tuning); off = none. Admins can open them from any PC (Station → Kamera → "
                          "Diagnosebilder). The log (portal.log) has the numbers of every action either way.",
        "photo_after_mark": True,
        "_photo_after_mark": "A photo of the part right after each marking, kept with the marking (job page and "
                             "history) in the data folder's photos. About 1 MB each, never deleted by the program.",
        "mount": "housing",
        "_mount": "Where the camera is fixed. housing = to the housing, still (recommended): one picture of the empty "
                  "field serves every part, plates are found against it, and a camera that was knocked is noticed "
                  "before it aligns wrongly; the focus check finds the direction from the column's movement. head = "
                  "on the laser head, moving with the column: the empty field is per template and taken at focus "
                  "height, no check for a moved camera. A change needs a new calibration.",
        "width": 3264,
        "height": 2448,
        "fps": 15,
        "_size": "Picture size and pictures per second asked of the camera; it gives the nearest it has. The default "
                 "is the full picture of the 8 megapixel camera. A change of size needs a new calibration.",
        "format": "MJPG",
        "_format": "How the camera sends its pictures. MJPG = compressed, 15 per second at full size (recommended); YUY2 = "
                   "not compressed, cleaner edges, but only 1 or 2 large pictures per second: everything with the camera "
                   "takes longer. The log and the kept pictures' numbers tell which one a measurement was made with.",
        "rotate": 0,
        "_rotate": "Turn the picture: 0, 90, 180 or 270 degrees clockwise, so that it shows the table as the "
                   "operator stands in front of it. A change needs a new calibration.",
        "mirror": False,
        "autofocus": "calibration",
        "_autofocus": "When an autofocus lens focuses. calibration = once, while calibrating, and it goes back to that "
                      "place every time (recommended: the picture's scale stays as calibrated); measurement = anew before "
                      "each measuring, aligning and teaching, then locked: sharp also when the part lies at another "
                      "height, but about 3 s longer, and the scale is a little off the calibrated one.",
        "exposure": None,
        "_exposure": "null = the camera sets its exposure itself. A number fixes it (the camera driver's scale; on "
                     "Windows a power of two in seconds: -6 = 1/64 s, -4 = 1/16 s): steadier measurements, because "
                     "the red light then does not darken the rest of the picture.",
        "settle_ms": 600,
        "_settle_ms": "Only for a laser agent older than 0.8.18, which does not tell when the red light draws at its "
                      "new place: how long the camera then waits after the red light was switched or moved before it "
                      "takes its pictures (at least the time of one pass of the red-light frame). A newer agent tells, "
                      "and the camera takes its pictures as soon as the red light is there.",
        "tolerance_mm": 0.15,
        "tolerance_deg": 0.2,
        "_tolerance": "The layout counts as on the part when the red-light frame is no further than this from its "
                      "place (mm and degrees). Not finer than about one camera pixel (Station → Kamera shows mm per pixel).",
        "focus_tolerance_mm": 0.5,
        "_focus_tolerance_mm": "Focus check (the two red pointer dots): the surface counts as in focus when it is no "
                               "further than this from the focus distance (mm). About half the depth of focus of the "
                               "lens: 0.5 for a 160 mm lens, more for a longer one. The portal only tells; the column "
                               "is moved by its switch.",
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
        "hide_console": True,
        "_hide_console": "true = the program's terminal (console window) is hidden while the portal runs; the "
                         "tray icon's menu (next to the clock) shows it again. false = it stays open. "
                         "Everything it shows is on the Logs page either way.",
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
        "keep": 30,
        "_keep": "Nightly copies kept in backup.dir (folders named by date and time); older ones are deleted. 0 = keep all.",
    },
    "update": {
        "repo": "jeanole/sicksicksick",
        "_repo": "GitHub repository whose releases Settings > Program update offers (owner/name).",
        "keep_versions": 3,
        "_keep_versions": "Earlier versions kept in versions\\ for going back (about 270 MB each).",
    },
    "report": {
        "_readme": "Crash reports: when the agent ends unexpectedly, the laser DLL crashes or hangs, or an error "
                   "nobody caught happens, the portal sends what happened with the newest logs, every way set up "
                   "below (any number of them). Settings → Testnachricht senden tries them all; Protokolle → "
                   "Absturzberichte lists every report to copy and send by hand.",
        "email_to": [],
        "_email_to": "Email: who gets the report with the logs as a zip. Several: comma-separated. Empty = no email.",
        "email_service": "smtp",
        "_email_service": "How the email goes out: smtp = through a mail server (smtp_* below); resend or brevo = "
                          "through that service's web API with email_api_key (HTTPS, also where the network lets "
                          "no mail out; email_from must be an address of a domain verified there).",
        "email_from": "",
        "_email_from": "Sender address. Empty = smtp_user (needed for resend and brevo).",
        "email_api_key": "",
        "_email_api_key": "API key of Resend or Brevo (email_service). Never shown, never in a log.",
        "smtp_host": "",
        "_smtp_host": "Mail server that sends it, e.g. smtp.office365.com, smtp.gmail.com or the company's mail relay.",
        "smtp_port": 587,
        "_smtp_port": "587 with starttls, 465 with ssl, 25 for a company relay without encryption.",
        "smtp_security": "starttls",
        "_smtp_security": "starttls (port 587), ssl (port 465) or none (port 25, company relay).",
        "smtp_user": "",
        "_smtp_user": "Login at the mail server. Empty = no login (a relay that lets this PC send).",
        "smtp_password": "",
        "_smtp_password": "Password of smtp_user (Gmail, Microsoft 365: an app password). Never shown, never in a log.",
        "ntfy_url": "",
        "_ntfy_url": "Push message to your phone with the logs attached: https://ntfy.sh/<topic> and the same topic "
                     "subscribed in the ntfy app. Anyone who knows the topic can read it: take a long random name, "
                     "or your own ntfy server with ntfy_token. Empty = off.",
        "ntfy_token": "",
        "_ntfy_token": "Access token for a protected ntfy topic (tk_...). Empty = none.",
        "telegram_bot_token": "",
        "_telegram_bot_token": "Telegram: token of a bot made with @BotFather (123456:ABC...). The bot sends the "
                               "report and the logs zip to telegram_chat_id. Empty = off.",
        "telegram_chat_id": "",
        "_telegram_chat_id": "Your chat with that bot (send it a message first; the number from "
                             "api.telegram.org/bot<token>/getUpdates) or a group's id (-100...).",
        "webhook_url": "",
        "_webhook_url": "Chat webhook: Discord (message and logs zip), or Teams, Slack, Mattermost (JSON {\"text\": "
                        "...}, no logs). Empty = off.",
        "github_repo": "",
        "_github_repo": "GitHub: an issue per message in this PRIVATE repository (owner/name), with the report and "
                        "the end of portal.log and agent.log. A public repository is refused. Empty = off.",
        "github_token": "",
        "_github_token": "Fine-grained GitHub token with Issues: read and write on github_repo only.",
        "folder": "",
        "_folder": "A folder that gets every report and its logs zip, e.g. a network share "
                   "(\\\\server\\it\\sickshitserver): no internet needed. Empty = off.",
        "errors": True,
        "_errors": "true = also errors with a traceback that did not end the program (a page that failed, a "
                   "background loop); false = only crashes. The same problem is sent at most every 6 hours.",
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
    ("laser.inputs_while_marking", "false: Stop button and door are not read while a mark runs"),
    ("laser.cycle_output_bit", "null: the button box is not told that a mark runs"),
    ("laser.mark_input_condition", "null: a template that waits for inputs makes the mark hang with the door open"),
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


_CONTROL = re.compile(r"[\x00-\x1f]")


def _mangled_paths(d) -> bool:
    """A setting that looks like a Windows path and holds a control character: a lone backslash
    before b, f, n, r or t, which JSON reads as an escape. SQL texts may hold line breaks."""
    if isinstance(d, dict):
        return any(_mangled_paths(v) for k, v in d.items() if not k.startswith("_") and k != "sql_queries")
    if isinstance(d, list):
        return any(_mangled_paths(v) for v in d)
    return (isinstance(d, str) and bool(_CONTROL.search(d))
            and (re.match(r"[A-Za-z]:", d) is not None or "\\" in d))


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
        data = json.loads(text)
    except json.JSONDecodeError as e:
        err = e
    else:
        if not _mangled_paths(data):
            return data, False
        # Valid JSON, but a path like "\\nas\backup" or "D:\tools\new" read with \b, \t, \n as
        # control characters: the same repair as for an invalid escape (every lone \ is literal).
        err = json.JSONDecodeError("Invalid \\escape", text, 0)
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

    def _number(self, section: str, key: str, least: float, most: float, whole: bool = False) -> None:
        v = self.v[section].get(key)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not least <= v <= most \
                or (whole and v != int(v)):
            raise ValueError("%s: %s.%s must be a %snumber from %g to %g, not %r"
                             % (self.path, section, key, "whole " if whole else "", least, most, v))

    def _check_laser_numbers(self) -> None:
        """Inputs, levels and times of the laser. A bit the board does not have, or a level other than 0
        or 1, never matches: the door would always count as closed."""
        for k in ("door_input_bit", "start_input_bit", "door_close_output_bit", "cycle_output_bit"):
            if self.v["laser"].get(k) is not None:
                self._number("laser", k, 0, 15, whole=True)
                if not isinstance(self.v["laser"][k], int):
                    raise ValueError("%s: laser.%s must be a whole number" % (self.path, k))
        for k in ("door_open_level", "start_active_level", "cycle_output_level"):
            self._number("laser", k, 0, 1, whole=True)
        self._number("laser", "door_close_pulse_ms", 0, 60000)
        self._number("laser", "call_timeout_s", 1, 3600)
        self._number("laser", "mark_timeout_s", 0, 86400)   # 0 = no limit
        self._number("laser", "mark_input_wait_s", 0, 600)
        for k in ("field_width_mm", "field_height_mm"):
            self._number("laser", k, 1, 2000)

    def check_values(self) -> None:
        """Wrong value types and impossible ports, found now with the setting's name, instead of a
        traceback when the server starts (or an agent that crashes every few seconds)."""
        try:
            portal, agent = self.portal(), self.agent()
        except (TypeError, ValueError, KeyError, AttributeError) as e:
            raise ValueError("%s: a setting has a value of the wrong kind (%s)" % (self.path, e))
        try:
            io_signals.parse_condition(agent.mark_input_condition)
        except ValueError as e:
            raise ValueError("%s: %s" % (self.path, e))
        self._check_laser_numbers()
        cam = self.v["camera"]
        if cam["source"] not in ("off", "usb", "mock"):
            raise ValueError("%s: camera.source must be off, usb or mock, not %r" % (self.path, cam["source"]))
        if cam["format"] not in ("MJPG", "YUY2"):
            raise ValueError("%s: camera.format must be MJPG or YUY2, not %r" % (self.path, cam["format"]))
        if cam["autofocus"] not in ("calibration", "measurement"):
            raise ValueError("%s: camera.autofocus must be calibration or measurement, not %r" % (self.path, cam["autofocus"]))
        if cam["rotate"] not in (0, 90, 180, 270):
            raise ValueError("%s: camera.rotate must be 0, 90, 180 or 270, not %r" % (self.path, cam["rotate"]))
        for k, least, most in (("settle_ms", 0, 10000), ("tolerance_mm", 0.01, 10), ("tolerance_deg", 0.01, 10),
                               ("focus_tolerance_mm", 0.01, 20), ("width", 0, 10000), ("height", 0, 10000), ("fps", 0, 240)):
            self._number("camera", k, least, most)
        # A list written as one text ("board_owner_processes": "SIC Laser PC.exe") would become a
        # list of single letters and match nothing (the guard against SIC Laser PC silently off).
        defaults = _strip_comments(DEFAULTS)
        for section, values in defaults.items():
            for k, default in (values.items() if isinstance(values, dict) else ()):
                v = self.v.get(section, {}).get(k)
                if isinstance(default, list) and v is not None and not isinstance(v, list):
                    raise ValueError('%s: %s.%s must be a list in [ ], e.g. ["%s"], not %r'
                                     % (self.path, section, k, v if isinstance(v, str) else "...", v))
        rep = self.v["report"]
        if rep["email_service"] not in ("smtp", "resend", "brevo"):
            raise ValueError("%s: report.email_service must be smtp, resend or brevo, not %r"
                             % (self.path, rep["email_service"]))
        if rep["github_repo"] and not re.match(r"^[\w.-]+/[\w.-]+$", rep["github_repo"]):
            raise ValueError("%s: report.github_repo must be owner/name, not %r" % (self.path, rep["github_repo"]))
        if rep["ntfy_url"] and not re.match(r"^https?://[^/]+/.+", rep["ntfy_url"]):
            raise ValueError("%s: report.ntfy_url must be like https://ntfy.sh/<topic>, not %r"
                             % (self.path, rep["ntfy_url"]))
        if rep["smtp_security"] not in ("starttls", "ssl", "none"):
            raise ValueError("%s: report.smtp_security must be starttls, ssl or none, not %r"
                             % (self.path, rep["smtp_security"]))
        if not isinstance(rep["smtp_port"], int) or not 1 <= rep["smtp_port"] <= 65535:
            raise ValueError("%s: report.smtp_port must be 1..65535, not %r" % (self.path, rep["smtp_port"]))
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
        # Written beside it, then put in place in one step (as save_settings does): an init cut off
        # halfway must not leave a half file that the next init keeps.
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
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
        c.io_signals = io_signals.normalize(laser.get("io_signals") or {})
        c.door_close_pulse_ms = int(laser["door_close_pulse_ms"])
        c.board_owner_processes = list(laser["board_owner_processes"])
        c.auto_connect = bool(laser["auto_connect"])
        c.call_timeout = float(laser["call_timeout_s"])
        c.mark_timeout = float(laser["mark_timeout_s"])
        c.isolate_driver = bool(laser["isolate_driver"])
        c.pen_adjust = bool(laser.get("pen_adjust", False))
        c.require_laser_ready = bool(laser.get("require_laser_ready", False))
        c.test_mode = bool(laser.get("test_mode", False))
        c.inputs_while_marking = bool(laser.get("inputs_while_marking", False))
        c.door_opens_after_mark = bool(laser.get("door_opens_after_mark", False))
        c.start_ack_after_fault = bool(laser.get("start_ack_after_fault", True))
        c.cycle_output_bit = laser.get("cycle_output_bit")
        c.cycle_output_level = int(laser.get("cycle_output_level", 1))
        c.mark_input_condition = laser.get("mark_input_condition") or None
        c.mark_input_wait = float(laser.get("mark_input_wait_s", 5.0))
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
        try:
            c.backup_keep = max(0, int(self.v["backup"].get("keep", 30)))
        except (TypeError, ValueError):
            c.backup_keep = 30  # not a number: the default, never a start that fails over it
        c.camera = dict(self.v["camera"])
        if src["type"] == "sql":
            c.source = "sql:" + src["sql_connection"]
            c.source_driver = src["sql_driver"]
            c.source_queries = dict(src["sql_queries"])
        elif src["type"] == "local":
            c.source = "local"
        else:
            raise ValueError("source.type must be local or sql")
        return c
