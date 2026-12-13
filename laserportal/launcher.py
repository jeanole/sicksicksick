"""sickshitserver.exe: everything the laser PC needs, in one program.

    sickshitserver.exe init           first start: settings file, data folder, admin user
    sickshitserver.exe check          what is set up, what is found, what is still unclear
    sickshitserver.exe run            agent + portal, opens the browser (what the station starts at logon)
    sickshitserver.exe run --defensive   the same, but the laser board is left alone until someone connects
                                      at the station: SIC Laser PC can use the laser meanwhile
    sickshitserver.exe install        start at logon (Startup folder) and nightly backup (scheduled task)
    sickshitserver.exe install --defensive   start at logon with 'run --defensive'
    sickshitserver.exe uninstall      remove both again
    sickshitserver.exe smoke-test ... milestone 1 smoke test (tools/smoke_test.py; --ezcad-dir from the settings)
    sickshitserver.exe check-header F compare the SDK header with what the agent calls
    sickshitserver.exe demo           simulated laser with sample orders, to try the portal
    sickshitserver.exe create-user NAME --role operator
    sickshitserver.exe backup         copy database and templates to backup.dir now
    sickshitserver.exe agent | portal one part only (run starts both)

All commands read sickshitserver.json next to the program (or --config FILE).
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

from . import __version__, crashreport, oscmd

log = logging.getLogger("laserportal")
FROZEN = getattr(sys, "frozen", False)


def program_dir() -> str:
    return os.path.dirname(sys.executable) if FROZEN else os.getcwd()


def default_config_path() -> str:
    path = os.path.join(program_dir(), "sickshitserver.json")
    old = os.path.join(program_dir(), "laserportal.json")  # written by 0.1.0, before the rename
    return old if not os.path.isfile(path) and os.path.isfile(old) else path


def self_command(*args: str) -> List[str]:
    """Command line that runs this program again with other arguments."""
    if FROZEN:
        return [sys.executable] + list(args)
    return [sys.executable, "-m", "laserportal"] + list(args)


def load(path: str):
    from .app_config import AppConfig

    if not os.path.isfile(path):
        sys.exit("No settings file at %s.\nRun 'sickshitserver.exe init' first." % path)
    try:
        cfg = AppConfig.load(path)
    except ValueError as e:
        sys.exit("Settings file %s: %s" % (path, e))
    os.makedirs(os.path.join(cfg.data_dir, "templates"), exist_ok=True)
    os.makedirs(os.path.join(cfg.data_dir, "logs"), exist_ok=True)
    return cfg


def rotating_log(path: str) -> logging.Handler:
    """A log file that is moved to .1 (up to .5) at 5 MB: a PC that runs for months must not fill its disk."""
    import logging.handlers

    return logging.handlers.RotatingFileHandler(path, maxBytes=5_000_000, backupCount=5, encoding="utf-8")


def quiet_http_client_logs() -> None:
    """The portal asks the agent every few seconds; a line per request would bury what matters in the
    log. Problems of those requests are still logged (WARNING and above), and by the portal itself."""
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


def setup_logging(cfg, name: str) -> None:
    log_dir = os.path.join(cfg.data_dir, "logs")
    # First: the console handler below then writes into the copy (NAME-console.log) as well.
    crashreport.capture_console(log_dir, name)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[logging.StreamHandler(), rotating_log(os.path.join(log_dir, name + ".log"))])
    quiet_http_client_logs()
    crashreport.install(log_dir, name)


def start_crash_reports(cfg):
    """The portal sends the crash reports of both processes (settings "report")."""
    v = getattr(cfg, "v", None) or {}
    return crashreport.Sender(v.get("report") or {}, os.path.join(cfg.data_dir, "logs"),
                              secrets=[(v.get("security") or {}).get("api_key", "")],
                              extra_logs=[_startup_log_path()], where=cfg.data_dir).start()


def report_agent_end(cfg, code, ran_s: float) -> None:
    """The agent ended by itself: a crash report with its last console lines and any fatal error dump."""
    if crashreport.quiet_exit(code):
        return
    log_dir = os.path.join(cfg.data_dir, "logs")
    dump = crashreport.last_dump(os.path.join(log_dir, "agent-crash.log"))
    console = crashreport.tail_lines(os.path.join(log_dir, "agent-console.log"), 120)
    title = "agent ended unexpectedly (exit code %s) after %.0f s" % (crashreport.describe_exit(code), ran_s)
    details = ("Fatal error dump (agent-crash.log):\n" + dump + "\n\n" if dump else "") \
        + "Last lines of the agent's console (agent-console.log):\n" + (console or "-")
    crashreport.report("crash", title, details, signature="agent-exit-%s" % code, process="agent")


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
    print("\nNext: edit %s (values marked UNCLEAR), then run 'sickshitserver.exe check'." % path)


def cmd_check(path: str) -> int:
    """What is set up, what is found, what is still unclear (the same checks as the Settings screen)."""
    from .station_setup import checks

    cfg = load(path)
    print("sickshitserver %s, Python %s %d-bit, settings %s\n" % (__version__, sys.version.split()[0],
                                                                 struct.calcsize("P") * 8, cfg.path))
    problems, group = 0, None
    for c in checks(cfg):
        if c["group"] != group:
            group = c["group"]
            title = "Still to confirm on site (docs/milestone1-record.md)" if group == "To confirm on site" else group
            print(title if group == "Laser" else "\n" + title)
        if group == "To confirm on site":
            print("  -     %s" % c["text"])
            continue
        if c["ok"] is False:
            problems += 1
        print("  %s  %s" % ({True: "ok  ", False: "FAIL", None: "note"}[c["ok"]], c["text"]))
    print("  data: %s" % cfg.data_dir)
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
    """The agent must not outlive 'sickshitserver.exe run': it would keep the laser board."""
    pid = int(os.environ.get("LASERPORTAL_PARENT_PID", "0") or 0)
    if not pid:
        return

    handle = None
    if sys.platform == "win32":
        import ctypes

        # A handle opened now keeps the parent's process id from being given to another process
        # (asking by id every few seconds could find an unrelated program and never stop).
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        handle = k32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            log.warning("the program that started the agent is already gone; agent stops")
            os._exit(0)

    def watch():
        if handle:
            k32.WaitForSingleObject(handle, 0xFFFFFFFF)  # INFINITE: returns when the parent ends
        else:
            while _process_alive(pid):
                time.sleep(2)
        log.warning("the program that started the agent has ended; agent stops")
        os._exit(0)  # the DLL's child process ends with its pipes (and stops the laser)

    threading.Thread(target=watch, name="parent-watch", daemon=True).start()


def console_no_quick_edit() -> None:
    """Windows 10's console window stops every program writing to it while text is selected, and one
    click into the window starts a selection ("QuickEdit"): the portal and the agent would stand
    still at their next line, without any error, until someone presses Enter there. Switch it off for
    this window. Never fatal: no console (started hidden), Windows 7, or not Windows."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        k32 = ctypes.windll.kernel32
        k32.GetStdHandle.restype = ctypes.c_void_p
        k32.GetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        k32.SetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        h = k32.GetStdHandle(-10)  # STD_INPUT_HANDLE
        mode = ctypes.c_ulong()
        if not h or not k32.GetConsoleMode(h, ctypes.byref(mode)):
            return  # no console window
        new = (mode.value & ~0x0040) | 0x0080  # ENABLE_QUICK_EDIT_MODE off; ENABLE_EXTENDED_FLAGS: it counts
        if new != mode.value:
            k32.SetConsoleMode(h, new)
    except Exception as e:  # noqa: BLE001
        log.debug("console mode not changed: %s", e)


