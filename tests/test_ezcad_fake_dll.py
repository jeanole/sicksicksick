"""The real EzCad driver against a stand-in MarkEzd.dll (tests/fake_markezd/MarkEzd.c).

Runs only on 32-bit Windows Python with the stand-in built (see .github/workflows/ci.yml):
    FAKE_EZCAD_DIR          folder with the cdecl build
    FAKE_EZCAD_DIR_STDCALL  folder with the stdcall build
This checks everything on our side of the DLL boundary: ctypes signatures, Unicode
strings, 4-byte BOOL, WORD&, the blocking mark with Stop from a second thread, the
calling-convention setting, and the child process on a real hang and a real crash.
It cannot check the vendor DLL or the laser.
"""

import json
import os
import struct
import subprocess
import sys
import threading
import time

import pytest

CDECL_DIR = os.environ.get("FAKE_EZCAD_DIR")
STDCALL_DIR = os.environ.get("FAKE_EZCAD_DIR_STDCALL")

pytestmark = pytest.mark.skipif(
    sys.platform != "win32" or struct.calcsize("P") != 4 or not CDECL_DIR,
    reason="needs 32-bit Windows Python and the stand-in DLL (FAKE_EZCAD_DIR)",
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXT = "Prüf-Ø 42 µm"  # non-ASCII on purpose: proves the Unicode path
FIELD_TEXT = "Prüf-Ø 42"  # within the agent's default font character set (no µ)


@pytest.fixture(autouse=True)
def keep_cwd():
    cwd = os.getcwd()  # EzCadDriver changes into the EzCad folder, as the DLL expects
    yield
    os.chdir(cwd)


@pytest.fixture
def env(tmp_path, monkeypatch):
    log = tmp_path / "marks.log"
    monkeypatch.setenv("FAKE_MARK_LOG", str(log))
    monkeypatch.setenv("FAKE_MARK_MS", "200")
    monkeypatch.setenv("FAKE_INPUTS", "5")
    tdir = tmp_path / "templates"
    tdir.mkdir()
    (tdir / "plate.ezd").write_text("SERIAL=SN000\nTAG=FE-000\nLOGO\n", encoding="utf-8")
    (tdir / "hang.ezd").write_text("X=1\n", encoding="utf-8")
    (tdir / "crash.ezd").write_text("X=1\n", encoding="utf-8")
    return {"log": log, "tdir": tdir}


def marks(env):
    return env["log"].read_text(encoding="utf-8").splitlines() if env["log"].exists() else []


def driver(directory=CDECL_DIR, **kw):
    from laserportal.agent.drivers.ezcad import EzCadDriver

    return EzCadDriver(directory, owner_window="none", **kw)


def test_signatures_unicode_and_mark(env):
    d = driver()
    d.initialise()
    d.load_ezd(str(env["tdir"] / "plate.ezd"))
    objs = d.text_objects()
    assert [o.name for o in objs] == ["SERIAL", "TAG"]  # LOGO is not a text object
    assert objs[0].text == "SN000"
    d.set_text("SERIAL", TEXT)
    assert d.read_inputs() == 5
    d.mark()
    assert marks(env) == ["fly=0|SERIAL=%s|TAG=FE-000" % TEXT]  # BOOL False arrived as 0
    d.close()


def test_test_file_written_and_read_back(env):
    from laserportal.agent.drivers.base import TEST_TEXTS

    d = driver()
    d.initialise()
    path = env["tdir"] / "test_v1.ezd"
    d.make_test_file(str(path), TEST_TEXTS)
    assert path.read_text(encoding="utf-8") == "TAG={tag}\nDN=DN{dn} PN{pn}\n"
    d.load_ezd(str(path))
    assert [(o.name, o.text) for o in d.text_objects()] == [("TAG", "{tag}"), ("DN", "DN{dn} PN{pn}")]
    d.close()


def test_unnamed_text_objects_get_names_and_are_saved(env):
    # T1 is taken: the next free names are used. The logo stays unnamed.
    path = env["tdir"] / "unnamed.ezd"
    path.write_text("T1=fixed\n=SN000\n~\n=DN50\n", encoding="utf-8")
    d = driver()
    d.initialise()
    d.load_ezd(str(path))
    assert [o.name for o in d.text_objects()] == ["T1"]
    assert d.name_unnamed_texts("T") == ["T2", "T3"]  # SetEntityName (int, TCHAR*) arrived
    assert [(o.name, o.text) for o in d.text_objects()] == [("T1", "fixed"), ("T2", "SN000"), ("T3", "DN50")]
    d.save_ezd(str(path))
    assert path.read_text(encoding="utf-8") == "T1=fixed\nT2=SN000\n~\nT3=DN50\n"  # the logo got "" back
    d.close()


def test_entities_sizes_and_pens_also_of_unnamed_objects(env):
    path = env["tdir"] / "unnamed.ezd"
    path.write_text("SERIAL=1\n~\n", encoding="utf-8")
    d = driver()
    d.initialise()
    d.load_ezd(str(path))
    ents = d.entities()
    assert [(e.index, e.name, e.text, e.pen) for e in ents] == [(0, "SERIAL", True, 0), (1, "", False, 0)]
    assert ents[0].box == [10.0, 0.0, 30.0, 10.0] and ents[1].box == [15.0, 0.0, 35.0, 10.0]  # double& out
    assert [e.name for e in d.entities()] == ["SERIAL", ""]  # the lent name is given back
    d.close()


def test_pen_settings_cross_the_boundary(env):
    """GetPenParam fills int*, double* and BOOL* cells of the right width; SetPenParam takes values."""
    from laserportal.agent.drivers.base import PEN_FIELDS, DriverError

    path = env["tdir"] / "pens.ezd"
    path.write_text("SERIAL=1\n", encoding="utf-8")
    d = driver()
    d.initialise()
    d.load_ezd(str(path))
    p = d.pen(3)  # the stand-in's pen n: power 10 + n, speed 100 (n + 1), freq 20000 + 1000 n, Q pulse 1.5 + n
    assert (p.no, p.name, p.disabled) == (3, "Pen 3", False)
    assert p.params["power"] == 13.0 and p.params["speed"] == 400.0 and p.params["freq"] == 23000
    assert p.params["q_pulse"] == 4.5 and p.params["poly_tc"] == 103 and p.params["pulse_point"] is False
    values = dict(p.params, power=55.5, q_pulse=7.25, freq=31000, pulse_num=4)
    d._call("lmc1_SetPenParam", 3, *[values[f] for f, _ in PEN_FIELDS])  # what the smoke test does on the board
    assert d.pen(3).params == values
    d.load_ezd(str(path))
    assert d.pen(3).params["power"] == 13.0  # the pens come with the file
    with pytest.raises(DriverError) as e:
        d.pen(256)
    assert e.value.code == 15
    d.close()


def test_extras_cross_the_boundary(env):
    """Serial/barcode flags, font settings, fonts, board status, pen colour and wobble, pen off,
    red-light modes, one object, test burns: each with the argument types of the laser's own DLL."""
    from laserportal.agent.drivers.base import DriverError

    path = env["tdir"] / "extras.ezd"
    path.write_text("SN1=0001\nDM1=CODE\nTAG=FE-1\nLOGO\n", encoding="utf-8")
    d = driver()
    d.initialise()
    d.load_ezd(str(path))
    objs = {o.name: o for o in d.text_objects()}
    assert [(n, o.variable, o.barcode) for n, o in objs.items()] == [
        ("SN1", True, False), ("DM1", False, True), ("TAG", False, False)]
    assert objs["DM1"].font == {"font": "Arial", "height": 3.5, "width": 3.0, "angle": 0.0, "char_space": 0.25,
                                "line_space": 1.0, "space_width": 1.25, "equal_width": True}
    assert d.fonts() == [{"name": "Arial", "kinds": ["truetype"]}, {"name": "Romans", "kinds": ["shx"]},
                         {"name": "Barcode", "kinds": ["barcode"]}]
    # Not the laser's own DLL build: the field size is not read from memory.
    assert d.board_info() == {"laser_ready": True, "board_type": 2, "card_sn": 12345, "demo": False}
    p = d.pen(3)
    assert p.color == "#0300fc"  # COLORREF RGB(3, 0, 252)
    assert p.extra["wobble"] is True and p.extra["spi_wave"] == 3
    assert p.extra["wobble_diameter"] == pytest.approx(0.3) and p.extra["wobble_distance"] == pytest.approx(0.15)
    d.set_pen_disabled(0, True)  # every stand-in object has pen 0
    assert d.pen(0).disabled is True
    d.mark()
    d.set_pen_disabled(0, False)
    d.red_light_once("contour")
    d.red_light_once("frame", "TAG")
    d.red_light_once("contour", "TAG")
    with pytest.raises(DriverError) as e:
        d.red_light_once("frame", "NOPE")
    assert e.value.code == 18
    d.mark_entity("TAG")
    d.mark_line(-5, 0, 5, 0, 2)
    d.mark_point(0, 5, 20, 1)
    d.mark_crosses([(-10, -10), (0, 0), (10, 10)], 2)
    d.mark_check_lines()
    assert marks(env) == ["fly=0", "entity=TAG|TAG=FE-1", "line=-5.00,0.00,5.00,0.00|pen=2",
                          "point=0.00,5.00|ms=20.0|pen=1", "crosses=3|first=-10.00,-10.00|last=10.00,10.00|half=2.00",
                          "check_lines"]
    d.close()


def test_add_file_places_scales_and_saves(env):
    src = env["tdir"] / "logo.dxf"
    src.write_text("0\nEOF\n")
    d = driver()
    d.initialise()
    d.load_ezd(str(env["tdir"] / "plate.ezd"))
    # The stand-in takes every file as 20 x 10 mm: scale 2 -> 40 x 20, align 2 = bottom right on (5, -3).
    d.add_file(str(src), "DXF1", 5.0, -3.0, 2, 2.0, 7, True)
    dxf = [e for e in d.entities() if e.name == "DXF1"][0]
    assert dxf.box == [-35.0, -3.0, 5.0, 17.0] and dxf.pen == 7 and dxf.text is False
    out = env["tdir"] / "plate_v2.ezd"
    d.save_ezd(str(out))
    assert out.read_text(encoding="utf-8") == "SERIAL=SN000\nTAG=FE-000\nLOGO\nDXF1\n"
    from laserportal.agent.drivers.base import DriverError

    with pytest.raises(DriverError) as e:
        d.add_file(str(env["tdir"] / "missing.dxf"), "X", 0, 0, 8, 1.0, 0, False)
    assert e.value.code == 12  # READFILE
    with pytest.raises(DriverError) as e:
        d.add_file(str(src), "X", 0, 0, 8, 1.0, 300, False)
    assert e.value.code == 15  # PENNO
    d.close()


def test_outputs_reach_the_dll(env, tmp_path, monkeypatch):
    log = tmp_path / "out.log"
    monkeypatch.setenv("FAKE_OUTPUT_LOG", str(log))
    d = driver()
    d.initialise()
    d.write_outputs(0b1)
    d.write_outputs(d.read_outputs() | 0b1000)  # WORD passed by value, read back through WORD&
    assert d.read_outputs() == 0b1001
    assert log.read_text().split() == ["1", "9"]
    d.close()


def test_dll_error_codes(env):
    from laserportal.agent.drivers.base import DriverError

    d = driver()
    with pytest.raises(DriverError) as e:
        d.load_ezd(str(env["tdir"] / "plate.ezd"))
    assert e.value.code == 11  # NOINITIAL
    d.initialise()
    with pytest.raises(DriverError) as e:
        d.load_ezd(str(env["tdir"] / "missing.ezd"))
    assert e.value.code == 12  # READFILE
    d.load_ezd(str(env["tdir"] / "plate.ezd"))
    with pytest.raises(DriverError) as e:
        d.set_text("LOGO", "x")
    assert e.value.code == 16  # NOTTEXT
    d.close()


def test_stop_from_second_thread(env, monkeypatch):
    monkeypatch.setenv("FAKE_MARK_MS", "10000")
    d = driver()
    d.initialise()
    d.load_ezd(str(env["tdir"] / "plate.ezd"))
    done = {}

    def run():
        d.mark()
        done["t"] = time.perf_counter()

    th = threading.Thread(target=run)
    th.start()
    time.sleep(0.3)
    t_stop = time.perf_counter()
    d.stop_mark()
    th.join(5)
    assert not th.is_alive()
    assert done["t"] - t_stop < 0.5  # spec section 9: Stop reaches the board in under 0.5 s
    assert marks(env) == []
    d.close()


@pytest.mark.skipif(not STDCALL_DIR, reason="stdcall build not given")
def test_calling_convention_setting(env):
    d = driver(STDCALL_DIR, calling_convention="stdcall")
    d.initialise()
    d.load_ezd(str(env["tdir"] / "plate.ezd"))
    assert [o.name for o in d.text_objects()] == ["SERIAL", "TAG"]
    d.close()


def _cycle(d, env, text):
    d.initialise()
    d.load_ezd(str(env["tdir"] / "plate.ezd"))
    names = [o.name for o in d.text_objects()]
    d.set_text("SERIAL", text)
    inputs = d.read_inputs()
    d.mark()
    d.close()
    return names, inputs


@pytest.mark.skipif(not STDCALL_DIR, reason="stdcall build not given")
@pytest.mark.parametrize("dll_dir,setting", [("cdecl", "stdcall"), ("stdcall", "cdecl")])
def test_wrong_calling_convention_still_calls_correctly(env, dll_dir, setting):
    """Finding from CI: ctypes does NOT raise on a convention mismatch.

    32-bit CPython calls through libffi, which restores the stack pointer after every
    call, so a wrong setting is expected not to corrupt the stack. This checks that every
    call still returns the right result in both directions.
    """
    d = driver({"cdecl": CDECL_DIR, "stdcall": STDCALL_DIR}[dll_dir], calling_convention=setting)
    names, inputs = _cycle(d, env, "W-" + setting)
    assert names == ["SERIAL", "TAG"] and inputs == 5
    assert marks(env) == ["fly=0|SERIAL=W-%s|TAG=FE-000" % setting]


def make_controller(env, door_input_bit=None):
    from laserportal.agent.controller import Controller
    from laserportal.agent.driver_host import ProcessDriver

    drv = ProcessDriver("ezcad", {"ezcad_dir": CDECL_DIR, "owner_window": "none"}, call_timeout=3, mark_timeout=20)
    return Controller(drv, str(env["tdir"]), door_input_bit=door_input_bit, door_open_level=1,
                      input_poll_seconds=0, call_timeout=15)


@pytest.mark.parametrize("bit,is_open", [(0, True), (1, False), (2, True)])
def test_door_bit_read_through_child(env, bit, is_open):
    c = make_controller(env, door_input_bit=bit)  # FAKE_INPUTS=5 = 0b101
    try:
        c.connect()
        assert c.driver.pid != os.getpid()
        assert c.status()["inputs"] == 5
        assert c.status()["door_open"] is is_open
    finally:
        c.shutdown()


def test_full_cycle_hang_and_crash_through_child(env):
    from laserportal.agent.controller import AgentError
    from laserportal.agent.driver_host import DIED, HUNG
    from laserportal.common import states as S

    c = make_controller(env)
    try:
        c.connect()
        c.load_job("J1", "plate.ezd", {"SERIAL": FIELD_TEXT, "TAG": "FE-1"},
                   [{"name": "SERIAL", "max_length": 20}, {"name": "TAG", "max_length": 20}])
        c.mark("a1")
        assert c.get_attempt("a1", wait=10)["result"] == S.RESULT_MARKED
        assert marks(env) == ["fly=0|SERIAL=%s|TAG=FE-1" % FIELD_TEXT]
        c.ack_attempt("a1")

        with pytest.raises(AgentError) as e:  # the stand-in never returns from hang.ezd
            c.inspect_template("hang.ezd")
        assert e.value.detail["code"] == HUNG and c.state == S.ERROR
        c.reset()
        c.connect()

        with pytest.raises(AgentError) as e:  # access violation inside the DLL; ctypes catches it
            c.inspect_template("crash.ezd")
        assert e.value.detail["code"] == DIED and c.state == S.ERROR
        assert "access violation" in e.value.detail["message"]
        assert not c.driver.alive()  # the process with the corrupt DLL is gone
        c.reset()
        c.connect()
        assert c.state == S.IDLE and c.driver.starts == 3
    finally:
        c.shutdown()


def test_smoke_test_unattended(tmp_path):
    child_env = dict(os.environ, FAKE_INPUTS="5")
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "smoke_test.py"), "--ezcad-dir", CDECL_DIR,
                          "--owner-window", "none", "--unattended"],
                         capture_output=True, text=True, timeout=60, cwd=str(tmp_path), env=child_env)
    assert out.returncode == 0, out.stdout + out.stderr
    assert "unattended initialisation worked" in out.stdout
    assert "inputs after init: 0000000000000101" in out.stdout


