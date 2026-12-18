"""The New order window in a real browser: its positions fit the window (nothing to scroll
sideways, however many columns the template reads), and removing a position keeps the others.

Needs node with the playwright package and its Chromium; skipped where they are missing.
"""

import json

import pytest

from laserportal.agent.api import create_app as create_agent_app
from laserportal.agent.controller import Controller
from laserportal.agent.drivers.mock import MockDriver
from laserportal.backend.agent_client import AgentClient
from laserportal.backend.app import create_app
from laserportal.backend.auth import Auth
from laserportal.backend.db import Database
from laserportal.backend.service import Portal
from laserportal.backend.source import LocalSource

from test_station_screen import KEY, Page, _browser_there, api, serve

pytestmark = pytest.mark.skipif(not _browser_there(), reason="node with playwright is not installed")

COLS = ["bauteil", "DN", "PN", "PS", "PT", "SN", "TSmax", "TSmin", "TagNo", "material", "charge", "datum", "norm"]
PLATE = json.dumps({"objects": [{"name": c.upper() + "_OBJ"} for c in COLS]})


@pytest.fixture
def env(tmp_path):
    tdir = tmp_path / "templates"
    tdir.mkdir()
    ctl = Controller(MockDriver(), str(tdir), call_timeout=5)
    agent_server, agent_url = serve(create_agent_app(ctl, KEY))
    db = Database(str(tmp_path / "portal.sqlite"))
    auth = Auth(db, 12)
    auth.create_user("admin", "admin-pass", "admin", "de")
    source = LocalSource(db)
    portal = Portal(db, AgentClient(base_url=agent_url, api_key=KEY), source, str(tdir))
    portal_server, url = serve(create_app(portal, auth, ["127.0.0.1"]))
    ctl.connect()
    page = Page()
    yield {"page": page, "url": url}
    page.close()
    portal_server.should_exit = agent_server.should_exit = True
    portal.stop_background()
    ctl.shutdown()


def open_window(env):
    """Signed in, a template reading 13 columns, the window open with it chosen (page 1280 x 720)."""
    page = env["page"]
    page.do(goto=env["url"] + "/")
    api(page, "POST", "/api/login", {"username": "admin", "password": "admin-pass"})
    form = """async () => {
      const f = new FormData();
      f.append("name", "schild");
      f.append("file", new File([%s], "schild.ezd"));
      return (await (await fetch("/api/templates", {method: "POST", body: f})).json()).id;
    }""" % json.dumps(PLATE)
    tid = page.do(eval="(%s)()" % form)
    api(page, "PUT", "/api/templates/%d/fields" % tid,
        [{"object_name": c.upper() + "_OBJ", "source_column": c, "max_length": 20} for c in COLS])
    api(page, "POST", "/api/templates/%d/activate" % tid)
    page.do(goto=env["url"] + "/#/orders")
    page.do(eval="location.reload()")
    page.do(wait="!!document.querySelector('#oNew') && !!document.querySelector('#orderDlg')")
    page.do(eval="document.querySelector('#oNew').click()")
    page.do(eval="""(() => { const s = document.querySelector('#oTpl');
      s.value = 'schild'; s.dispatchEvent(new Event('change')); document.querySelector('#oNo').value = 'A-1'; })()""")
    page.do(wait="document.querySelectorAll('#oGrid input[data-r=\"0\"]').length === %d" % (len(COLS) + 1))
    return page


def test_all_fields_of_a_position_are_in_view_without_scrolling_sideways(env):
    page = open_window(env)
    out = page.do(eval="""(() => {
      const d = document.querySelector('#orderDlg'), s = d.querySelector('.dlgscroll');
      const box = s.getBoundingClientRect();
      const out = [...document.querySelectorAll('#oGrid [data-r="0"]')].filter((i) => {
        const r = i.getBoundingClientRect();
        return r.left < box.left - 1 || r.right > box.right + 1;
      }).map((i) => i.dataset.c);
      const save = document.querySelector('#oSave').getBoundingClientRect();
      return {out, dlgScrolls: d.scrollWidth > d.clientWidth, gridScrolls: s.scrollWidth > s.clientWidth,
              saveInView: save.bottom <= innerHeight && save.right <= innerWidth};
    })()""")
    assert out == {"out": [], "dlgScrolls": False, "gridScrolls": False, "saveInView": True}


def test_removing_a_position_keeps_the_values_of_the_others(env):
    page = open_window(env)
    page.do(eval="""(() => {
      const set = (r, v) => { document.querySelector(`#oGrid input[data-r="${r}"][data-c="DN"]`).value = v; };
      set(0, '50');
      document.querySelector('#oAdd').click(); set(1, '80');
      document.querySelector('#oAdd').click(); set(2, '100');
      document.querySelector('.odelrow[data-r="1"]').click();
    })()""")
    shown = page.do(eval="""[...document.querySelectorAll('#oGrid input[data-c="__pos"]')].map((i) =>
      i.value + '=' + document.querySelector(`#oGrid input[data-r="${i.dataset.r}"][data-c="DN"]`).value)""")
    assert shown == ["001=50", "003=100"]
    page.do(eval="document.querySelector('#oSave').click()")
    page.do(wait="!document.querySelector('#orderDlg').open")
    saved = api(page, "GET", "/api/source/items?q=A-1")
    assert {r["position"]: r["values"]["DN"] for r in saved} == {"001": "50", "003": "100"}
