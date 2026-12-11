"""laser.mark_input_condition: the inputs a template's IO Input object waits for.

On site (8 Dec 2026) '30x Griffschild 180°.ezd' held a 'Wait IO input' object; lmc1_Mark runs it, so with
the door open the mark never returned. The agent now waits briefly for the condition, then refuses.
"""

import json
import threading
import time

import pytest

from laserportal.agent.controller import INTERRUPTED, AgentError, Controller
from laserportal.agent.drivers.mock import MockDriver
from laserportal.app_config import AppConfig
from laserportal.common import io_signals as io
from laserportal.common import states as S

FIELDS = [{"name": "SERIAL", "max_length": 10}]
GRIFFSCHILD = "00xx xx00 xxx0 0000"  # inputs 0-4, 8, 9, 14, 15 off; the rest not checked
DOOR_OPEN_READING = 0b1100             # inputs 2 and 3 on, as logged before the hanging mark


@pytest.fixture
def tdir(tmp_path):
    (tmp_path / "plate.ezd").write_text(json.dumps({"objects": [{"name": "SERIAL"}]}))
    return tmp_path


@pytest.fixture
def made():
    ctls = []

    def _make(tdir, mark_seconds=0.05, **kw):
        d = MockDriver(mark_seconds=mark_seconds, red_light_seconds=0.05)
        args = dict(input_poll_seconds=0, call_timeout=5, mark_input_condition=GRIFFSCHILD, mark_input_wait=0.3)
        args.update(kw)
        c = Controller(d, str(tdir), **args)
        c.connect()
        ctls.append(c)
        return c, d

    yield _make
    for c in ctls:
        c.shutdown()


def test_pattern_parsing():
    assert io.parse_condition(None) is None and io.parse_condition("  ") is None
    mask, value = io.parse_condition(GRIFFSCHILD)
    assert mask == 0b1100_0011_0001_1111 and value == 0
    assert io.parse_condition("1xxxxxxxxxxxxxx0") == (0x8001, 0x8000)
    assert io.condition_misses((mask, value), DOOR_OPEN_READING) == {"off": [2, 3], "on": []}
    assert io.condition_misses((mask, value), 0b0011_1100_1110_0000) == {"off": [], "on": []}  # unchecked bits on
    assert io.condition_misses((0x8000, 0x8000), None) == {"off": [], "on": [15]}
    for bad in ("0" * 15, "0" * 17, "00xx xx00 xxx0 000y"):
        with pytest.raises(ValueError, match="mark_input_condition"):
            io.parse_condition(bad)


def test_mark_refused_instead_of_hanging(tdir, made):
    c, d = made(tdir, io_signals={"stop": {"bit": 4, "level": 1}})
    d.inputs = DOOR_OPEN_READING | 1 << 4
    c.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, FIELDS)
    t0 = time.monotonic()
    with pytest.raises(AgentError) as e:
        c.mark("a1")
    assert e.value.status_code == 409
    assert str(e.value.message) == ("inputs not ready to mark (laser.mark_input_condition): "
                                    "must be off: 2, 3, 4 (stop)")
    # The held stop input counts as a Stop during the Mark's preparation: the wait ends at once.
    assert time.monotonic() - t0 < 2.0
    assert d.marks == [] and c.state == S.LOADED and "a1" not in c.attempts  # nothing fired, job still loaded


def test_mark_waits_for_the_condition(tdir, made):
    c, d = made(tdir, mark_input_wait=3.0)
    d.inputs = DOOR_OPEN_READING | 1 << 9  # door not yet closed, start pulse still on

    def box_closes_door():
        time.sleep(0.3)
        d.inputs = 0b0000_0100_0000_0000  # door closed, pulse over; input 10 is not checked

    threading.Thread(target=box_closes_door, daemon=True).start()
    c.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, FIELDS)
    c.mark("a1")
    att = c.get_attempt("a1", wait=5)
    assert att["result"] == S.RESULT_MARKED and len(d.marks) == 1


def test_no_condition_changes_nothing(tdir, made):
    c, d = made(tdir, mark_input_condition=None)
    d.inputs = DOOR_OPEN_READING
    c.load_job("J1", "plate.ezd", {"SERIAL": "A1"}, FIELDS)
    c.mark("a1")
    assert c.get_attempt("a1", wait=5)["result"] == S.RESULT_MARKED


def test_condition_lost_between_plates(tdir, made):
    c, d = made(tdir, mark_seconds=0.4)
    d.inputs = 0
    slots = [{"key": "P%d" % i, "values": {"SERIAL": "S%d" % i}, "dx": 30.0 * i, "dy": 0} for i in range(3)]
    c.load_job("B1", "plate.ezd", fields=FIELDS, slots=slots, plate={"w": 20, "h": 10})

    def door_opens():
        time.sleep(0.15)
        d.inputs = DOOR_OPEN_READING

    threading.Thread(target=door_opens, daemon=True).start()
    c.mark("a1")
    att = c.get_attempt("a1", wait=5)
    assert [s["result"] for s in att["slots"]] == [S.RESULT_MARKED, "not_fired", "not_fired"]
    assert att["result"] == S.RESULT_FAILED and att["error_code"] == INTERRUPTED
    assert att["error_message"].startswith("before plate P1: inputs not ready to mark")
    assert len(d.marks) == 1


def test_setting_is_checked(tmp_path):
    p = tmp_path / "laserportal.json"
    raw = AppConfig.write_default(str(p))
    assert AppConfig.load(str(p)).agent().mark_input_condition is None
    raw["laser"].update({"mark_input_condition": GRIFFSCHILD, "mark_input_wait_s": 2})
    p.write_text(json.dumps(raw), encoding="utf-8")
    a = AppConfig.load(str(p)).agent()
    assert a.mark_input_condition == GRIFFSCHILD and a.mark_input_wait == 2.0
    raw["laser"]["mark_input_condition"] = "0000"
    p.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="mark_input_condition must be 16 characters"):
        AppConfig.load(str(p))