def test_smoke_test_creates_its_own_test_file(tmp_path):
    child_env = dict(os.environ, SMOKE_LOG_DIR=str(tmp_path), FAKE_MARK_MS="50")
    out = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "smoke_test.py"), "--ezcad-dir", CDECL_DIR,
                          "--owner-window", "none"], input="y\n" + "n\n" * 10,
                         capture_output=True, text=True, timeout=60, cwd=str(tmp_path), env=child_env)
    assert out.returncode == 0, out.stdout + out.stderr
    assert (tmp_path / "smoke_test.ezd").read_text(encoding="utf-8") == "SMOKE=SMOKE-01\n"
    assert "1 objects, named: ['SMOKE']" in out.stdout


def test_layout_offset_reaches_the_dll(env):
    """Several plates in one run: lmc1_SetRotateMoveParam moves the layout for each mark."""
    d = driver()
    d.initialise()
    assert d.layout_supported
    d.load_ezd(str(env["tdir"] / "plate.ezd"))
    for dx, dy, tag in ((0, 0, "A"), (45.5, 0, "B"), (0, -25, "C")):
        d.set_text("TAG", tag)
        d.set_offset(dx, dy)
        d.mark()
    d.set_offset(0, 0)
    d.close()
    assert marks(env) == ["fly=0|SERIAL=SN000|TAG=A",
                          "fly=0|at=45.5,0.0|SERIAL=SN000|TAG=B",
                          "fly=0|at=0.0,-25.0|SERIAL=SN000|TAG=C"]


