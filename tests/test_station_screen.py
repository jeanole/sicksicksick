"""The station screen in a real browser: what it does with a press of START on the button box.

Needs node with the playwright package and its Chromium; skipped where they are missing.
The agent and the portal run as real servers here, since the screen hears of a press over the
live event stream.
"""

import json
import os
import shutil
import socket
import sqlite3
import subprocess
import threading
import time

import pytest
import uvicorn

from laserportal.agent.api import create_app as create_agent_app
from laserportal.agent.controller import Controller
from laserportal.agent.drivers.mock import MockDriver
from laserportal.app_config import AppConfig
from laserportal.backend.agent_client import AgentClient
from laserportal.backend.app import create_app
from laserportal.backend.auth import Auth
from laserportal.backend.db import Database
from laserportal.backend.service import Portal
from laserportal.backend.source import SqliteSource

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "k"
DOOR, START = 0, 1
PLATE = json.dumps({"objects": [{"name": "SERIAL"}, {"name": "TAG"}]}).encode()


def _browser_there():
    node = shutil.which("node")
    if not node:
        return False
    try:
        return subprocess.run([node, "-e", "require('playwright')"], cwd=HERE, capture_output=True,
                              timeout=30).returncode == 0
    except Exception:  # noqa: BLE001
        return False


pytestmark = pytest.mark.skipif(not _browser_there(), reason="node with playwright is not installed")


def serve(app):
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True).start()
    end = time.time() + 10
    while not server.started:
        assert time.time() < end, "server did not start"
        time.sleep(0.02)
    return server, "http://127.0.0.1:%d" % port


