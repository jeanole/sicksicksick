"""Red-light modes, marking one object, pens off for a run, board status, fonts, test burns, and what
the DLL tells about text objects (serial/date, barcode, font) on the Templates screen.

Against the mock driver; the same calls against the stand-in DLL are in tests/test_ezcad_fake_dll.py.
"""

import json
import time

import pytest

from laserportal.agent.controller import AgentError, Controller
from laserportal.agent.drivers.mock import MockDriver
from laserportal.common import states as S
from laserportal.common.target import burn_target

from test_template_files import portal_client

FIELDS = [{"name": "SERIAL", "max_length": 10, "required": True},
          {"name": "DM", "kind": "datamatrix", "max_length": 40, "required": False}]
PLATE = {"objects": [{"name": "SERIAL", "pen": 1}, {"name": "DM", "pen": 2, "barcode": True},
                     {"name": "LOGO", "kind": "curve", "pen": 3}],
         "pens": {"1": {"power": 80}, "2": {"power": 60}, "3": {"power": 40}}}


@pytest.fixture
def ctl(tmp_path):
    (tmp_path / "plate.ezd").write_text(json.dumps(PLATE))
    c = Controller(MockDriver(mark_seconds=0.2, red_light_seconds=0.02), str(tmp_path), door_input_bit=2,
                   input_poll_seconds=0, call_timeout=5, pen_adjust=True)
    c.connect()
    yield c
    c.shutdown()


