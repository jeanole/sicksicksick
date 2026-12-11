"""The edges of the program update and of the start: a swap that is cut off, a helper that does not
run, the proxy on the own address, a full crash-report spool, the report of a start-up error, the
console window, the menu without a keyboard, the autostart file."""
import http.server
import json
import os
import stat
import sys
import threading
import time

import pytest

from laserportal import __version__, crashreport, launcher, updater
from laserportal.crashreport import Sender
from tests.test_crashreport import pending, spool  # noqa: F401 - fixture
from tests.test_updater import NEW, helper_plan, make_root, program_zip  # noqa: F401 - fixture


def staged(tmp_path, root, version=NEW):
    z = tmp_path / "a.zip"
    z.write_bytes(program_zip(version))
    return updater.unpack(str(z), root, version)


def read(root, *p):
    with open(os.path.join(root, *p)) as f:
        return f.read()


# ------------------------------------------------------------------ the swap and its journal


def test_swap_writes_its_moves_first_and_a_cut_off_swap_is_put_back(tmp_path, monkeypatch):
    root = make_root(tmp_path)
    src = staged(tmp_path, root)
    real, n = os.rename, []

    def rename(a, b):
        n.append(a)
        if len(n) == 4:  # the old files are half out: the PC loses power here
            raise KeyboardInterrupt
        return real(a, b)

    monkeypatch.setattr(updater.os, "rename", rename)
    monkeypatch.setattr(updater, "undo", lambda done, timeout=60.0: None)  # power is gone: nothing is undone
    with pytest.raises(KeyboardInterrupt):
        updater.swap(root, src, helper_exe=r"C:\x\versions\1.0.0\sickshitserver.exe",
                     info={"kind": "update", "from": "1.0.0", "to": NEW})
    monkeypatch.undo()
    assert not os.path.exists(os.path.join(root, "_internal"))  # the program cannot start like this
    j = updater.journal(root)
    assert j["from"] == "1.0.0" and j["to"] == NEW and len(j["moves"]) > 4
    cmd = open(os.path.join(root, "update", "recover.cmd"), "rb").read().decode("ascii")
    assert cmd.splitlines()[1] == r'"C:\x\versions\1.0.0\sickshitserver.exe" apply-update --recover "%s"' % root

    j["pid"] = 0  # its helper is gone
    with open(os.path.join(root, "update", "swap.json"), "w") as f:
        json.dump(j, f)
    result = updater.recover(root)
    assert not result["ok"] and "were put back" in result["message"]
    assert read(root, "sickshitserver.exe") == "exe 1.0.0" and read(root, "_internal", "lib.dll") == "lib 1.0.0"
    assert read(root, "docs", "operator-guide.md") == "guide 1.0.0"
    assert read(src, "sickshitserver.exe") == "exe " + NEW  # the new version is whole again too
    for gone in ("swap.json", "recover.cmd", "trash"):
        assert not os.path.exists(os.path.join(root, "update", gone))
    assert updater.last_result(root)["message"] == result["message"]
    assert updater.recover(root) is None  # nothing left to do


def test_recover_leaves_a_swap_alone_while_its_helper_works(tmp_path, monkeypatch):
    root = make_root(tmp_path)
    updater.swap(root, staged(tmp_path, root))
    j = updater.journal(root)
    j["pid"] = os.getpid() + 1
    with open(os.path.join(root, "update", "swap.json"), "w") as f:
        json.dump(j, f)
    monkeypatch.setattr(updater, "_alive", lambda pid: True)
    assert updater.recover(root) is None and updater.at_start(root) is None
    assert read(root, "sickshitserver.exe") == "exe " + NEW
    # ... but not for ever: the process id may be another program's after a restart of the PC
    j["at"] = time.time() - updater.JOURNAL_FRESH - 1
    with open(os.path.join(root, "update", "swap.json"), "w") as f:
        json.dump(j, f)
    assert "were put back" in updater.recover(root)["message"]
    assert read(root, "sickshitserver.exe") == "exe 1.0.0"


def test_new_version_starting_without_its_helper_settles_the_swap(tmp_path, monkeypatch):
    root = make_root(tmp_path)
    updater.swap(root, staged(tmp_path, root), info={"kind": "update", "from": "1.0.0", "to": __version__})
    monkeypatch.setattr(updater, "_helper_at_work", lambda j: False)
    result = updater.at_start(root)
    assert result["ok"] and "runs" in result["message"]
    assert read(root, "sickshitserver.exe") == "exe " + NEW  # stays
    assert updater.journal(root) is None and not os.path.exists(os.path.join(root, "update", "trash"))
    assert updater.at_start(root) is None and updater.at_start(None) is None


