"""Settings screen: checks, automatic EzCad search, saving the settings file, restart."""

import json
import os
import struct

import pytest
from fastapi.testclient import TestClient

from laserportal import station_setup
from laserportal.app_config import AppConfig
from laserportal.backend.app import create_app
from tests.test_backend import env, login  # noqa: F401 - the portal fixture

HEADER = """
// MarkEzdDll.h (SDK excerpt)
typedef int (WINAPI *LMC1_INITIAL)(TCHAR* strEzCadPath, BOOL bTestMode, HWND hOwenWnd);
extern "C" int WINAPI lmc1_LoadEzdFile(TCHAR* strFileName);
"""


def fake_pe(path, machine=0x14C):
    head = bytearray(512)
    head[0:2] = b"MZ"
    struct.pack_into("<I", head, 0x3C, 0x80)
    head[0x80:0x84] = b"PE\0\0"
    struct.pack_into("<H", head, 0x84, machine)
    with open(path, "wb") as f:
        f.write(bytes(head))


@pytest.fixture
def ezcad(tmp_path, monkeypatch):
    """A SIC Laser PC folder as found on the laser PC, with the program running."""
    d = tmp_path / "SIC Laser PC"
    d.mkdir()
    fake_pe(str(d / "MarkEzd.dll"))
    (d / "MarkEzdDll.h").write_text(HEADER)
    for exe in ("SIC Laser PC.exe", "unins000.exe"):
        (d / exe).write_bytes(b"MZ")
    monkeypatch.setattr(station_setup, "COMMON_EZCAD_DIRS", [])
    monkeypatch.setattr(station_setup, "running_programs", lambda: [("SIC Laser PC.exe", str(d / "SIC Laser PC.exe"))])
    return d


@pytest.fixture
def settings_file(tmp_path):
    p = str(tmp_path / "sickshitserver.json")
    AppConfig.write_default(p)
    return p


def test_search_finds_the_running_sic_folder_and_reads_the_header(ezcad, settings_file):
    cfg = AppConfig.load(settings_file)
    found = station_setup.find_ezcad(cfg, scan_seconds=0)
    assert len(found) == 1
    c = found[0]
    assert c["dir"] == str(ezcad) and c["bits"] == 32 and c["running"] and "running program" in c["sources"]
    assert c["hints"] == {"calling_convention": "stdcall", "string_encoding": "unicode"}
    assert c["exes"] == ["SIC Laser PC.exe"]  # not the uninstaller
    got = {s["key"]: s["value"] for s in station_setup.suggestions(cfg, found)}
    assert got == {"laser.ezcad_dir": str(ezcad), "laser.calling_convention": "stdcall",
                   "laser.board_owner_processes": ["SIC Laser PC.exe"]}
    # Once applied, nothing more to suggest.
    station_setup.save_settings(settings_file, got)
    cfg = AppConfig.load(settings_file)
    assert station_setup.suggestions(cfg, station_setup.find_ezcad(cfg, scan_seconds=0)) == []


def test_a_64_bit_dll_is_found_but_not_preferred(ezcad, settings_file, tmp_path):
    other = tmp_path / "EzCad64"
    other.mkdir()
    fake_pe(str(other / "MarkEzd.dll"), machine=0x8664)
    station_setup.COMMON_EZCAD_DIRS.append(str(other))
    found = station_setup.find_ezcad(AppConfig.load(settings_file), scan_seconds=0)
    assert [c["bits"] for c in found] == [32, 64]


def test_saving_keeps_comments_backs_up_and_refuses_what_it_must(settings_file):
    before = open(settings_file, encoding="utf-8").read()
    station_setup.save_settings(settings_file, {"laser.field_width_mm": "120", "laser.door_input_bit": "3",
                                                "station.open_browser": False, "backup.dir": r"\\srv\backup"})
    raw = json.load(open(settings_file, encoding="utf-8"))
    assert raw["laser"]["field_width_mm"] == 120.0 and raw["laser"]["door_input_bit"] == 3
    assert raw["station"]["open_browser"] is False and raw["backup"]["dir"] == r"\\srv\backup"
    assert raw["laser"]["_field_mm"]  # the help texts stay in the file
    assert open(settings_file + ".bak", encoding="utf-8").read() == before
    station_setup.save_settings(settings_file, {"laser.door_input_bit": ""})  # empty = no door check
    assert json.load(open(settings_file, encoding="utf-8"))["laser"]["door_input_bit"] is None
    for bad, msg in (({"security.api_key": "x"}, "cannot be changed"), ({"station.station_hosts": ["0.0.0.0"]}, "cannot"),
                     ({"laser.nope": 1}, "unknown"), ({"laser.driver": "magic"}, "one of"),
                     ({"laser.field_width_mm": "wide"}, "field_width_mm"), ({"station.open_browser": "yes"}, "true or false")):
        with pytest.raises(ValueError, match=msg):
            station_setup.save_settings(settings_file, bad)
    AppConfig.load(settings_file)  # still a valid file


