"""laser.test_mode: the DLL starts in the SDK's test mode without a board, and nothing is marked."""

import json
import os
import struct
import sys

import pytest

from laserportal.agent.controller import AgentError, Controller
from laserportal.agent.drivers.base import DriverError
from laserportal.agent.drivers.mock import MockDriver
from laserportal.app_config import AppConfig
from laserportal.common import states as S
from laserportal.station_setup import checks

CDECL_DIR = os.environ.get("FAKE_EZCAD_DIR")
needs_fake_dll = pytest.mark.skipif(
    sys.platform != "win32" or struct.calcsize("P") != 4 or not CDECL_DIR,
    reason="needs 32-bit Windows Python and the stand-in DLL (FAKE_EZCAD_DIR)")


def test_setting_is_off_by_default_and_reaches_the_agent(tmp_path):
    p = tmp_path / "sickshitserver.json"
    raw = AppConfig.write_default(str(p))
    assert raw["laser"]["test_mode"] is False and "Never on at the laser" in raw["laser"]["_test_mode"]
    assert AppConfig.load(str(p)).agent().test_mode is False
    raw["laser"]["test_mode"] = True
    p.write_text(json.dumps(raw), encoding="utf-8")
    assert AppConfig.load(str(p)).agent().test_mode is True


def test_check_says_test_mode_is_on(tmp_path):
    p = tmp_path / "sickshitserver.json"
    raw = AppConfig.write_default(str(p))
    raw["laser"].update({"test_mode": True, "ezcad_dir": str(tmp_path)})
    p.write_text(json.dumps(raw), encoding="utf-8")
    lines = [x for x in checks(AppConfig.load(str(p))) if x.get("key") == "laser.test_mode"]
    assert len(lines) == 1 and "nothing is marked" in lines[0]["text"] and lines[0]["ok"] is None


@pytest.fixture
def ctl(tmp_path):
    (tmp_path / "plate.ezd").write_text(json.dumps({"objects": [{"name": "SERIAL"}]}))
    driver = MockDriver(mark_seconds=0.05, red_light_seconds=0.01)
    c = Controller(driver, str(tmp_path), input_poll_seconds=0, call_timeout=5, test_mode=True)
    yield c
    c.shutdown()


def test_controller_refuses_marks_and_test_burns(ctl):
    ctl.connect()
    ctl.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, [{"name": "SERIAL", "max_length": 10, "required": True}])
    assert ctl.state == S.LOADED and ctl.status()["test_mode"] is True
    for call in (lambda: ctl.mark("a1"), lambda: ctl.mark("a2", entity="SERIAL"),
                 lambda: ctl.test_burn("line", {"x1": 0, "y1": 0, "x2": 1, "y2": 0})):
        with pytest.raises(AgentError) as e:
            call()
        assert e.value.status_code == 409 and "test mode" in str(e.value)
    assert ctl.state == S.LOADED and ctl.driver.marks == [] and ctl.attempts == {}


def test_status_says_no_test_mode_by_default(tmp_path):
    c = Controller(MockDriver(), str(tmp_path), input_poll_seconds=0)
    try:
        assert c.status()["test_mode"] is False
    finally:
        c.shutdown()


@needs_fake_dll
def test_dll_starts_without_a_board_and_marks_nothing(tmp_path, monkeypatch):
    from laserportal.agent.drivers.ezcad import EzCadDriver

    cwd = os.getcwd()  # the driver changes into the EzCad folder
    log = tmp_path / "marks.log"
    monkeypatch.setenv("FAKE_MARK_LOG", str(log))
    monkeypatch.setenv("FAKE_MARK_MS", "10")
    monkeypatch.setenv("FAKE_NO_DEVICE", "1")  # no board on this PC
    plate = tmp_path / "plate.ezd"
    plate.write_text("SERIAL=SN000\nLOGO\n", encoding="utf-8")
    try:
        normal = EzCadDriver(CDECL_DIR, owner_window="none")
        with pytest.raises(DriverError) as e:
            normal.initialise()
        assert e.value.code == 4  # NODEVICE
        normal.close()

        d = EzCadDriver(CDECL_DIR, owner_window="none", test_mode=True)
        d.initialise()  # True arrived as a BOOL: the stand-in lets test mode start without a board
        d.load_ezd(str(plate))
        assert [o.name for o in d.text_objects()] == ["SERIAL"]
        d.set_text("SERIAL", "A1")
        for burn in (d.mark, lambda: d.mark_entity("SERIAL"), lambda: d.mark_line(0, 0, 1, 0, 0),
                     lambda: d.mark_point(0, 0, 1, 0), lambda: d.mark_crosses([(0, 0)], 1),
                     d.mark_check_lines):
            with pytest.raises(DriverError) as e:
                burn()
            assert "test mode" in str(e.value)
        assert not log.exists()  # the DLL was never asked to mark
        d.close()
    finally:
        os.chdir(cwd)