def run_agent(cfg, defensive: bool = False) -> None:
    from .agent.__main__ import run as agent_run

    console_no_quick_edit()
    _exit_with_parent()
    ac = cfg.agent()
    if defensive:  # 'run --defensive': the board is opened only when someone connects at the station
        ac.auto_connect = False
        ac.defensive = True
    agent_run(ac)


def find_console(cfg):
    """The console window to hide while the server runs (settings station.hide_console), or None:
    no window, switched off, or a command prompt shares it (the program was typed there). Asked
    before the agent is started: it writes to the same window."""
    if sys.platform != "win32":
        return None
    from .tray import Console

    console = Console.find()
    if console is not None and not (console.own and cfg.v["station"].get("hide_console", True)):
        console.own = False
    return console


def web_url(host: str, port: int, scheme: str = "http") -> str:
    """http://host, with :port only when it is not the standard one (80, or 443 for https)."""
    standard = 443 if scheme == "https" else 80
    return "%s://%s%s" % (scheme, host, "" if int(port) == standard else ":%d" % int(port))


def lan_urls(host: str, port: int, mdns_name: str = "", scheme: str = "http") -> List[str]:
    """Addresses office PCs use; none when the portal only listens on this PC."""
    if host in ("127.0.0.1", "::1", "localhost"):
        return []
    urls = []
    if mdns_name:
        urls.append(web_url(mdns_name.lower() + ".local", port, scheme))
    urls.append(web_url(socket.gethostname(), port, scheme))
    return urls


def port_taken_message(port: int, error: Exception) -> str:
    other = 8700 if port != 8700 else port + 10  # never suggest the port that is taken
    return ("Port %d is already in use by another program on this PC (%s).\n"
            "Either end that program, or give the portal another port: station.port in %s.json "
            "or on the Settings screen, e.g. %d (addresses then end in :%d)."
            % (port, error, APP_NAME.lower(), other, other))


