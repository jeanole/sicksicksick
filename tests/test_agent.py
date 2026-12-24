import json
import time

import pytest
from fastapi.testclient import TestClient

from laserportal.agent.api import create_app
from laserportal.agent.controller import AgentError, Controller
from laserportal.agent.drivers.mock import MockDriver
from laserportal.common import states as S

KEY = "test-key"
FIELDS = [{"name": "SERIAL", "max_length": 10, "required": True},
          {"name": "DM", "kind": "datamatrix", "max_length": 40, "required": False}]


@pytest.fixture
def tdir(tmp_path):
    (tmp_path / "plate.ezd").write_text(json.dumps({"objects": [{"name": "SERIAL"}, {"name": "DM"}]}))
    (tmp_path / "dated.ezd").write_text(json.dumps({"objects": [{"name": "DATE", "variable": True}]}))
    return tmp_path


@pytest.fixture
def ctl(tdir):
    driver = MockDriver(mark_seconds=0.3, red_light_seconds=0.05)
    c = Controller(driver, str(tdir), door_input_bit=2, input_poll_seconds=0, call_timeout=5)
    yield c
    c.shutdown()


def wait_state(c, state, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if c.state == state:
            return
        time.sleep(0.01)
    raise AssertionError("state %s, expected %s" % (c.state, state))


def load(c, job="J1", values=None):
    return c.load_job(job, "plate.ezd", values or {"SERIAL": "A123"}, FIELDS)


def test_full_cycle(ctl):
    ctl.connect()
    assert ctl.state == S.IDLE
    load(ctl)
    assert ctl.state == S.LOADED
    ctl.preview_start()
    assert ctl.state == S.PREVIEW
    time.sleep(0.1)
    ctl.preview_stop()
    assert ctl.state == S.LOADED
    ctl.mark("a1")
    assert ctl.state == S.MARKING
    att = ctl.get_attempt("a1", wait=3)
    assert att["result"] == S.RESULT_MARKED
    wait_state(ctl, S.IDLE)
    assert ctl.driver.marks[-1]["SERIAL"] == "A123"


def test_next_job_waits_for_ack(ctl):
    ctl.connect()
    load(ctl)
    ctl.mark("a1")
    ctl.get_attempt("a1", wait=3)
    wait_state(ctl, S.IDLE)
    with pytest.raises(AgentError) as e:
        load(ctl, "J2")
    assert e.value.status_code == 409
    ctl.ack_attempt("a1")
    load(ctl, "J2")
    assert ctl.state == S.LOADED


def test_stop_aborts_mark(ctl):
    ctl.driver.mark_seconds = 5
    ctl.connect()
    load(ctl)
    ctl.mark("a1")
    t0 = time.time()
    ctl.stop()
    att = ctl.get_attempt("a1", wait=3)
    assert att["result"] == S.RESULT_STOPPED
    assert time.time() - t0 < 0.5
    wait_state(ctl, S.IDLE)
    assert ctl.driver.marks == []


def test_fault_goes_to_error_and_reset_to_offline(ctl):
    ctl.connect()
    load(ctl)
    ctl.driver.fail_next_mark = 9
    ctl.mark("a1")
    att = ctl.get_attempt("a1", wait=3)
    assert att["result"] == S.RESULT_FAILED and att["error_code"] == 9
    wait_state(ctl, S.ERROR)
    with pytest.raises(AgentError):
        load(ctl, "J2")
    ctl.reset()
    assert ctl.state == S.OFFLINE


def test_usb_unplug_during_mark_is_error_not_hang(ctl):
    ctl.driver.mark_seconds = 1
    ctl.connect()
    load(ctl)
    ctl.mark("a1")
    ctl.driver.disconnected = True
    ctl.driver.stop_mark()
    att = ctl.get_attempt("a1", wait=3)
    assert att["result"] == S.RESULT_FAILED
    wait_state(ctl, S.ERROR)


def test_door_open_refuses_mark(ctl):
    ctl.connect()
    load(ctl)
    ctl.driver.inputs = 1 << 2
    with pytest.raises(AgentError) as e:
        ctl.mark("a1")
    assert "door" in e.value.message
    assert ctl.state == S.LOADED


def test_validation(ctl):
    ctl.connect()
    with pytest.raises(AgentError) as e:
        load(ctl, values={"SERIAL": "this is far too long"})
    assert e.value.status_code == 422 and "SERIAL" in e.value.detail
    with pytest.raises(AgentError) as e:
        ctl.load_job("J", "plate.ezd", {"SERIAL": "ok"}, FIELDS + [{"name": "MISSING"}])
    assert "MISSING" in e.value.detail
    assert ctl.state == S.IDLE


def test_disconnect_refused_while_marking(ctl):
    ctl.driver.mark_seconds = 1
    ctl.connect()
    load(ctl)
    ctl.mark("a1")
    with pytest.raises(AgentError):
        ctl.disconnect()
    ctl.stop()
    ctl.get_attempt("a1", wait=3)


def test_board_owner_check(tdir):
    owner = {"name": "SIC Laser PC.exe"}
    c = Controller(MockDriver(), str(tdir), board_owner_check=lambda: owner["name"], input_poll_seconds=0)
    with pytest.raises(AgentError) as e:
        c.connect()
    assert "SIC Laser PC" in e.value.message
    # Said in the status: the screens tell that SIC Laser PC has the laser and editing goes on.
    assert c.status()["board_owner"]["name"] == "SIC Laser PC.exe"
    owner["name"] = None
    c.connect()
    assert c.status()["board_owner"] is None
    c.shutdown()


def test_template_path_traversal(ctl):
    ctl.connect()
    with pytest.raises(AgentError) as e:
        ctl.inspect_template("../secret.ezd")
    assert e.value.status_code == 404


def test_api_requires_key_and_lists_templates(ctl):
    client = TestClient(create_app(ctl, KEY))
    assert client.get("/status").status_code == 401
    h = {"X-API-Key": KEY}
    assert client.post("/connect", headers=h).json()["state"] == S.IDLE
    t = client.get("/templates/dated.ezd", headers=h).json()
    obj = t["objects"][0]
    assert {k: obj[k] for k in ("name", "variable", "text", "barcode")} == {
        "name": "DATE", "variable": True, "text": "", "barcode": False}
    assert obj["font"]["font"] == "Arial" and obj["font"]["height"] == 3.0
    r = client.post("/job", headers=h, json={"job_id": "J1", "template": "plate.ezd",
                                             "values": {"SERIAL": "X1"}, "fields": FIELDS})
    assert r.status_code == 200, r.text
    assert client.get("/job/preview", headers=h).headers["content-type"].startswith("image/svg")
    r = client.post("/mark", headers=h, json={"attempt_id": "a9"})
    assert r.status_code == 200
    assert client.get("/attempts/a9", headers=h, params={"wait": 3}).json()["result"] == "marked"
    assert client.post("/attempts/a9/ack", headers=h).json()["acked"] is True
    r = client.post("/preview/start", headers=h)
    assert r.status_code == 409 and "not allowed" in r.json()["error"]


def test_driver_without_stop_reports_it(ctl):
    from laserportal.agent.drivers.base import DriverError

    def no_stop():
        raise DriverError("lmc1_StopMark", -2, "this MarkEzd.dll has no lmc1_StopMark")

    ctl.driver.mark_seconds = 0.5
    ctl.connect()
    load(ctl)
    ctl.driver.stop_supported = False
    real_stop = ctl.driver.stop_mark
    ctl.driver.stop_mark = no_stop
    assert ctl.status()["stop_supported"] is False
    ctl.mark("a1")
    end = time.time() + 3
    while not ctl.attempts["a1"].slots[0]["started_at"] and time.time() < end:
        time.sleep(0.005)
    time.sleep(0.1)   # the plate is being marked (a Stop before that keeps it from starting)
    with pytest.raises(AgentError) as e:
        ctl.stop()
    assert e.value.status_code == 501 and "emergency stop" in e.value.message
    ctl.driver.stop_mark = real_stop
    assert ctl.get_attempt("a1", wait=3)["result"] == S.RESULT_MARKED


SLOTS = [{"key": "J1", "values": {"SERIAL": "A1"}, "dx": 0, "dy": 0},
         {"key": "J2", "values": {"SERIAL": "A2"}, "dx": 45, "dy": 0},
         {"key": "J3", "values": {"SERIAL": "A3"}, "dx": 0, "dy": -25}]


def test_several_plates_in_one_run(ctl):
    ctl.connect()
    ctl.load_job("B1", "plate.ezd", fields=FIELDS, slots=SLOTS, plate={"w": 40, "h": 20})
    st = ctl.status()
    assert [s["key"] for s in st["job"]["slots"]] == ["J1", "J2", "J3"]
    data, mime = ctl.preview()
    assert mime == "image/svg+xml" and b"A3" in data
    ctl.mark("b1")
    att = ctl.get_attempt("b1", wait=5)
    assert att["result"] == S.RESULT_MARKED
    assert [s["result"] for s in att["slots"]] == ["marked"] * 3
    assert [m["SERIAL"] for m in ctl.driver.marks] == ["A1", "A2", "A3"]
    assert ctl.driver.mark_offsets == [(0, 0), (45, 0), (0, -25)]
    assert ctl.driver.offset == (0, 0)  # put back after the run
    wait_state(ctl, S.IDLE)


def test_stop_ends_the_run_between_plates(ctl):
    ctl.driver.mark_seconds = 0.4
    ctl.connect()
    ctl.load_job("B1", "plate.ezd", fields=FIELDS, slots=SLOTS)
    ctl.mark("b1")
    time.sleep(0.6)  # inside the second plate
    ctl.stop()
    att = ctl.get_attempt("b1", wait=5)
    assert [s["result"] for s in att["slots"]] == ["marked", "stopped", "not_fired"]
    assert att["result"] == S.RESULT_STOPPED
    assert [m["SERIAL"] for m in ctl.driver.marks] == ["A1"]


def test_fault_in_run_fails_that_plate_and_skips_the_rest(ctl):
    ctl.connect()
    ctl.load_job("B1", "plate.ezd", fields=FIELDS, slots=SLOTS)
    orig = ctl.driver.mark
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) == 2:
            from laserportal.agent.drivers.base import DriverError
            raise DriverError("mark", 9, "simulated")
        return orig()

    ctl.driver.mark = flaky
    ctl.mark("b1")
    att = ctl.get_attempt("b1", wait=5)
    assert [s["result"] for s in att["slots"]] == ["marked", "failed", "not_fired"]
    assert att["slots"][1]["error_code"] == 9 and att["result"] == S.RESULT_FAILED
    wait_state(ctl, S.ERROR)


