"""Named buttons, switches and end switches (laser.io_signals): checking, door state, start/stop
buttons, warnings, live update and saving. Against the mock driver."""

import json
import time

import pytest

from laserportal.agent.controller import AgentError, Controller
from laserportal.agent.drivers.mock import MockDriver
from laserportal.common import io_signals as io
from laserportal.common import states as S

from test_template_files import portal_client

# Door end switches wired as normally-open contacts to GND with a pull-up: actuated reads 0.
DOOR = {"door_closed": {"bit": 4, "level": 0, "kind": "end_switch", "travel_s": 1.5},
        "door_open": {"bit": 5, "level": 0, "kind": "end_switch"}}
CLOSED, OPEN, BETWEEN = 0b1111111111101111, 0b1111111111011111, 0b1111111111111111


def ctl_with(tmp_path, signals, poll=0, **kw):
    (tmp_path / "plate.ezd").write_text(json.dumps({"objects": [{"name": "SERIAL", "pen": 1}]}))
    d = MockDriver(mark_seconds=0.1, red_light_seconds=0.02)
    d.inputs = OPEN
    c = Controller(d, str(tmp_path), input_poll_seconds=poll, call_timeout=5, io_signals=signals, **kw)
    c.connect()
    return c


def set_inputs(c, v):
    c.driver.inputs = v
    c.inputs = v  # what a poll does


# ---------------------------------------------------------------- checking

def test_normalize_accepts_and_fills_in():
    out = io.normalize({**DOOR, "start": {"bit": 0, "level": 0},
                        "auto_door": {"bit": 1, "level": 1, "normal_active": True},
                        "safety": {"bit": None, "level": 1},
                        "custom_extraction": {"bit": 2, "level": 1, "kind": "switch", "name": "Absaugung"}})
    assert out["start"]["kind"] == "button" and out["safety"]["bit"] is None
    assert out["door_closed"]["travel_s"] == 1.5 and out["start"]["travel_s"] is None
    assert out["auto_door"]["normal_active"] is True and out["start"]["normal_active"] is None
    assert io.normalize(None) == {} and io.normalize("") == {}


@pytest.mark.parametrize("bad", [
    {"nonsense": {"bit": 1}},
    {"start": {"bit": 16}}, {"start": {"bit": True}}, {"start": {"bit": 1, "level": 2}},
    {"start": {"bit": 1}, "stop": {"bit": 1}},                      # one input, two signals
    {"start": {"bit": 1, "kind": "switch"}},                        # Start is a button
    {"custom_x": {"bit": 1, "kind": "button"}},                     # custom needs a name
    {"custom_x": {"bit": 1, "kind": "lever", "name": "x"}},
    {"door_closed": {"bit": 1, "travel_s": 0}}, {"door_closed": {"bit": 1, "travel_s": 99}},
    {"auto_door": {"bit": 1, "normal_active": "yes"}},
    "text", [1, 2],
])
def test_normalize_refuses(bad):
    with pytest.raises(ValueError):
        io.normalize(bad)


def test_stuck_time_follows_the_measured_travel():
    assert io.door_stuck_seconds({"travel_s": 1.5}) == 4.5
    assert io.door_stuck_seconds({"travel_s": 0.4}) == io.DOOR_STUCK_MIN_SECONDS
    assert io.door_stuck_seconds({}) == io.DOOR_STUCK_SECONDS


# ---------------------------------------------------------------- door

def test_door_state_from_both_end_switches(tmp_path):
    c = ctl_with(tmp_path, DOOR)
    try:
        assert c.door_state() == "open" and c.door_open() is True and c.door_seen()
        set_inputs(c, BETWEEN)
        assert c.door_state() == "moving"
        c._door_between_since -= 10  # longer than 3 x 1.5 s
        assert c.door_state() == "stuck" and "door_stuck" in c.warnings()
        set_inputs(c, CLOSED)
        assert c.door_state() == "closed" and c.door_open() is False and c.warnings() == []
        set_inputs(c, CLOSED & OPEN)  # both actuated
        assert c.door_state() == "fault" and "door_fault" in c.warnings()
        st = c.status()
        assert st["door_state"] == "fault" and st["door_seen"] is True
        assert {s["role"] for s in st["signals"]} == {"door_closed", "door_open"}
    finally:
        c.shutdown()