def listen_sockets(port: int, v4: str = "0.0.0.0", v6: Optional[str] = "::") -> List[socket.socket]:
    """The portal on the LAN: IPv4 and, where the PC has it, IPv6 as well.

    Windows resolves a PC's name (http://LASERPC) to its IPv6 addresses first; with IPv4
    only, a client would wait for IPv6 to time out before trying IPv4 (some never do).
    """
    s4 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s4.bind((v4, port))
    except OSError:
        s4.close()
        raise
    socks = [s4]
    if v6 and socket.has_ipv6:
        s6 = None
        try:
            # Creating the socket fails too where IPv6 is switched off: not "port in use".
            s6 = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
            s6.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)  # IPv4 has its own socket
            s6.bind((v6, port))
            socks.append(s6)
        except OSError as e:  # no IPv6 on this PC: IPv4 alone is fine
            log.info("portal on IPv4 only: %s", e)
            if s6 is not None:
                s6.close()
    return socks


def serve(app, host: str, port: int, url: str, ssl_certfile=None, ssl_keyfile=None,
          log_level: str = "info", open_browser: bool = False, mdns_name: str = "", console=None) -> bool:
    """Run the portal until it is stopped, with a tray icon on Windows (open / terminal / restart / end).

    CONSOLE (tray.Console): the program's console window. The tray menu shows and hides it; one
    that is this program's alone (console.own) is hidden once the tray icon is there.

    URL is this PC's own address (127.0.0.1: the only one that may fire the laser). When the portal
    listens on the LAN and MDNS_NAME is set, the name is announced as MDNS_NAME.local.
    Returns True when "restart" was chosen in the tray; the caller restarts once it has cleaned up.
    """
    import webbrowser

    import uvicorn

    console_no_quick_edit()
    # timeout_graceful_shutdown: an open portal page keeps a live event stream; without a limit
    # End / Restart would wait for it forever.
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, ssl_certfile=ssl_certfile,
                                           ssl_keyfile=ssl_keyfile, log_level=log_level,
                                           timeout_graceful_shutdown=3,
                                           log_config=crashreport.uvicorn_log_config()))
    wanted = {"restart": False}

    def stop(restart: bool) -> None:
        wanted["restart"] = restart
        server.should_exit = True

    if hasattr(app, "state"):
        app.state.request_restart = lambda: stop(True)  # the Settings screen's "Restart now"
        app.state.request_stop = lambda: stop(False)  # an update: the helper takes over
    lan = lan_urls(host, port, mdns_name, url.split(":", 1)[0])
    mdns = {"responder": None}
    mdns_stop = threading.Event()
    if lan and mdns_name:
        from .mdns import Responder

        try:
            mdns["responder"] = Responder(mdns_name).start()
        except Exception as e:  # the portal stays reachable by the PC's name and IP
            log.warning("name %s.local not announced: %s; trying again every 30 s", mdns_name, e)
            lan = lan[1:]  # not shown as an address while it does not work

            def retry():  # e.g. no network address yet at logon: announce once there is one
                while not mdns_stop.wait(30):
                    try:
                        mdns["responder"] = Responder(mdns_name).start()
                        return
                    except Exception as e2:  # noqa: BLE001
                        log.debug("mdns: still not possible: %s", e2)

            threading.Thread(target=retry, name="mdns-retry", daemon=True).start()
    if lan:
        print("Office PCs: %s" % "  or  ".join(lan), flush=True)
    tray = None
    if sys.platform == "win32":
        from .tray import TrayIcon

        try:
            tray = TrayIcon(APP_NAME, "%s %s – %s" % (APP_NAME, __version__, lan[0] if lan else url),
                            lambda: webbrowser.open(url), lambda: stop(True), lambda: stop(False),
                            console=console).start()
        except Exception as e:  # the server runs without it
            log.warning("no tray icon: %s", e)
    browser = None
    hidden = False
    try:
        try:
            if host == "0.0.0.0":
                sockets = listen_sockets(port)  # LAN: IPv4 and IPv6
            elif host == "127.0.0.1":
                sockets = listen_sockets(port, v4=host, v6=None)
            else:
                sockets = None  # an unusual setting: uvicorn binds it itself
        except (OSError, OverflowError) as e:
            log.error("cannot listen on port %s: %s", port, e)  # the console may close at once
            sys.exit(port_taken_message(port, e))
        # Only once the port is this program's: with the port taken, the browser would open the
        # other program's page while the reason is only in startup-error.log.
        if open_browser and not os.environ.get(RESTARTED_ENV):  # a restart does not open a second tab
            browser = threading.Timer(2.0, webbrowser.open, args=(url,))
            browser.daemon = True
            browser.start()
        if tray and console is not None and console.own and console.visible:
            # Only with the icon: its menu is the way to get the window back (and to end the server).
            # Only now that the port is this program's: a start that fails must be seen.
            log.info("this window is hidden now: tray icon (next to the clock) > Show the terminal / "
                     "Terminal anzeigen; station.hide_console = false keeps it open")
            try:
                console.hide()
                hidden = True
            except Exception as e:  # noqa: BLE001 - the server runs with its window shown
                log.warning("console window not hidden: %s", e)
        if sockets:
            server.run(sockets=sockets)
        else:
            server.run()
    finally:
        if hidden and sys.exc_info()[0] is not None and not console.visible:
            try:
                console.show()  # ended by an error: the menu shows it in this window and waits for Enter
            except Exception:  # noqa: BLE001
                pass
        if browser is not None:
            browser.cancel()  # the server ended within its 2 s (e.g. uvicorn could not bind)
        if tray:
            tray.close()
        mdns_stop.set()
        if mdns["responder"]:
            mdns["responder"].stop()
    return wanted["restart"]


