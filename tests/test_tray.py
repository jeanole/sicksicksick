"""Tray icon (Windows), stopping/restarting the server from it, and the rename to SickShitServer."""

import os
import socket
import sys
import threading
import time
import urllib.request

import pytest

from laserportal import launcher

windows = pytest.mark.skipif(sys.platform != "win32", reason="the tray icon is Windows only")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_http(url: str, timeout: float = 15.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=1)
            return
        except Exception:
            time.sleep(0.1)
    raise AssertionError("server did not answer: " + url)


async def tiny_app(scope, receive, send):
    if scope["type"] == "lifespan":
        while True:
            msg = await receive()
            if msg["type"] == "lifespan.startup":
                await send({"type": "lifespan.startup.complete"})
            elif msg["type"] == "lifespan.shutdown":
                await send({"type": "lifespan.shutdown.complete"})
                return
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/plain")]})
    await send({"type": "http.response.body", "body": b"ok"})


@windows
def test_icon_appears_and_goes_away():
    from laserportal.tray import TrayIcon

    calls = []
    tray = TrayIcon("SickShitServer", "SickShitServer test", lambda: calls.append("open"),
                    lambda: calls.append("restart"), lambda: calls.append("quit"), lang="de").start()
    assert tray.hwnd
    generic = tray.u.LoadIconW(None, __import__("ctypes").c_void_p(32512))
    assert tray.hicon and tray.hicon != generic  # the FCK AFD icon from favicon.ico, not the default one
    tray._ask = lambda key: True  # the confirmation box, answered with Yes
    tray._do(1)
    tray._do(2)
    tray._do(3)
    assert calls == ["open", "restart", "quit"]
    tray._ask = lambda key: False  # No: nothing happens
    tray._do(3)
    assert calls == ["open", "restart", "quit"]
    tray.close()
    assert tray.hwnd is None
    assert not tray._thread.is_alive()


class FakeConsole:
    def __init__(self, own=True, visible=True):
        self.own, self.visible, self.calls = own, visible, []

    def hide(self):
        self.calls.append("hide")
        self.visible = False

    def show(self):
        self.calls.append("show")
        self.visible = True

    def toggle(self):
        self.hide() if self.visible else self.show()


@windows
def test_tray_menu_shows_and_hides_the_terminal():
    from laserportal.tray import CMD_CONSOLE, TrayIcon

    console = FakeConsole(visible=False)
    tray = TrayIcon("SickShitServer", "t", lambda: None, lambda: None, lambda: None, lang="en", console=console)
    tray._do(CMD_CONSOLE)  # "Show the terminal": no question asked
    assert console.calls == ["show"] and console.visible
    tray._do(CMD_CONSOLE)  # now "Hide the terminal"
    assert console.calls == ["show", "hide"]
    TrayIcon("SickShitServer", "t", lambda: None, lambda: None, lambda: None, lang="en")._do(CMD_CONSOLE)  # none


@windows
def test_console_window_is_found_or_none():
    from laserportal.tray import Console

    c = Console.find()  # with or without a console window: never raises
    assert c is None or (c.hwnd and c.own in (True, False))


@windows
@pytest.mark.parametrize("own,hidden", [(True, True), (False, False)])
def test_own_console_is_hidden_once_the_server_listens(monkeypatch, own, hidden):
    """Hidden only when the window is this program's alone, and only with a tray icon to get it back."""
    import laserportal.tray as tray_mod

    made = {}

    class FakeTray:
        def __init__(self, *a, console=None, **k):
            made.update(quit=a[4], console=console)

        def start(self):
            return self

        def close(self):
            pass

    monkeypatch.setattr(tray_mod, "TrayIcon", FakeTray)
    console = FakeConsole(own=own)
    port = free_port()
    url = "http://127.0.0.1:%d" % port
    t = threading.Thread(target=lambda: launcher.serve(tiny_app, "127.0.0.1", port, url, log_level="warning",
                                                       console=console))
    t.start()
    wait_http(url)
    assert made["console"] is console  # the menu item is there either way
    assert (console.calls == ["hide"]) is hidden
    made["quit"]()
    t.join(15)
    assert not t.is_alive()
    assert console.calls == (["hide"] if hidden else [])  # ended from the tray: not shown again


