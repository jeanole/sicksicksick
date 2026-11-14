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
    c = Controller(MockDriver(), str(tdir), board_owner_check=lambda: "SIC Laser PC.exe", input_poll_seconds=0)
    with pytest.raises(AgentError) as e:
        c.connect()
    assert "SIC Laser PC" in e.value.message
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
    assert t["objects"][0] == {"name": "DATE", "variable": True, "text": ""}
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
    with pytest.raises(AgentError) as e:
        ctl.stop()
    assert e.value.status_code == 501 and "emergency stop" in e.value.message
    ctl.driver.stop_mark = real_stop
    assert ctl.get_attempt("a1", wait=3)["result"] == S.RESULT_MARKED
