"""Stop at the edges of a mark: before the laser fires (the Mark still waits for the door, state
Loaded), and a mark the board stopped itself (the DLL returns USERSTOP without the agent's Stop)."""
import json
import threading
import time

import pytest

from laserportal.agent.controller import AgentError, Controller
from laserportal.agent.drivers.mock import MockDriver
from laserportal.common import states as S

FIELDS = [{"name": "SERIAL", "max_length": 10, "required": True}]
SLOTS = [{"key": "1", "values": {"SERIAL": "A1"}, "dx": 0, "dy": 0},
         {"key": "2", "values": {"SERIAL": "A2"}, "dx": 45, "dy": 0},
         {"key": "3", "values": {"SERIAL": "A3"}, "dx": 0, "dy": -25}]
DOOR, STOP = 2, 4


@pytest.fixture
def tdir(tmp_path):
    (tmp_path / "plate.ezd").write_text(json.dumps({"objects": [{"name": "SERIAL"}]}))
    return tmp_path


@pytest.fixture
def make(tdir):
    ctls = []

    def _make(mark_seconds=0.2, **kw):
        d = MockDriver(mark_seconds=mark_seconds, red_light_seconds=0.05)
        c = Controller(d, str(tdir), door_input_bit=DOOR, input_poll_seconds=0, call_timeout=5, **kw)
        ctls.append(c)
        c.connect()
        return c, d

    yield _make
    for c in ctls:
        c.shutdown()


def mark_in_thread(c, attempt_id):
    """Start Mark on its own thread; returns (thread, box) with the result or the error in box."""
    box = {}

    def run():
        try:
            box["ok"] = c.mark(attempt_id)
        except AgentError as e:
            box["error"] = e

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t, box


def waiting_for_the_door(c, d):
    """A Mark that waits: the door is open and the close output does not move the simulated door."""
    c.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, FIELDS)
    d.inputs |= 1 << DOOR
    t, box = mark_in_thread(c, "a1")
    time.sleep(0.3)
    assert t.is_alive() and c.state == S.LOADED  # still in preparation
    return t, box


def test_stop_cancels_a_mark_that_waits_for_the_door(make):
    c, d = make(door_close_output_bit=3, door_close_pulse_ms=30)
    t, box = waiting_for_the_door(c, d)
    t0 = time.time()
    c.stop()
    d.inputs &= ~(1 << DOOR)  # the door closes after the Stop: the mark must not fire now
    t.join(3)
    assert not t.is_alive() and time.time() - t0 < 1.5
    assert box["error"].status_code == 409 and "stopped before the mark started" in str(box["error"])
    time.sleep(0.4)
    assert d.marks == [] and c.state == S.LOADED and "a1" not in c.attempts
    # The Stop is used up: the next Mark fires.
    c.mark("a2")
    assert c.get_attempt("a2", wait=3)["result"] == S.RESULT_MARKED
    assert len(d.marks) == 1


def test_stop_button_cancels_a_mark_that_waits_for_the_door(make):
    c, d = make(door_close_output_bit=3, door_close_pulse_ms=30, io_signals={"stop": {"bit": STOP, "level": 1}})
    t, box = waiting_for_the_door(c, d)
    d.inputs |= 1 << STOP  # read by the Mark's own wait for the door
    t.join(3)
    d.inputs &= ~((1 << STOP) | (1 << DOOR))
    assert not t.is_alive()
    assert box["error"].status_code == 409 and "stopped before the mark started" in str(box["error"])
    time.sleep(0.4)
    assert d.marks == [] and c.state == S.LOADED


def test_a_stop_before_the_mark_was_asked_for_does_not_cancel_it(make):
    c, d = make()
    c.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, FIELDS)
    c.stop()  # nothing to stop
    c.mark("a1")
    assert c.get_attempt("a1", wait=3)["result"] == S.RESULT_MARKED


def test_mark_stopped_at_the_board_is_not_logged_as_marked(make):
    c, d = make(mark_seconds=5)
    c.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, FIELDS)
    c.mark("a1")
    time.sleep(0.2)
    d._stop.set()  # the board's own stop input: lmc1_Mark returns USERSTOP, the agent was not asked
    att = c.get_attempt("a1", wait=3)
    assert att["result"] == S.RESULT_STOPPED
    assert d.marks == []


def test_stop_at_the_board_ends_the_run_of_plates(make):
    c, d = make(mark_seconds=0.4)
    c.load_job("B1", "plate.ezd", fields=FIELDS, slots=SLOTS)
    c.mark("b1")
    time.sleep(0.6)  # inside the second plate
    d._stop.set()
    att = c.get_attempt("b1", wait=5)
    assert [s["result"] for s in att["slots"]] == ["marked", "stopped", "not_fired"]
    assert att["result"] == S.RESULT_STOPPED
    assert [m["SERIAL"] for m in d.marks] == ["A1"]