def test_layout_needs_driver_support(ctl):
    ctl.connect()
    ctl.driver.layout_supported = False
    with pytest.raises(AgentError) as e:
        ctl.load_job("B1", "plate.ezd", fields=FIELDS, slots=SLOTS)
    assert e.value.status_code == 409 and "one at a time" in e.value.message
    assert ctl.state == S.IDLE


def test_validation_names_the_plate(ctl):
    ctl.connect()
    bad = [dict(SLOTS[0]), dict(SLOTS[1], values={"SERIAL": "far too long for it"})]
    with pytest.raises(AgentError) as e:
        ctl.load_job("B1", "plate.ezd", fields=FIELDS, slots=bad)
    assert list(e.value.detail) == ["J2"] and "SERIAL" in e.value.detail["J2"]


def test_alignment_moves_and_rotates_red_light_and_mark(ctl):
    ctl.connect()
    load(ctl)
    assert ctl.status()["job"]["align"]["dx"] == 0
    ctl.preview_start()
    time.sleep(0.1)
    ctl.set_align({"dx": 0.5, "dy": -1.25, "angle": 2.0})  # nudged while the red light runs
    time.sleep(0.2)
    assert ctl.driver.offset == (0.5, -1.25) and ctl.driver.rotation[0] == 2.0  # the outline moved
    ctl.preview_stop()
    assert ctl.driver.offset == (0, 0)  # put back after the red light
    ctl.mark("a1")
    att = ctl.get_attempt("a1", wait=5)
    assert att["result"] == S.RESULT_MARKED and att["align"]["dx"] == 0.5
    assert ctl.driver.mark_offsets[-1] == (0.5, -1.25) and ctl.driver.mark_rotations[-1][0] == 2.0
    assert ctl.driver.offset == (0, 0)


