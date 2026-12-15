"""The template editor in a real browser: which texts are fixed and which variable, required or optional.

Needs node with the playwright package and its Chromium; skipped where they are missing (like
tests/test_station_screen.py, whose servers it uses).
"""

import json

from test_station_screen import api, env, pytestmark  # noqa: F401  (fixture and skip mark)

BASE = {"objects": [
    {"name": "TITLE", "text": "Griffschild", "box": [-10, 2, 10, 6], "pen": 0},
    {"name": "", "kind": "curve", "box": [-20, -20, -10, -10], "pen": 1},
    {"name": "SN", "text": "{serial}", "box": [-8, -4, 8, -1], "pen": 0},
]}


def upload(page):
    form = """async () => {
      const f = new FormData();
      f.append("name", "griff");
      f.append("file", new File([%s], "g.ezd"));
      return (await (await fetch("/api/templates", {method: "POST", body: f})).json()).id;
    }""" % json.dumps(json.dumps(BASE))
    return page.do(eval="(%s)()" % form)


def open_editor(env, tid):
    page = env["page"]
    page.do(goto=env["url"] + "/#/templates/edit/%d" % tid)
    page.do(eval="location.reload()")
    page.do(wait="document.querySelectorAll('#edRows tr').length === 3")


ROW = "document.querySelector('#edRows tr[data-i=\"%d\"]')"


def set_value(page, i, cls, value):
    page.do(eval="""(() => { const e = %s.querySelector('.%s'); e.value = %s;
      e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})); })()"""
            % (ROW % i, cls, json.dumps(value)))


def fields(page, tid):
    t = next(x for x in api(page, "GET", "/api/templates")["templates"] if x["id"] == tid)
    return {f["object_name"]: (f["source_column"], bool(f["required"])) for f in t["fields"]}


def test_editor_shows_fixed_and_variable_and_saves_the_content_without_a_new_version(env):
    page = env["page"]
    page.do(goto=env["url"] + "/")
    api(page, "POST", "/api/login", {"username": "admin", "password": "admin-pass"})
    tid = upload(page)
    assert fields(page, tid) == {"TITLE": (None, True), "SN": ("serial", True)}
    open_editor(env, tid)
    rows = page.do(eval="""[...document.querySelectorAll('#edRows tr')].map((tr) => ({
      var: tr.classList.contains('var'), mode: tr.querySelector('.eMode') ? tr.querySelector('.eMode').value : null,
      src: tr.querySelector('.eSrc') ? !tr.querySelector('.eSrc').hidden : null}))""")
    assert rows == [{"var": False, "mode": "fixed", "src": False},   # TITLE: fixed text
                    {"var": False, "mode": None, "src": None},       # the curve: a graphic, always fixed
                    {"var": True, "mode": "req", "src": True}]       # SN: from the order, required

    set_value(page, 0, "eMode", "opt")                                # TITLE becomes variable, optional
    assert page.do(eval="%s.querySelector('.eSrc').value" % (ROW % 0)) == "TITLE"  # the name as a first guess
    set_value(page, 0, "eSrc", "")
    page.do(wait="document.querySelector('#edSave').disabled && !!document.querySelector('#edFields .err')")
    set_value(page, 0, "eSrc", "tag")
    set_value(page, 2, "eMode", "fixed")                              # SN becomes fixed text
    page.do(wait="!document.querySelector('#edSave').disabled")
    assert "tag" in page.do(eval="document.querySelector('#edFields').textContent")
    page.do(eval="document.querySelector('#edSave').click()")
    page.do(wait="location.hash === '#/templates/%d'" % tid)
    assert fields(page, tid) == {"TITLE": ("tag", False), "SN": (None, True)}
    assert len(api(page, "GET", "/api/templates")["templates"]) == 1  # no new version for the content alone


def test_content_changed_with_the_drawing_goes_to_the_new_version(env):
    page = env["page"]
    page.do(goto=env["url"] + "/")
    api(page, "POST", "/api/login", {"username": "admin", "password": "admin-pass"})
    tid = upload(page)
    open_editor(env, tid)
    set_value(page, 2, "eMode", "opt")                                # SN: optional now
    set_value(page, 0, "eX", "1")                                     # and TITLE moved: a new version
    page.do(wait="!document.querySelector('#edSave').disabled && document.querySelector('#edOut li')")
    page.do(eval="document.querySelector('#edSave').click()")
    page.do(wait="location.hash !== '#/templates/edit/%d' && location.hash !== '#/templates/%d'" % (tid, tid))
    v2 = next(x for x in api(page, "GET", "/api/templates")["templates"] if x["version"] == 2)
    assert fields(page, v2["id"]) == {"TITLE": (None, True), "SN": ("serial", False)}
    assert fields(page, tid) == {"TITLE": (None, True), "SN": ("serial", True)}  # the base stays as it is


