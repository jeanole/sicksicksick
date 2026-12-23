"""Setting up the laser PC: checks, automatic search, and editing the settings file.

Shared by 'sickshitserver.exe check' (prints the checks) and the Settings screen of the portal
(shows them, searches for the EzCad folder, saves changes). Everything here reads the machine;
only save_settings() writes, and only the settings file.
"""

from __future__ import annotations

import copy
import ctypes
import importlib
import importlib.util
import json
import os
import re
import shutil
import socket
import struct
import sys
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from .app_config import COMMON_EZCAD_DIRS, DEFAULTS, UNCLEAR, AppConfig, _strip_comments, read_settings_file

# Not changed from a browser: secrets, who may fire the laser, where the data lives, nested queries.
READ_ONLY = {"security.api_key", "station.station_hosts", "data_dir", "source.sql_queries"}
NULLABLE = {"laser.door_input_bit": int, "laser.start_input_bit": int, "laser.door_close_output_bit": int, "laser.cycle_output_bit": int,
            "laser.mark_input_condition": str,
            "station.ssl_certfile": str, "station.ssl_keyfile": str, "camera.exposure": float}
HELP_ALIAS = {"laser.field_width_mm": "_field_mm", "laser.field_height_mm": "_field_mm",
              "laser.call_timeout_s": "_timeouts", "laser.mark_timeout_s": "_timeouts",
              "source.sql_connection": "_sql", "source.sql_driver": "_sql",
              "camera.width": "_size", "camera.height": "_size", "camera.fps": "_size",
              "camera.tolerance_mm": "_tolerance", "camera.tolerance_deg": "_tolerance"}
CHOICES = {"laser.driver": ["ezcad", "mock"], "laser.calling_convention": ["cdecl", "stdcall"],
           "laser.string_encoding": ["unicode", "ansi"], "laser.owner_window": ["desktop", "none"],
           "source.type": ["local", "sql"], "camera.source": ["off", "usb", "mock"],
           "camera.mount": ["housing", "head"], "camera.format": ["MJPG", "YUY2"],
           "camera.autofocus": ["calibration", "measurement"], "camera.keep_pictures": ["failures", "all", "off"],
           "report.smtp_security": ["starttls", "ssl", "none"], "report.email_service": ["smtp", "resend", "brevo"]}
# Shown as •••• and typed into a password field; "••••" sent back means "unchanged".
SECRET = {"report.smtp_password", "report.email_api_key", "report.ntfy_token", "report.telegram_bot_token",
          "report.github_token"}
MASK = "••••"


# ------------------------------------------------------------------------------ small helpers

def dll_bits(path: str) -> Optional[int]:
    """32 or 64 from the PE header, None if not readable."""
    try:
        with open(path, "rb") as f:
            head = f.read(4096)
        pe = struct.unpack_from("<I", head, 0x3C)[0]
        machine = struct.unpack_from("<H", head, pe + 4)[0]
        return {0x14C: 32, 0x8664: 64}.get(machine)
    except (OSError, struct.error):
        return None


def dll_exports(path: str) -> Optional[set]:
    """Names a Windows DLL exports, read from its PE export table (no need to load it). None if unreadable."""
    try:
        with open(path, "rb") as f:
            d = f.read()
        pe = struct.unpack_from("<I", d, 0x3C)[0]
        nsect, opt_size = struct.unpack_from("<H", d, pe + 6)[0], struct.unpack_from("<H", d, pe + 20)[0]
        opt = pe + 24
        magic = struct.unpack_from("<H", d, opt)[0]
        exp_rva = struct.unpack_from("<I", d, opt + (96 if magic == 0x10B else 112))[0]
        sects = []
        for i in range(nsect):
            s = opt + opt_size + 40 * i
            vsize, va, rsize, raw = struct.unpack_from("<IIII", d, s + 8)
            sects.append((va, max(vsize, rsize), raw))

        def off(rva):
            for va, size, raw in sects:
                if va <= rva < va + size:
                    return rva - va + raw
            raise ValueError("rva outside the sections")

        if not exp_rva:
            return set()
        e = off(exp_rva)
        n_names, names = struct.unpack_from("<I", d, e + 24)[0], struct.unpack_from("<I", d, e + 32)[0]
        out = set()
        for i in range(n_names):
            o = off(struct.unpack_from("<I", d, off(names) + 4 * i)[0])
            out.add(d[o:d.index(b"\0", o)].decode("ascii", "replace"))
        return out
    except (OSError, struct.error, ValueError):
        return None


