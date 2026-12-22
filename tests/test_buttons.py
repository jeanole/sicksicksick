"""The XL-Box button box (START, STOP) on the board's inputs, and marks cut off by the safety circuit.

XL-Box 4 manual, Use 2.1: an open door or the emergency stop powers the laser source off, while the
DLL still ends the mark normally. Such a mark must not be logged as marked.
"""

import json
import threading
import time

import pytest

from laserportal.agent.controller import INTERRUPTED, AgentError, Controller
from laserportal.agent.driver_host import ProcessDriver
from laserportal.agent.drivers.mock import MockDriver
from laserportal.common import states as S

FIELDS = [{"name": "SERIAL", "max_length": 10}]
DOOR, START, STOP = 0, 1, 2


@pytest.fixture
def tdir(tmp_path):
    (tmp_path / "plate.ezd").write_text(json.dumps({"objects": [{"name": "SERIAL"}]}))
    return tmp_path


def make(tdir, **kw):
    driver = MockDriver(mark_seconds=kw.pop("mark_seconds", 0.4), red_light_seconds=0.05)
    args = dict(door_input_bit=DOOR, start_input_bit=START, input_poll_seconds=1.0, call_timeout=5)
    args.update(kw)
    c = Controller(driver, str(tdir), **args)
    c.connect()
    return c, driver


@pytest.fixture
def made():
    ctls = []

    def _make(tdir, **kw):
        c, d = make(tdir, **kw)
        ctls.append(c)
        return c, d

    yield _make
    for c in ctls:
        c.shutdown()


def load(c):
    return c.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, FIELDS)


def buttons(c):
    """Collects the agent's button events."""
    q, got = c.subscribe(), []

    def drain():
        while True:
            e = q.get()
            if e.get("type") == "button":
                got.append(e)

    threading.Thread(target=drain, daemon=True).start()
    return got


def press(d, bit, ms):
    d.inputs |= 1 << bit
    time.sleep(ms / 1000.0)
    d.inputs &= ~(1 << bit)