def test_mapping_lost_by_a_rename_in_sic_laser_pc_is_said_in_step_2(env):
    """A new version takes the mapping by object name: one renamed outside the portal starts as fixed
    text, and step 2 lists what the version before had mapped under the old name."""
    page = env["page"]
    page.do(goto=env["url"] + "/")
    api(page, "POST", "/api/login", {"username": "admin", "password": "admin-pass"})
    upload(page)
    renamed = {"objects": [dict(o, name="SN_value", text="V26-0612-001") if o["name"] == "SN" else o
                           for o in BASE["objects"]]}
    form = """async () => {
      const f = new FormData();
      f.append("name", "griff");
      f.append("file", new File([%s], "g2.ezd"));
      return (await (await fetch("/api/templates", {method: "POST", body: f})).json()).id;
    }""" % json.dumps(json.dumps(renamed))
    v2 = page.do(eval="(%s)()" % form)
    assert fields(page, v2) == {"TITLE": (None, True), "SN_value": (None, True)}
    page.do(goto=env["url"] + "/#/templates/%d" % v2)
    page.do(eval="location.reload()")
    page.do(wait="!!document.querySelector('tr[data-obj]')")
    warn = page.do(eval="[...document.querySelectorAll('.warn')].map((w) => w.textContent).join(' ')")
    assert "v1" in warn and "SN → serial" in warn


def test_step_2_saves_default_value_units_and_fixed_width(env):
    page = env["page"]
    page.do(goto=env["url"] + "/")
    api(page, "POST", "/api/login", {"username": "admin", "password": "admin-pass"})
    tid = upload(page)
    page.do(goto=env["url"] + "/#/templates/%d" % tid)
    page.do(eval="location.reload()")
    page.do(wait="!!document.querySelector('tr[data-obj=\"SN\"] .varopts')")
    # only a variable has them; the fixed width offers the object's width as designed
    assert page.do(eval="document.querySelector('tr[data-obj=\"TITLE\"] .varopts').hidden") is True
    assert page.do(eval="document.querySelector('tr[data-obj=\"SN\"] [name=fit_width]').value") == "16"
    page.do(eval="""(() => { const tr = document.querySelector('tr[data-obj="SN"]');
      const set = (n, v) => { const i = tr.querySelector('[name=' + n + ']'); if (i.type === 'checkbox') i.checked = v; else i.value = v;
        i.dispatchEvent(new Event('input', {bubbles: true})); };
      set('default_value', '0000'); set('units', 'barg, bar'); set('fit_on', true); set('fit_width', '12,5');
      document.querySelector('#save').click(); })()""")
    page.do(wait="location.hash === '#/templates/%d' && !document.querySelector('#dirty').textContent" % tid)
    import time
    end = time.time() + 5
    while True:
        t = next(x for x in api(page, "GET", "/api/templates")["templates"] if x["id"] == tid)
        sn = next(f for f in t["fields"] if f["object_name"] == "SN")
        if sn["fit_width"] or time.time() > end:
            break
        time.sleep(0.1)
    assert (sn["default_value"], sn["units"], sn["fit_width"]) == ("0000", "barg, bar", 12.5)


def test_editor_sets_default_value_units_and_fixed_width(env):
    page = env["page"]
    page.do(goto=env["url"] + "/")
    api(page, "POST", "/api/login", {"username": "admin", "password": "admin-pass"})
    tid = upload(page)
    open_editor(env, tid)
    assert page.do(eval="%s.querySelector('.edOpts').hidden" % (ROW % 0)) is True   # fixed text: none
    set_value(page, 0, "eMode", "req")
    assert page.do(eval="%s.querySelector('.edOpts').hidden" % (ROW % 0)) is False
    assert page.do(eval="%s.querySelector('.eFit').value" % (ROW % 0)) == "20"      # its width as designed
    set_value(page, 0, "eSrc", "title")
    set_value(page, 0, "eDef", "Typenschild")
    set_value(page, 0, "eUnits", "mm, inch")
    page.do(eval="""(() => { const c = %s.querySelector('.eFitOn'); c.checked = true;
      c.dispatchEvent(new Event('input', {bubbles: true})); })()""" % (ROW % 0))
    set_value(page, 0, "eFit", "18,5")
    page.do(wait="!document.querySelector('#edSave').disabled")
    assert "18.5" in page.do(eval="document.querySelector('#edFields').textContent")
    page.do(eval="document.querySelector('#edSave').click()")
    page.do(wait="location.hash === '#/templates/%d'" % tid)
    t = next(x for x in api(page, "GET", "/api/templates")["templates"] if x["id"] == tid)
    title = next(f for f in t["fields"] if f["object_name"] == "TITLE")
    assert (title["source_column"], title["default_value"], title["units"], title["fit_width"]) == \
        ("title", "Typenschild", "mm, inch", 18.5)