def folder_parent(path: str, windows: bool) -> Optional[str]:
    """The folder one level up; "" = the list of drives (Windows), None = nothing above."""
    import ntpath
    import posixpath

    if windows:
        if re.fullmatch(r"[A-Za-z]:\\?", path):
            return ""
        if path.startswith("\\\\") and path.rstrip("\\").count("\\") <= 3:
            return None  # \\server\share
        head = ntpath.dirname(path.rstrip("\\/"))
        return head + "\\" if re.fullmatch(r"[A-Za-z]:", head) else (head or None)
    head = posixpath.dirname(path.rstrip("/")) or "/"
    return None if path in ("/", "") else head


def list_folders(path: str = "", mark_file: str = "MarkEzd.dll", limit: int = 400) -> Dict:
    """One level of this PC's folders, for picking a folder in the browser (settings screen, station only).

    path "" = the drives (Windows) or "/" (elsewhere). Each folder says whether it holds MARK_FILE.
    """
    def entry(p: str, name: str) -> Dict:
        return {"name": name, "path": p, "marked": os.path.isfile(os.path.join(p, mark_file))}

    if not path:
        if sys.platform == "win32":
            import string

            drives = ["%s:\\" % c for c in string.ascii_uppercase if os.path.isdir("%s:\\" % c)]
            return {"path": "", "parent": None, "marked": False, "folders": [entry(d, d) for d in drives]}
        path = "/"
    path = os.path.abspath(os.path.expanduser(path))
    if not os.path.isdir(path):
        raise FileNotFoundError("no such folder: %s" % path)
    folders, error = [], None
    try:
        with os.scandir(path) as it:
            for e in it:
                try:
                    if e.is_dir() and not e.name.startswith((".", "$")) and e.name.lower() not in (
                            "system volume information", "recovery", "config.msi"):
                        folders.append(entry(e.path, e.name))
                except OSError:
                    continue
    except PermissionError as e:
        error = "no access: %s" % e
    folders.sort(key=lambda f: (not f["marked"], f["name"].lower()))
    parent = folder_parent(path, sys.platform == "win32")
    return {"path": path, "parent": parent, "marked": os.path.isfile(os.path.join(path, mark_file)),
            "folders": folders[:limit], "more": max(0, len(folders) - limit), "error": error}


def port_free(port: int, host: str = "127.0.0.1") -> bool:
    """Whether the portal could listen there (bind only, no listen: no firewall prompt)."""
    s = socket.socket()
    try:
        s.bind((host, port))
        return True
    except (OSError, OverflowError):  # OverflowError: a port beyond 65535
        return False
    finally:
        s.close()