def run_portal(cfg, open_browser: bool = False, console=None) -> bool:
    """The portal in this process; True when a restart was asked for in the tray."""
    from .backend.__main__ import build, build_camera
    from .backend.app import create_app

    pc = cfg.portal()
    sender = start_crash_reports(cfg)
    _db, auth, portal = build(pc)
    portal.start_background()
    # Stopped however serve ends (Ctrl+C, port taken): from the menu, "start" again in the same
    # process would otherwise run a second recovery loop next to the first.
    try:
        app = create_app(portal, auth, pc.station_hosts, secure_cookie=bool(pc.ssl_certfile), settings_path=cfg.path,
                         log_dir=os.path.join(cfg.data_dir, "logs"), extra_logs=[_startup_log_path()],
                         camera=build_camera(pc, portal, picture_dir=os.path.join(cfg.data_dir, "logs", "camera")))
        url = web_url("127.0.0.1", pc.port, "https" if pc.ssl_certfile else "http")
        return serve(app, pc.host, pc.port, url, ssl_certfile=pc.ssl_certfile, ssl_keyfile=pc.ssl_keyfile,
                     open_browser=open_browser, mdns_name=pc.mdns_name, console=console)
    finally:
        portal.stop_background()
        sender.stop()


RESTARTED_ENV = "LASERPORTAL_RESTARTED"  # set for the new process: wait for the old one, no new browser tab
WAIT_PID_ENV = "LASERPORTAL_WAIT_PID"


def _restart_self(*args: str) -> None:
    """Start this program again with ARGS (same console); it waits until this process has ended."""
    env = dict(os.environ, **{RESTARTED_ENV: "1", WAIT_PID_ENV: str(os.getpid())})
    env.pop("LASERPORTAL_PARENT_PID", None)
    log.warning("restarting")
    subprocess.Popen(self_command(*args), env=env, cwd=os.getcwd())


def _wait_for_old_process(timeout: float = 30.0) -> None:
    """After a restart: the old process must have released the port and the laser board."""
    pid = int(os.environ.pop(WAIT_PID_ENV, "0") or 0)
    end = time.time() + timeout
    while pid and _process_alive(pid) and time.time() < end:
        time.sleep(0.2)


LOCK_FILE = "sickshitserver.lock"


def instance_lock(data_dir: str, wait: float = 0.0):
    """Hold the data folder for this process (portal database, templates, the laser board behind
    the agent): an open, locked file, or None if another running instance holds it. The OS lets go
    of it when the process ends, however it ends. WAIT: seconds to keep trying (after a restart,
    the old process may still be ending)."""
    os.makedirs(data_dir, exist_ok=True)
    f = open(os.path.join(data_dir, LOCK_FILE), "a+")
    end = time.time() + wait
    while True:
        try:
            f.seek(0)
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return f
        except OSError:
            if time.time() >= end:
                f.close()
                return None
            time.sleep(0.5)


def _take_instance_lock(cfg):
    """The lock, or stop with a message: started twice, the second program would open the laser
    board the first one is marking with, and run the portal's loops on the same database."""
    lock = instance_lock(cfg.data_dir, wait=30.0 if os.environ.get(RESTARTED_ENV) else 3.0)
    if lock is None:
        port = cfg.v["station"]["port"]
        sys.exit("%s is already running on this PC (data folder %s): open %s in the browser, or end it "
                 "(tray icon: End) before starting it again." % (APP_NAME, cfg.data_dir, web_url("127.0.0.1", port)))
    return lock