@windows
def test_console_is_not_hidden_when_the_port_is_taken_or_without_tray(monkeypatch):
    import laserportal.tray as tray_mod

    console = FakeConsole()

    class FakeTray:
        def __init__(self, *a, **k):
            pass

        def start(self):
            return self

        def close(self):
            pass

    monkeypatch.setattr(tray_mod, "TrayIcon", FakeTray)
    monkeypatch.setattr(launcher, "listen_sockets", lambda *a, **k: (_ for _ in ()).throw(OSError(10048, "in use")))
    with pytest.raises(SystemExit):
        launcher.serve(tiny_app, "127.0.0.1", 80, "http://127.0.0.1", console=console)
    assert console.calls == []  # the message must be seen


@windows
@pytest.mark.parametrize("choice,restart", [("quit", False), ("restart", True)])
def test_tray_stops_the_server(monkeypatch, choice, restart):
    """'End' and 'Restart' in the tray stop the portal; serve() says which one was chosen."""
    import laserportal.tray as tray_mod

    made = {}

    class FakeTray:
        def __init__(self, app_name, tooltip, on_open, on_restart, on_quit, lang=None, console=None):
            made.update(name=app_name, tooltip=tooltip, restart=on_restart, quit=on_quit)

        def start(self):
            return self

        def close(self):
            made["closed"] = True

    monkeypatch.setattr(tray_mod, "TrayIcon", FakeTray)
    port = free_port()
    url = "http://127.0.0.1:%d" % port
    result = {}
    t = threading.Thread(target=lambda: result.update(r=launcher.serve(tiny_app, "127.0.0.1", port, url,
                                                                          log_level="warning")))
    t.start()
    wait_http(url)
    assert made["name"] == "SickShitServer" and url in made["tooltip"]
    made[choice]()
    t.join(15)
    assert not t.is_alive(), "the server did not stop"
    assert result["r"] is restart
    assert made["closed"]


def test_settings_file_falls_back_to_the_old_name(tmp_path, monkeypatch):
    monkeypatch.setattr(launcher, "program_dir", lambda: str(tmp_path))
    assert launcher.default_config_path() == str(tmp_path / "sickshitserver.json")
    (tmp_path / "laserportal.json").write_text("{}")
    assert launcher.default_config_path() == str(tmp_path / "laserportal.json")  # written by 0.1.0
    (tmp_path / "sickshitserver.json").write_text("{}")
    assert launcher.default_config_path() == str(tmp_path / "sickshitserver.json")  # the new one wins


def test_restart_waits_only_for_a_living_old_process(monkeypatch):
    monkeypatch.setenv(launcher.WAIT_PID_ENV, "999999")  # long gone
    t0 = time.time()
    launcher._wait_for_old_process(timeout=5)
    assert time.time() - t0 < 2
    assert launcher.WAIT_PID_ENV not in os.environ  # the agent child must not wait again


class StreamingApp:
    """Like an open portal page: an event stream that never ends by itself."""

    def __init__(self):
        import types

        self.state = types.SimpleNamespace()

    async def __call__(self, scope, receive, send):
        import asyncio

        if scope["type"] == "lifespan":
            return await tiny_app(scope, receive, send)
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/event-stream")]})
        while True:
            await send({"type": "http.response.body", "body": b"data: x\n\n", "more_body": True})
            await asyncio.sleep(0.2)


def test_restart_does_not_hang_on_an_open_page(monkeypatch):
    """The Settings screen's restart (and the tray's) must end the server although a page streams."""
    class NoTray:
        def __init__(self, *a, **k):
            pass

        def start(self):
            return self

        def close(self):
            pass

    if sys.platform == "win32":  # serve() only makes a tray icon on Windows (the module is Windows-only)
        import laserportal.tray as tray_mod

        monkeypatch.setattr(tray_mod, "TrayIcon", NoTray)
    app = StreamingApp()
    port = free_port()
    url = "http://127.0.0.1:%d" % port
    result = {}
    t = threading.Thread(target=lambda: result.update(r=launcher.serve(app, "127.0.0.1", port, url, log_level="warning")))
    t.start()
    end = time.time() + 15
    stream = None
    while stream is None and time.time() < end:
        try:
            stream = urllib.request.urlopen(url + "/events", timeout=5)
        except Exception:
            time.sleep(0.1)
    assert stream is not None and stream.read(5) == b"data:"
    app.state.request_restart()
    t.join(15)
    assert not t.is_alive(), "the server waited for the open stream"
    assert result["r"] is True