def smoke_module():
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location("smoke_test", os.path.join(base, "tools", "smoke_test.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def header_hints(header: str) -> Dict[str, str]:
    """calling_convention / string_encoding as the SDK header declares them (empty when unclear)."""
    try:
        with open(header, "rb") as f:
            raw = f.read()
        text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("latin-1")
        smoke = smoke_module()
        decls = smoke.parse_header(text)
    except Exception:  # noqa: BLE001 - an odd header gives no hint, not an error
        return {}
    convs = {d["conv"] for d in decls.values()}
    strings = {smoke._string_kind(t) for d in decls.values() for t in [d["ret"]] + d["args"]} - {None}
    out = {}
    stdcall = {"WINAPI", "__stdcall", "_stdcall", "CALLBACK", "APIENTRY", "PASCAL"}
    if convs and convs <= stdcall:
        out["calling_convention"] = "stdcall"
    elif convs and all(not c or "cdecl" in c.lower() for c in convs):
        out["calling_convention"] = "cdecl"
    if strings == {"ansi"}:
        out["string_encoding"] = "ansi"
    elif strings in ({"wide"}, {"tchar"}):
        out["string_encoding"] = "unicode"  # SDK manual: MarkEzd.dll's TCHAR is Unicode
    return out


def running_programs() -> List[Tuple[str, str]]:
    """(exe name, full path) of running programs; empty off Windows."""
    if sys.platform != "win32":
        return []
    from ctypes import wintypes as W

    psapi, k32 = ctypes.WinDLL("psapi"), ctypes.WinDLL("kernel32")
    k32.OpenProcess.restype = W.HANDLE
    k32.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    k32.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD)]
    k32.CloseHandle.argtypes = [W.HANDLE]
    pids = (W.DWORD * 4096)()
    got = W.DWORD()
    if not psapi.EnumProcesses(ctypes.byref(pids), ctypes.sizeof(pids), ctypes.byref(got)):
        return []
    out = []
    for pid in pids[:got.value // ctypes.sizeof(W.DWORD)]:
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            continue
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = W.DWORD(len(buf))
            if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                out.append((os.path.basename(buf.value), buf.value))
        finally:
            k32.CloseHandle(h)
    return out


# ------------------------------------------------------------------------------ checks

def checks(cfg: AppConfig, running: bool = False) -> List[Dict]:
    """Everything 'check' reports, as data: {group, ok (True / False / None = note), text}.

    RUNNING: called from inside the running portal (its own ports are in use, which is fine).
    """
    from .agent.system import make_board_owner_check
    from .backend.db import Database

    out: List[Dict] = []

    def line(group, ok, text, key=None):
        out.append({"group": group, "ok": ok, "text": text, "key": key})

    if cfg.lone_backslashes:
        line("Settings", None, "%s has paths with single \\ (typed in Notepad): read as folder separators. "
                               "Saving on the settings screen writes them the JSON way." % os.path.basename(cfg.path))

    laser = cfg.v["laser"]
    line("Laser", True if laser["driver"] in ("ezcad", "mock") else False, "driver: %s" % laser["driver"],
         "laser.driver")
    if laser["driver"] == "ezcad" and laser.get("test_mode"):
        line("Laser", None, "test mode on: the DLL starts without a board, nothing is marked "
                            "(laser.test_mode; never at the laser)", "laser.test_mode")
    if laser["driver"] == "ezcad":
        d = cfg.find_ezcad_dir()
        dll = os.path.join(d, laser["dll_name"]) if d else ""
        if not d:
            line("Laser", False, "MarkEzd.dll not found: set laser.ezcad_dir to the SIC Laser PC folder "
                                 "(or use the automatic search)", "laser.ezcad_dir")
        else:
            bits = dll_bits(dll)
            line("Laser", True, "DLL: %s%s" % (dll, "" if laser["ezcad_dir"] else " (found automatically)"),
                 "laser.ezcad_dir")
            line("Laser", bits == 32 if bits else None, "DLL is %s-bit" % (bits or "?"))
            line("Laser", struct.calcsize("P") == 4,
                 "this program is %d-bit (the DLL needs 32-bit)" % (struct.calcsize("P") * 8))
            from .agent.drivers.ezcad import C_SIGS, OPTIONAL

            names = dll_exports(dll)
            if names is not None:
                missing = sorted(f for f in C_SIGS if f not in OPTIONAL and f not in names)
                if missing:
                    line("Laser", False, "the DLL lacks functions the program needs: %s" % ", ".join(missing))
                else:
                    line("Laser", True, "the DLL has every function the program needs")
                line("Laser", "lmc1_StopMark" in names,
                     "Stop: lmc1_StopMark is in the DLL" if "lmc1_StopMark" in names else
                     "this DLL has no lmc1_StopMark: Stop cannot end a mark (emergency stop only); "
                     "ask SIC Marking for a newer EzCad2 SDK")
                if not {"lmc1_WritePort", "lmc1_GetOutPort"} <= names:
                    line("Laser", None, "this DLL cannot switch outputs: no 'Close door' button")
            headers = [os.path.join(d, n) for n in ("MarkEzdDll.h", "MarkEzd.h") if os.path.isfile(os.path.join(d, n))]
            if headers:
                line("Laser", None, "SDK header: %s -> 'sickshitserver.exe check-header' compares it" % headers[0])
        owner = make_board_owner_check(laser["board_owner_processes"])()
        line("Laser", None if owner else True, "SIC Laser PC is %s" % (
            "running (%s): the agent will not connect" % owner if owner else "not running"),
            "laser.board_owner_processes")
    for mod in ("laserportal.agent.api", "laserportal.agent.driver_host", "laserportal.backend.app",
                "laserportal.backend.agent_client", "laserportal.demo"):
        try:
            importlib.import_module(mod)
        except Exception as e:  # noqa: BLE001 - a broken build must show here, not at start
            line("Program", False, "%s cannot be loaded: %s" % (mod, e))
            break
    else:
        line("Program", True, "all parts load")
    st = cfg.v["station"]
    for p, host, key in ((st["port"], st["listen"], "station.port"), (st["agent_port"], "127.0.0.1", "station.agent_port")):
        if running:
            line("Station", True, "port %s: used by this program" % p, key)
        else:
            free = port_free(int(p), host)
            line("Station", True if free else None, "port %s %s" % (
                p, "free" if free else "in use: sickshitserver already running, or another program "
                                       "(then set %s to another number, e.g. 8700)" % key), key)
    pc = cfg.portal()
    db = Database(pc.db_path)
    with db.connect() as conn:
        admins = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin' AND active = 1").fetchone()[0]
        users = conn.execute("SELECT COUNT(*) FROM users WHERE active = 1").fetchone()[0]
    line("Station", admins > 0, "%d user(s), %d admin(s)%s" % (
        users, admins, "" if admins else ": run 'sickshitserver.exe init'"))
    line("Station", bool(cfg.v["security"]["api_key"]), "API key %s" % (
        "set" if cfg.v["security"]["api_key"] else "missing: run 'sickshitserver.exe init' or set security.api_key"))
    from .crashreport import Sender

    reports = Sender(cfg.v["report"], os.path.join(cfg.data_dir, "logs"))
    if reports.configured():
        line("Station", True, "crash reports go to %s" % reports.targets(), "report.email_to")
    else:
        line("Station", None, "crash reports: no way of sending set up (settings \"report\"); they are kept "
                              "in data\\logs\\reports and can be copied on the Logs page", "report.email_to")
    cam = cfg.v["camera"]
    if cam["source"] != "off":
        from .backend.camera import opencv_problem

        problem = opencv_problem()
        line("Camera", problem is None, "camera: %s, device %s%s" % (
            cam["source"], cam["device"], "" if problem is None else ": " + problem), "camera.source")
    from .launcher import lan_urls  # noqa: PLC0415 - avoids an import cycle at module load

    lan = lan_urls(pc.host, pc.port, pc.mdns_name)
    if not lan:
        line("Network", None, "office PCs cannot open the portal (station.listen is %s)" % pc.host, "station.listen")
    else:
        line("Network", True, "office PCs: %s" % "  or  ".join(lan), "station.mdns_name")
        if sys.platform == "win32":
            from . import winfw

            rules = [winfw.PORTAL_RULE] + ([winfw.MDNS_RULE] if pc.mdns_name else [])
            missing = [r for r in rules if not winfw.rule_exists(r)]
            line("Network", None if missing else True, "firewall: %s" % (
                "rule(s) missing: %s -> 'sickshitserver.exe install' adds them" % ", ".join(missing)
                if missing else "office PCs are let in"))
    for key, _value, why in cfg.unclear():
        line("To confirm on site", None, "%s: %s" % (key, why), key)
    return out


# ------------------------------------------------------------------------------ automatic search

SKIP_DIRS = {"windows", "$recycle.bin", "system volume information", "programdata\\microsoft", "node_modules",
             ".git", "winsxs", "appdata"}


def _scan(root: str, dll_name: str, depth: int, deadline: float, found: List[str]) -> None:
    if time.time() > deadline or depth < 0:
        return
    try:
        entries = list(os.scandir(root))
    except OSError:
        return
    if any(e.is_file() and e.name.lower() == dll_name.lower() for e in entries):
        found.append(root)
    for e in entries:
        if time.time() > deadline:
            return
        try:
            if e.is_dir(follow_symlinks=False) and e.name.lower() not in SKIP_DIRS and not e.name.startswith("."):
                _scan(e.path, dll_name, depth - 1, deadline, found)
        except OSError:
            continue


def find_ezcad(cfg: AppConfig, scan_seconds: float = 8.0) -> List[Dict]:
    """Folders that hold MarkEzd.dll, best first: {dir, bits, header, hints, exes, sources, running}."""
    laser = cfg.v["laser"]
    dll_name = laser["dll_name"]
    found: Dict[str, Dict] = {}

    def add(d: str, source: str) -> None:
        d = os.path.normpath(d)
        if not os.path.isfile(os.path.join(d, dll_name)):
            return
        c = found.setdefault(d.lower(), {"dir": d, "sources": []})
        if source not in c["sources"]:
            c["sources"].append(source)

    if laser["ezcad_dir"]:
        add(laser["ezcad_dir"], "settings")
    programs = running_programs()
    for _name, path in programs:
        add(os.path.dirname(path), "running program")
    for d in COMMON_EZCAD_DIRS:
        add(d, "usual place")
    roots = [os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), "C:\\", "D:\\"]
    deadline = time.time() + scan_seconds
    hits: List[str] = []
    for r in [r for r in roots if r and os.path.isdir(r)]:
        _scan(r, dll_name, 3, deadline, hits)
    for d in hits:
        add(d, "search")
    running_dirs = {os.path.normcase(os.path.dirname(p)) for _n, p in programs}
    out = []
    for c in found.values():
        d = c["dir"]
        c["bits"] = dll_bits(os.path.join(d, dll_name))
        headers = [os.path.join(d, n) for n in ("MarkEzdDll.h", "MarkEzd.h") if os.path.isfile(os.path.join(d, n))]
        c["header"] = headers[0] if headers else None
        c["hints"] = header_hints(headers[0]) if headers else {}
        try:
            c["exes"] = sorted(n for n in os.listdir(d) if n.lower().endswith(".exe")
                               and not n.lower().startswith(("unins", "setup", "vc_redist", "vcredist")))
        except OSError:
            c["exes"] = []
        c["running"] = os.path.normcase(d) in running_dirs
        out.append(c)
    # The folder SIC Laser PC runs from is the best hint; then 32-bit DLLs; then where it was found.
    out.sort(key=lambda c: (not c["running"], c["bits"] != 32, "settings" not in c["sources"], c["dir"].lower()))
    return out


