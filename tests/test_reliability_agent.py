"""Findings of the reliability review on the laser side: each fired, or left something on, before the fix."""

import json
import subprocess
import threading
import time

import pytest

from laserportal.agent.controller import AgentError, Controller
from laserportal.agent.drivers.base import DriverError
from laserportal.agent.drivers.mock import MockDriver
from laserportal.app_config import AppConfig

F = [{"name": "SERIAL", "max_length": 10, "required": True}]
SLOTS = [{"key": str(i), "values": {"SERIAL": "A%d" % i}, "dx": i * 10, "dy": 0} for i in range(3)]
DOOR = 2


@pytest.fixture
def make(tmp_path):
    (tmp_path / "p.ezd").write_text(json.dumps({"objects": [{"name": "SERIAL"}]}))
    made = []

    def build(mark_seconds=0.2, **kw):
        d = MockDriver(mark_seconds=mark_seconds, red_light_seconds=0.02)
        c = Controller(d, str(tmp_path), door_input_bit=DOOR, input_poll_seconds=0, call_timeout=5, **kw)
        c.connect()
        made.append(c)
        return c, d

    yield build
    for c in made:
        c.shutdown()


def plates(c, a):
    return [s["result"] for s in c.get_attempt(a, wait=8)["slots"]]


def test_the_next_plate_never_starts_with_the_door_open(make):
    """The machine opens the door at the end of plate 1: plates 2 and 3 were fired and logged as marked."""
    c, d = make(door_opens_after_mark=True)
    c.load_job("J", "p.ezd", fields=F, slots=SLOTS)
    real = d.mark

    def mark():
        r = real()
        d.inputs |= 1 << DOOR
        return r

    d.mark = mark
    c.mark("a")
    assert plates(c, "a") == ["marked", "not_fired", "not_fired"] and len(d.marks) == 1
    a = c.get_attempt("a")
    assert a["result"] == "failed" and "before plate 1: door is open" in a["error_message"]
    assert c.state == "Idle"   # no fault of the board


def test_a_door_opened_while_waiting_for_the_inputs_refuses_the_mark(make):
    c, d = make(mark_input_condition="xxxxxxxxxxxxxxx0", mark_input_wait=3)
    c.load_job("J", "p.ezd", {"SERIAL": "A"}, F)
    d.inputs = 1

    def later():
        time.sleep(0.3)
        d.inputs = 1 << DOOR   # the condition is met now, and the door is open

    threading.Thread(target=later).start()
    with pytest.raises(AgentError) as e:
        c.mark("a")
    assert e.value.status_code == 409 and "door is open" in e.value.message and not d.marks


def test_a_door_opened_just_before_the_laser_starts_keeps_it_from_firing(make):
    c, d = make(mark_seconds=2, inputs_while_marking=True)
    c.load_job("J", "p.ezd", {"SERIAL": "A"}, F)
    real = d.read_outputs

    def slow():
        d.inputs |= 1 << DOOR
        time.sleep(0.4)
        return real()

    d.read_outputs = slow   # the DLL call before lmc1_Mark
    c.mark("a")
    assert plates(c, "a") == ["not_fired"] and not d.marks


def test_a_stop_for_the_door_the_dll_forgot_is_sent_again(make):
    c, d = make(mark_seconds=2, inputs_while_marking=True)
    c.load_job("J", "p.ezd", {"SERIAL": "A"}, F)
    real, stops = d.stop_mark, []

    def stop():
        stops.append(1)
        if len(stops) > 2:   # the first ones came before the DLL was marking
            real()

    d.stop_mark = stop
    t0 = time.time()
    c.mark("a")
    time.sleep(0.2)
    d.inputs |= 1 << DOOR
    assert plates(c, "a") == ["failed"] and len(stops) > 2 and time.time() - t0 < 1.8


def test_stop_cancels_a_test_burn_in_preparation(make):
    c, d = make(require_laser_ready=True)
    real = d.board_info

    def slow():
        time.sleep(0.6)
        return real()

    d.board_info = slow
    out = []

    def burn():
        try:
            out.append(c.test_burn("point", {"x": 0, "y": 0, "ms": 100}))
        except AgentError as e:
            out.append(e)

    th = threading.Thread(target=burn)
    th.start()
    time.sleep(0.2)
    c.stop()
    th.join()
    assert isinstance(out[0], AgentError) and "stopped before" in out[0].message and not d.burns


def test_no_further_plate_after_a_stop_the_dll_cannot_do(make):
    c, d = make(mark_seconds=0.4)
    c.load_job("J", "p.ezd", fields=F, slots=SLOTS)

    def none():
        raise DriverError("lmc1_StopMark", -2, "none")

    d.stop_mark = none
    c.mark("a")
    time.sleep(0.15)
    with pytest.raises(AgentError):
        c.stop()
    assert plates(c, "a") == ["marked", "not_fired", "not_fired"]


def test_a_mark_asked_for_before_a_stop_is_refused(make):
    c, d = make()
    c.load_job("J", "p.ezd", {"SERIAL": "A"}, F)
    seen = c.status()["stop_seq"]
    c.stop()
    with pytest.raises(AgentError) as e:
        c.mark("a", stop_seq=seen)
    assert "stopped before" in e.value.message and not d.marks
    c.mark("b", stop_seq=c.status()["stop_seq"])
    assert plates(c, "b") == ["marked"]


def test_the_door_output_goes_off_after_an_error_during_the_pulse(make):
    c, d = make(door_close_output_bit=3, door_close_pulse_ms=20)
    real, n = d.read_outputs, []

    def read():
        n.append(1)
        if len(n) == 2:
            raise DriverError("read_outputs", 9, "glitch")
        return real()

    d.read_outputs = read
    try:
        c.close_door()
    except AgentError:
        pass
    assert not d.outputs & 1 << 3


def test_the_turning_point_of_an_alignment_is_limited(make):
    c, _d = make()
    with pytest.raises(AgentError) as e:
        c.load_job("J", "p.ezd", {"SERIAL": "A"}, F, align={"angle": 1, "cx": 1e6})
    assert e.value.status_code == 422


@pytest.mark.parametrize("bad", [{"door_input_bit": 20}, {"door_input_bit": "2"}, {"door_input_bit": True},
                                 {"door_open_level": 2}, {"call_timeout_s": 0}, {"cycle_output_bit": 40},
                                 {"start_input_bit": -1}, {"mark_input_wait_s": float("nan")}])
def test_settings_that_would_switch_the_door_check_off_are_refused(tmp_path, bad):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"laser": bad}))
    with pytest.raises(ValueError) as e:
        AppConfig.load(str(p))
    assert list(bad)[0] in str(e.value)


@pytest.mark.parametrize("code,out", [(1, ""), (0, ""), (0, "INFO: No tasks are running")])
def test_a_failed_tasklist_is_not_taken_for_a_free_board(monkeypatch, code, out):
    from laserportal.agent import system

    class Win:
        platform = "win32"

    monkeypatch.setattr(system, "sys", Win)
    monkeypatch.setattr(system.oscmd, "run", lambda *a, **k: subprocess.CompletedProcess(a, code, out, "RPC error"))
    with pytest.raises(OSError):
        system.make_board_owner_check(["EzCad2.exe"])()
    monkeypatch.setattr(system.oscmd, "run", lambda *a, **k: subprocess.CompletedProcess(
        a, 0, '"System","4","Services","0","8 K"\r\n"EzCad2.exe","99","Console","1","9 K"\r\n', ""))
    assert system.make_board_owner_check(["EzCad2.exe"])() == "EzCad2.exe"
