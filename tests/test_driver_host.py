"""The DLL in a child process: hangs and crashes end in Error, Reset + Connect recover."""

import json
import os
import time

import pytest

from laserportal.agent.controller import AgentError, Controller
from laserportal.agent.driver_host import DIED, HUNG, ProcessDriver
from laserportal.common import states as S

FIELDS = [{"name": "SERIAL", "max_length": 10}]


@pytest.fixture
def tdir(tmp_path):
    (tmp_path / "plate.ezd").write_text(json.dumps({"objects": [{"name": "SERIAL"}]}))
    return tmp_path


@pytest.fixture
def ctl(tdir):
    drv = ProcessDriver("mock", {"mark_seconds": 0.3, "red_light_seconds": 0.05},
                        call_timeout=1.5, mark_timeout=3, stop_timeout=2)
    c = Controller(drv, str(tdir), input_poll_seconds=0, call_timeout=10)
    yield c
    c.shutdown()
    drv.kill()


def load(c, value="A1"):
    return c.load_job("J", "plate.ezd", {"SERIAL": value}, FIELDS)


def wait_state(c, state, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if c.state == state:
            return
        time.sleep(0.02)
    raise AssertionError("state %s, expected %s" % (c.state, state))


def test_runs_in_child_process(ctl):
    ctl.connect()
    pid = ctl.driver.pid
    assert pid and pid != os.getpid()
    assert ctl.status()["driver_process"] == {"pid": pid, "starts": 1}
    load(ctl)
    ctl.mark("a1")
    assert ctl.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED
    wait_state(ctl, S.IDLE)


def test_stop_reaches_child_while_mark_blocks(ctl):
    ctl.connect()
    ctl.driver.set_child_attr("mark_seconds", 10)
    load(ctl)
    ctl.mark("a1")
    time.sleep(0.2)
    t0 = time.time()
    ctl.stop()
    att = ctl.get_attempt("a1", wait=5)
    assert att["result"] == S.RESULT_STOPPED
    assert time.time() - t0 < 1.0
    wait_state(ctl, S.IDLE)


def test_hung_call_kills_child_then_reset_and_connect_recover(ctl):
    ctl.connect()
    first_pid = ctl.driver.pid
    ctl.driver.set_child_attr("hang_on", "load_ezd")
    t0 = time.time()
    with pytest.raises(AgentError) as e:
        load(ctl)
    assert time.time() - t0 < 5
    assert e.value.detail["code"] == HUNG
    assert ctl.state == S.ERROR
    assert not ctl.driver.alive()

    ctl.reset()
    assert ctl.state == S.OFFLINE
    ctl.connect()
    assert ctl.driver.pid != first_pid and ctl.driver.starts == 2
    load(ctl)  # the new child has no hang hook
    assert ctl.state == S.LOADED


def test_crash_during_mark_is_a_failed_attempt(ctl):
    ctl.connect()
    load(ctl)
    ctl.driver.set_child_attr("crash_on", "mark")
    ctl.mark("a1")
    att = ctl.get_attempt("a1", wait=5)
    assert att["result"] == S.RESULT_FAILED and att["error_code"] == DIED
    wait_state(ctl, S.ERROR)
    ctl.reset()
    ctl.connect()
    assert ctl.state == S.IDLE


def test_mark_that_never_ends_is_killed(ctl):
    ctl.connect()
    load(ctl)
    ctl.driver.set_child_attr("hang_on", "mark")
    ctl.mark("a1")
    att = ctl.get_attempt("a1", wait=8)
    assert att["result"] == S.RESULT_FAILED and att["error_code"] == HUNG
    wait_state(ctl, S.ERROR)


def test_dll_error_codes_pass_through(ctl):
    ctl.connect()
    load(ctl)
    ctl.driver.set_child_attr("fail_next_mark", 9)
    ctl.mark("a1")
    att = ctl.get_attempt("a1", wait=5)
    assert att["result"] == S.RESULT_FAILED and att["error_code"] == 9 and att["error_call"] == "mark"
    assert ctl.driver.alive()  # an ordinary DLL error does not cost the process


def test_disconnect_ends_child(ctl):
    ctl.connect()
    assert ctl.driver.alive()
    ctl.disconnect()
    assert not ctl.driver.alive()
    ctl.connect()
    assert ctl.driver.alive() and ctl.state == S.IDLE


def test_caught_dll_crash_kills_child(ctl):
    """On Windows ctypes catches an access violation and raises OSError("exception: ...").
    The process survives with a possibly corrupt DLL, so the agent must end it."""
    ctl.connect()
    first = ctl.driver.pid
    ctl.driver.set_child_attr("seh_on", "load_ezd")
    with pytest.raises(AgentError) as e:
        load(ctl)
    assert e.value.detail["code"] == DIED and "access violation" in e.value.detail["message"]
    assert ctl.state == S.ERROR and not ctl.driver.alive()
    ctl.reset()
    ctl.connect()
    assert ctl.driver.pid != first and ctl.state == S.IDLE


def test_crash_in_stop_kills_child(ctl):
    """Stop takes DIED as "the process was killed, the laser with it": a crash inside lmc1_StopMark
    must make that true, or the mark would run on while Stop said OK."""
    ctl.connect()
    ctl.driver.set_child_attr("mark_seconds", 10)
    ctl.driver.set_child_attr("seh_on", "stop_mark")
    load(ctl)
    ctl.mark("a1")
    time.sleep(0.2)
    ctl.stop()
    assert not ctl.driver.alive()
    assert ctl.get_attempt("a1", wait=5)["result"] != S.RESULT_MARKED


def test_ordinary_oserror_is_not_a_crash(ctl):
    from laserportal.agent.driver_host import _reply

    class D:
        stop_supported = True

    def boom():
        raise OSError("disk full")

    assert _reply(D(), boom)[0] == "err"


def test_template_editing_calls_cross_the_process(ctl, tdir):
    (tdir / "unnamed.ezd").write_text(json.dumps({"objects": [{"name": "", "text": "A", "box": [0, 0, 5, 2]}]}))
    (tdir / "logo.dxf").write_text("0\nEOF\n")
    ctl.connect()
    out = ctl.inspect_template("unnamed.ezd", name_texts=True)
    assert out["renamed"] == ["T1"] and out["entities"][0]["box"] == [0, 0, 5, 2]
    assert json.loads((tdir / "unnamed.ezd").read_text())["objects"][0]["name"] == "T1"
    out = ctl.import_file("unnamed.ezd", "logo.dxf", "unnamed_v2.ezd", "DXF1", 1.0, 2.0, 0, 1.0, 3, False)
    assert [(e["name"], e["box"], e["pen"]) for e in out["entities"]][-1] == ("DXF1", [1.0, 2.0, 11.0, 12.0], 3)


def test_driver_that_cannot_be_made_says_why(tdir):
    """make_driver failing in the child (e.g. "run the agent with 32-bit Python") must reach
    connect() with its own message, not as "driver process ended"."""
    drv = ProcessDriver("no-such-driver", {}, call_timeout=5)
    c = Controller(drv, str(tdir), input_poll_seconds=0, call_timeout=10)
    try:
        with pytest.raises(AgentError) as e:
            c.connect()
        assert "unknown driver 'no-such-driver'" in e.value.detail["message"]
        assert e.value.detail["code"] != DIED and c.state == S.ERROR
        c.reset()
        assert c.state == S.OFFLINE and not drv.alive()
    finally:
        c.shutdown()
        drv.kill()