def cmd_run(path: str, defensive: bool = False) -> bool:
    """Agent as a child process (32-bit DLL side), portal in this process; restarts the agent if it ends.

    DEFENSIVE: the agent does not open the laser board by itself (not at its start, not when it is
    started again after it ended): SIC Laser PC can use the laser until someone connects at the station.
    Returns True when "restart" was chosen in the tray: everything is stopped, the caller starts anew.
    """
    cfg = load(path)
    setup_logging(cfg, "portal")
    if not cfg.v["security"]["api_key"]:
        sys.exit("security.api_key is empty: run 'sickshitserver.exe init'.")
    lock = _take_instance_lock(cfg)  # before the agent: it opens the board
    if FROZEN:
        from . import updater

        updater.at_start(updater.program_root())  # a swap of the program files its helper did not finish
        refresh_autostart(cfg.path)
    console = find_console(cfg)  # before the agent: it joins this console window
    os.environ.pop(DEFENSIVE_ENV, None)
    if defensive:
        os.environ[DEFENSIVE_ENV] = "1"
        log.warning("defensive start: the laser board is not opened until someone connects at the station")
    agent_args = ["agent", "--config", cfg.path] + (["--defensive"] if defensive else [])
    stop = threading.Event()
    state = {"proc": None}

    def supervise():
        delay = 5.0
        while not stop.is_set():
            env = dict(os.environ, LASERPORTAL_PARENT_PID=str(os.getpid()))
            started = time.time()
            try:
                state["proc"] = subprocess.Popen(self_command(*agent_args), env=env)
            except Exception:  # noqa: BLE001 - e.g. the exe quarantined or replaced: keep trying
                log.exception("agent could not be started; trying again in %.0f s", delay)
                stop.wait(delay)
                delay = min(delay * 2, 60.0)
                continue
            log.info("agent started (pid %s)", state["proc"].pid)
            while state["proc"].poll() is None and not stop.is_set():
                time.sleep(0.5)
            if stop.is_set() or stop.wait(1.0):  # ended because everything ends (window closed): no crash
                break
            report_agent_end(cfg, state["proc"].returncode, time.time() - started)
            # Ending again and again (port taken, broken DLL): wait longer each time, up to a minute;
            # after a run of more than a minute, from 5 s again.
            delay = 5.0 if time.time() - started > 60 else min(delay * 2, 60.0)
            log.warning("agent ended with code %s; restarting in %.0f s", state["proc"].returncode, delay)
            stop.wait(delay)

    import signal

    def on_signal(_signum, _frame):
        raise KeyboardInterrupt  # runs the finally below, which stops the agent

    for name in ("SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), on_signal)
    threading.Thread(target=supervise, name="agent-supervisor", daemon=True).start()
    restart = False
    try:
        restart = run_portal(cfg, open_browser=bool(cfg.v["station"]["open_browser"]), console=console)
    finally:
        stop.set()
        p = state["proc"]
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
        lock.close()  # the restarted program takes it next
    return restart


# ------------------------------------------------------------------------------------ install

APP_NAME = "SickShitServer"
OLD_APP_NAME = "LaserPortal"  # name of 0.1.0; install/uninstall clean up what it left behind


def _startup_file(name: str = APP_NAME) -> str:
    appdata = os.environ.get("APPDATA", "")
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup", name + ".cmd")


def _remove_old_install() -> None:
    if os.path.isfile(_startup_file(OLD_APP_NAME)):
        os.remove(_startup_file(OLD_APP_NAME))
        print("Removed %s" % _startup_file(OLD_APP_NAME))
    if sys.platform == "win32":
        subprocess.run(["schtasks", "/Delete", "/F", "/TN", OLD_APP_NAME + " Backup"], capture_output=True)


DEFENSIVE_FLAG = "--defensive"
DEFENSIVE_ENV = "LASERPORTAL_DEFENSIVE"  # set while 'run --defensive' runs: an update starts it that way again


def autostart_script(config_path: str, defensive: bool = False) -> str:
    """The batch file in the Startup folder. cmd.exe reads it in the console's (OEM) code page, not
    UTF-8: a folder like C:\\Users\\Jürgen must be written in it (the caller encodes), and a % in a
    path doubled. Every word of the start line is in quotes: unquoted, a folder like C:\\R&D or
    C:\\Laser(alt) would cut the line in two and nothing would start.

    Before the start: update\\recover.cmd, if an update's swap of the program files was cut off
    (power loss): it puts the files back, with the copy of the program in versions\\ (updater.recover).

    The window starts minimised (it is hidden once the tray icon is there). DEFENSIVE: 'run
    --defensive', the laser board is left to SIC Laser PC until someone connects at the station."""
    args = ["run", "--config", config_path] + ([DEFENSIVE_FLAG] if defensive else [])
    words = " ".join('"%s"' % w for w in self_command(*args))
    return ('@echo off\r\ncd /d "%s"\r\nif exist "update\\recover.cmd" call "update\\recover.cmd"\r\n'
            'start "%s" /min %s\r\n') % (program_dir().replace("%", "%%"), APP_NAME, words.replace("%", "%%"))


def refresh_autostart(config_path: str) -> bool:
    """A Startup file written by an earlier version, written again as this version writes it (the
    call of update\\recover.cmd, the quotes). Only one that is there and is this program's; never
    raises. True when it was rewritten."""
    if sys.platform != "win32" or not FROZEN:
        return False
    try:
        path = _startup_file()
        with open(path, "rb") as f:
            old = f.read()
        # A defensive autostart stays one, whichever way this run was started.
        new = autostart_script(config_path, ('"%s"' % DEFENSIVE_FLAG).encode("ascii") in old).encode("oem")
        if old == new or ('start "%s"' % APP_NAME).encode("ascii") not in old:
            return False
        # Only the start of this same program with this same settings file (a start by hand with
        # another --config must not change what starts at logon).
        for word in (sys.executable, config_path):
            if word.replace("%", "%%").encode("oem").lower() not in old.lower():
                return False
        with open(path + ".tmp", "wb") as f:
            f.write(new)
        os.replace(path + ".tmp", path)
        log.info("autostart file %s written again for this version", path)
        return True
    except (OSError, UnicodeError) as e:
        log.debug("autostart file not refreshed: %s", e)
        return False


AUTOSTART_MODES = ("off", "normal", "defensive")


def autostart_mode(config_path: str) -> str:
    """What the Startup folder does at logon: 'off' (no file), 'normal' ('run'), 'defensive'
    ('run --defensive'), or 'other': a file that starts another program or settings file."""
    try:
        with open(_startup_file(), "rb") as f:
            old = f.read()
    except OSError:
        return "off"
    if ('start "%s"' % APP_NAME).encode("ascii") not in old:
        return "other"
    try:
        for word in (self_command()[0], config_path):
            if word.replace("%", "%%").encode("oem").lower() not in old.lower():
                return "other"
    except UnicodeError:
        return "other"
    return "defensive" if ('"%s"' % DEFENSIVE_FLAG).encode("ascii") in old else "normal"


def set_autostart(config_path: str, mode: str) -> str:
    """Write or remove the Startup file (the Settings screen; 'install' also sets up the nightly
    backup and the firewall). Returns the mode now in place. ValueError: a mode that does not exist,
    or a folder a batch file cannot hold."""
    if mode not in AUTOSTART_MODES:
        raise ValueError("autostart: off, normal or defensive")
    path = _startup_file()
    if mode == "off":
        if os.path.isfile(path):
            os.remove(path)
        return autostart_mode(config_path)
    try:
        data = autostart_script(config_path, mode == "defensive").encode("oem")
    except UnicodeEncodeError:
        raise ValueError("the program's folder %s has characters a batch file cannot hold: move the folder "
                         "(e.g. to C:\\SickShitServer)" % program_dir())
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)
    return autostart_mode(config_path)