def test_closed_is_never_inferred_from_not_open(tmp_path):
    c = ctl_with(tmp_path, {"door_open": DOOR["door_open"]})
    try:
        assert c.door_state() == "open" and not c.door_seen()
        set_inputs(c, CLOSED)
        assert c.door_state() is None and c.door_open() is None  # not open, but not seen closed
        with pytest.raises(AgentError) as e:
            c.test_burn("point", {})
        assert e.value.status_code == 409 and "door input" in e.value.message
    finally:
        c.shutdown()


def test_end_switch_wins_over_the_older_door_input(tmp_path):
    c = ctl_with(tmp_path, DOOR, door_input_bit=0, door_open_level=1)
    try:
        set_inputs(c, CLOSED)  # bit 0 is 1 = "open" for the old setting; the end switch says closed
        assert c.door_state() == "closed"
    finally:
        c.shutdown()


def test_mark_and_test_burn_need_the_door_closed(tmp_path):
    c = ctl_with(tmp_path, DOOR)
    try:
        c.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, [{"name": "SERIAL", "max_length": 10}])
        for v, word in ((OPEN, "open"), (BETWEEN, "stuck")):
            c.driver.inputs = v
            with pytest.raises(AgentError) as e:
                c.mark("a%d" % v)
            assert e.value.status_code == 409 and word in e.value.message
            with pytest.raises(AgentError):
                c.test_burn("point", {})
        c.driver.inputs = CLOSED
        assert c.test_burn("point", {})["result"] == "done"
        c.mark("ok")
        assert c.get_attempt("ok", wait=3)["result"] == S.RESULT_MARKED
    finally:
        c.shutdown()


# ---------------------------------------------------------------- buttons and switches

def test_start_counts_after_two_reads(tmp_path):
    c = ctl_with(tmp_path, {"start": {"bit": 0, "level": 0, "kind": "button"}})
    try:
        set_inputs(c, 0xFFFF)
        assert c.start_pressed() is False
        set_inputs(c, 0xFFFE)
        assert c.start_pressed() is False  # one read: could be a glitch
        set_inputs(c, 0xFFFE)
        assert c.start_pressed() is True
        set_inputs(c, 0xFFFF)
        assert c.start_pressed() is False
    finally:
        c.shutdown()


def test_stop_button_ends_the_red_light(tmp_path):
    c = ctl_with(tmp_path, {"stop": {"bit": 3, "level": 1, "kind": "button"}}, poll=0.05)
    try:
        assert c._poll_seconds == 0.05  # a button assigned: quick polling (never slower than set)
        set_inputs(c, OPEN & ~0b1000)  # released: a button active since connecting is not a press
        c.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, [{"name": "SERIAL", "max_length": 10}])
        c.preview_start()
        assert c.state == S.PREVIEW
        c.driver.inputs = OPEN | 0b1000  # pressed: the red-light loop reads it on its next passes
        end = time.time() + 3
        while c.state != S.LOADED and time.time() < end:
            time.sleep(0.02)
        assert c.state == S.LOADED
    finally:
        c.shutdown()


def test_switch_warnings_and_not_on_board(tmp_path):
    c = ctl_with(tmp_path, {"auto_door": {"bit": 1, "level": 1, "kind": "switch", "normal_active": True},
                            "safety": {"bit": 2, "level": 1, "kind": "switch", "normal_active": False},
                            "focus_up": {"bit": None, "level": 1, "kind": "button"}})
    try:
        set_inputs(c, 0b010)
        assert c.warnings() == []
        set_inputs(c, 0b100)
        assert c.warnings() == ["auto_door_not_normal", "safety_not_normal"]
        sig = {s["role"]: s for s in c.status()["signals"]}
        assert sig["focus_up"]["bit"] is None and sig["focus_up"]["active"] is None
        assert sig["auto_door"]["warn"] == "not_normal"
    finally:
        c.shutdown()


def test_assignment_takes_effect_at_once(tmp_path):
    c = ctl_with(tmp_path, {})
    try:
        assert c.door_state() is None
        st = c.set_io_signals(DOOR)
        assert st["door_state"] == "open" and st["door_seen"] is True
        with pytest.raises(AgentError) as e:
            c.set_io_signals({"start": {"bit": 4}, "stop": {"bit": 4}})
        assert e.value.status_code == 422 and c._sig("door_closed") is not None  # unchanged
    finally:
        c.shutdown()