def test_red_light_tells_which_alignment_it_draws(ctl):
    """The camera takes its pictures once a pass at the alignment it set has begun: the agent tells
    the pass being drawn and the last whole one, each with its alignment, mode and object."""
    ctl.connect()
    load(ctl)
    assert ctl.status()["preview"]["drawing"] is None and ctl.status()["preview"]["shown"] is None
    ctl.preview_start("frame", "")
    end = time.time() + 3
    while ctl.status()["preview"]["shown"] is None and time.time() < end:
        time.sleep(0.005)
    pv = ctl.status()["preview"]
    assert pv["shown"]["pass"] >= 1 and pv["shown"]["mode"] == "frame" and pv["shown"]["entity"] is None
    assert pv["shown"]["align"] == ctl.status()["job"]["align"]
    before = pv["drawing"]["pass"]
    want = ctl.set_align({"dx": 1.5, "dy": -2.0})["job"]["align"]
    end = time.time() + 3
    while (ctl.status()["preview"]["drawing"] or {}).get("align") != want and time.time() < end:
        time.sleep(0.005)
    drawing = ctl.status()["preview"]["drawing"]
    assert drawing["align"] == want and drawing["pass"] > before   # a later pass, never the one running at the move
    end = time.time() + 3
    while (ctl.status()["preview"]["shown"] or {}).get("align") != want and time.time() < end:
        time.sleep(0.005)
    assert ctl.status()["preview"]["shown"]["pass"] == drawing["pass"]
    ctl.preview_stop()
    assert ctl.status()["preview"]["drawing"] is None and ctl.status()["preview"]["shown"] is None   # off: nothing drawn
    ctl.preview_start()
    assert ctl.status()["preview"]["shown"] is None or ctl.status()["preview"]["shown"]["pass"] == 1   # counted anew
    ctl.preview_stop()