def cmd_install(path: str, defensive: bool = False) -> int:
    """Start at logon via the Startup folder (no admin rights, works on Windows 7); backup via schtasks.
    DEFENSIVE: started at logon, the program leaves the laser board alone ('run --defensive')."""
    if sys.platform != "win32":
        sys.exit("install only works on the laser PC (Windows)")
    cfg = load(path)
    _remove_old_install()
    try:
        data = autostart_script(cfg.path, defensive).encode("oem")
    except UnicodeEncodeError:
        sys.exit("The program's folder %s has characters a batch file cannot hold: move the folder "
                 "(e.g. to C:\\SickShitServer) and run install again." % program_dir())
    with open(_startup_file(), "wb") as f:
        f.write(data)
    print("Starts at logon of %s: %s" % (os.environ.get("USERNAME", "this user"), _startup_file()))
    if defensive:
        print("Defensive: the laser is not connected at logon, SIC Laser PC can use it. "
              "Connect at the station (Verbinden) once SIC Laser PC is closed.")
    b = cfg.v["backup"]
    if b["dir"]:
        tr = subprocess.list2cmdline(self_command("backup", "--config", cfg.path))
        r = oscmd.run(["schtasks", "/Create", "/F", "/TN", APP_NAME + " Backup", "/SC", "DAILY",
                       "/ST", b["time"], "/TR", tr])
        print(("Nightly backup at %s to %s" % (b["time"], b["dir"])) if r.returncode == 0
              else "Backup task not created: %s" % (r.stderr or r.stdout).strip())
    else:
        print("No nightly backup: backup.dir is empty in the settings.")
    _install_firewall(cfg)
    return 0


def _install_firewall(cfg) -> None:
    """Let office PCs in (portal port, and mDNS for NAME.local); Windows asks for admin rights once."""
    from . import winfw

    pc = cfg.portal()
    lan = lan_urls(pc.host, pc.port, pc.mdns_name)
    if not lan:
        print("Firewall: nothing to open, the portal only listens on this PC (station.listen).")
        return
    print("Firewall: allowing office PCs in - Windows asks for admin rights ...")
    lines = winfw.rule_commands(pc.port, bool(pc.mdns_name), winfw.program_path())
    ok = winfw.run_elevated(lines)
    rules = [winfw.PORTAL_RULE] + ([winfw.MDNS_RULE] if pc.mdns_name else [])
    missing = [r for r in rules if not winfw.rule_exists(r)]
    if not ok and not missing:
        # Old rules exist, but the new ones were not written (admin prompt refused): they may be
        # for another port or program.
        print("Firewall: the admin prompt was refused or failed; the existing rules may not match "
              "port %d. Run install again and confirm the prompt." % pc.port)
    elif missing:
        print("Firewall rule(s) not created: %s. Run install again and confirm the admin prompt,\n"
              "or click 'Allow' when Windows asks on the first start." % ", ".join(missing))
    else:
        print("Firewall: office PCs can open %s" % "  or  ".join(lan))