def test_watch_polls_fast_for_a_while(tmp_path):
    c = ctl_with(tmp_path, {}, poll=1.0)
    try:
        assert c._poll_seconds == 1.0
        assert c.watch_inputs(30)["poll_seconds"] == 0.05 and c.status()["inputs_fast"] is True
        c.watch_inputs(0)
        assert c._poll_seconds == 1.0
        assert c.watch_inputs(99999)["fast_seconds"] == 600.0
    finally:
        c.shutdown()


# ---------------------------------------------------------------- settings and portal

def test_settings_take_and_check_io_signals(tmp_path):
    from laserportal.app_config import AppConfig
    from laserportal.station_setup import save_settings

    path = str(tmp_path / "settings.json")
    AppConfig.write_default(path)
    cfg = save_settings(path, {"laser.io_signals": DOOR})
    assert cfg.agent().io_signals["door_closed"]["bit"] == 4
    with pytest.raises(ValueError):
        save_settings(path, {"laser.io_signals": {"start": {"bit": 20}}})
    assert AppConfig.load(path).agent().io_signals["door_open"]["bit"] == 5  # the bad save changed nothing


@pytest.fixture
def portal(tmp_path):
    c, ctl = portal_client(tmp_path, "p")
    yield c, ctl
    ctl.shutdown()


def test_assign_through_the_portal(portal):
    c, ctl = portal
    r = c.put("/api/station/io-signals", json={"signals": DOOR})
    assert r.status_code == 200 and ctl._sig("door_closed")["bit"] == 4
    rows = [x for x in c.get("/api/changes").json() if x["subject"] == "buttons and switches"]
    assert rows and json.loads(rows[0]["new_value"]) == {"door_closed": 4, "door_open": 5}
    r = c.put("/api/station/io-signals", json={"signals": {"start": {"bit": 1}, "stop": {"bit": 1}}})
    assert r.status_code == 422
    assert c.post("/api/station/inputs/watch?seconds=20").json()["fast_seconds"] == 20.0


def test_mark_closes_the_door_first_when_a_door_output_is_set(tmp_path):
    c = ctl_with(tmp_path, DOOR, door_close_output_bit=2, door_close_pulse_ms=50)
    try:
        orig = c.driver.write_outputs

        def write_outputs(v):  # the simulated door: the close output moves it to the closed end switch
            orig(v)
            if v & (1 << 2):
                c.driver.inputs = CLOSED

        c.driver.write_outputs = write_outputs
        c.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, [{"name": "SERIAL", "max_length": 10}])
        c.driver.inputs = OPEN
        c.mark("m1")
        assert c.get_attempt("m1", wait=3)["result"] == S.RESULT_MARKED
        assert c.driver.outputs & (1 << 2) == 0  # the pulse ended
    finally:
        c.shutdown()


def test_mark_without_door_output_still_refuses_an_open_door(tmp_path):
    c = ctl_with(tmp_path, DOOR)
    try:
        c.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, [{"name": "SERIAL", "max_length": 10}])
        with pytest.raises(AgentError) as e:
            c.mark("m1")
        assert e.value.status_code == 409 and c.driver.outputs == 0
    finally:
        c.shutdown()


def test_polled_reads_are_logged_only_when_they_change(caplog):
    import logging

    from laserportal.agent.system import LoggingDriver

    d = MockDriver()
    d.initialise()
    w = LoggingDriver(d, logging.getLogger("laserportal.dllcalls.test"))
    with caplog.at_level(logging.INFO, logger="laserportal.dllcalls.test"):
        for v in (1, 1, 1, 2, 2, 1):
            d.inputs = v
            w.read_inputs()
    assert [r.getMessage() for r in caplog.records].__len__() == 3  # 1, 2, 1


def test_assignment_waits_until_the_mark_is_done(tmp_path):
    """A door input assigned mid-mark would count as the door opening: a good mark logged as failed."""
    c = ctl_with(tmp_path, {}, inputs_while_marking=True)
    c.driver.mark_seconds = 0.6
    c.driver.inputs = 0b1000  # bit 3 on all the time
    c.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, [{"name": "SERIAL", "max_length": 10}])
    c.mark("a1")
    with pytest.raises(AgentError) as e:
        c.set_io_signals({"door_open": {"bit": 3, "level": 1, "kind": "end_switch"}})
    assert e.value.status_code == 409 and c.io_signals == {}
    end = time.time() + 5
    while c.status()["state"] == S.MARKING and time.time() < end:
        time.sleep(0.05)
    assert c.attempts["a1"].result == "marked"
    c.set_io_signals({"door_open": {"bit": 3, "level": 1, "kind": "end_switch"}})  # afterwards: taken
    c.shutdown()
