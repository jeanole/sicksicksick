"""laserportal.exe: everything the laser PC needs, in one program.

    laserportal.exe init           first start: settings file, data folder, admin user
    laserportal.exe check          what is set up, what is found, what is still unclear
    laserportal.exe run            agent + portal, opens the browser (what the station starts at logon)
    laserportal.exe install        start at logon (Startup folder) and nightly backup (scheduled task)
    laserportal.exe uninstall      remove both again
    laserportal.exe smoke-test ... milestone 1 smoke test (tools/smoke_test.py; --ezcad-dir from the settings)
    laserportal.exe check-header F compare the SDK header with what the agent calls
    laserportal.exe demo           simulated laser with sample orders, to try the portal
    laserportal.exe create-user NAME --role operator
    laserportal.exe backup         copy database and templates to backup.dir now
    laserportal.exe agent | portal one part only (run starts both)

All commands read laserportal.json next to the program (or --config FILE).
"""

from __future__ import annotations

import argparse
import getpass
import importlib.util
import logging
import os
import socket
import struct
import subprocess
import sys
import threading
import time
from typing import List, Optional

from . import __version__

log = logging.getLogger("laserportal")
FROZEN = getattr(sys, "frozen", False)


def program_dir() -> str:
    return os.path.dirname(sys.executable) if FROZEN else os.getcwd()


def default_config_path() -> str:
    return os.path.join(program_dir(), "laserportal.json")


def self_command(*args: str) -> List[str]:
    """Command line that runs this program again with other arguments."""
    if FROZEN:
        return [sys.executable] + list(args)
    return [sys.executable, "-m", "laserportal"] + list(args)


def load(path: str):
    from .app_config import AppConfig

    if not os.path.isfile(path):
        sys.exit("No settings file at %s.\nRun 'laserportal.exe init' first." % path)
    try:
        cfg = AppConfig.load(path)
    except ValueError as e:
        sys.exit("Settings file %s: %s" % (path, e))
    os.makedirs(os.path.join(cfg.data_dir, "templates"), exist_ok=True)
    os.makedirs(os.path.join(cfg.data_dir, "logs"), exist_ok=True)
    return cfg


def setup_logging(cfg, name: str) -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[logging.StreamHandler(),
                  logging.FileHandler(os.path.join(cfg.data_dir, "logs", name + ".log"), encoding="utf-8")])


# ------------------------------------------------------------------------------------ init / check

def cmd_init(path: str, admin_user: Optional[str] = None, admin_password: Optional[str] = None) -> None:
    from .app_config import AppConfig
    from .backend.auth import Auth
    from .backend.db import Database

    if os.path.isfile(path):
        print("Settings file exists: %s (left as it is)" % path)
    else:
        AppConfig.write_default(path)
        print("Settings file written: %s" % path)
    cfg = load(path)
    db = Database(cfg.portal().db_path)
    with db.connect() as conn:
        n = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin' AND active = 1").fetchone()[0]
    if n:
        print("An admin user exists already.")
    else:
        if admin_user and admin_password:
            name, pw = admin_user, admin_password
        else:
            print("Create the first admin user.")
            name = input("User name [admin]: ").strip() or "admin"
            while True:
                pw = getpass.getpass("Password (8+ characters): ")
                if len(pw) >= 8 and pw == getpass.getpass("Repeat: "):
                    break
                print("Too short, or the two did not match.")
        Auth(db, 12).create_user(name, pw, "admin")
        print("Admin %s created." % name)
    print("\nNext: edit %s (values marked UNCLEAR), then run 'laserportal.exe check'." % path)


def _dll_bits(path: str) -> Optional[int]:
    try:
        with open(path, "rb") as f:
            head = f.read(4096)
        pe = struct.unpack_from("<I", head, 0x3C)[0]
        machine = struct.unpack_from("<H", head, pe + 4)[0]
        return {0x14C: 32, 0x8664: 64}.get(machine)
    except (OSError, struct.error):
        return None