def test_view_hides_the_key_and_marks_what_to_confirm(settings_file):
    items = {it["key"]: it for sec in station_setup.view(AppConfig.load(settings_file)) for it in sec["items"]}
    assert items["security.api_key"]["value"] == "••••" and not items["security.api_key"]["editable"]
    assert items["laser.ezcad_dir"]["unclear"] and items["laser.ezcad_dir"]["help"]
    assert items["laser.field_width_mm"]["help"]  # shared help text (_field_mm)
    assert items["laser.door_input_bit"]["type"] == "int?" and items["laser.driver"]["choices"] == ["ezcad", "mock"]


def test_checks_as_data(settings_file):
    out = station_setup.checks(AppConfig.load(settings_file), running=True)
    groups = [c["group"] for c in out]
    assert {"Laser", "Program", "Station", "Network", "To confirm on site"} <= set(groups)
    assert any("used by this program" in c["text"] for c in out)
    assert all(c["ok"] in (True, False, None) for c in out)
    assert "Camera" not in groups   # no camera set: nothing to check


def test_checks_name_the_camera_when_one_is_set(settings_file):
    station_setup.save_settings(settings_file, {"camera.source": "usb", "camera.device": 1})
    out = [c for c in station_setup.checks(AppConfig.load(settings_file), running=True) if c["group"] == "Camera"]
    assert len(out) == 1 and "usb, device 1" in out[0]["text"] and out[0]["key"] == "camera.source"
    with pytest.raises(ValueError):
        station_setup.save_settings(settings_file, {"camera.source": "webcam"})


def test_settings_api_view_anywhere_change_only_at_the_laser_pc(env, settings_file, ezcad):  # noqa: F811
    station = TestClient(create_app(env["portal"], env["auth"], ["testclient"], settings_path=settings_file))
    office = TestClient(create_app(env["portal"], env["auth"], [], settings_path=settings_file))
    for c in (station, office):
        login(c, "admin", "admin-pass")
    s = office.get("/api/settings").json()
    assert s["available"] and not s["can_save"] and not s["can_restart"]
    assert office.get("/api/settings/checks").status_code == 200
    assert office.post("/api/settings/search").status_code == 200  # looking changes nothing
    r = office.put("/api/settings", json={"changes": {"laser.field_width_mm": 150}})
    assert r.status_code == 403 and "laser PC" in r.json()["detail"]
    r = station.put("/api/settings", json={"changes": {"laser.field_width_mm": 150}})
    assert r.status_code == 200 and r.json()["restart_needed"]
    assert AppConfig.load(settings_file).v["laser"]["field_width_mm"] == 150.0
    r = station.put("/api/settings", json={"changes": {"security.api_key": "stolen"}})
    assert r.status_code == 422
    op = TestClient(create_app(env["portal"], env["auth"], ["testclient"], settings_path=settings_file))
    login(op, "op", "operator-pass")
    assert op.get("/api/settings").status_code == 403  # admins only