def suggestions(cfg: AppConfig, candidates: List[Dict]) -> List[Dict]:
    """Settings the search can fill in: {key, value, why}; only where they differ from now."""
    if not candidates:
        return []
    best, laser, out = candidates[0], cfg.v["laser"], []
    if os.path.normcase(best["dir"]) != os.path.normcase(laser["ezcad_dir"] or ""):
        out.append({"key": "laser.ezcad_dir", "value": best["dir"],
                    "why": "MarkEzd.dll (%s-bit), found: %s" % (best["bits"] or "?", ", ".join(best["sources"]))})
    for k in ("calling_convention", "string_encoding"):
        v = best["hints"].get(k)
        if v and v != laser[k]:
            out.append({"key": "laser." + k, "value": v, "why": "from %s" % os.path.basename(best["header"])})
    exes = best["exes"]
    if exes and sorted(n.lower() for n in exes) != sorted(n.lower() for n in laser["board_owner_processes"]):
        out.append({"key": "laser.board_owner_processes", "value": exes,
                    "why": "programs in that folder (while one runs, the agent leaves the laser alone)"})
    return out


# ------------------------------------------------------------------------------ editing the settings file

def _defaults_flat() -> Dict[str, Any]:
    flat = {}
    for sec, v in _strip_comments(DEFAULTS).items():
        if isinstance(v, dict):
            for k, val in v.items():
                flat["%s.%s" % (sec, k)] = val
        else:
            flat[sec] = v
    return flat