def test_alignment_adds_to_each_plate_of_a_run(ctl):
    ctl.connect()
    ctl.load_job("B1", "plate.ezd", fields=FIELDS, slots=SLOTS, align={"dx": 1, "dy": 2, "angle": 0.5})
    ctl.mark("b1")
    ctl.get_attempt("b1", wait=5)
    assert ctl.driver.mark_offsets == [(1, 2), (46, 2), (1, -23)]
    assert all(r[0] == 0.5 for r in ctl.driver.mark_rotations)


def test_alignment_limits_and_driver_support(ctl):
    ctl.connect()
    load(ctl)
    with pytest.raises(AgentError) as e:
        ctl.set_align({"dx": 101})
    assert e.value.status_code == 422
    ctl.driver.layout_supported = False
    with pytest.raises(AgentError) as e:
        ctl.set_align({"dx": 1})
    assert e.value.status_code == 409
    ctl.set_align({"dx": 0})  # zero is always fine
    ctl.unload_job()
    with pytest.raises(AgentError):
        ctl.set_align({"dx": 1})  # nothing loaded


def test_rotation_centre_is_the_plate_not_the_field(tdir):
    (tdir / "boxed.ezd").write_text(json.dumps({"objects": [{"name": "SERIAL"}], "box": [20, 10, 60, 30]}))
    c = Controller(MockDriver(mark_seconds=0.05), str(tdir), input_poll_seconds=0, call_timeout=5)
    try:
        c.connect()
        one = [{"name": "SERIAL", "max_length": 10}]
        st = c.load_job("J", "boxed.ezd", {"SERIAL": "A1"}, one)
        assert (st["job"]["align"]["cx"], st["job"]["align"]["cy"]) == (40.0, 20.0)
        c.unload_job()
        st = c.load_job("J", "boxed.ezd", {"SERIAL": "A1"}, one, align={"cx": 5, "cy": 5})
        assert (st["job"]["align"]["cx"], st["job"]["align"]["cy"]) == (5.0, 5.0)  # saved centre wins
    finally:
        c.shutdown()