def test_autostart_on_the_settings_screen(env, settings_file, tmp_path, monkeypatch):  # noqa: F811
    """Off / normal / defensive, changed only at the laser PC; logged; not offered outside the exe."""
    import sys

    from laserportal import launcher

    station = TestClient(create_app(env["portal"], env["auth"], ["testclient"], settings_path=settings_file))
    office = TestClient(create_app(env["portal"], env["auth"], [], settings_path=settings_file))
    for c in (station, office):
        login(c, "admin", "admin-pass")
    monkeypatch.setattr(launcher, "FROZEN", False)
    assert station.get("/api/autostart").json()["available"] is False  # from source: not offered
    assert station.put("/api/autostart", json={"mode": "normal"}).status_code == 409
    if sys.platform != "win32":
        return
    startup = tmp_path / "Startup" / "SickShitServer.cmd"
    monkeypatch.setattr(launcher, "FROZEN", True)
    monkeypatch.setattr(launcher.sys, "executable", r"C:\Laser\sickshitserver.exe")
    monkeypatch.setattr(launcher, "program_dir", lambda: r"C:\Laser")
    monkeypatch.setattr(launcher, "_startup_file", lambda name=launcher.APP_NAME: str(startup))
    a = office.get("/api/autostart").json()
    assert a["available"] and a["mode"] == "off" and not a["can_change"]
    assert office.put("/api/autostart", json={"mode": "defensive"}).status_code == 403
    assert not startup.exists()
    r = station.put("/api/autostart", json={"mode": "defensive"})
    assert r.status_code == 200 and r.json() == {"mode": "defensive"}
    assert b'"run" "--config"' in startup.read_bytes() and b'"--defensive"' in startup.read_bytes()
    assert station.get("/api/autostart").json()["mode"] == "defensive"
    assert station.put("/api/autostart", json={"mode": "normal"}).json() == {"mode": "normal"}
    assert b"--defensive" not in startup.read_bytes()
    assert station.put("/api/autostart", json={"mode": "bogus"}).status_code == 422
    assert station.put("/api/autostart", json={"mode": "off"}).json() == {"mode": "off"}
    assert not startup.exists()
    with env["db"].connect() as conn:
        rows = conn.execute("SELECT * FROM change_log").fetchall()
    assert sum(1 for r in rows if "autostart" in tuple(str(x) for x in r)) == 3


def test_restart_from_the_screen(env, settings_file):  # noqa: F811
    app = create_app(env["portal"], env["auth"], ["testclient"], settings_path=settings_file)
    c = TestClient(app)
    login(c, "admin", "admin-pass")
    assert c.post("/api/restart").status_code == 409  # not started through the launcher
    called = []
    app.state.request_restart = lambda: called.append(1)
    assert c.get("/api/settings").json()["can_restart"]
    assert c.post("/api/restart").json() == {"restarting": True}
    import time

    time.sleep(1)
    assert called == [1]


def test_demo_has_no_settings_file(env):  # noqa: F811
    c = TestClient(create_app(env["portal"], env["auth"], ["testclient"]))
    login(c, "admin", "admin-pass")
    assert c.get("/api/settings").json() == {"available": False}
    assert c.post("/api/settings/search").status_code == 409


def test_command_output_in_another_code_page_does_not_crash():
    """netsh/tasklist on German Windows print cp850 ('ü' = 0x81), which cp1252 cannot decode."""
    import sys

    from laserportal import oscmd

    r = oscmd.run([sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'Regel \\x81bereinstimmen')"])
    assert r.returncode == 0 and r.stdout.startswith("Regel ") and r.stdout.endswith("bereinstimmen")


def test_folder_picker_lists_subfolders_and_marks_the_dll(env, settings_file, tmp_path):
    sic = tmp_path / "pick" / "SIC LASER PC 3.1.0 -E"
    sic.mkdir(parents=True)
    (sic / "MarkEzd.dll").write_bytes(b"MZ")
    (tmp_path / "pick" / "other").mkdir()
    (tmp_path / "pick" / ".hidden").mkdir()
    station = login(TestClient(create_app(env["portal"], env["auth"], ["testclient"], settings_path=settings_file)),
                    "admin", "admin-pass")
    r = station.get("/api/settings/folders", params={"path": str(tmp_path / "pick")})
    assert r.status_code == 200, r.text
    got = r.json()
    assert [(f["name"], f["marked"]) for f in got["folders"]] == [("SIC LASER PC 3.1.0 -E", True), ("other", False)]
    assert got["parent"] == str(tmp_path) and got["marked"] is False
    assert station.get("/api/settings/folders", params={"path": str(sic)}).json()["marked"] is True
    assert station.get("/api/settings/folders", params={"path": str(tmp_path / "nope")}).status_code == 404
    office = login(TestClient(create_app(env["portal"], env["auth"], [], settings_path=settings_file)), "admin", "admin-pass")
    assert office.get("/api/settings/folders").status_code == 403  # only at the laser PC


def test_folder_parent_on_windows():
    p = station_setup.folder_parent
    assert p("C:\\", True) == "" and p("C:\\Users", True) == "C:\\"
    assert p("C:\\Users\\Laser\\Desktop", True) == "C:\\Users\\Laser"
    assert p("\\\\srv\\share", True) is None
    assert p("/", False) is None and p("/home", False) == "/"