def cmd_uninstall() -> int:
    if os.path.isfile(_startup_file()):
        os.remove(_startup_file())
        print("Removed %s" % _startup_file())
    _remove_old_install()
    if sys.platform == "win32":
        subprocess.run(["schtasks", "/Delete", "/F", "/TN", APP_NAME + " Backup"], capture_output=True)
        print("Removed the backup task (if there was one).")
        from . import winfw

        if any(winfw.rule_exists(r) for r in (winfw.PORTAL_RULE, winfw.MDNS_RULE)):
            print("Removing the firewall rules - Windows asks for admin rights ...")
            winfw.run_elevated(winfw.delete_commands())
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
    "de": {"title": "SickShitServer %s – Laser-Markierportal SIC XLbox", "setup": "Ersteinrichtung (Einstellungen, Admin)",
           "start": "Portal starten", "check": "Prüfen: DLL, Einstellungen, was noch unklar ist",
           "edit": "Einstellungen in Notepad öffnen", "smoke": "Meilenstein 1: Smoke-Test (geführt)",
           "header": "Meilenstein 1: SDK-Header prüfen", "install": "Beim Anmelden automatisch starten + nächtliche Sicherung",
           "uninstall": "Autostart und Sicherung entfernen", "demo": "Ausprobieren ohne Laser (Demo)",
           "quit": "Beenden", "choice": "Auswahl", "enter": "Weiter mit Enter …",
           "need_setup": "Noch nicht eingerichtet: zuerst 1 wählen.", "header_path": "Pfad zu MarkEzdDll.h oder MarkEzd.h",
           "ezd": "Pfad zu einer .ezd-Datei für ein PROBETEIL (leer = Testdatei erzeugen lassen)",
           "obj": "Name eines Textobjekts darin (leer = Text nicht ändern)", "text": "Text zum Markieren [SMOKE-01]",
           "defensive": "Defensiv starten? Der Laser wird beim Anmelden NICHT verbunden, SIC Laser PC kann "
                        "ihn benutzen;\nverbunden wird erst an der Station (Verbinden). j = ja, n = nein [n]",
           "lang": "Sprache / Language: d = Deutsch, e = English [d]"},
    "en": {"title": "SickShitServer %s – laser marking portal SIC XLbox", "setup": "First-time setup (settings, admin)",
           "start": "Start the portal", "check": "Check: DLL, settings, what is still unclear",
           "edit": "Open the settings in Notepad", "smoke": "Milestone 1: smoke test (guided)",
           "header": "Milestone 1: check the SDK header", "install": "Start at logon + nightly backup",
           "uninstall": "Remove autostart and backup", "demo": "Try it without the laser (demo)",
           "quit": "Quit", "choice": "Choice", "enter": "Press Enter to go on …",
           "need_setup": "Not set up yet: choose 1 first.", "header_path": "Path to MarkEzdDll.h or MarkEzd.h",
           "ezd": "Path to an .ezd file for a SCRAP PART (empty = let it create a test file)",
           "obj": "Name of a text object in it (empty = do not change text)", "text": "Text to mark [SMOKE-01]",
           "defensive": "Start defensively? The laser is NOT connected at logon, SIC Laser PC can use it;\n"
                        "it is connected at the station (Connect). y = yes, n = no [n]",
           "lang": "Language: d = Deutsch, e = English [d]"},
}


def _ask(prompt: str, eof: str = "") -> str:
    """EOF: the answer when there is no keyboard to ask (started by a task, input from NUL)."""
    try:
        return input(prompt + ": ").strip().strip('"')
    except EOFError:
        return eof


def menu(path: str) -> None:
    """What a double-click on sickshitserver.exe shows: no command line needed."""
    lang = "en" if _ask(MENU_TEXT["de"]["lang"]).lower().startswith("e") else "de"
    t = MENU_TEXT[lang]
    items = [("1", "setup"), ("2", "start"), ("3", "check"), ("4", "edit"), ("5", "header"), ("6", "smoke"),
             ("7", "install"), ("8", "uninstall"), ("9", "demo"), ("0", "quit")]
    while True:
        print("\n" + t["title"] % __version__ + "\n" + "=" * 60)
        for key, name in items:
            print("  %s  %s" % (key, t[name]))
        choice = _ask("\n" + t["choice"], eof="0")  # nobody to choose: end, not the menu for ever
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
                print("%s  (Ctrl+C / Fenster schließen = stop)" % web_url("127.0.0.1", load(path).v["station"]["port"]))
                if cmd_run(path):
                    _restart_self("run", "--config", path)
                # Ended from the tray: end the program too. Its server threads, the agent's port and
                # background loops would otherwise stay behind and get in the way of the next start.
                return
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
                cmd_install(path, defensive=_ask(t["defensive"]).lower()[:1] in ("j", "y"))
            elif choice == "8":
                cmd_uninstall()
            elif choice == "9":
                from .demo import main as demo_main

                demo_dir = os.path.join(program_dir(), "demo-data")
                if demo_main(demo_dir, open_browser=True):
                    _restart_self("demo", "--dir", demo_dir)
                return  # as for 2: the demo's servers end with the program
        except SystemExit as e:  # a command that stops with a message must not close the window
            if e.code not in (None, 0):
                print(e.code if isinstance(e.code, str) else "")
        except KeyboardInterrupt:
            pass
        except Exception as e:  # noqa: BLE001 - e.g. no write access in Program Files: say so, stay
            import traceback

            traceback.print_exc()
            _log_startup_error("menu %s" % choice, e)
            crashreport.report("crash", "menu %s: %s" % (choice, e), "".join(
                traceback.format_exception(type(e), e, e.__traceback__)))
        _ask(t["enter"])