def test_swap_copes_with_a_trash_folder_left_behind(tmp_path, monkeypatch):
    root = make_root(tmp_path)
    left = os.path.join(root, "update", "trash", "_internal")
    os.makedirs(left)
    ro = os.path.join(left, "old.dll")
    with open(ro, "w") as f:
        f.write("x")
    os.chmod(ro, stat.S_IREAD)  # as copied from a read-only file: rmtree needs it writable first
    updater.swap(root, staged(tmp_path, root))
    assert read(root, "sickshitserver.exe") == "exe " + NEW and not os.path.exists(ro)

    # a file in the trash that cannot be deleted at all: a trash folder of its own, and it still works
    root2 = make_root(tmp_path / "two")
    os.makedirs(os.path.join(root2, "update", "trash"))
    monkeypatch.setattr(updater, "_rmtree", lambda p: None)
    done = updater.swap(root2, staged(tmp_path / "two", root2))
    assert read(root2, "sickshitserver.exe") == "exe " + NEW
    assert os.path.basename(os.path.dirname(done[0][1])).startswith("trash-")
    monkeypatch.undo()
    updater.undo(done)
    assert read(root2, "sickshitserver.exe") == "exe 1.0.0"


def test_helper_starts_the_old_version_again_whatever_stops_the_swap(helper_plan, monkeypatch):  # noqa: F811
    root, plan, start = helper_plan

    def swap(*a, **kw):
        raise FileExistsError("update\\trash")  # not an UpdateError

    monkeypatch.setattr(updater, "swap", swap)
    result = updater.apply(plan(NEW), start=start)
    assert not result["ok"] and "not swapped" in result["message"] and "1.0.0 runs again" in result["message"]
    assert read(root, "started.txt").split() == ["1.0.0"]


def test_helper_ends_a_portal_that_does_not_end(helper_plan, monkeypatch):  # noqa: F811
    root, plan, start = helper_plan
    alive, killed = {"v": True}, []
    monkeypatch.setattr(updater, "WAIT_EXIT_TIMEOUT", 0.5)
    monkeypatch.setattr(updater, "_alive", lambda pid: alive["v"])
    monkeypatch.setattr(updater, "_kill", lambda pid: (killed.append(pid), alive.update(v=False)))
    p = plan(NEW)
    with open(p) as f:
        data = json.load(f)
    data["pid"] = 4242
    with open(p, "w") as f:
        json.dump(data, f)
    result = updater.apply(p, start=start)
    assert killed == [4242] and result["ok"], result


def test_portal_does_not_end_itself_for_a_helper_that_is_gone(tmp_path, monkeypatch):
    root = make_root(tmp_path, __version__)
    kept = os.path.join(root, "versions", "0.1.0")
    os.makedirs(kept)
    for n in ("sickshitserver.exe", updater.COMPLETE):
        open(os.path.join(kept, n), "w").close()

    class Gone:
        returncode = 3221225781  # 0xC0000135: a DLL of the copy is missing

        def poll(self):
            return self.returncode

    checked, stopped = [], []
    monkeypatch.setattr(updater, "HELPER_SETTLE", 0.0)
    monkeypatch.setattr(updater, "check_program", lambda folder, version: checked.append((folder, version)))
    monkeypatch.setattr(updater, "_start", lambda cmd, cwd: Gone())
    u = updater.Updater(root, "me/prog", 3, "c.json", "http://127.0.0.1:1", lambda label: "backup")
    u.begin("0.1.0", "local", "admin", lambda: None, lambda: stopped.append(1))
    for _ in range(100):
        if not u.job.get("running"):
            break
        time.sleep(0.05)
    assert stopped == [] and "helper ended at once" in u.job["error"]
    assert checked == [(os.path.join(root, "versions", __version__), __version__)]  # the copy it runs from
    assert not os.path.exists(os.path.join(root, "update", "plan.json"))


def test_a_copy_that_does_not_start_is_made_again_before_the_update(tmp_path, monkeypatch):
    root = make_root(tmp_path, __version__)
    old = os.path.join(root, "versions", "0.1.0")
    kept = os.path.join(root, "versions", __version__)
    for d in (old, kept):
        os.makedirs(d)
        for n in ("sickshitserver.exe", updater.COMPLETE):
            open(os.path.join(d, n), "w").close()  # the kept copy: an exe, but its _internal is gone
    calls, stopped = [], []

    def check(folder, version):
        calls.append(os.path.isdir(os.path.join(folder, "_internal")))
        if not calls[-1]:
            raise updater.UpdateError("does not start")

    monkeypatch.setattr(updater, "HELPER_SETTLE", 0.0)
    monkeypatch.setattr(updater, "check_program", check)
    monkeypatch.setattr(updater, "_start", lambda cmd, cwd: None)
    u = updater.Updater(root, "me/prog", 3, "c.json", "http://127.0.0.1:1", lambda label: "backup")
    u.begin("0.1.0", "local", "admin", lambda: None, lambda: stopped.append(1))
    for _ in range(100):
        if stopped or not u.job.get("running"):
            break
        time.sleep(0.05)
    assert calls == [False, True] and stopped == [1], u.job
    assert read(kept, "_internal", "lib.dll") == "lib " + __version__