def wait_state(c, state, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if c.state == state:
            return
        time.sleep(0.01)
    raise AssertionError("state %s, expected %s" % (c.state, state))


def load(c, job="J1", **kw):
    return c.load_job(job, "plate.ezd", {"SERIAL": "A1", "DM": "CODE"}, FIELDS, **kw)


# ---------------------------------------------------------------- agent

def test_status_tells_what_the_driver_can(ctl):
    st = load(ctl)
    assert st["red_light_modes"] == ["frame", "contour"] and st["entity_supported"] is True
    assert st["job"]["objects"] == ["SERIAL", "DM", "LOGO"] and st["job"]["used_pens"] == [1, 2, 3]
    assert st["job"]["pen_objects"] == {"1": ["SERIAL"], "2": ["DM"], "3": ["LOGO"]}
    assert st["board"] == {"laser_ready": True, "board_type": 1, "card_sn": 92252, "demo": False, "field_mm": 110.0}
    assert st["preview"] == {"mode": "frame", "entity": None, "pass_s": None, "box": None, "drawing": None, "shown": None}


def test_red_light_modes_and_one_object(ctl):
    load(ctl)
    ctl.preview_start("contour", "LOGO")
    time.sleep(0.1)
    assert ctl.driver.red_lights[-1] == ("contour", "LOGO")
    ctl.preview_start(None, "")  # switched while on: the whole layout, mode kept
    assert ctl.state == S.PREVIEW
    time.sleep(0.1)
    assert ctl.driver.red_lights[-1] == ("contour", None)
    assert {k: ctl.status()["preview"][k] for k in ("mode", "entity")} == {"mode": "contour", "entity": None}
    for mode, entity in (("blink", None), (None, "NOPE")):
        with pytest.raises(AgentError) as e:
            ctl.preview_start(mode, entity)
        assert e.value.status_code == 422
    ctl.preview_stop()
    load_again = ctl.unload_job() and load(ctl, "J2")
    assert load_again["preview"]["mode"] == "contour"  # the operator's choice stays from job to job


def test_marking_one_object_keeps_the_job_loaded(ctl):
    load(ctl)
    ctl.mark("a1", entity="DM")
    att = ctl.get_attempt("a1", wait=3)
    assert att["result"] == S.RESULT_MARKED and att["entity"] == "DM"
    wait_state(ctl, S.LOADED)
    assert ctl.driver.entity_marks == ["DM"] and ctl.job.job_id == "J1"
    with pytest.raises(AgentError) as e:  # the result before is not logged yet
        ctl.mark("a2")
    assert e.value.status_code == 409
    ctl.ack_attempt("a1")
    ctl.mark("a2")
    assert ctl.get_attempt("a2", wait=3)["entity"] is None
    wait_state(ctl, S.IDLE)
    with pytest.raises(AgentError):
        ctl.mark("a3", entity="DM")  # nothing loaded


def test_one_object_is_refused_for_runs_and_unknown_objects(ctl):
    slots = [{"key": "1", "values": {"SERIAL": "A1"}, "dx": 0, "dy": 0},
             {"key": "2", "values": {"SERIAL": "A2"}, "dx": 30, "dy": 0}]
    ctl.load_job("B1", "plate.ezd", fields=FIELDS, slots=slots)
    with pytest.raises(AgentError) as e:
        ctl.mark("a1", entity="DM")
    assert e.value.status_code == 409
    ctl.unload_job()
    load(ctl)
    with pytest.raises(AgentError) as e:
        ctl.mark("a1", entity="NOPE")
    assert e.value.status_code == 422


def test_pens_off_for_a_run(ctl):
    load(ctl)
    st = ctl.set_pens_off([2])
    assert st["job"]["pens_off"] == [2]
    ctl.set_pens({"1": {"power": 85}})  # writing pen 1 must not switch pen 2 on again
    assert ctl.driver.pen(2).disabled is True
    for bad, code in (([1, 2, 3], 422), ([7], 422)):
        with pytest.raises(AgentError) as e:
            ctl.set_pens_off(bad)
        assert e.value.status_code == code
    ctl.mark("a1")
    att = ctl.get_attempt("a1", wait=3)
    assert att["pens_off"] == [2]
    assert ctl.driver.marks[-1] == {"SERIAL": "A1"}  # DM has pen 2


def test_pens_off_needs_pen_adjust(ctl):
    ctl.pen_adjust = False
    load(ctl)
    with pytest.raises(AgentError) as e:
        ctl.set_pens_off([2])
    assert e.value.status_code == 409


def test_pens_off_survive_reading_another_template(ctl):
    load(ctl)
    ctl.set_pens_off([3])
    ctl.inspect_template("plate.ezd")  # loads the file again, then puts the job back
    assert ctl.driver.pen(3).disabled is True


def test_not_ready_laser_blocks_marking_when_required(ctl):
    ctl.require_laser_ready = True
    ctl.driver.laser_ready = False
    load(ctl)
    with pytest.raises(AgentError) as e:
        ctl.mark("a1")
    assert e.value.status_code == 409 and "not ready" in e.value.message
    assert ctl.status()["board"]["laser_ready"] is False
    ctl.driver.laser_ready = True
    ctl.mark("a1")
    assert ctl.get_attempt("a1", wait=3)["result"] == S.RESULT_MARKED


def test_test_burns(ctl):
    out = ctl.test_burn("line", {"x1": -5, "y1": 0, "x2": 5, "y2": 0, "pen": 1})
    assert out["result"] == "done" and ctl.state == S.IDLE
    ctl.test_burn("point", {"x": 1, "y": 2, "ms": 20})
    ctl.test_burn("crosses", {"n": 3, "pitch": 20, "half": 2})
    ctl.test_burn("target", {"width": 60, "height": 40})   # the camera's calibration crosses
    t = burn_target(60, 40)
    assert ctl.driver.burns[3] == ("crosses", [tuple(p) for p in t["points"]], t["arm"])
    assert ctl.driver.burns[0] == ("line", -5.0, 0.0, 5.0, 0.0, 1)
    assert ctl.driver.burns[1] == ("point", 1.0, 2.0, 20.0, 0)
    assert ctl.driver.burns[2][1] == [(x, y) for y in (-20.0, 0.0, 20.0) for x in (-20.0, 0.0, 20.0)]
    for kind, p in (("line", {"x1": -60, "y1": 0, "x2": 0, "y2": 0}),  # beyond the 110 mm field
                    ("line", {"x1": 1, "y1": 1, "x2": 1, "y2": 1}),
                    ("point", {"ms": 5000}), ("crosses", {"n": 9}), ("crosses", {"n": 5, "pitch": 30, "half": 2}),
                    ("target", {"width": 15, "height": 40}), ("target", {"width": 120, "height": 40}),
                    ("target", {"width": 40}), ("laser_on", {})):
        with pytest.raises(AgentError) as e:
            ctl.test_burn(kind, p)
        assert e.value.status_code == 422, (kind, p)
    assert len(ctl.driver.burns) == 4


def test_a_test_burn_stops_and_keeps_the_job(ctl):
    load(ctl)
    import threading

    t = threading.Thread(target=lambda: (time.sleep(0.2), ctl.stop()))
    t.start()
    out = ctl.test_burn("check_lines")  # 1 s in the mock
    t.join()
    assert out["result"] == S.RESULT_STOPPED and ctl.state == S.LOADED and ctl.job.job_id == "J1"
    ctl.driver.inputs = 1 << 2  # door open
    with pytest.raises(AgentError) as e:
        ctl.test_burn("point", {})
    assert e.value.status_code == 409


def test_the_red_light_shows_a_box_with_or_without_a_job(ctl):
    """The camera's calibration: the red light on a box of the field, with no job, or with one that is
    loaded: that one comes back into the DLL, as it was, when the red light goes off."""
    ctl.preview_box([-30, -20, 30, 20])
    assert ctl.state == S.PREVIEW
    time.sleep(0.1)
    st = ctl.status()
    assert st["preview"]["box"] == [-30, -20, 30, 20] and st["preview"]["shown"]["box"] == [-30, -20, 30, 20]
    assert ctl.driver.entity_box(ctl.BOX_NAME) == [-30, -20, 30, 20]
    assert ctl.driver.red_lights[-1] == ("frame", None)
    ctl.preview_box([-10, -5, 25, 15])                 # another box while on
    time.sleep(0.1)
    assert ctl.status()["preview"]["shown"]["box"] == [-10, -5, 25, 15]
    assert ctl.driver.entity_box(ctl.BOX_NAME) == [-10, -5, 25, 15]
    assert ctl.preview_stop()["state"] == S.IDLE
    # With a job: its texts and pens are back afterwards, and its own red light works as before.
    load(ctl)
    ctl.set_pens_off([3])
    before = dict(ctl.driver._texts)
    ctl.preview_start()
    ctl.preview_box([-40, -30, 40, 30])                # the job's red light makes room for the box
    time.sleep(0.1)
    assert ctl.state == S.PREVIEW and ctl.status()["preview"]["box"] == [-40, -30, 40, 30]
    assert {e.name for e in ctl.driver.entities()} == {ctl.BOX_NAME}  # in place of the job, for now
    ctl.stop()                                         # Stop ends it as any red light
    assert ctl.state == S.LOADED and ctl.status()["preview"]["box"] is None
    assert ctl.driver._texts == before and {e.name for e in ctl.driver.entities()} == {"SERIAL", "DM", "LOGO"}
    assert ctl.driver._pen_off.get("3") is True                                 # pens off kept
    ctl.preview_box([-40, -30, 40, 30])
    ctl.preview_start()                                # the job's red light again: the box goes
    assert ctl.state == S.PREVIEW and ctl.status()["preview"]["box"] is None
    ctl.preview_stop()
    for bad in ([0, 0, 0.5, 10], [-80, -10, 0, 10], ["a", 0, 1, 1], [0, 0, 1]):
        with pytest.raises(AgentError) as e:
            ctl.preview_box(bad)
        assert e.value.status_code == 422, bad
    assert ctl.state == S.LOADED
    assert "camera_box" not in {e.name for e in ctl.driver.entities()}


def test_fonts(ctl):
    assert {"name": "Arial", "kinds": ["truetype"]} in ctl.fonts()


# ---------------------------------------------------------------- portal

DESIGN = json.dumps({"objects": [
    {"name": "TAG", "text": "{tag}", "pen": 1, "font": {"font": "Arial", "height": 3.5, "width": 2.8}},
    {"name": "DM", "text": "{dm}", "pen": 2, "barcode": True},
    {"name": "OLD", "text": "x", "pen": 1, "font": {"font": "Comic"}},
    {"name": "SN", "text": "0001", "pen": 1, "variable": True}]}).encode()


@pytest.fixture
def portal(tmp_path):
    c, ctl = portal_client(tmp_path, "p")
    ctl.pen_adjust = True
    assert c.get("/api/station").json()["fonts"] == 4  # read the first time the laser is seen ready
    yield c, ctl
    ctl.shutdown()


def upload(c, data=DESIGN):
    r = c.post("/api/templates", data={"name": "plate"}, files={"file": ("t.ezd", data)})
    assert r.status_code == 200, r.text
    return r.json()


def test_template_shows_what_the_dll_tells_about_objects(portal):
    c, _ = portal
    t = upload(c)
    assert t["object_info"]["TAG"]["font"]["font"] == "Arial" and t["object_info"]["DM"]["barcode"] is True
    assert t["object_warnings"] == [{"code": "barcode_as_text", "object": "DM"},
                                    {"code": "font_unknown", "object": "OLD", "font": "Comic"}]
    fields = {f["object_name"]: f for f in t["fields"]}
    assert fields["SN"]["variable"] == 1 and fields["TAG"]["variable"] == 0  # read from the .ezd, not asked
    r = c.put("/api/templates/%d/fields" % t["id"], json=[{"object_name": "SN", "source_column": "tag"}])
    assert "serial/date" in r.json()["problems"]["SN"]
    r = c.put("/api/templates/%d/fields" % t["id"], json=[{"object_name": "DM", "kind": "datamatrix"}])
    assert r.status_code == 200 and r.json()["object_warnings"] == [
        {"code": "font_unknown", "object": "OLD", "font": "Comic"}]


def setup_job(c):
    t = upload(c, json.dumps({"objects": [{"name": "TAG", "text": "{tag}", "pen": 1},
                                          {"name": "LOGO", "kind": "curve", "pen": 2}]}).encode())
    assert c.post("/api/templates/%d/activate" % t["id"]).status_code == 200, t["problems"]
    r = c.post("/api/jobs/manual", json={"template_id": t["id"], "values": {"TAG": "FT-1"}})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def wait_job(c, jid, until):
    end = time.time() + 5
    while time.time() < end:
        j = c.get("/api/jobs/%d" % jid).json()
        if until(j):
            return j
        time.sleep(0.05)
    raise AssertionError(j)


def test_one_object_is_logged_but_does_not_mark_the_plate(portal):
    c, ctl = portal
    jid = setup_job(c)
    assert c.post("/api/jobs/%d/load" % jid).status_code == 200
    r = c.post("/api/preview/start", json={"mode": "contour", "entity": "LOGO"})
    assert r.status_code == 200 and {k: r.json()["preview"][k] for k in ("mode", "entity")} == {"mode": "contour", "entity": "LOGO"}
    assert c.post("/api/preview/stop").status_code == 200  # as the page does before marking
    assert c.post("/api/jobs/%d/mark" % jid, json={"entity": "LOGO"}).status_code == 200
    j = wait_job(c, jid, lambda j: j["attempts"] and j["attempts"][0]["result"])
    assert j["attempts"][0]["entity"] == "LOGO" and "only object LOGO" in j["attempts"][0]["note"]
    assert j["status"] != "Marked" and j["already_marked"] is False
    wait = time.time() + 3
    while ctl.status()["unacked_attempt"] and time.time() < wait:
        time.sleep(0.05)
    assert ctl.state == S.LOADED  # still loaded: now the whole plate, no re-mark reason needed
    assert c.post("/api/jobs/%d/mark" % jid, json={}).status_code == 200
    j = wait_job(c, jid, lambda j: j["status"] == "Marked")
    assert j["already_marked"] is True
    # The whole plate marked: done, off the laser, so START cannot mark it a second time.
    wait = time.time() + 3
    while ctl.state != S.IDLE and time.time() < wait:
        time.sleep(0.05)
    assert ctl.state == S.IDLE and ctl.job is None
    r = c.post("/api/jobs/%d/mark" % jid, json={"remark_reason": "again"})
    assert r.status_code == 409  # load it again first (Nachmarkieren)
    assert c.post("/api/jobs/%d/load" % jid).status_code == 200
    assert c.post("/api/jobs/%d/mark" % jid, json={"remark_reason": "again"}).status_code == 200


def test_pens_off_through_the_portal_and_in_the_log(portal):
    c, _ = portal
    jid = setup_job(c)
    c.post("/api/jobs/%d/load" % jid)
    assert c.post("/api/pens-off", json={"pens": [1, 2]}).status_code == 422
    r = c.post("/api/pens-off", json={"pens": [2]})
    assert r.status_code == 200 and r.json()["job"]["pens_off"] == [2]
    c.post("/api/jobs/%d/mark" % jid, json={})
    j = wait_job(c, jid, lambda j: j["status"] == "Marked")
    assert "pens switched off for this run: 2" in j["attempts"][0]["note"]


def test_test_burn_and_board_through_the_portal(portal):
    c, ctl = portal
    r = c.post("/api/station/test-burn", json={"kind": "line", "params": {"x1": 0, "y1": 0, "x2": 10, "y2": 0}})
    assert r.status_code == 409 and "door input" in r.json()["error"]  # no door input set: refused
    assert ctl.driver.burns == []
    ctl.door_input_bit = 0  # mock inputs 0: door closed
    r = c.post("/api/station/test-burn", json={"kind": "line", "params": {"x1": 0, "y1": 0, "x2": 10, "y2": 0}})
    assert r.status_code == 200 and r.json()["result"] == "done"
    assert c.post("/api/station/test-burn", json={"kind": "line", "params": {"x1": 0}}).status_code == 422
    burns = [x for x in c.get("/api/changes").json() if x["subject"] == "test burn"]  # newest first
    assert [b["note"] for b in burns][:2] == ["refused or failed: y1 must be a number", "done"]
    assert c.post("/api/station/board").json()["board"]["field_mm"] == 110.0
    st = c.get("/api/station").json()
    assert st["field"] == {"w": 100.0, "h": 100.0} and st["agent"]["board"]["laser_ready"] is True
    assert len(c.post("/api/station/fonts").json()["fonts"]) == 4


# ---------------------------------------------------------------- door, outputs, driver gone

def test_a_test_burn_needs_the_door_seen_closed(tmp_path):
    (tmp_path / "plate.ezd").write_text(json.dumps(PLATE))
    c = Controller(MockDriver(), str(tmp_path), input_poll_seconds=0, call_timeout=5)  # no door input
    try:
        c.connect()
        with pytest.raises(AgentError) as e:
            c.test_burn("point", {})
        assert e.value.status_code == 409 and "door input" in e.value.message
        assert c.driver.burns == [] and c.state == S.IDLE
    finally:
        c.shutdown()


def test_all_outputs_off(ctl):
    ctl.driver.outputs = 0b1000000000000101
    st = ctl.outputs_off()
    assert st["outputs"] == 0 and ctl.driver.outputs == 0 and ctl.state == S.IDLE
    load(ctl)
    ctl.preview_start()
    ctl.driver.outputs = 0b10
    st = ctl.outputs_off()  # ends the red light and leaves it off
    assert st["outputs"] == 0 and ctl.state == S.LOADED
    ctl.disconnect()
    with pytest.raises(AgentError) as e:
        ctl.outputs_off()
    assert e.value.status_code == 409


def test_all_outputs_off_through_the_portal(portal):
    c, ctl = portal
    ctl.driver.outputs = 0b11
    r = c.post("/api/station/outputs/off")
    assert r.status_code == 200 and r.json()["outputs"] == 0 and ctl.driver.outputs == 0
    rows = [x for x in c.get("/api/changes").json() if x["subject"] == "outputs"]
    assert rows and rows[0]["field"] == "all off" and rows[0]["new_value"] == "0" * 16


def test_a_dead_driver_process_puts_the_agent_in_error(tmp_path):
    from laserportal.agent.driver_host import NOT_RUNNING
    from laserportal.agent.drivers.base import DriverError

    drv = MockDriver()
    c = Controller(drv, str(tmp_path), input_poll_seconds=0.05, call_timeout=5)
    try:
        c.connect()
        calls = []

        def gone():
            calls.append(1)
            raise DriverError("read_inputs", NOT_RUNNING, "driver process not running; reset and connect")

        drv.read_inputs = gone
        wait_state(c, S.ERROR)
        assert c.last_error["code"] == NOT_RUNNING
        n = len(calls)
        time.sleep(0.3)
        assert len(calls) == n  # no more asking every poll once in Error
        drv.read_inputs = lambda: 0
        c.reset()
        c.connect()
        assert c.state == S.IDLE
    finally:
        c.shutdown()


def test_other_poll_errors_stay_best_effort(tmp_path):
    from laserportal.agent.drivers.base import DriverError

    drv = MockDriver()
    c = Controller(drv, str(tmp_path), input_poll_seconds=0.05, call_timeout=5)
    try:
        c.connect()

        def flaky():
            raise DriverError("lmc1_ReadPort", 7, "some board error")

        drv.read_inputs = flaky
        time.sleep(0.3)
        assert c.state == S.IDLE
    finally:
        c.shutdown()
