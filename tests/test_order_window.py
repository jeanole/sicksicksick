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


def add_template(page, name, cols, units=None):
    plate = json.dumps({"name": name, "objects": [{"name": c.upper() + "_OBJ"} for c in cols]})
    form = """async () => {
      const f = new FormData();
      f.append("name", %s);
      f.append("file", new File([%s], "t.ezd"));
      return (await (await fetch("/api/templates", {method: "POST", body: f})).json()).id;
    }""" % (json.dumps(name), json.dumps(plate))
    tid = page.do(eval="(%s)()" % form)
    api(page, "PUT", "/api/templates/%d/fields" % tid,
        [{"object_name": c.upper() + "_OBJ", "source_column": c, "max_length": 20,
          "units": (units or {}).get(c, "")} for c in cols])
    api(page, "POST", "/api/templates/%d/activate" % tid)


def open_window(env, units=None, more=None):
    """Signed in, a template reading 13 columns, the window open with it chosen (page 1280 x 720).
    UNITS: column -> its units. MORE: further templates, name -> columns."""
    page = env["page"]
    page.do(goto=env["url"] + "/")
    api(page, "POST", "/api/login", {"username": "admin", "password": "admin-pass"})
    add_template(page, "schild", COLS, units)
    for name, cols in (more or {}).items():
        add_template(page, name, cols, units)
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


UNITS = {"TSmax": "°C, K", "PS": "barg, bar"}


def test_a_unit_is_picked_inside_its_values_field(env):
    page = open_window(env, UNITS)
    seen = page.do(eval="""(() => {
      const sel = document.querySelector('#oGrid select[data-c="TSMAX_OBJ_einheit"]');
      return {fields: document.querySelectorAll('#oGrid .opos label').length,
              with: sel.parentElement.querySelector('input').dataset.c,
              shown: sel.selectedOptions[0].textContent, units: [...sel.options].map((o) => o.textContent)};
    })()""")
    # Pos., Vorlage and the 13 values: no field of its own for a unit; the default is shown.
    assert seen == {"fields": 15, "with": "TSmax", "shown": "°C", "units": ["°C", "K"]}
    page.do(eval="""(() => {
      const el = (r, c) => document.querySelector(`#oGrid [data-r="${r}"][data-c="${c}"]`);
      el(0, 'TSmax').value = '120';
      el(0, 'PS').value = '16'; el(0, 'PS_OBJ_einheit').value = 'bar';
      document.querySelector('#oAdd').click();
      el(1, 'TSmax').value = '400'; el(1, 'TSMAX_OBJ_einheit').value = 'K';
      document.querySelector('#oSave').click();
    })()""")
    page.do(wait="!document.querySelector('#orderDlg').open")
    saved = {r["position"]: r["values"] for r in api(page, "GET", "/api/source/items?q=A-1")}
    # Nothing chosen stays "the default"; what was chosen is in the unit's column, as before.
    assert (saved["001"]["TSmax"], saved["001"].get("TSMAX_OBJ_einheit", "")) == ("120", "")
    assert (saved["001"]["PS"], saved["001"]["PS_OBJ_einheit"]) == ("16", "bar")
    assert (saved["002"]["TSmax"], saved["002"]["TSMAX_OBJ_einheit"]) == ("400", "K")