def _port_free(port: int) -> bool:
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def cmd_check(path: str) -> int:
    from .agent.system import make_board_owner_check
    from .backend.db import Database

    cfg = load(path)
    problems = 0

    def line(ok, text):
        nonlocal problems
        mark = {True: "ok  ", False: "FAIL", None: "note"}[ok]
        if ok is False:
            problems += 1
        print("  %s  %s" % (mark, text))

    print("laserportal %s, Python %s %d-bit, settings %s\n" % (__version__, sys.version.split()[0],
                                                              struct.calcsize("P") * 8, cfg.path))
    laser = cfg.v["laser"]
    print("Laser")
    line(True if laser["driver"] in ("ezcad", "mock") else False, "driver: %s" % laser["driver"])
    if laser["driver"] == "ezcad":
        d = cfg.find_ezcad_dir()
        dll = os.path.join(d, laser["dll_name"]) if d else ""
        if not d:
            line(False, "MarkEzd.dll not found: set laser.ezcad_dir to the SIC Laser PC folder")
        else:
            bits = _dll_bits(dll)
            line(True, "DLL: %s%s" % (dll, "" if laser["ezcad_dir"] else " (found automatically)"))
            line(bits == 32 if bits else None, "DLL is %s-bit" % (bits or "?"))
            line(struct.calcsize("P") == 4, "this program is %d-bit (the DLL needs 32-bit)" % (struct.calcsize("P") * 8))
            headers = [os.path.join(d, n) for n in ("MarkEzdDll.h", "MarkEzd.h") if os.path.isfile(os.path.join(d, n))]
            line(None, "SDK header: %s" % (headers[0] + " -> run 'laserportal.exe check-header'" if headers
                                          else "not in that folder (ask SIC Marking for the SDK)"))
        owner = make_board_owner_check(laser["board_owner_processes"])()
        line(None if owner else True, "SIC Laser PC is %s" % ("running (%s): the agent will not connect" % owner
                                                               if owner else "not running"))
    print("\nProgram")
    for mod in ("laserportal.agent.api", "laserportal.agent.driver_host", "laserportal.backend.app",
                "laserportal.backend.agent_client", "laserportal.demo"):
        try:
            importlib.import_module(mod)
        except Exception as e:  # noqa: BLE001 - a broken build must show here, not at start
            line(False, "%s cannot be loaded: %s" % (mod, e))
            break
    else:
        line(True, "all parts load")
    print("\nStation")
    st = cfg.v["station"]
    for p in (st["port"], st["agent_port"]):
        line(True if _port_free(int(p)) else None, "port %s %s" % (p, "free" if _port_free(int(p))
                                                                   else "in use (laserportal already running?)"))
    db = Database(cfg.portal().db_path)
    with db.connect() as conn:
        admins = conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin' AND active = 1").fetchone()[0]
        users = conn.execute("SELECT COUNT(*) FROM users WHERE active = 1").fetchone()[0]
    line(admins > 0, "%d user(s), %d admin(s)%s" % (users, admins, "" if admins else ": run 'laserportal.exe init'"))
    line(bool(cfg.v["security"]["api_key"]), "API key %s" % ("set" if cfg.v["security"]["api_key"] else
                                                            "missing: run 'laserportal.exe init' or set security.api_key"))
    print("  data: %s" % cfg.data_dir)
    unclear = cfg.unclear()
    print("\nStill to confirm on site (docs/milestone1-record.md)")
    for key, value, why in unclear:
        print("  -     %-28s %s" % (key, why))
    if not unclear:
        print("  nothing")
    print("\n%s" % ("Ready." if problems == 0 else "%d problem(s) above." % problems))
    return 1 if problems else 0


# ------------------------------------------------------------------------------------ run