def _help(key: str) -> str:
    sec, _, name = key.rpartition(".")
    block = DEFAULTS.get(sec, DEFAULTS) if sec else DEFAULTS
    return block.get("_" + name) or block.get(HELP_ALIAS.get(key, ""), "") or ""


def view(cfg: AppConfig) -> List[Dict]:
    """The settings for the screen, by section: {section, items: [{key, value, type, help, unclear, editable}]}."""
    unclear = {k for k, _v, _w in cfg.unclear()}
    sections: Dict[str, List[Dict]] = {}
    for key, default in _defaults_flat().items():
        sec, _, name = key.rpartition(".")
        value = cfg.v[sec][name] if sec else cfg.v[name]
        if key == "security.api_key" or key in SECRET:
            value = MASK if value else ""
        typ = (NULLABLE[key].__name__ + "?") if key in NULLABLE else type(default).__name__
        sections.setdefault(sec or "general", []).append({
            "key": key, "value": value, "type": typ, "help": _help(key), "choices": CHOICES.get(key),
            "unclear": key in unclear, "editable": key not in READ_ONLY, "secret": key in SECRET})
    return [{"section": s, "items": items} for s, items in sections.items()]


def _coerce(key: str, value: Any, default: Any) -> Any:
    if key in NULLABLE:
        if value in (None, ""):
            return None
        return NULLABLE[key](value)
    if isinstance(default, bool):
        if isinstance(value, bool):
            return value
        raise ValueError("%s must be true or false" % key)
    if isinstance(default, int):
        return int(value)
    if isinstance(default, float):
        return float(value)
    if isinstance(default, list):
        items = value if isinstance(value, list) else str(value).split(",")
        return [str(x).strip() for x in items if str(x).strip()]
    if isinstance(default, str):
        if not isinstance(value, str):
            raise ValueError("%s must be text" % key)
        return value.strip()
    if key == "laser.io_signals":
        from .common import io_signals

        return io_signals.normalize(value)
    raise ValueError("%s cannot be changed here" % key)