def test_own_address_is_not_asked_through_a_proxy(monkeypatch):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"version": "1.2.3"}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")  # nothing listens there
        monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
        for k in ("NO_PROXY", "no_proxy"):
            monkeypatch.delenv(k, raising=False)
        assert updater.answers("http://127.0.0.1:%d" % server.server_address[1], "1.2.3") is True
    finally:
        server.shutdown()


# ------------------------------------------------------------------ crash reports


def test_a_full_spool_drops_the_oldest_report_not_the_new_one(spool, monkeypatch):  # noqa: F811
    monkeypatch.setattr(crashreport, "SPOOL_MAX", 3)
    for i in range(5):
        assert crashreport.report("crash", "problem %d" % i, signature="s%d" % i)
    assert [r["title"] for r in pending(spool)] == ["problem 2", "problem 3", "problem 4"]


def test_error_that_ends_the_portal_is_sent_after_its_sender_was_stopped(spool, monkeypatch):  # noqa: F811
    monkeypatch.setattr(crashreport, "FIRST_WAIT", 60.0)
    sent = []
    s = Sender({"folder": str(spool / "out")}, str(spool))
    monkeypatch.setattr(s, "cycle", lambda force=False, now=None: sent.append(force))
    monkeypatch.setattr(crashreport, "_sender", None)
    monkeypatch.setattr(crashreport, "_stopped_sender", None)
    s.start()
    s.stop()  # run_portal's clean-up, before the error reaches main()
    try:
        raise RuntimeError("create_app failed")
    except RuntimeError as e:
        crashreport.report_exception("run", e)
    assert sent == [True]


# ------------------------------------------------------------------ the program's start


def test_browser_is_not_opened_when_the_port_is_taken(monkeypatch):
    import webbrowser

    opened = []
    monkeypatch.setattr(webbrowser, "open", lambda url: opened.append(url))
    monkeypatch.delenv(launcher.RESTARTED_ENV, raising=False)

    def taken(*a, **kw):
        raise OSError(10048, "address in use")

    monkeypatch.setattr(launcher, "listen_sockets", taken)
    monkeypatch.setattr(launcher.threading, "Timer", lambda *a, **kw: opened.append("timer"))
    monkeypatch.setattr(sys, "platform", "linux")  # no tray icon in the test
    with pytest.raises(SystemExit):
        launcher.serve(object(), "127.0.0.1", 80, "http://127.0.0.1", open_browser=True)
    assert opened == []


def test_menu_ends_when_there_is_no_keyboard(monkeypatch, capsys):
    def no_input(prompt=""):
        raise EOFError

    monkeypatch.setattr("builtins.input", no_input)
    launcher.menu("nowhere.json")  # returned: before, it printed the menu for ever
    assert capsys.readouterr().out.count("=" * 60) == 1


def test_console_mode_change_never_raises():
    launcher.console_no_quick_edit()  # with or without a console window, on any system


def test_autostart_file_quotes_every_word_and_calls_the_recovery(monkeypatch):
    monkeypatch.setattr(launcher, "program_dir", lambda: r"C:\R&D\Laser(alt)")
    monkeypatch.setattr(launcher, "self_command",
                        lambda *a: [r"C:\R&D\Laser(alt)\sickshitserver.exe"] + list(a))
    lines = launcher.autostart_script(r"C:\R&D\Laser(alt)\100%.json").split("\r\n")
    assert lines[:3] == ["@echo off", r'cd /d "C:\R&D\Laser(alt)"',
                         r'if exist "update\recover.cmd" call "update\recover.cmd"']
    assert lines[3] == (r'start "SickShitServer" /min "C:\R&D\Laser(alt)\sickshitserver.exe" "run" "--config" '
                        r'"C:\R&D\Laser(alt)\100%%.json"')
    defensive = launcher.autostart_script(r"C:\R&D\Laser(alt)\100%.json", defensive=True).split("\r\n")
    assert defensive[:3] == lines[:3] and defensive[3] == lines[3] + ' "--defensive"'