def test_close_door_pulses_only_its_output(tdir):
    driver = MockDriver(mark_seconds=0.1, red_light_seconds=0.05)
    driver.door_output_bit, driver.door_bit = 3, 2
    c = Controller(driver, str(tdir), door_input_bit=2, door_close_output_bit=3, door_close_pulse_ms=50,
                   input_poll_seconds=0, call_timeout=5)
    try:
        with pytest.raises(AgentError):
            c.close_door()  # Offline
        c.connect()
        driver.inputs = 0b100  # door open
        driver.outputs = 0b1  # another output already on: must stay on
        st = c.close_door()
        assert st["door_close_supported"] is True and st["outputs"] == 0b1
        assert driver.inputs & 0b100 == 0  # the simulated door closed
        st = c.pulse_output(5, 60)
        assert st["outputs"] == 0b1
        with pytest.raises(AgentError):
            c.pulse_output(16)
    finally:
        c.shutdown()


def test_close_door_without_output_configured(ctl):
    ctl.connect()
    with pytest.raises(AgentError) as e:
        ctl.close_door()
    assert e.value.status_code == 409 and ctl.state == "Idle"
    assert ctl.status()["door_close_supported"] is False


def test_reading_another_template_keeps_the_loaded_job(ctl, tdir):
    ctl.connect()
    (tdir / "other.ezd").write_text(json.dumps({"objects": [{"name": "X", "text": "x"}]}))
    load(ctl, "J1", {"SERIAL": "SN1"})
    assert ctl.state == S.LOADED
    objs = ctl.inspect_template("other.ezd")["objects"]
    assert [o["name"] for o in objs] == ["X"]
    assert ctl.state == S.LOADED and ctl.job.job_id == "J1"
    assert ctl.driver._texts["SERIAL"] == "SN1" and "X" not in ctl.driver._texts  # the job's file and texts are back
    ctl.make_test_template("test_v1.ezd")
    assert ctl.driver._texts["SERIAL"] == "SN1" and "TAG" not in ctl.driver._texts


@pytest.mark.parametrize("wrapper", ["LoggingDriver", "ProcessDriver"])
def test_driver_wrappers_forward_every_driver_method(wrapper):
    """A wrapper that leaves a Driver method out answers with the base class's fallback ("this
    driver cannot ...") instead of the real driver: in the exe, naming, sizes, DXF import and pens
    would quietly not work."""
    import inspect

    from laserportal.agent import driver_host, system
    from laserportal.agent.drivers.base import Driver

    cls = getattr(system, wrapper, None) or getattr(driver_host, wrapper)
    methods = {n for n, f in inspect.getmembers(Driver, inspect.isfunction) if not n.startswith("_")}
    missing = sorted(n for n in methods if n not in cls.__dict__)
    assert not missing, "%s does not forward %s" % (wrapper, missing)


# ---------------------------------------------------------------- test burns: Stop and door

def test_stop_before_a_test_burn_fires_nothing(ctl):
    """A Stop after the state went Marking but before the DLL started: the DLL forgets a stop sent
    before the burn, so the burn must not fire at all."""
    import threading

    ctl.connect()
    real_emit = ctl._emit

    def emit(ev):
        real_emit(ev)
        if ev.get("type") == "state" and ev.get("state") == S.MARKING:
            threading.Thread(target=ctl.stop, daemon=True).start()
            end = time.time() + 2
            while not ctl._stop_requested and time.time() < end:
                time.sleep(0.005)

    ctl._emit = emit
    out = ctl.test_burn("check_lines")
    assert out["result"] == S.RESULT_STOPPED and out["fired"] is False
    assert ctl.driver.burns == [] and ctl.state == S.IDLE


