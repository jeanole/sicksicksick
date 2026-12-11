"""Edges of the agent found in review: a Stop the DLL answers without ending the mark, the cycle
output after a dead driver, a red-light pass that fails while it is stopped, slow template jobs,
an unreadable template at load, a DLL crash without the driver process, Stop during a door pulse."""
import json
import threading
import time

import pytest

from laserportal.agent import controller as controller_mod
from laserportal.agent.controller import AgentError, Controller
from laserportal.agent.drivers.base import DriverError
from laserportal.agent.drivers.mock import MockDriver
from laserportal.common import states as S

FIELDS = [{"name": "SERIAL", "max_length": 10, "required": True}]


@pytest.fixture
def tdir(tmp_path):
    (tmp_path / "plate.ezd").write_text(json.dumps({"objects": [{"name": "SERIAL"}]}))
    return tmp_path


@pytest.fixture
def make(tdir):
    ctls = []

    def _make(connect=True, mark_seconds=0.2, call_timeout=5, **kw):
        d = MockDriver(mark_seconds=mark_seconds, red_light_seconds=0.05)
        c = Controller(d, str(tdir), door_input_bit=2, input_poll_seconds=0, call_timeout=call_timeout, **kw)
        ctls.append(c)
        if connect:
            c.connect()
        return c, d

    yield _make
    for c in ctls:
        c.shutdown()


def load(c):
    return c.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, FIELDS)


def wait_state(c, state, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if c.state == state:
            return
        time.sleep(0.01)
    raise AssertionError("state %s, expected %s" % (c.state, state))


def test_stop_that_does_not_end_the_mark_gives_it_up(make, monkeypatch):
    monkeypatch.setattr(controller_mod, "STOP_ESCALATE_SECONDS", 3.5)
    c, d = make(mark_seconds=20)
    load(c)
    c.mark("a1")
    time.sleep(0.2)
    d.stop_mark = lambda: None  # the DLL answers Stop, lmc1_Mark does not return
    assert c.stop()["state"] == S.MARKING  # not held: Stop itself returns after its 3 s
    att = c.get_attempt("a1", wait=3)
    assert att["result"] == S.RESULT_FAILED and "after Stop" in att["error_message"]
    wait_state(c, S.ERROR)  # out of Marking: Reset + Connect work, not 10 minutes of waiting
    d._stop.set()  # let the simulated mark end


def test_stop_that_ends_the_mark_does_not_escalate(make, monkeypatch):
    monkeypatch.setattr(controller_mod, "STOP_ESCALATE_SECONDS", 3.5)
    c, d = make(mark_seconds=5)
    load(c)
    c.mark("a1")
    c.stop()
    assert c.get_attempt("a1", wait=3)["result"] == S.RESULT_STOPPED
    wait_state(c, S.IDLE)
    assert c._stop_escalating is False


def test_cycle_output_left_on_is_switched_off_at_connect(make):
    c, d = make(connect=False, cycle_output_bit=3)
    d.outputs = 0b1001  # "cycle in progress" kept by the board after the driver process was killed
    c.connect()
    assert d.outputs == 0b0001  # only the cycle output: the other one stays on


def test_red_light_pass_that_fails_on_stop_leaves_error_not_loaded(make):
    for _ in range(10):  # the old order of wake-up and callback was a matter of timing
        c, d = make()
        load(c)
        go = threading.Event()

        def failing_pass(mode="frame", entity=None, go=go):
            go.wait(5)
            raise DriverError("lmc1_RedLightMark", 9, "simulated")

        d.red_light_once = failing_pass
        d.stop_mark = go.set
        c.preview_start()
        time.sleep(0.05)
        st = c.preview_stop()
        assert st["state"] == S.ERROR and c.job is None
        c.shutdown()


def test_red_light_stop_waits_for_a_fault_that_is_being_set(make, monkeypatch):
    """The pass's own callback has taken the fault but not set it yet when Stop looks: Stop must
    wait for it and answer Error, not Loaded (it used to depend on which thread was faster)."""
    c, d = make()
    load(c)
    go = threading.Event()

    def failing_pass(mode="frame", entity=None):
        go.wait(5)
        raise DriverError("lmc1_RedLightMark", 9, "simulated")

    real_fault = c._fault

    def slow_fault(*a):
        time.sleep(0.3)  # the callback thread is slow: the stopping thread gets there meanwhile
        real_fault(*a)

    monkeypatch.setattr(c, "_fault", slow_fault)
    d.red_light_once = failing_pass
    d.stop_mark = go.set
    c.preview_start()
    time.sleep(0.05)
    st = c.preview_stop()
    assert st["state"] == S.ERROR and c.job is None
    c.shutdown()


def test_slow_template_job_is_not_a_hang(make):
    c, d = make(call_timeout=0.4)
    slow = d.text_objects

    def text_objects():
        time.sleep(0.6)  # longer than one call timeout: several healthy calls of a large template
        return slow()

    d.text_objects = text_objects
    assert load(c)["state"] == S.LOADED


def test_unreadable_template_at_load_is_a_file_error_not_a_fault(make):
    c, d = make()
    good = d.load_ezd

    def bad(path):
        raise DriverError("lmc1_LoadEzdFile", 12, "READFILE (cannot read the file)")

    d.load_ezd = bad
    with pytest.raises(AgentError) as e:
        load(c)
    assert e.value.status_code == 422 and "plate.ezd" in str(e.value)
    assert c.state == S.IDLE and c.job is None  # the board is fine: no Reset + Connect needed
    d.load_ezd = good
    assert load(c)["state"] == S.LOADED


def test_dll_crash_without_the_driver_process_is_a_fault(make):
    c, d = make()
    d.seh_on = "load_ezd"  # what ctypes raises on an access violation
    with pytest.raises(AgentError) as e:
        load(c)
    d.seh_on = None
    assert e.value.status_code == 502 and c.state == S.ERROR
    assert "access violation" in c.last_error["message"]


def test_dll_that_cannot_be_loaded_is_a_fault_at_connect(make):
    c, d = make(connect=False)

    def no_dll():
        raise OSError("[WinError 126] The specified module could not be found")

    d.initialise = no_dll
    with pytest.raises(AgentError) as e:  # an AgentError: auto-connect at start-up logs it and goes on
        c.connect()
    assert e.value.status_code == 502 and c.state == S.ERROR


def test_stop_during_a_door_pulse_keeps_the_red_light_off(make):
    c, d = make(door_close_output_bit=3, door_close_pulse_ms=400)
    load(c)
    c.preview_start()
    t = threading.Thread(target=c.close_door, daemon=True)
    t.start()
    time.sleep(0.2)  # inside the pulse: the red light is paused, the state is Loaded
    c.stop()
    t.join(3)
    assert not t.is_alive()
    time.sleep(0.2)
    assert c.state == S.LOADED


def test_door_pulse_without_a_stop_puts_the_red_light_back(make):
    c, d = make(door_close_output_bit=3, door_close_pulse_ms=50)
    load(c)
    c.preview_start()
    c.close_door()
    assert c.state == S.PREVIEW
    c.preview_stop()