def test_portal_runs_on_ipv4_where_ipv6_is_switched_off(monkeypatch):
    """Without IPv6 even creating the socket fails: that is IPv4 only, not "port in use"."""
    real = socket.socket

    def no_v6(family=socket.AF_INET, *a, **k):
        if family == socket.AF_INET6:
            raise OSError(97, "Address family not supported by protocol")
        return real(family, *a, **k)

    monkeypatch.setattr(launcher.socket, "socket", no_v6)
    socks = launcher.listen_sockets(free_port(), v4="127.0.0.1", v6="::1")
    try:
        assert [s.family for s in socks] == [socket.AF_INET]
    finally:
        for s in socks:
            s.close()


def test_portal_answers_on_ipv4_and_ipv6(monkeypatch):
    """A PC's name resolves to IPv6 first on Windows: the portal must answer there too.

    Loopback addresses here (no firewall prompt in tests); serve() uses 0.0.0.0 and ::.
    """
    import asyncio

    import uvicorn

    if not socket.has_ipv6:
        pytest.skip("no IPv6")
    port = free_port()
    socks = launcher.listen_sockets(port, v4="127.0.0.1", v6="::1")
    if len(socks) < 2:
        pytest.skip("IPv6 loopback not available")
    assert {s.family for s in socks} == {socket.AF_INET, socket.AF_INET6}
    server = uvicorn.Server(uvicorn.Config(tiny_app, log_level="warning"))
    t = threading.Thread(target=lambda: asyncio.run(server.serve(sockets=socks)))
    t.start()
    try:
        wait_http("http://127.0.0.1:%d/" % port)
        wait_http("http://[::1]:%d/" % port)
    finally:
        server.should_exit = True
        t.join(10)


def test_second_instance_is_refused_until_the_first_ends(tmp_path):
    first = launcher.instance_lock(str(tmp_path))
    assert first is not None
    assert launcher.instance_lock(str(tmp_path), wait=0.6) is None
    first.close()  # as when the first program ends
    again = launcher.instance_lock(str(tmp_path))
    assert again is not None
    again.close()


def test_agent_whose_port_is_taken_never_opens_the_board(tmp_path, monkeypatch):
    """Started twice, the second agent must stop before lmc1_Initial: the first one owns the board."""
    from laserportal.agent import __main__ as agent_main
    from laserportal.agent.config import AgentConfig

    taken = socket.socket()
    taken.bind(("127.0.0.1", 0))
    taken.listen(1)
    try:
        cfg = AgentConfig()
        cfg.host, cfg.port, cfg.log_dir = "127.0.0.1", taken.getsockname()[1], str(tmp_path)
        monkeypatch.setattr(agent_main, "build", lambda c: pytest.fail("the board was opened"))
        with pytest.raises(SystemExit, match="in use"):
            agent_main.run(cfg)
    finally:
        taken.close()


@pytest.mark.parametrize("ending", [KeyboardInterrupt, SystemExit])
def test_portal_background_loop_ends_with_the_server(tmp_path, monkeypatch, ending):
    """From the menu, Ctrl+C or a taken port returns to the menu: "start" again in the same process
    must not run a second recovery loop next to the first."""
    from types import SimpleNamespace

    from laserportal.backend import __main__ as backend_main
    from laserportal.backend import app as backend_app

    class FakePortal:
        running = 0

        def start_background(self):
            FakePortal.running += 1

        def stop_background(self):
            FakePortal.running -= 1

    pc = SimpleNamespace(station_hosts=[], ssl_certfile=None, ssl_keyfile=None, port=free_port(), host="127.0.0.1",
                         mdns_name="")
    cfg = SimpleNamespace(portal=lambda: pc, path=str(tmp_path / "s.json"), data_dir=str(tmp_path))
    monkeypatch.setattr(backend_main, "build", lambda c: (None, None, FakePortal()))
    monkeypatch.setattr(backend_main, "build_camera", lambda c, p, **kw: None)
    monkeypatch.setattr(backend_app, "create_app", lambda *a, **k: tiny_app)
    monkeypatch.setattr(launcher, "serve", lambda *a, **k: (_ for _ in ()).throw(ending("port taken")))
    for _ in range(2):  # chosen twice from the menu
        with pytest.raises(ending):
            launcher.run_portal(cfg)
        assert FakePortal.running == 0


def test_port_taken_message_suggests_another_port():
    assert "e.g. 8700" in launcher.port_taken_message(80, OSError("in use"))
    msg = launcher.port_taken_message(8700, OSError("in use"))
    assert "Port 8700 is already in use" in msg and "e.g. 8710 (addresses then end in :8710)" in msg