def test_stop_repeats_until_a_test_burn_has_started(ctl):
    """Stop sent while the burn call is on its way to the DLL (not yet firing) is repeated, as for
    a mark: once would be lost and the burn would run in full."""
    import threading

    ctl.connect()
    on_way = threading.Event()
    real = ctl.driver.mark_check_lines

    def slow_start():
        on_way.set()
        time.sleep(0.3)  # the DLL has not started the burn yet
        real()

    ctl.driver.mark_check_lines = slow_start
    t = threading.Thread(target=lambda: (on_way.wait(2), ctl.stop()))
    t.start()
    t0 = time.time()
    out = ctl.test_burn("check_lines")  # 1 s in the mock
    t.join()
    assert out["result"] == S.RESULT_STOPPED and ctl.driver.burns == []
    assert time.time() - t0 < 0.9


def test_door_opened_during_a_test_burn_is_not_done(tdir):
    import threading

    c = Controller(MockDriver(), str(tdir), door_input_bit=2, input_poll_seconds=0, inputs_while_marking=True)
    try:
        c.connect()
        t = threading.Thread(target=lambda: (time.sleep(0.2), setattr(c.driver, "inputs", 1 << 2)))
        t.start()
        out = c.test_burn("check_lines")
        t.join()
        assert out["result"] == "interrupted" and "door" in out["message"]
        assert c.driver.burns == [] and c.state == S.IDLE
    finally:
        c.shutdown()


# ---------------------------------------------------------------- exceptions around a mark

def test_crash_switching_the_cycle_output_still_ends_the_mark(tdir):
    """Without the driver process an access violation comes as OSError: from the mark's finally it
    must not leave the state at Marking (until the watchdog) or the attempt open."""
    c = Controller(MockDriver(mark_seconds=0.1), str(tdir), input_poll_seconds=0, call_timeout=5,
                   cycle_output_bit=3)
    try:
        c.connect()
        load(c)
        c.driver.seh_on = "read_outputs"
        c.mark("a1")
        assert c.get_attempt("a1", wait=3)["result"] == S.RESULT_MARKED
        wait_state(c, S.IDLE)
    finally:
        c.driver.seh_on = None
        c.shutdown()


def test_exception_outside_the_plate_loop_is_a_fault_not_stopped(ctl):
    ctl.connect()
    load(ctl)

    def boom(on, what):
        if on:
            raise OSError("exception: access violation reading 0x00000000")

    ctl._cycle_output = boom
    ctl.mark("a1")
    att = ctl.get_attempt("a1", wait=3)
    assert att["result"] == S.RESULT_FAILED and "access violation" in att["error_message"]
    wait_state(ctl, S.ERROR)
    assert ctl.driver.marks == []


# ---------------------------------------------------------------- connect and the board-owner check

def test_board_owner_check_runs_outside_the_state_lock(tdir):
    """tasklist can take seconds: status, Stop and the event stream must not wait for it."""
    import threading

    release = threading.Event()
    c = Controller(MockDriver(), str(tdir), board_owner_check=lambda: release.wait(5) and None,
                   input_poll_seconds=0)
    try:
        t = threading.Thread(target=c.connect)
        t.start()
        time.sleep(0.1)
        assert c._lock.acquire(timeout=1)
        c._lock.release()
        assert c.status()["state"] == S.OFFLINE
        release.set()
        t.join(5)
        assert c.state == S.IDLE
    finally:
        c.shutdown()


def test_board_owner_check_failing_refuses_connect(tdir):
    def broken():
        raise OSError("tasklist did not answer within 15 s")

    c = Controller(MockDriver(), str(tdir), board_owner_check=broken, input_poll_seconds=0)
    try:
        with pytest.raises(AgentError) as e:
            c.connect()
        assert e.value.status_code == 503 and "tasklist" in e.value.message
        assert c.state == S.OFFLINE and not c.driver.initialised
    finally:
        c.shutdown()


def test_board_owner_check_has_a_time_limit(monkeypatch):
    import subprocess

    from laserportal.agent import system

    seen = {}

    def run(args, **kw):
        seen.update(kw)
        raise subprocess.TimeoutExpired(args, kw.get("timeout"))

    monkeypatch.setattr(system.sys, "platform", "win32")
    monkeypatch.setattr(system.oscmd, "run", run)
    with pytest.raises(OSError, match="did not answer"):
        system.make_board_owner_check(["SIC Laser PC.exe"])()
    assert seen["timeout"] == system.OWNER_CHECK_TIMEOUT