def save_settings(path: str, changes: Dict[str, Any]) -> AppConfig:
    """Write CHANGES ({dotted key: value}) into the settings file; the comments stay.

    Checked first: known, editable keys of the right type, and a file the program can still start
    with. The previous file is kept as <file>.bak. Takes effect after a restart.
    """
    with _SAVE_LOCK:  # two saves at once: one after the other, neither change lost
        return _save_settings(path, changes)


_SAVE_LOCK = threading.Lock()


def _save_settings(path: str, changes: Dict[str, Any]) -> AppConfig:
    if not isinstance(changes, dict):
        raise ValueError("changes must be {setting: value}")
    defaults = _defaults_flat()
    raw, _lone = read_settings_file(path)  # saving writes the paths back with \\
    new = copy.deepcopy(raw)
    for key, value in changes.items():
        if key not in defaults:
            raise ValueError("unknown setting %s" % key)
        if key in READ_ONLY:
            raise ValueError("%s cannot be changed here (edit the settings file on the laser PC)" % key)
        if key in SECRET and value == MASK:
            continue  # shown masked, not changed
        try:
            v = _coerce(key, value, defaults[key])
        except (TypeError, ValueError) as e:
            raise ValueError("%s: %s" % (key, e)) from None
        if key in CHOICES and v not in CHOICES[key]:
            raise ValueError("%s must be one of %s" % (key, ", ".join(CHOICES[key])))
        sec, _, name = key.rpartition(".")
        (new.setdefault(sec, {}) if sec else new)[name] = v
    cfg = AppConfig(path, new)
    cfg.check_values()  # raises on settings the program could not start with (types, ports)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(new, f, indent=2, ensure_ascii=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())  # on disk before it replaces the old file (power cut at the machine)
    if os.path.exists(path):
        shutil.copy2(path, path + ".bak")
    os.replace(tmp, path)  # one step: the file is never missing or half written
    return cfg


__all__ = ["checks", "find_ezcad", "suggestions", "view", "save_settings", "header_hints", "UNCLEAR"]