def _startup_log_path() -> str:
    return os.path.join(program_dir(), "startup-error.log")


def _log_startup_error(what: str, err) -> None:
    """Why the program stopped, in a file next to it: started at logon its window closes at once."""
    import traceback

    if not FROZEN:  # from source the console stays open; no file in the working folder
        return
    text = err if isinstance(err, str) else "".join(traceback.format_exception(type(err), err, err.__traceback__))
    try:
        with open(_startup_log_path(), "a", encoding="utf-8") as f:
            f.write("%s %s %s\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), __version__, what, text.rstrip()))
    except OSError:
        pass


def main(argv: Optional[List[str]] = None) -> None:
    """Any stop with a message or an error is also written to startup-error.log (see _main)."""
    raw = list(sys.argv[1:] if argv is None else argv)
    try:
        _main(raw)
    except SystemExit as e:
        if isinstance(e.code, str):
            _log_startup_error(" ".join(raw[:1]) or "menu", e.code)
        raise
    except KeyboardInterrupt:
        raise
    except Exception as e:  # noqa: BLE001
        _log_startup_error(" ".join(raw[:1]) or "menu", e)
        crashreport.report_exception(" ".join(raw[:1]) or "menu", e)  # logged, and sent now if the portal ran
        raise


def _main(raw: List[str]) -> None:
    import multiprocessing

    multiprocessing.freeze_support()  # the DLL's child process starts this program again
    _wait_for_old_process()  # only after a restart from the tray
    p = argparse.ArgumentParser(prog="sickshitserver", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=None, help="settings file (default: sickshitserver.json next to the program)")
    p.add_argument("--version", action="version", version="sickshitserver %s" % __version__)
    sub = p.add_subparsers(dest="cmd")
    for name in ("init", "check", "run", "agent", "portal", "install", "uninstall", "backup", "apply-update"):
        sp = sub.add_parser(name)
        sp.add_argument("--config", default=None)
        if name == "apply-update":
            sp.add_argument("--plan", help="update\\plan.json, written by the portal")
            sp.add_argument("--recover", metavar="FOLDER", help="put the program files of FOLDER back after a "
                            "swap that was cut off (update\\recover.cmd)")
        if name in ("run", "agent", "install"):
            sp.add_argument("--defensive", action="store_true",
                            help="do not open the laser board until someone connects at the station "
                                 "(SIC Laser PC can use the laser); install: start at logon that way")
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
        if cmd_run(path, defensive=args.defensive):  # a restart stays defensive
            _restart_self("run", "--config", path, *([DEFENSIVE_FLAG] if args.defensive else []))
    elif args.cmd == "agent":
        cfg = load(path)
        run_agent(cfg, defensive=args.defensive)
    elif args.cmd == "portal":
        cfg = load(path)
        setup_logging(cfg, "portal")
        _lock = _take_instance_lock(cfg)  # noqa: F841 - held until the program ends
        if run_portal(cfg, console=find_console(cfg)):
            _restart_self("portal", "--config", path)
    elif args.cmd == "apply-update":
        from .updater import apply, recover

        if args.recover:
            result = recover(os.path.abspath(args.recover))
            print((result or {}).get("message", "nothing to put back"), flush=True)
            sys.exit(0)  # the Startup script goes on to start the program either way
        if not args.plan:
            sys.exit("apply-update needs --plan FILE or --recover FOLDER")
        result = apply(os.path.abspath(args.plan))  # the helper: swap the files, start, check, go back if needed
        print(result.get("message", ""), flush=True)
        sys.exit(0 if result.get("ok") else 1)
    elif args.cmd == "install":
        sys.exit(cmd_install(path, defensive=args.defensive))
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

        if demo_main(args.dir, open_browser=True):
            _restart_self("demo", "--dir", args.dir)
    elif args.cmd == "check-header":
        mod = _smoke_module()
        sys.exit(1 if mod.check_header(args.header) else 0)


if __name__ == "__main__":
    main()