class Page:
    def __init__(self):
        self.p = subprocess.Popen(["node", os.path.join(HERE, "browser", "drive.js")], cwd=HERE, encoding="utf-8",
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        assert json.loads(self.p.stdout.readline())["ready"]

    def do(self, **cmd):
        self.p.stdin.write(json.dumps(cmd) + "\n")
        self.p.stdin.flush()
        out = json.loads(self.p.stdout.readline())
        assert out["ok"], out
        return out.get("value")

    def close(self):
        try:
            self.p.stdin.write('{"quit": true}\n')
            self.p.stdin.flush()
            self.p.wait(10)
        except Exception:  # noqa: BLE001
            self.p.kill()


@pytest.fixture
def env(tmp_path, request):
    tdir = tmp_path / "templates"
    tdir.mkdir()
    src = tmp_path / "source.sqlite"
    c = sqlite3.connect(str(src))
    c.execute("CREATE TABLE marking_queue (ref TEXT, order_no TEXT, position TEXT, part_type TEXT,"
              " serial TEXT, tag TEXT, open INTEGER)")
    c.execute("INSERT INTO marking_queue VALUES ('V26-1/10','V26-1','10','PLATE','SN0001','FT-101',1)")
    c.commit()
    c.close()
    driver = MockDriver(mark_seconds=0.2, red_light_seconds=0.05)
    ctl = Controller(driver, str(tdir), door_input_bit=DOOR, start_input_bit=START, input_poll_seconds=1.0,
                     call_timeout=5)
    agent_server, agent_url = serve(create_agent_app(ctl, KEY))
    db = Database(str(tmp_path / "portal.sqlite"))
    auth = Auth(db, 12)
    auth.create_user("admin", "admin-pass", "admin")
    portal = Portal(db, AgentClient(base_url=agent_url, api_key=KEY), SqliteSource(str(src)), str(tdir))
    camera = None
    if getattr(request, "param", None) == "camera":
        pytest.importorskip("cv2")
        from laserportal.backend.camera import Camera
        from laserportal.backend.camera_scene import Scene
        from laserportal.backend.camera_station import CameraStation

        camera = CameraStation(portal, Camera(source="mock", fps=10, scene=Scene(lambda: {}, field=(100, 100), seed=1)))
    settings = None
    if getattr(request, "param", None) == "settings":
        settings = str(tmp_path / "settings.json")
        AppConfig.write_default(settings)
    portal_server, url = serve(create_app(portal, auth, ["127.0.0.1"], camera=camera,   # the browser here is the station
                                          settings_path=settings))
    ctl.connect()
    page = Page()
    yield {"ctl": ctl, "driver": driver, "page": page, "url": url, "camera": camera, "settings": settings}
    page.close()
    if camera:
        camera.camera.close()
    portal_server.should_exit = agent_server.should_exit = True
    portal.stop_background()
    ctl.shutdown()


API = """async (a) => {
  const r = await fetch(a.path, {method: a.method, headers: a.body ? {"Content-Type": "application/json"} : {},
                                 body: a.body ? JSON.stringify(a.body) : undefined});
  return {status: r.status, body: await r.json().catch(() => null)};
}"""


def api(page, method, path, body=None):
    out = page.do(eval="(%s)(%s)" % (API, json.dumps({"method": method, "path": path, "body": body})))
    assert out["status"] == 200, out
    return out["body"]


def loaded_job(env, layout=PLATE):
    """Signed in at the station with one job made and loaded; returns its id."""
    page = env["page"]
    page.do(goto=env["url"] + "/")
    api(page, "POST", "/api/login", {"username": "admin", "password": "admin-pass"})
    form = """async () => {
      const f = new FormData();
      f.append("name", "plate");
      f.append("file", new File([%s], "plate.ezd"));
      return (await (await fetch("/api/templates", {method: "POST", body: f})).json()).id;
    }""" % json.dumps(layout.decode())
    tid = page.do(eval="(%s)()" % form)
    api(page, "PUT", "/api/templates/%d/fields" % tid, [
        {"object_name": "SERIAL", "source_column": "serial", "max_length": 12},
        {"object_name": "TAG", "source_column": "tag", "max_length": 12}])
    api(page, "POST", "/api/templates/%d/activate" % tid)
    api(page, "PUT", "/api/part-types/PLATE", {"template_name": "plate"})
    jid = api(page, "POST", "/api/jobs/from-source", {"ref": "V26-1/10"})["id"]
    assert api(page, "POST", "/api/jobs/%d/load" % jid)["state"] == "Loaded"
    return jid


def open_page(env, hash_, ready):
    page = env["page"]
    page.do(goto=env["url"] + "/" + hash_)
    page.do(eval="location.reload()")
    page.do(wait=ready)
    page.do(wait="typeof events !== 'undefined' && events && events.readyState === 1")  # live stream open
    time.sleep(0.3)


def press_start(env, ms=200):
    d = env["driver"]
    d.inputs |= 1 << START
    time.sleep(ms / 1000.0)
    d.inputs &= ~(1 << START)


def status(env, jid):
    return api(env["page"], "GET", "/api/jobs/%d" % jid)["status"]


TOAST = "(() => { const e = document.querySelector('#toast'); return e && !e.hidden ? e.textContent : ''; })()"


def test_start_marks_the_job_open_on_the_station_screen(env, caplog):
    jid = loaded_job(env)
    open_page(env, "#/job/%d" % jid, "(() => { const b = document.querySelector('#bMark'); return b && !b.disabled; })()")
    with caplog.at_level("INFO", logger="laserportal.backend"):
        press_start(env)
        end = time.time() + 8
        while status(env, jid) != "Marked":
            assert time.time() < end, "the job was not marked"
            time.sleep(0.1)
    assert env["driver"].marks[-1] == {"SERIAL": "SN0001", "TAG": "FT-101"}
    assert "press #1 at the station screen" in caplog.text and "marking the job on the screen" in caplog.text


def test_start_with_the_job_not_open_marks_nothing_and_says_why(env, caplog):
    jid = loaded_job(env)
    open_page(env, "#/queue", "!document.querySelector('#bMark') && !!document.querySelector('#main').children.length")
    with caplog.at_level("INFO", logger="laserportal.backend"):
        press_start(env)
        env["page"].do(wait="%s !== ''" % TOAST)
    toast = env["page"].do(eval=TOAST)
    assert toast == env["page"].do(eval='t("btnStart") + " " + t("btnStartNoPage")')
    time.sleep(0.5)
    assert status(env, jid) != "Marked" and env["driver"].marks == []
    assert "NOT marked" in caplog.text


def test_start_as_acknowledgement_of_a_fault_marks_nothing_and_the_next_press_marks(env):
    jid = loaded_job(env)
    open_page(env, "#/job/%d" % jid, "(() => { const b = document.querySelector('#bMark'); return b && !b.disabled; })()")
    env["ctl"]._need_ack("door stuck between open and closed")
    press_start(env)
    env["page"].do(wait="%s !== ''" % TOAST)
    assert env["page"].do(eval=TOAST) == env["page"].do(eval='t("btnStart") + " " + t("btnStartAck")')
    time.sleep(0.5)
    assert status(env, jid) != "Marked" and env["driver"].marks == []
    press_start(env)
    end = time.time() + 8
    while status(env, jid) != "Marked":
        assert time.time() < end, "the second press did not mark"
        time.sleep(0.1)


MARK_READY = "(() => { const b = document.querySelector('#bMark'); return b && !b.disabled; })()"
TWO_PENS = json.dumps({"objects": [{"name": "SERIAL", "pen": 1}, {"name": "TAG", "pen": 2}],
                       "pens": {"1": {"power": 80.0}, "2": {"power": 20.0}}}).encode()


@pytest.mark.parametrize("size", [[1280, 800], [1024, 768]])
def test_mark_and_stop_are_in_view_without_scrolling(env, size):
    env["ctl"].pen_adjust = True
    jid = loaded_job(env, TWO_PENS)
    page = env["page"]
    page.do(size=size)
    open_page(env, "#/job/%d" % jid, MARK_READY)
    page.do(eval="document.querySelector('#moreOpts').open = true")  # what is folded below must not push them out
    page.do(eval="document.querySelector('#main').style.paddingBottom = '900px'")  # as with the camera picture
    for down in (0, 200):
        page.do(eval="window.scrollTo(0, %d)" % down)
        for button in ("#bMark", "#bStop"):
            seen = page.do(eval="""(() => { const b = document.querySelector('%s'), r = b.getBoundingClientRect();
              return r.top >= 0 && r.bottom <= innerHeight
                && b.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2)); })()""" % button)
            assert seen, "%s is out of view or covered at %s, scrolled by %d" % (button, size, down)


def test_a_pen_without_a_tick_is_not_lasered(env):
    env["ctl"].pen_adjust = True
    jid = loaded_job(env, TWO_PENS)
    page = env["page"]
    open_page(env, "#/job/%d" % jid, MARK_READY)
    page.do(eval="document.querySelector('#moreOpts').open = true")
    page.do(eval="document.querySelector('#bPensOff').click()")
    ticks = "[...document.querySelectorAll('#penOffDlg .pon')].map((e) => [e.value, e.checked])"
    assert page.do(eval=ticks) == [["1", True], ["2", True]]  # ticked = is lasered
    page.do(eval="document.querySelector('#penOffDlg .pon[value=\"2\"]').click()")
    page.do(eval="document.querySelector('#poApply').click()")
    page.do(wait="!document.querySelector('#penOffDlg').open")
    assert env["ctl"].job.pens_off == [2]


def test_start_burns_the_cameras_crosses_when_its_window_waits_for_it(env, caplog):
    """The door is open and closes only on START: the calibration window waits for that press."""
    loaded_job(env)
    open_page(env, "#/queue", "!document.querySelector('#bMark') && !!document.querySelector('#main').children.length")
    page = env["page"]
    env["driver"].inputs |= 1 << DOOR
    page.do(wait="agent && agent.door_open === true")
    page.do(eval="""(() => {
      const real = window.fetch;
      window.asked = [];
      window.fetch = (u, o) => String(u).includes("/calibrate/ready") ? (asked.push(o.body), Promise.resolve(new Response("{}",
        {status: 200, headers: {"Content-Type": "application/json"}}))) : real(u, o);
      cam = {target_size: [60, 40], field: [100, 100]};
      window.got = undefined;
      askCalSize().then((v) => { window.got = v; });
      document.querySelector("#calBurn").click();
    })()""")
    page.do(wait="typeof calOnStart === 'function'")
    assert page.do(eval="document.querySelector('#calWait').textContent") == page.do(eval="t('camCalPressStart')")
    env["driver"].inputs &= ~(1 << DOOR)
    with caplog.at_level("INFO", logger="laserportal.backend"):
        press_start(env)
        page.do(wait="window.got !== undefined")
        time.sleep(0.3)
    assert page.do(eval="got") == {"width_mm": 60, "height_mm": 40, "started": True}
    assert "burning the camera's crosses" in caplog.text and env["driver"].marks == []
    # Given up instead: the lens goes back, and START does nothing here any more.
    env["driver"].inputs |= 1 << DOOR
    page.do(wait="agent && agent.door_open === true")
    page.do(eval="(() => { askCalSize().then((v) => { window.got = v; }); document.querySelector('#calBurn').click(); })()")
    page.do(wait="typeof calOnStart === 'function'")
    page.do(eval="document.querySelector('#dlg').close('')")
    page.do(wait="window.got === null && calOnStart === null")
    assert page.do(eval="asked.at(-1)") == '{"ready":false}'


CAL = {"at": 1.0, "by": "admin", "rms_mm": 0.15, "max_mm": 0.4, "mm_per_px": 0.05, "size": [960, 720],
       "points_used": 24, "template": None}


@pytest.mark.parametrize("env", ["camera"], indirect=True)
def test_the_station_page_opens_whatever_the_camera_is_calibrated_with(env):
    """0.8.37: without a calibration the whole page failed, and with it the button to make one."""
    page = env["page"]
    page.do(goto=env["url"] + "/")
    api(page, "POST", "/api/login", {"username": "admin", "password": "admin-pass"})
    for cal, key in ((None, "camCalNone"), ({**CAL, "printed": {"scale": 0.96}}, "camPrRed"),
                     ({**CAL, "printed": {"scale": 1.0}}, None),
                     ({**CAL, "burnt": {"width": 60, "height": 40}}, None), (CAL, None)):
        page.do(goto="about:blank")   # not the page before
        env["camera"]._put("calibration", cal, None)
        open_page(env, "#/station", "!!document.querySelector('#camCalPr') && !!document.querySelector('#camForget') === %s"
                  % ("true" if cal else "false"))
        shown = page.do(eval="document.querySelector('#camInfo').textContent")
        assert "undefined" not in shown and "NaN" not in shown, shown
        if key:
            assert page.do(eval="t('%s')" % key) in shown
    # The printout's window opens without a calibration, from any page.
    env["camera"]._put("calibration", None, None)
    open_page(env, "#/queue", "!!document.querySelector('#main').children.length")
    page.do(eval="void run(async () => { await askPrinted(); })()")
    page.do(wait="document.querySelector('#dlg').open && !!document.querySelector('#prLight')")
    page.do(eval="document.querySelector('#dlg').close('')")


@pytest.mark.parametrize("env", ["camera"], indirect=True)
def test_a_template_is_connected_to_a_taught_part_on_its_page(env):
    page, cam = env["page"], env["camera"]
    page.do(goto=env["url"])
    api(page, "POST", "/api/login", {"username": "admin", "password": "admin-pass"})
    tid = page.do(eval="""(async () => {
      const f = new FormData();
      f.append("name", "schild");
      f.append("file", new File([%s], "s.ezd"));
      return (await (await fetch("/api/templates", {method: "POST", body: f})).json()).id;
    })()""" % json.dumps(PLATE.decode()))
    square = [[-20.0, -5.0], [20.0, -5.0], [20.0, 5.0], [-20.0, 5.0]]
    cam._put("part:ROHR", {"kind": "shape", "ref": {"points": square, "area_mm2": 400.0, "long": 40.0}, "at": time.time(), "by": "admin"}, None)

    page.do(goto=env["url"] + "/#/templates/%d" % tid)
    page.do(eval="location.reload()")
    page.do(wait="!!document.querySelector('#tpSel')")
    assert page.do(eval="document.querySelector('#tpSel').value") == ""
    page.do(eval="(() => { const s = document.querySelector('#tpSel'); s.value = 'p:ROHR'; s.dispatchEvent(new Event('input', {bubbles: true}));"
                 " s.dispatchEvent(new Event('change', {bubbles: true})); })()")
    page.do(wait="!!document.querySelector('#tplPart .partpic')")   # its outline, and that its place is missing
    assert page.do(eval="document.querySelector('#tpSay').className") == "warn"
    assert page.do(eval="document.querySelector('#dirty').textContent") == ""   # kept at once, nothing left to save
    assert api(page, "GET", "/api/camera/teaching?template=schild")["place_missing"] is True

    cam.library.add({"at": time.time(), "part": "ROHR", "template": "schild", "action": "auto-align", "outcome": "refused",
                     "message": "camera: no part is seen in the field", "by": "admin",
                     "data": {"fit_mm": 9.0, "limits": {"fit_mm": 1.5, "area": [0.7, 1.4]}, "notes": ["looked"]}})
    cam.library.flush()
    page.do(goto=env["url"] + "/#/templates/seen/part:ROHR")   # its detections: one card, all numbers in a window
    page.do(wait="document.querySelectorAll('.dtcard').length === 1")
    page.do(eval="document.querySelector('.dtcard').click()")
    page.do(wait="!!document.querySelector('#dlg[open] .dtvals tr.bad')")
    page.do(eval="document.querySelector('#dlg button[value=ok]').click()")

    page.do(goto=env["url"] + "/#/templates")
    page.do(wait="!!document.querySelector('#taughtParts [data-off]')")
    page.do(eval="document.querySelector('#taughtParts [data-off]').click()")
    page.do(wait="!document.querySelector('#taughtParts [data-off]')")
    page.do(eval="document.querySelector('#taughtParts [data-del]').click()")
    page.do(wait="!!document.querySelector('#dlg[open] button[value=ok]')")
    page.do(eval="document.querySelector('#dlg button[value=ok]').click()")
    page.do(wait="!!document.querySelector('#taughtParts') && !document.querySelector('#taughtParts [data-del]')")
    assert api(page, "GET", "/api/camera/parts") == {"parts": [], "own": []}


@pytest.mark.parametrize("env", ["settings"], indirect=True)
def test_the_camera_resolution_is_chosen_from_a_list(env):
    """One choice sets width and height; a size that is not in the list can still be typed."""
    page = env["page"]
    page.do(goto=env["url"] + "/")
    api(page, "POST", "/api/login", {"username": "admin", "password": "admin-pass"})
    open_page(env, "#/settings", "document.querySelector('#camSize')")

    def saved():
        cam = AppConfig.load(env["settings"]).v["camera"]
        return cam["width"], cam["height"]

    def choose(value, then=""):
        page.do(eval="""(() => { const s = document.querySelector('#camSize'); s.closest('details').open = true;
          s.value = '%s'; s.onchange(); %s window.before = s; document.querySelector('#save').click(); })()""" % (value, then))
        page.do(wait="document.querySelector('#camSize') && document.querySelector('#camSize') !== window.before")

    own = "document.querySelector('.camsize .own').hidden"
    assert page.do(eval="document.querySelector('#camSize').value") == "3264x2448" and page.do(eval=own)
    choose("2048x1536")
    assert saved() == (2048, 1536) and page.do(eval="document.querySelector('#camSize').value") == "2048x1536"
    choose("", "document.querySelector('[data-key=\"camera.width\"]').value = 1000;"
               "document.querySelector('[data-key=\"camera.height\"]').value = 700;")
    assert saved() == (1000, 700)
    assert page.do(eval="document.querySelector('#camSize').value") == "" and not page.do(eval=own)