def wait_for(cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


# -- a mark cut off by the safety circuit ---------------------------------------------------------

def test_door_open_at_the_end_of_a_mark_is_not_marked(tdir, made):
    c, d = made(tdir)
    load(c)
    c.mark("a1")
    time.sleep(0.1)
    d.inputs |= 1 << DOOR
    a = c.get_attempt("a1", wait=5)
    assert a["result"] == S.RESULT_FAILED and a["error_code"] == INTERRUPTED
    assert "door" in a["error_message"] and a["slots"][0]["result"] == S.RESULT_FAILED
    assert wait_for(lambda: c.state == S.IDLE)  # no fault of the board: no Reset needed
    assert c.last_error is None and c.door_open() is True


def test_door_closed_all_along_is_marked(tdir, made):
    c, _d = made(tdir)
    load(c)
    c.mark("a1")
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED


def door_opens_when_the_mark_ends(d):
    """The machine opens the door itself as soon as lmc1_Mark is done (an output at the end of the .ezd)."""
    inner = d.mark

    def mark():
        inner()
        d.inputs |= 1 << DOOR
    d.mark = mark


def test_door_the_machine_opens_after_the_mark_counts_with_the_setting(tdir, made):
    c, d = made(tdir, door_opens_after_mark=True)
    door_opens_when_the_mark_ends(d)
    load(c)
    c.mark("a1")
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED


def test_door_seen_shut_until_the_end_of_the_mark_counts_without_the_setting(tdir, made):
    c, d = made(tdir, inputs_while_marking=True, io_signals={"stop": {"bit": STOP, "level": 1}})
    door_opens_when_the_mark_ends(d)
    load(c)
    c.mark("a1")
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED


def test_door_open_after_the_mark_unwatched_and_without_the_setting_is_not_marked(tdir, made):
    c, d = made(tdir)
    door_opens_when_the_mark_ends(d)
    load(c)
    c.mark("a1")
    a = c.get_attempt("a1", wait=5)
    assert a["result"] == S.RESULT_FAILED and "end of the mark" in a["error_message"]


def test_door_opened_while_marking_still_fails_with_the_setting(tdir, made):
    c, d = made(tdir, door_opens_after_mark=True, inputs_while_marking=True,
                io_signals={"stop": {"bit": STOP, "level": 1}}, mark_seconds=1.0)
    load(c)
    c.mark("a1")
    time.sleep(0.2)
    d.inputs |= 1 << DOOR
    a = c.get_attempt("a1", wait=5)
    assert a["result"] == S.RESULT_FAILED and "opened while marking" in a["error_message"]


def test_laser_source_off_at_the_end_of_a_mark_is_not_marked(tdir, made):
    c, d = made(tdir, require_laser_ready=True)
    load(c)
    c.mark("a1")
    time.sleep(0.1)
    d.laser_ready = False  # emergency stop: the source is powered off
    a = c.get_attempt("a1", wait=5)
    assert a["result"] == S.RESULT_FAILED and "laser source" in a["error_message"]
    assert wait_for(lambda: c.state == S.IDLE)


def test_a_run_ends_at_the_plate_that_was_cut_off(tdir, made):
    c, d = made(tdir)
    c.load_job("B1", "plate.ezd", fields=FIELDS, slots=[
        {"key": "1", "values": {"SERIAL": "A1"}, "dx": 0, "dy": 0},
        {"key": "2", "values": {"SERIAL": "A2"}, "dx": 20, "dy": 0}])
    c.mark("a1")
    time.sleep(0.1)
    d.inputs |= 1 << DOOR
    a = c.get_attempt("a1", wait=5)
    assert [s["result"] for s in a["slots"]] == [S.RESULT_FAILED, "not_fired"]
    assert a["result"] == S.RESULT_FAILED and len(d.marks) == 1


def test_door_opened_and_closed_again_during_a_mark_is_seen_with_a_stop_button(tdir, made):
    c, d = made(tdir, io_signals={"stop": {"bit": STOP, "level": 1}}, inputs_while_marking=True, mark_seconds=1.0)
    load(c)
    c.mark("a1")
    time.sleep(0.2)
    press(d, DOOR, 200)
    t0 = time.time()
    a = c.get_attempt("a1", wait=5)
    assert a["result"] == S.RESULT_FAILED and "opened while marking" in a["error_message"]
    assert time.time() - t0 < 0.5  # the mark was stopped, not left to run with the laser off


# -- START ---------------------------------------------------------------------------------------

def test_start_press_is_told_once_per_press(tdir, made):
    c, d = made(tdir)
    got = buttons(c)
    load(c)
    for _ in range(3):
        press(d, START, 120)  # shorter than the old 200 ms sampling
        time.sleep(0.2)
    assert [e["button"] for e in got] == ["start"] * 3
    assert [e["seq"] for e in got] == [1, 2, 3] and got[0]["state"] == S.LOADED


def test_start_held_when_connecting_is_no_press(tdir, made):
    driver = MockDriver()
    driver.inputs = 1 << START  # held, or the wrong level set
    c = Controller(driver, str(tdir), start_input_bit=START, call_timeout=5)
    got = buttons(c)
    try:
        c.connect()
        load(c)
        time.sleep(0.3)
        assert got == [] and c.status()["start_pressed"] is True
    finally:
        c.shutdown()


def test_start_works_while_the_red_light_is_on(tdir, made):
    c, d = made(tdir)
    got = buttons(c)
    load(c)
    c.preview_start()
    press(d, START, 200)
    assert wait_for(lambda: got)
    assert got[0]["button"] == "start" and got[0]["state"] == S.PREVIEW
    c.preview_stop()


def test_start_while_marking_starts_nothing(tdir, made):
    c, d = made(tdir, io_signals={"stop": {"bit": STOP, "level": 1}}, inputs_while_marking=True)
    got = buttons(c)
    load(c)
    c.mark("a1")
    time.sleep(0.1)
    press(d, START, 150)
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED
    time.sleep(0.2)
    assert got == []


def test_door_shown_follows_while_the_red_light_is_on(tdir, made):
    c, d = made(tdir)
    load(c)
    c.preview_start()
    d.inputs |= 1 << DOOR
    assert wait_for(lambda: c.status()["door_open"] is True)
    c.preview_stop()


# -- STOP ----------------------------------------------------------------------------------------

def test_stop_button_stops_a_mark(tdir, made):
    c, d = made(tdir, io_signals={"stop": {"bit": STOP, "level": 1}}, inputs_while_marking=True, mark_seconds=5)
    got = buttons(c)
    load(c)
    c.mark("a1")
    time.sleep(0.2)
    t0 = time.time()
    press(d, STOP, 120)
    a = c.get_attempt("a1", wait=5)
    assert a["result"] == S.RESULT_STOPPED and time.time() - t0 < 1.0
    assert [e["button"] for e in got] == ["stop"]


def test_a_stop_tap_shorter_than_the_poll_stops_a_mark(tdir, made):
    """Seen pressed once, it is read again at once: with the next poll only, a tap released by then was lost."""
    c, d = made(tdir, io_signals={"stop": {"bit": STOP, "level": 1}}, inputs_while_marking=True, mark_seconds=3)
    load(c)
    read, seen = d.read_inputs_live, []

    def tapped():
        if c.state != S.MARKING:
            return read()
        seen.append(time.monotonic())
        return read() | (1 << STOP if seen[-1] - seen[0] < 0.03 else 0)   # released 30 ms after it was first read

    d.read_inputs_live = tapped
    c.mark("a1")
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_STOPPED


def test_one_stray_reading_of_stop_does_not_stop_a_mark(tdir, made):
    c, d = made(tdir, io_signals={"stop": {"bit": STOP, "level": 1}}, inputs_while_marking=True, mark_seconds=0.4)
    load(c)
    read, n = d.read_inputs_live, []

    def stray():
        n.append(1)
        return read() | (1 << STOP if len(n) == 3 else 0)

    d.read_inputs_live = stray
    c.mark("a1")
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED and len(n) > 3


def test_stop_button_ends_the_red_light(tdir, made):
    c, d = made(tdir, io_signals={"stop": {"bit": STOP, "level": 1}}, inputs_while_marking=True)
    load(c)
    c.preview_start()
    press(d, STOP, 200)
    assert wait_for(lambda: c.state == S.LOADED)


def test_assigned_start_signal_is_told_from_the_poll_after_two_reads(tdir, made):
    c, d = made(tdir, start_input_bit=None, io_signals={"start": {"bit": START, "level": 1}})
    got = buttons(c)
    load(c)
    time.sleep(0.15)  # seen released
    press(d, START, 200)
    assert wait_for(lambda: got) and got[0]["button"] == "start"
    time.sleep(0.2)
    assert len(got) == 1 and c.start_pressed() is False


def test_assigned_start_held_when_connecting_is_no_press(tdir):
    driver = MockDriver()
    driver.inputs = 1 << START
    c = Controller(driver, str(tdir), io_signals={"start": {"bit": START, "level": 1}}, input_poll_seconds=1.0,
                   call_timeout=5)
    got = buttons(c)
    try:
        c.connect()
        load(c)
        time.sleep(0.3)
        assert got == []
        driver.inputs = 0
        time.sleep(0.2)
        press(driver, START, 200)  # released once: now it counts
        assert wait_for(lambda: got)
    finally:
        c.shutdown()


def test_stop_button_without_inputs_while_marking_does_not_read_the_board_during_a_mark(tdir, made):
    c, d = made(tdir, io_signals={"stop": {"bit": STOP, "level": 1}})
    d.crash_on = "read_inputs_live"  # would end the test run
    load(c)
    c.mark("a1")
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED


def test_without_a_stop_button_the_board_is_not_read_while_marking(tdir, made):
    c, d = made(tdir)
    d.crash_on = "read_inputs_live"  # would end the test run
    load(c)
    c.mark("a1")
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED


def test_inputs_that_cannot_be_read_while_marking_do_not_fault_the_mark(tdir, made):
    c, d = made(tdir, io_signals={"stop": {"bit": STOP, "level": 1}}, inputs_while_marking=True)

    def cannot():
        raise RuntimeError("the DLL refuses")

    d.read_inputs_live = cannot
    load(c)
    c.mark("a1")
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED
    assert wait_for(lambda: c.state == S.IDLE)


# -- the driver in its own process -----------------------------------------------------------------

def test_stop_button_reaches_the_driver_process(tdir):
    drv = ProcessDriver("mock", {"mark_seconds": 10, "red_light_seconds": 0.05},
                        call_timeout=1.5, mark_timeout=20, stop_timeout=2)
    c = Controller(drv, str(tdir), io_signals={"stop": {"bit": STOP, "level": 1}}, inputs_while_marking=True, input_poll_seconds=0, call_timeout=10)
    try:
        c.connect()
        load(c)
        c.mark("a1")
        time.sleep(0.3)
        assert drv.read_inputs_live() == 0  # answered while mark() blocks the command pipe
        # The command pipe is busy with mark(): tell the child over the stop button's own path.
        drv_inputs = 1 << STOP
        orig = drv.read_inputs_live
        drv.read_inputs_live = lambda: orig() | drv_inputs
        a = c.get_attempt("a1", wait=5)
        assert a["result"] == S.RESULT_STOPPED
    finally:
        c.shutdown()
        drv.kill()


def test_live_read_without_an_answer_never_holds_stop(tdir):
    drv = ProcessDriver("mock", {"mark_seconds": 10, "red_light_seconds": 0.05},
                        call_timeout=1.5, mark_timeout=20, stop_timeout=2)
    drv.live_timeout = 0.3
    c = Controller(drv, str(tdir), io_signals={"stop": {"bit": STOP, "level": 1}}, inputs_while_marking=True, input_poll_seconds=0, call_timeout=10)
    try:
        c.connect()
        drv.set_child_attr("hang_on", "read_inputs_live")  # as if the DLL held ReadPort back during a mark
        load(c)
        c.mark("a1")
        time.sleep(0.6)  # the watcher has given up by now
        assert drv.alive()
        c.stop()
        assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_STOPPED
    finally:
        c.shutdown()
        drv.kill()


# -- START as the acknowledgement of a fault (manual p. 15) ---------------------------------------

def test_start_after_a_cut_off_mark_is_the_acknowledgement_and_the_next_press_marks(tdir, made):
    c, d = made(tdir)
    got = buttons(c)
    load(c)
    c.mark("a1")
    time.sleep(0.1)
    d.inputs |= 1 << DOOR  # the door opens during the mark: the box is in a fault
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_FAILED
    d.inputs &= ~(1 << DOOR)
    assert wait_for(lambda: c.state == S.IDLE and c.door_open() is False)
    assert "cut off" in c.status()["start_ack_pending"]
    press(d, START, 200)
    assert wait_for(lambda: len(got) == 1)
    assert "cut off" in got[0]["ack"] and c.status()["start_ack_pending"] is None
    time.sleep(0.15)
    press(d, START, 200)
    assert wait_for(lambda: len(got) == 2)
    assert "ack" not in got[1]  # this one the station screen turns into a mark


def test_start_after_a_fault_is_a_start_when_the_setting_is_off(tdir, made):
    c, d = made(tdir, start_ack_after_fault=False)
    got = buttons(c)
    load(c)
    c.mark("a1")
    time.sleep(0.1)
    d.inputs |= 1 << DOOR
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_FAILED
    d.inputs &= ~(1 << DOOR)
    assert wait_for(lambda: c.state == S.IDLE and c.door_open() is False)
    assert c.status()["start_ack_pending"] is None
    press(d, START, 200)
    assert wait_for(lambda: len(got) == 1) and "ack" not in got[0]


def test_emergency_stop_makes_the_next_start_an_acknowledgement_once(tdir, made):
    safety = {"safety": {"bit": 5, "level": 1, "normal_active": True}}
    c, d = made(tdir, io_signals=safety)  # inputs 0 on connect: the safety circuit is open
    got = buttons(c)
    assert wait_for(lambda: c.status()["start_ack_pending"] is not None)
    assert "safety" in c.status()["start_ack_pending"]
    d.inputs |= 1 << 5  # emergency stop released
    time.sleep(0.2)
    press(d, START, 200)
    assert wait_for(lambda: len(got) == 1) and got[0]["ack"]
    time.sleep(0.15)
    press(d, START, 200)
    assert wait_for(lambda: len(got) == 2) and "ack" not in got[1]
    # A press while the fault still shows acknowledges it; the same fault does not ask again.
    d.inputs &= ~(1 << 5)
    assert wait_for(lambda: c.status()["start_ack_pending"] is not None)
    press(d, START, 200)
    assert wait_for(lambda: len(got) == 3) and got[2]["ack"]
    time.sleep(0.3)
    assert c.status()["start_ack_pending"] is None


def test_a_mark_from_the_screen_drops_the_awaited_acknowledgement(tdir, made):
    safety = {"safety": {"bit": 5, "level": 1, "normal_active": True}}
    c, d = made(tdir, io_signals=safety)
    assert wait_for(lambda: c.status()["start_ack_pending"] is not None)
    d.inputs |= 1 << 5
    load(c)
    c.mark("a1")
    assert c.status()["start_ack_pending"] is None
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED


# -- "cycle in progress" for the button box (manual p. 42) and its automatic door -----------------

def written(d):
    """Records every write to the outputs of the mock board."""
    seen, orig = [], d.write_outputs

    def write(value):
        seen.append(value)
        orig(value)

    d.write_outputs = write
    return seen


def test_cycle_output_is_on_during_the_mark_and_off_after_it(tdir, made):
    c, d = made(tdir, cycle_output_bit=6)
    d.outputs = 0b1  # another output that is on stays on
    seen = written(d)
    load(c)
    c.mark("a1")
    assert wait_for(lambda: d.outputs == 0b1000001)
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED
    assert seen == [0b1000001, 0b1] and d.outputs == 0b1 and c.status()["outputs"] == 0b1


def test_cycle_output_level_0_and_off_again_after_a_failed_mark(tdir, made):
    c, d = made(tdir, cycle_output_bit=6, cycle_output_level=0)
    d.outputs = 0b1000000
    seen = written(d)
    load(c)
    d.fail_next_mark = 7
    c.mark("a1")
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_FAILED
    assert seen == [0, 0b1000000]


def test_cycle_hold_lasts_over_a_burn_and_ends_on_stop_by_itself_and_not_with_the_door_open(tdir, made, monkeypatch):
    c, d = made(tdir, cycle_output_bit=6)
    on = lambda: d.outputs >> 6 & 1  # noqa: E731
    assert c.cycle_hold(True) == {"held": True} and on()
    c.test_burn("target", {"width": 60, "height": 40})
    assert on()                                  # the camera's second picture is still to come
    c.cycle_hold(False)
    assert wait_for(lambda: not on())
    c.test_burn("target", {"width": 60, "height": 40})
    assert not on()                              # without it: off with the burn, as before
    c.cycle_hold(True)
    c.stop()
    assert wait_for(lambda: not on())
    monkeypatch.setattr("laserportal.agent.controller.CYCLE_HOLD_SECONDS", 0.2)
    c.cycle_hold(True)
    assert on() and wait_for(lambda: not on())   # forgotten: it ends by itself
    d.inputs |= 1 << DOOR
    with pytest.raises(AgentError):
        c.cycle_hold(True)
    assert not on()
    d.inputs &= ~(1 << DOOR)
    c.cycle_output_bit = None
    assert c.cycle_hold(True) == {"held": False} and not on()


def test_without_a_cycle_output_nothing_is_written(tdir, made):
    c, d = made(tdir)
    seen = written(d)
    load(c)
    c.mark("a1")
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED and seen == []


# Door end switches and START as contacts to GND (actuated reads 0); the auto/manual switch reads 1 on auto.
BOX = {"door_closed": {"bit": 4, "level": 0, "kind": "end_switch", "travel_s": 0.5},
       "door_open": {"bit": 5, "level": 0, "kind": "end_switch"},
       "start": {"bit": 0, "level": 0}, "auto_door": {"bit": 1, "level": 1, "normal_active": True}}
B_CLOSED, B_OPEN, B_BETWEEN = 0b1111111111101111, 0b1111111111011111, 0b1111111111111111


def box(tdir, inputs=B_OPEN, **kw):
    d = MockDriver(mark_seconds=0.1, red_light_seconds=0.02)
    d.inputs = inputs
    c = Controller(d, str(tdir), input_poll_seconds=0, call_timeout=5, io_signals=BOX, **kw)
    c.connect()
    return c, d


def feed(c, d, value):
    d.inputs = value
    c.inputs = value  # what a poll does


def test_mark_right_after_start_waits_for_the_box_to_close_the_door(tdir):
    c, d = box(tdir)
    try:
        load(c)
        for _ in range(2):
            feed(c, d, B_OPEN & ~1)  # START pressed (two reads)
        feed(c, d, B_OPEN)

        def door():  # the box closes the door: it leaves "open" late and arrives a little later
            time.sleep(0.4)
            d.inputs = B_BETWEEN
            time.sleep(0.4)
            d.inputs = B_CLOSED

        threading.Thread(target=door, daemon=True).start()
        c.mark("a1")
        assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED
    finally:
        c.shutdown()


def test_mark_with_the_door_open_is_refused_at_once_without_a_start_press_or_in_manual_mode(tdir):
    from laserportal.agent.controller import AgentError
    c, d = box(tdir)
    try:
        load(c)
        t0 = time.time()
        with pytest.raises(AgentError) as e:
            c.mark("a1")  # Mark on the screen: nothing closes the door
        assert "open" in e.value.message and time.time() - t0 < 0.5
        manual = B_OPEN & ~0b10
        for v in (manual & ~1, manual & ~1, manual):  # START pressed with the switch on manual
            feed(c, d, v)
        t0 = time.time()
        with pytest.raises(AgentError):
            c.mark("a2")
        assert time.time() - t0 < 0.5
    finally:
        c.shutdown()


def test_door_that_stays_closed_after_a_mark_in_auto_mode_is_reported(tdir):
    c, d = box(tdir, inputs=B_CLOSED)
    try:
        load(c)
        c.mark("a1")
        assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED
        assert "door_not_reopened" not in c.warnings()
        assert wait_for(lambda: "door_not_reopened" in c.warnings(), timeout=5)  # stuck time 3 s
        feed(c, d, B_BETWEEN)
        assert "door_not_reopened" not in c.warnings()
    finally:
        c.shutdown()


def test_door_reopened_by_the_box_after_a_mark_is_no_warning(tdir):
    c, d = box(tdir, inputs=B_CLOSED)
    try:
        load(c)
        c.mark("a1")
        assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED
        feed(c, d, B_BETWEEN)
        feed(c, d, B_OPEN)
        time.sleep(3.5)
        assert c.warnings() == []
    finally:
        c.shutdown()


def test_start_after_a_stopped_mark_is_the_acknowledgement_unless_the_door_is_on_manual(tdir):
    for inputs, expect in ((B_CLOSED, True), (B_CLOSED & ~0b10, False)):
        d = MockDriver(mark_seconds=2.0, red_light_seconds=0.02)
        d.inputs = inputs
        c = Controller(d, str(tdir), input_poll_seconds=0, call_timeout=5, io_signals=BOX)
        c.connect()
        try:
            load(c)
            c.mark("a1")
            time.sleep(0.1)
            c.stop()
            assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_STOPPED
            assert wait_for(lambda: c.state == S.IDLE)
            assert (c.status()["start_ack_pending"] is not None) is expect
        finally:
            c.shutdown()