def _process_alive(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes

        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        k32.GetExitCodeProcess(h, ctypes.byref(code))
        k32.CloseHandle(h)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _exit_with_parent() -> None:
    """The agent must not outlive 'laserportal.exe run': it would keep the laser board."""
    pid = int(os.environ.get("LASERPORTAL_PARENT_PID", "0") or 0)
    if not pid:
        return

    def watch():
        while _process_alive(pid):
            time.sleep(2)
        log.warning("the program that started the agent has ended; agent stops")
        os._exit(0)  # the DLL's child process ends with its pipes

    threading.Thread(target=watch, name="parent-watch", daemon=True).start()


def run_agent(cfg) -> None:
    from .agent.__main__ import run as agent_run

    _exit_with_parent()
    agent_run(cfg.agent())


def run_portal(cfg, open_browser: bool = False) -> None:
    import uvicorn

    from .backend.__main__ import build
    from .backend.app import create_app

    pc = cfg.portal()
    _db, auth, portal = build(pc)
    portal.start_background()
    app = create_app(portal, auth, pc.station_hosts, secure_cookie=bool(pc.ssl_certfile))
    if open_browser:
        import webbrowser

        scheme = "https" if pc.ssl_certfile else "http"
        threading.Timer(2.0, webbrowser.open, args=("%s://127.0.0.1:%d" % (scheme, pc.port),)).start()
    uvicorn.run(app, host=pc.host, port=pc.port, ssl_certfile=pc.ssl_certfile, ssl_keyfile=pc.ssl_keyfile,
                log_level="info")


def cmd_run(path: str) -> None:
    """Agent as a child process (32-bit DLL side), portal in this process; restarts the agent if it ends."""
    cfg = load(path)
    setup_logging(cfg, "portal")
    if not cfg.v["security"]["api_key"]:
        sys.exit("security.api_key is empty: run 'laserportal.exe init'.")
    stop = threading.Event()
    state = {"proc": None}

    def supervise():
        while not stop.is_set():
            env = dict(os.environ, LASERPORTAL_PARENT_PID=str(os.getpid()))
            state["proc"] = subprocess.Popen(self_command("agent", "--config", cfg.path), env=env)
            log.info("agent started (pid %s)", state["proc"].pid)
            while state["proc"].poll() is None and not stop.is_set():
                time.sleep(0.5)
            if stop.is_set():
                break
            log.warning("agent ended with code %s; restarting in 5 s", state["proc"].returncode)
            stop.wait(5)

    import signal

    def on_signal(_signum, _frame):
        raise KeyboardInterrupt  # runs the finally below, which stops the agent

    for name in ("SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), on_signal)
    threading.Thread(target=supervise, name="agent-supervisor", daemon=True).start()
    try:
        run_portal(cfg, open_browser=bool(cfg.v["station"]["open_browser"]))
    finally:
        stop.set()
        p = state["proc"]
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()


# ------------------------------------------------------------------------------------ install

def _startup_file() -> str:
    appdata = os.environ.get("APPDATA", "")
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "LaserPortal.cmd")


def cmd_install(path: str) -> int:
    """Start at logon via the Startup folder (no admin rights, works on Windows 7); backup via schtasks."""
    if sys.platform != "win32":
        sys.exit("install only works on the laser PC (Windows)")
    cfg = load(path)
    cmd = subprocess.list2cmdline(self_command("run", "--config", cfg.path))
    with open(_startup_file(), "w", encoding="utf-8") as f:
        f.write('@echo off\r\ncd /d "%s"\r\nstart "LaserPortal" %s\r\n' % (program_dir(), cmd))
    print("Starts at logon of %s: %s" % (os.environ.get("USERNAME", "this user"), _startup_file()))
    b = cfg.v["backup"]
    if b["dir"]:
        tr = subprocess.list2cmdline(self_command("backup", "--config", cfg.path))
        r = subprocess.run(["schtasks", "/Create", "/F", "/TN", "LaserPortal Backup", "/SC", "DAILY",
                            "/ST", b["time"], "/TR", tr], capture_output=True, text=True)
        print(("Nightly backup at %s to %s" % (b["time"], b["dir"])) if r.returncode == 0
              else "Backup task not created: %s" % (r.stderr or r.stdout).strip())
    else:
        print("No nightly backup: backup.dir is empty in the settings.")
    return 0


def cmd_uninstall() -> int:
    if os.path.isfile(_startup_file()):
        os.remove(_startup_file())
        print("Removed %s" % _startup_file())
    if sys.platform == "win32":
        subprocess.run(["schtasks", "/Delete", "/F", "/TN", "LaserPortal Backup"], capture_output=True)
        print("Removed the backup task (if there was one).")
    return 0


# ------------------------------------------------------------------------------------ tools

def _smoke_module():
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    spec = importlib.util.spec_from_file_location("smoke_test", os.path.join(base, "tools", "smoke_test.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cmd_smoke(path: str, args: List[str]) -> None:
    if os.path.isfile(path):
        os.environ["SMOKE_LOG_DIR"] = os.path.join(load(path).data_dir, "logs")  # not inside _internal
    if "--check-header" not in args and "--ezcad-dir" not in args and os.path.isfile(path):
        cfg = load(path)
        d = cfg.find_ezcad_dir()
        if d:
            args = ["--ezcad-dir", d] + args
        laser = cfg.v["laser"]
        if "--convention" not in args:
            args += ["--convention", laser["calling_convention"]]
        if laser["string_encoding"] == "ansi" and "--ansi" not in args:
            args.append("--ansi")
    mod = _smoke_module()
    sys.argv = ["smoke_test"] + args
    mod.main()


# ------------------------------------------------------------------------------------ menu (double-click)

MENU_TEXT = {
    "de": {"title": "LaserPortal %s – Laser-Markierportal SIC XLbox", "setup": "Ersteinrichtung (Einstellungen, Admin)",
           "start": "Portal starten", "check": "Prüfen: DLL, Einstellungen, was noch unklar ist",
           "edit": "Einstellungen in Notepad öffnen", "smoke": "Meilenstein 1: Smoke-Test (geführt)",
           "header": "Meilenstein 1: SDK-Header prüfen", "install": "Beim Anmelden automatisch starten + nächtliche Sicherung",
           "uninstall": "Autostart und Sicherung entfernen", "demo": "Ausprobieren ohne Laser (Demo)",
           "quit": "Beenden", "choice": "Auswahl", "enter": "Weiter mit Enter …",
           "need_setup": "Noch nicht eingerichtet: zuerst 1 wählen.", "header_path": "Pfad zu MarkEzdDll.h oder MarkEzd.h",
           "ezd": "Pfad zu einer .ezd-Datei für ein PROBETEIL (leer = nur Initialisieren)",
           "obj": "Name eines Textobjekts darin (leer = Text nicht ändern)", "text": "Text zum Markieren [SMOKE-01]",
           "lang": "Sprache / Language: d = Deutsch, e = English [d]"},
    "en": {"title": "LaserPortal %s – laser marking portal SIC XLbox", "setup": "First-time setup (settings, admin)",
           "start": "Start the portal", "check": "Check: DLL, settings, what is still unclear",
           "edit": "Open the settings in Notepad", "smoke": "Milestone 1: smoke test (guided)",
           "header": "Milestone 1: check the SDK header", "install": "Start at logon + nightly backup",
           "uninstall": "Remove autostart and backup", "demo": "Try it without the laser (demo)",
           "quit": "Quit", "choice": "Choice", "enter": "Press Enter to go on …",
           "need_setup": "Not set up yet: choose 1 first.", "header_path": "Path to MarkEzdDll.h or MarkEzd.h",
           "ezd": "Path to an .ezd file for a SCRAP PART (empty = only initialise)",
           "obj": "Name of a text object in it (empty = do not change text)", "text": "Text to mark [SMOKE-01]",
           "lang": "Language: d = Deutsch, e = English [d]"},
}


def _ask(prompt: str) -> str:
    try:
        return input(prompt + ": ").strip().strip('"')
    except EOFError:
        return ""


def menu(path: str) -> None:
    """What a double-click on laserportal.exe shows: no command line needed."""
    lang = "en" if _ask(MENU_TEXT["de"]["lang"]).lower().startswith("e") else "de"
    t = MENU_TEXT[lang]
    items = [("1", "setup"), ("2", "start"), ("3", "check"), ("4", "edit"), ("5", "header"), ("6", "smoke"),
             ("7", "install"), ("8", "uninstall"), ("9", "demo"), ("0", "quit")]
    while True:
        print("\n" + t["title"] % __version__ + "\n" + "=" * 60)
        for key, name in items:
            print("  %s  %s" % (key, t[name]))
        choice = _ask("\n" + t["choice"])
        if choice == "0":
            return
        if choice not in dict(items):
            continue
        needs_setup = choice in ("2", "3", "4", "6", "7")
        if needs_setup and not os.path.isfile(path):
            print(t["need_setup"])
            continue
        try:
            if choice == "1":
                cmd_init(path)
            elif choice == "2":
                print("http://127.0.0.1:%s  (Ctrl+C / Fenster schließen = stop)" % load(path).v["station"]["port"])
                cmd_run(path)
            elif choice == "3":
                cmd_check(path)
            elif choice == "4":
                subprocess.Popen(["notepad.exe", path] if sys.platform == "win32" else ["xdg-open", path])
            elif choice == "5":
                f = _ask(t["header_path"])
                if f:
                    _smoke_module().check_header(f)
            elif choice == "6":
                args = []
                ezd = _ask(t["ezd"])
                if ezd:
                    args += ["--ezd", ezd]
                    obj = _ask(t["obj"])
                    if obj:
                        args += ["--text-object", obj, "--text", _ask(t["text"]) or "SMOKE-01"]
                cmd_smoke(path, args)
            elif choice == "7":
                cmd_install(path)
            elif choice == "8":
                cmd_uninstall()
            elif choice == "9":
                from .demo import main as demo_main

                demo_main(os.path.join(program_dir(), "demo-data"), open_browser=True)
        except SystemExit as e:  # a command that stops with a message must not close the window
            if e.code not in (None, 0):
                print(e.code if isinstance(e.code, str) else "")
        except KeyboardInterrupt:
            pass
        _ask(t["enter"])


def main(argv: Optional[List[str]] = None) -> None:
    import multiprocessing

    multiprocessing.freeze_support()  # the DLL's child process starts this program again
    p = argparse.ArgumentParser(prog="laserportal", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None, help="settings file (default: laserportal.json next to the program)")
    p.add_argument("--version", action="version", version="laserportal %s" % __version__)
    sub = p.add_subparsers(dest="cmd")
    for name in ("init", "check", "run", "agent", "portal", "install", "uninstall", "backup"):
        sp = sub.add_parser(name)
        sp.add_argument("--config", default=None)
        if name == "init":
            sp.add_argument("--admin-user", help="create this admin without asking (installers, tests)")
            sp.add_argument("--admin-password")
    sp = sub.add_parser("demo")
    sp.add_argument("--dir", default=os.path.join(program_dir(), "demo-data"))
    sp = sub.add_parser("create-user")
    sp.add_argument("--config", default=None)
    sp.add_argument("username")
    sp.add_argument("--role", choices=("viewer", "operator", "admin"), required=True)
    sp.add_argument("--language", choices=("de", "en"), default="de")
    sub.add_parser("smoke-test", help="milestone 1 smoke test; its own options follow (smoke-test --help)")
    sp = sub.add_parser("check-header")
    sp.add_argument("header")

    raw = list(sys.argv[1:] if argv is None else argv)
    if "smoke-test" in raw:  # everything after it belongs to the smoke test, unchanged
        i = raw.index("smoke-test")
        pre = p.parse_args(raw[:i])
        cmd_smoke(os.path.abspath(pre.config or default_config_path()), raw[i + 1:])
        return
    args, extra = p.parse_known_args(raw)
    path = os.path.abspath(getattr(args, "config", None) or default_config_path())
    if args.cmd is None:
        menu(path)  # double-click: a numbered menu instead of commands
        return
    if args.cmd == "init":
        cmd_init(path, args.admin_user, args.admin_password)
    elif args.cmd == "check":
        code = cmd_check(path)
        sys.exit(code)
    elif args.cmd == "run":
        cmd_run(path)
    elif args.cmd == "agent":
        cfg = load(path)
        run_agent(cfg)
    elif args.cmd == "portal":
        cfg = load(path)
        setup_logging(cfg, "portal")
        run_portal(cfg)
    elif args.cmd == "install":
        sys.exit(cmd_install(path))
    elif args.cmd == "uninstall":
        sys.exit(cmd_uninstall())
    elif args.cmd == "backup":
        from .backend.__main__ import cmd_backup

        cfg = load(path)
        cmd_backup(cfg.portal(), argparse.Namespace(to=None))
    elif args.cmd == "create-user":
        from .backend.__main__ import cmd_create_user

        cfg = load(path)
        cmd_create_user(cfg.portal(), argparse.Namespace(username=args.username, role=args.role,
                                                         language=args.language, password=None))
    elif args.cmd == "demo":
        from .demo import main as demo_main

        demo_main(args.dir, open_browser=True)
    elif args.cmd == "check-header":
        mod = _smoke_module()
        sys.exit(1 if mod.check_header(args.header) else 0)


if __name__ == "__main__":
    main()