def test_several_plates_through_child_process(env):
    from laserportal.common import states as S

    c = make_controller(env)
    try:
        c.connect()
        slots = [{"key": "1", "values": {"SERIAL": "S1", "TAG": "T1"}, "dx": 0, "dy": 0},
                 {"key": "2", "values": {"SERIAL": "S2", "TAG": "T2"}, "dx": 55, "dy": 0}]
        c.load_job("B1", "plate.ezd", fields=[{"name": "SERIAL"}, {"name": "TAG"}], slots=slots)
        c.mark("r1")
        att = c.get_attempt("r1", wait=10)
        assert [s["result"] for s in att["slots"]] == ["marked", "marked"]
        assert marks(env) == ["fly=0|SERIAL=S1|TAG=T1", "fly=0|at=55.0,0.0|SERIAL=S2|TAG=T2"]
    finally:
        c.shutdown()


def test_alignment_rotation_reaches_the_dll_in_radians(env):
    d = driver()
    d.initialise()
    d.load_ezd(str(env["tdir"] / "plate.ezd"))
    d.set_offset(1.0, 2.0, 90.0, 5.0, 5.0)  # degrees in the portal, radians in the SDK
    d.mark()
    d.set_offset(0, 0)
    d.close()
    assert marks(env) == ["fly=0|at=1.0,2.0|rot=1.5708@5.0,5.0|SERIAL=SN000|TAG=FE-000"]


def test_layout_centre_from_object_sizes(env):
    d = driver()
    d.initialise()
    d.load_ezd(str(env["tdir"] / "plate.ezd"))  # SERIAL (object 0) and TAG (object 1) are text
    assert d.layout_center() == (22.5, 5.0)     # union of 10..30 and 15..35 mm, 0..10 mm
    d.close()


def test_curves_cross_the_boundary(env):
    """lmc1_GetAllCurveFromLib's array of pointers to {pen, flag, n, x[], y[]}, read and freed."""
    path = env["tdir"] / "lines.ezd"
    path.write_text("SERIAL=1\n~\n", encoding="utf-8")
    d = driver()
    d.initialise()
    d.load_ezd(str(path))
    assert d.curves() == [(0, [[10.0, 0.0], [30.0, 0.0], [30.0, 10.0], [10.0, 10.0], [10.0, 0.0]]),
                          (0, [[15.0, 0.0], [35.0, 0.0], [35.0, 10.0], [15.0, 10.0], [15.0, 0.0]])]
    d.close()