def test_the_orders_list_has_the_unit_in_its_values_field(env):
    page = open_window(env, UNITS)
    api(page, "POST", "/api/source/orders", {"order_no": "A-2", "part_type": "", "template_name": "schild", "positions": [
        {"position": "001", "values": {"TSmax": "120", "PS": "16", "PS_OBJ_einheit": "psi"}}]})
    page.do(eval="location.reload()")
    page.do(wait="!!document.querySelector('#olist select.ival[data-col=\"PS_OBJ_einheit\"]')")
    seen = page.do(eval="""(() => {
      const sel = (c) => document.querySelector(`#olist select.ival[data-col="${c}"]`).selectedOptions[0].textContent;
      return {heads: [...document.querySelectorAll('#olist th')].filter((h) => h.textContent.includes('einheit')).length,
              ts: sel('TSMAX_OBJ_einheit'), ps: sel('PS_OBJ_einheit')};
    })()""")
    assert seen == {"heads": 0, "ts": "°C", "ps": "psi"}  # psi, not one of the template's: still shown
    page.do(eval="""(() => { const s = document.querySelector('#olist select.ival[data-col="TSMAX_OBJ_einheit"]');
      s.value = 'K'; s.dispatchEvent(new Event('change')); })()""")
    page.do(wait="document.querySelector('#toast') && document.querySelector('#toast').textContent.length > 0")
    values = api(page, "GET", "/api/source/items?q=A-2")[0]["values"]
    assert (values["TSMAX_OBJ_einheit"], values["TSmax"], values["PS_OBJ_einheit"]) == ("K", "120", "psi")


def pick(page, selector, name, shows, n):
    """Choose a template in SELECTOR and wait until N fields for the column SHOWS are there."""
    page.do(eval="""(() => { const s = document.querySelector(%s); s.value = %s; s.dispatchEvent(new Event('change', {bubbles: true})); })()"""
            % (json.dumps(selector), json.dumps(name)))
    page.do(wait="document.querySelectorAll('#oGrid [data-c=\"%s\"]').length === %d" % (shows, n))


def test_values_stay_with_the_position_when_the_template_changes(env):
    """Typed for one template, another chosen and back: shared values stay, the others come back,
    in the window and after the order is saved."""
    page = open_window(env, UNITS, more={"klein": ["DN", "TSmax", "extra"]})
    typed = """(() => Object.fromEntries([...document.querySelectorAll('#oGrid [data-r="0"]:not([data-c^="__"])')]
      .filter((i) => i.value).map((i) => [i.dataset.c, i.value])))()"""
    page.do(eval="""(() => {
      const set = (c, v) => { document.querySelector(`#oGrid [data-r="0"][data-c="${c}"]`).value = v; };
      set('DN', '50'); set('material', '1.4571'); set('TSmax', '400'); set('TSMAX_OBJ_einheit', 'K'); set('PS', '16'); set('PS_OBJ_einheit', 'bar');
    })()""")
    all_of = {"DN": "50", "material": "1.4571", "TSmax": "400", "TSMAX_OBJ_einheit": "K", "PS": "16", "PS_OBJ_einheit": "bar"}
    pick(page, "#oTpl", "klein", "material", 0)
    assert page.do(eval=typed) == {"DN": "50", "TSmax": "400", "TSMAX_OBJ_einheit": "K"}  # what both read
    page.do(eval="document.querySelector('#oGrid [data-c=\"extra\"]').value = 'x'")
    pick(page, "#oTpl", "schild", "material", 1)
    assert page.do(eval=typed) == all_of
    # The same for a position's own template.
    pick(page, '#oGrid [data-r="0"][data-c="__tpl"]', "klein", "extra", 1)
    pick(page, '#oGrid [data-r="0"][data-c="__tpl"]', "", "extra", 0)
    assert page.do(eval=typed) == all_of
    # Saved with the smaller template: the values it does not read are saved too ...
    pick(page, "#oTpl", "klein", "material", 0)
    page.do(eval="document.querySelector('#oSave').click()")
    page.do(wait="!document.querySelector('#orderDlg').open")

    def stored():
        return {k: v for k, v in api(page, "GET", "/api/source/items?q=A-1")[0]["values"].items() if v and k in {**all_of, "extra": 1}}

    assert stored() == {**all_of, "extra": "x"}
    # ... and there when the saved order, or the position, goes back to the other template.
    api(page, "PUT", "/api/orders/A-1/plan", {"template_name": "schild"})
    assert stored() == {**all_of, "extra": "x"}
    ref = api(page, "GET", "/api/source/items?q=A-1")[0]["ref"]
    for name in ("klein", None):
        assert api(page, "PUT", "/api/source/items/template", {"ref": ref, "template_name": name})["ok"]
        assert stored() == {**all_of, "extra": "x"}