@pytest.mark.skipif(sys.platform != "win32", reason="the Startup folder is Windows only")
@pytest.mark.parametrize("defensive", [False, True])
def test_autostart_file_of_an_older_version_stays_defensive_or_not(tmp_path, monkeypatch, defensive):
    exe, cfg = r"C:\Laser\sickshitserver.exe", r"C:\Laser\sickshitserver.json"
    startup = tmp_path / "SickShitServer.cmd"
    monkeypatch.setattr(launcher, "FROZEN", True)
    monkeypatch.setattr(launcher.sys, "executable", exe)
    monkeypatch.setattr(launcher, "program_dir", lambda: r"C:\Laser")
    monkeypatch.setattr(launcher, "_startup_file", lambda name=launcher.APP_NAME: str(startup))
    old = launcher.autostart_script(cfg, defensive).replace(" /min", "")  # as 0.8.14 wrote the start line
    startup.write_bytes(old.encode("oem"))
    assert launcher.refresh_autostart(cfg) is True
    assert startup.read_bytes() == launcher.autostart_script(cfg, defensive).encode("oem")
    assert launcher.refresh_autostart(cfg) is False  # nothing to do the second time


@pytest.mark.skipif(sys.platform != "win32", reason="the Startup folder is Windows only")
def test_autostart_file_is_written_and_removed_by_mode(tmp_path, monkeypatch):
    from laserportal.app_config import AppConfig

    exe = r"C:\Laser\sickshitserver.exe"
    startup = tmp_path / "Startup" / "SickShitServer.cmd"
    settings = str(tmp_path / "sickshitserver.json")
    AppConfig.write_default(settings)
    monkeypatch.setattr(launcher, "FROZEN", True)
    monkeypatch.setattr(launcher.sys, "executable", exe)
    monkeypatch.setattr(launcher, "program_dir", lambda: r"C:\Laser")
    monkeypatch.setattr(launcher, "_startup_file", lambda name=launcher.APP_NAME: str(startup))
    assert launcher.autostart_mode(settings) == "off"
    assert launcher.set_autostart(settings, "defensive") == "defensive"
    assert startup.read_bytes() == launcher.autostart_script(settings, True).encode("oem")
    assert launcher.set_autostart(settings, "normal") == "normal"
    assert launcher.set_autostart(settings, "off") == "off" and not startup.exists()
    with pytest.raises(ValueError):
        launcher.set_autostart(settings, "sometimes")
    startup.write_bytes(b'@echo off\r\nstart "Other" "C:\\x.exe"\r\n')
    assert launcher.autostart_mode(settings) == "other"


def test_defensive_start_never_opens_the_board(tmp_path, monkeypatch):
    """'run --defensive': the agent starts without connecting, whatever laser.auto_connect says, and
    says so in its status until someone connects."""
    from laserportal.agent import __main__ as agent_main
    from laserportal.agent.config import AgentConfig

    cfg = AgentConfig()
    cfg.driver, cfg.isolate_driver, cfg.host, cfg.port = "mock", False, "127.0.0.1", 0
    cfg.log_dir, cfg.template_dir = str(tmp_path / "logs"), str(tmp_path / "templates")
    cfg.auto_connect, cfg.defensive = True, True
    seen = {}

    class Server:
        def __init__(self, config):
            pass

        def run(self, sockets=None):
            c = seen["controller"]
            seen["before"] = c.status()
            c.connect()
            seen["after"] = c.status()

    real_build = agent_main.build
    monkeypatch.setattr(agent_main, "build", lambda c: seen.setdefault("controller", real_build(c)))
    monkeypatch.setattr(agent_main.uvicorn, "Server", Server)
    monkeypatch.setattr(agent_main.crashreport, "capture_console", lambda *a, **k: None)
    monkeypatch.setattr(agent_main.crashreport, "install", lambda *a, **k: None)
    agent_main.run(cfg)
    assert seen["before"]["state"] == "Offline" and seen["before"]["defensive"] is True
    assert seen["after"]["state"] == "Idle" and seen["after"]["defensive"] is False


def test_run_passes_defensive_on_to_the_agent_and_the_restart(monkeypatch):
    calls = []
    monkeypatch.setattr(launcher, "cmd_run", lambda path, defensive=False: calls.append(("run", defensive)) or True)
    monkeypatch.setattr(launcher, "_restart_self", lambda *a: calls.append(a))
    monkeypatch.setattr(launcher, "cmd_install", lambda path, defensive=False: calls.append(("install", defensive)) or 0)
    launcher._main(["run", "--config", "x.json", "--defensive"])
    assert calls[0] == ("run", True) and calls[1][-1] == "--defensive"
    launcher._main(["run", "--config", "x.json"])
    assert calls[2] == ("run", False) and "--defensive" not in calls[3]
    with pytest.raises(SystemExit):
        launcher._main(["install", "--config", "x.json", "--defensive"])
    assert calls[4] == ("install", True)
