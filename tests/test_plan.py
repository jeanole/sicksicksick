"""Warteschlange as a planning board: effective template, order, runs, drops (mock agent, local source)."""

import json
import sqlite3
import time

from fastapi.testclient import TestClient

from laserportal.backend import plan as P
from laserportal.backend.db import Database
from tests.test_backend import env as sql_env  # noqa: F401 - company-database fixture
from tests.test_backend import login as sql_login
from tests.test_backend import setup_template as sql_setup
from tests.test_local_and_batches import env, login, make_template, wait_job  # noqa: F401

MAT = json.dumps({"objects": [{"name": "TAG"}, {"name": "MAT"}]}).encode()


def make_mat_template(c, layout=True):
    """mat_plate: needs the column 'material' besides 'tag'."""
    t = c.post("/api/templates", data={"name": "mat_plate"}, files={"file": ("m.ezd", MAT)}).json()
    assert c.put("/api/templates/%d/fields" % t["id"], json=[
        {"object_name": "TAG", "source_column": "tag", "max_length": 20},
        {"object_name": "MAT", "source_column": "material", "max_length": 20}]).status_code == 200
    if layout:
        c.put("/api/templates/%d/layout" % t["id"], json={"plate_width_mm": 40, "plate_height_mm": 20, "gap_mm": 5})
    assert c.post("/api/templates/%d/activate" % t["id"]).status_code == 200
    return t


def order(c, order_no, n=3, template="tag_plate", date=None, part="TAG", first=10, extra=None):
    body = {"order_no": order_no, "part_type": part, "status": "ready", "positions": [
        {"position": str(first + 10 * i), "values": dict({"tag": "FT-%d" % i, "dn": "50", "pn": "16"}, **(extra or {}))}
        for i in range(n)]}
    if template is not None:
        body["template_name"] = template
    if date is not None:
        body["laser_date"] = date
    r = c.post("/api/source/orders", json=body)
    assert r.status_code == 200, r.text
    return ["%s/%d" % (order_no, first + 10 * i) for i in range(n)]


def items(plan, name="tag_plate"):
    g = [g for g in plan["groups"] if g["template_name"] == name]
    return [it for r in (g[0]["runs"] if g else []) for it in r["items"]]


def refs(plan, name="tag_plate"):
    return [it["ref"] for it in items(plan, name)]


def queue_rows(env, field=None):
    with env["db"].connect() as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM change_log WHERE area = 'queue' ORDER BY id")]
    return [r for r in rows if field is None or r["field"] == field]


def test_effective_template_order_then_item_then_once(env):
    assert P.effective_template("c", "b", "a", "p") == "c"
    assert P.effective_template(None, "b", "a", "p") == "b"
    assert P.effective_template(None, None, "a", "p") == "a"
    assert P.effective_template(None, None, None, "p") == "p"
    assert P.effective_template(None, None, None, None) is None
    c = login(env["c"])
    make_template(c)
    make_mat_template(c)
    r1, _r2 = order(c, "A1", 2, template=None)
    # no order template, part without template: "Ohne Vorlage", last
    p = c.get("/api/plan").json()
    assert p["source_ok"] and [g["template_name"] for g in p["groups"]] == [None]
    assert p["groups"][0]["capacity"] == 1 and p["groups"][0]["template_id"] is None
    c.put("/api/part-types/TAG", json={"template_name": "tag_plate"})  # the part's only template
    assert refs(c.get("/api/plan").json()) == ["A1/10", "A1/20"]
    assert c.put("/api/orders/A1/plan", json={"template_name": "mat_plate"}).json() == {"ok": True}
    it = items(c.get("/api/plan").json(), "mat_plate")[0]
    assert it["template_name"] == "mat_plate" and it["order_template_name"] == "mat_plate"
    with env["db"].connect() as conn:
        conn.execute("UPDATE queue_item SET template_name = 'tag_plate' WHERE ref = ?", (r1,))
    p = c.get("/api/plan").json()
    assert refs(p) == [r1] and items(p)[0]["item_template_name"] == "tag_plate"
    with env["db"].connect() as conn:
        conn.execute("UPDATE queue_item SET once_template_name = 'mat_plate' WHERE ref = ?", (r1,))
    p = c.get("/api/plan").json()
    assert refs(p) == [] and refs(p, "mat_plate") == ["A1/10", "A1/20"]
    assert items(p, "mat_plate")[0]["once_template_name"] == "mat_plate"
    # a job opened from the queue uses the effective template
    job = c.post("/api/jobs/from-source", json={"ref": r1}).json()
    assert job["template"]["name"] == "mat_plate"


def test_sort_hand_first_then_date_then_order_position(env):
    c = login(env["c"])
    make_template(c)
    order(c, "C3", 1)  # no date: last
    order(c, "A1", 2, date="2026-12-05")
    order(c, "B2", 2, date="2026-12-01", first=2)  # positions 2, 12: numeric order
    order(c, "A0", 1, date="2026-12-05")
    p = c.get("/api/plan").json()
    assert refs(p) == ["B2/2", "B2/12", "A0/10", "A1/10", "A1/20", "C3/10"]
    it = items(p)[0]
    assert it["laser_date"] == "2026-12-01" and it["by_hand"] is False and it["hand_rank"] is None
    with env["db"].connect() as conn:
        conn.execute("UPDATE queue_item SET hand_rank = 1 WHERE ref = 'C3/10'")
    p = c.get("/api/plan").json()
    assert refs(p)[0] == "C3/10" and items(p)[0]["by_hand"] is True
    # overdue / today
    assert P.due("2000-01-01") == "overdue" and P.due(None) is None
    import datetime as dt
    assert P.due(dt.date.today().isoformat()) == "today" and P.due("2999-01-01") is None
    # search filters the items
    assert refs(c.get("/api/plan", params={"q": "B2"}).json()) == ["B2/2", "B2/12"]


def test_runs_cut_by_capacity(env):
    c = login(env["c"])
    make_template(c)  # 4 plates per run
    order(c, "R1", 6)
    g = c.get("/api/plan").json()["groups"][0]
    assert g["capacity"] == 4 and g["layout_error"] is None and g["template_id"] and g["version"] == 1
    assert [(r["index"], len(r["items"])) for r in g["runs"]] == [(0, 4), (1, 2)]
    # "Laden" on a run: the batch holds exactly that run's items
    run = [it["ref"] for it in g["runs"][1]["items"]]
    out = c.post("/api/batches", json={"refs": run, "template_id": g["template_id"]}).json()
    b = c.get("/api/batches/%d" % out["batches"][0]).json()
    assert [j["source_ref"] for j in b["jobs"]] == run


def test_drop_on_a_full_run_lands_inside_it(env):
    c = login(env["c"])
    make_template(c)  # 4 plates per run
    a = order(c, "F1", 4)  # fills run 1
    b = order(c, "F2", 2)  # run 2
    runs = lambda p: [[it["ref"] for it in r["items"]] for r in p["groups"][0]["runs"]]
    # one item of run 2 into the full run 1: it takes the last place, the last item of run 1 moves on
    p = c.post("/api/plan/move", json={"refs": [b[1]], "template_name": "tag_plate", "run_index": 0})
    assert p.status_code == 200, p.text
    assert runs(p.json()) == [a[:3] + [b[1]], [a[3], b[0]]]
    # two items from run 1 into run 2 (not full): appended there
    p = c.post("/api/plan/move", json={"refs": [a[0], a[1]], "template_name": "tag_plate", "run_index": 1}).json()
    assert runs(p)[1][-2:] == [a[0], a[1]] and a[0] not in runs(p)[0]


def test_each_position_can_have_its_own_template(env):
    c = login(env["c"])
    make_template(c)
    make_mat_template(c)
    body = {"order_no": "E1", "part_type": "TAG", "template_name": "tag_plate", "status": "ready", "positions": [
        {"position": "10", "values": {"tag": "A", "dn": "50", "pn": "16"}},
        {"position": "20", "values": {"tag": "B", "dn": "50", "pn": "16", "material": "1.4404"},
         "template_name": "mat_plate"}]}
    assert c.post("/api/source/orders", json=body).status_code == 200
    p = c.get("/api/plan").json()
    assert refs(p) == ["E1/10"] and refs(p, "mat_plate") == ["E1/20"]
    its = {i["ref"]: i for i in c.get("/api/source/items").json()}
    assert its["E1/10"]["item_template_name"] is None and its["E1/20"]["item_template_name"] == "mat_plate"
    # on the Orders screen: position 10 to mat_plate (lacks material), then back to the order's
    out = c.put("/api/source/items/template", json={"ref": "E1/10", "template_name": "mat_plate"}).json()
    assert out == {"ok": True, "missing": ["material"]}
    assert refs(c.get("/api/plan").json(), "mat_plate") == ["E1/10", "E1/20"]
    c.put("/api/source/items/template", json={"ref": "E1/10", "template_name": ""})
    assert refs(c.get("/api/plan").json()) == ["E1/10"]
    rows = env_rows(env, "E1/10")
    assert [(r["field"], r["old_value"], r["new_value"]) for r in rows if r["field"] == "template_name"] == [
        ("template_name", "tag_plate", "mat_plate"), ("template_name", "mat_plate", "tag_plate")]
    assert c.put("/api/source/items/template", json={"ref": "E1/10", "template_name": "nope"}).status_code == 422
    # the order takes the template position 20 has as its own: 20 now simply follows the order
    c.put("/api/orders/E1/plan", json={"template_name": "mat_plate"})
    its = {i["ref"]: i for i in c.get("/api/source/items").json()}
    assert its["E1/20"]["item_template_name"] is None and its["E1/20"]["template_name"] == "mat_plate"


def test_plan_items_name_missing_values(env):
    c = login(env["c"])
    make_template(c)
    make_mat_template(c)
    order(c, "N1", 1, template="mat_plate")  # no material
    it = items(c.get("/api/plan").json(), "mat_plate")[0]
    assert it["missing"] == ["material"] and "material" in it["needs"]
    c.put("/api/source/items", json={"order_no": "N1", "position": "10", "part_type": "TAG",
                                     "values": dict(it["values"], material="1.4404")})
    assert items(c.get("/api/plan").json(), "mat_plate")[0]["missing"] == []


def test_without_order_status_every_open_order_is_in_the_queue(env):
    c = login(env["c"])
    make_template(c)
    body = {"order_no": "S1", "part_type": "TAG", "template_name": "tag_plate", "positions": [
        {"position": "10", "values": {"tag": "A", "dn": "50", "pn": "16"}}]}
    assert c.post("/api/source/orders", json=body).status_code == 200
    assert refs(c.get("/api/plan").json()) == ["S1/10"]  # no "In Prüfung" first
    assert c.put("/api/orders/S1/plan", json={"status": "hold"}).status_code == 200  # an old status
    assert refs(c.get("/api/plan").json()) == ["S1/10"]  # does not keep it out any more


def test_order_status_review_hold_ready_progress_done(env, monkeypatch):
    from laserportal.backend import service
    monkeypatch.setattr(service, "ORDER_STATUS_ON", True)  # taken out for now; kept working
    c = login(env["c"])
    make_template(c)
    body = {"order_no": "S1", "part_type": "TAG", "template_name": "tag_plate", "positions": [
        {"position": "10", "values": {"tag": "A", "dn": "50", "pn": "16"}},
        {"position": "20", "values": {"tag": "B", "dn": "50", "pn": "16"}}]}
    assert c.post("/api/source/orders", json=body).status_code == 200
    status = lambda: {i["order_no"]: i["status"] for i in c.get("/api/source/items?closed=true").json()}["S1"]
    assert status() == "review" and refs(c.get("/api/plan").json()) == []  # not in the queue yet
    for st, queued in (("hold", False), ("ready", True)):
        assert c.put("/api/orders/S1/plan", json={"status": st}).status_code == 200
        assert status() == st and (refs(c.get("/api/plan").json()) == ["S1/10", "S1/20"]) == queued
    assert c.put("/api/orders/S1/plan", json={"status": "nope"}).status_code == 422
    # set one position aside by hand: still ready; the other aside too: done
    c.post("/api/source/items/open?ref=S1/10&open=false")
    assert status() == "ready"
    c.post("/api/source/items/open?ref=S1/20&open=false")
    assert status() == "done"
    c.post("/api/source/items/open?ref=S1/20&open=true")
    assert status() == "ready"
    rows = [r for r in env_rows(env, "S1") if r["field"] == "status"]
    assert [(r["username"], r["old_value"], r["new_value"]) for r in rows][:4] == [
        ("admin", None, "review"), ("admin", "review", "hold"), ("admin", "hold", "ready"), ("system", "ready", "done")]


def test_marking_sets_in_progress_then_done(env):
    c = login(env["c"])
    make_template(c)
    body = {"order_no": "S2", "part_type": "TAG", "template_name": "tag_plate", "status": "ready", "positions": [
        {"position": "10", "values": {"tag": "A", "dn": "50", "pn": "16"}},
        {"position": "20", "values": {"tag": "B", "dn": "50", "pn": "16"}}]}
    c.post("/api/source/orders", json=body)
    status = lambda: {i["order_no"]: i["status"] for i in c.get("/api/source/items?closed=true").json()}["S2"]
    for n, ref in enumerate(("S2/10", "S2/20")):
        job = c.post("/api/jobs/from-source", json={"ref": ref}).json()
        assert c.post("/api/jobs/%d/load" % job["id"]).status_code == 200
        assert c.post("/api/jobs/%d/mark" % job["id"], json={}).status_code == 200
        wait_job(c, job["id"], "Marked")
        want, end = ("progress" if n == 0 else "done"), time.time() + 5
        while status() != want and time.time() < end:  # set right after the job's result is logged
            time.sleep(0.03)
        assert status() == want


def env_rows(env, subject):
    with env["db"].connect() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM change_log WHERE subject = ? ORDER BY id", (subject,))]


def test_runs_listed_in_one_priority_across_templates(env):
    c = login(env["c"])
    make_template(c)  # tag_plate, 4 per run
    make_mat_template(c)
    a = order(c, "P1", 2, template="tag_plate", date="2026-01-10")
    b = order(c, "P2", 1, template="mat_plate", date="2026-01-05", extra={"material": "1.4404"})
    p = c.get("/api/plan").json()
    assert [(r["template_name"], [i["ref"] for i in r["items"]]) for r in p["runs"]] == [
        ("mat_plate", b), ("tag_plate", a)]  # earlier laser date first, whatever the template
    # drag the tag_plate run above the mat_plate run
    p = c.post("/api/plan/move", json={"refs": a, "template_name": "tag_plate", "before_ref": b[0]}).json()
    assert [r["template_name"] for r in p["runs"]] == ["tag_plate", "mat_plate"]


def test_move_between_items_sets_midpoint_rank(env):
    c = login(env["c"])
    make_template(c)
    r = order(c, "M1", 3)
    with env["db"].connect() as conn:
        conn.execute("UPDATE queue_item SET hand_rank = 1 WHERE ref = ?", (r[0],))
        conn.execute("UPDATE queue_item SET hand_rank = 2 WHERE ref = ?", (r[1],))
    p = c.post("/api/plan/move", json={"refs": [r[2]], "template_name": "tag_plate", "before_ref": r[1]})
    assert p.status_code == 200, p.text
    its = items(p.json())
    assert [it["ref"] for it in its] == [r[0], r[2], r[1]]
    assert [it["hand_rank"] for it in its] == [1.0, 1.5, 2.0]
    # pure: tiny gaps are numbered again
    ranks = P.place([{"ref": "a", "hand_rank": 1.0}, {"ref": "b", "hand_rank": 1.0 + 1e-9}], [["a", "b"]], ["x"],
                    after_ref="a")
    assert ranks == {"a": 1.0, "b": 2.0, "x": 1.5}


def test_move_relative_to_unranked_ranks_items_above(env):
    c = login(env["c"])
    make_template(c)
    r = order(c, "U1", 4)
    p = c.post("/api/plan/move", json={"refs": [r[3]], "template_name": "tag_plate", "after_ref": r[1]}).json()
    its = items(p)
    assert [it["ref"] for it in its] == [r[0], r[1], r[3], r[2]]
    assert [it["by_hand"] for it in its] == [True, True, True, False]
    assert its[0]["hand_rank"] < its[1]["hand_rank"] < its[2]["hand_rank"]
    # to the end of the group (run_index == number of runs): every item is placed by hand
    p = c.post("/api/plan/move", json={"refs": [r[0]], "template_name": "tag_plate", "run_index": 1}).json()
    assert refs(p) == [r[1], r[3], r[2], r[0]] and all(it["by_hand"] for it in items(p))
    # back to date order
    p = c.post("/api/plan/reset", json={"refs": [r[0]]}).json()
    assert refs(p)[-1] == r[0] and not items(p)[-1]["by_hand"]
    assert queue_rows(env, "reset")[-1]["username"] == "admin"
    # exactly one place
    assert c.post("/api/plan/move", json={"refs": [r[0]], "template_name": "tag_plate"}).status_code == 422


def test_move_to_other_template_needs_scope(env):
    c = login(env["c"])
    make_template(c)
    make_mat_template(c)
    r = order(c, "S1", 2)
    body = {"refs": [r[0]], "template_name": "mat_plate", "run_index": 0}
    resp = c.post("/api/plan/move", json=body)
    assert resp.status_code == 409 and resp.json() == {"error": "scope_required", "missing": {r[0]: ["material"]},
                                                        "choices": {}}
    resp = c.post("/api/plan/move", json=dict(body, scope="order"))
    assert resp.status_code == 409 and resp.json() == {"error": "values_required", "missing": {r[0]: ["material"]},
                                                        "choices": {}}
    assert refs(c.get("/api/plan").json()) == r  # nothing changed
    assert c.post("/api/plan/move", json=dict(body, scope="maybe")).status_code == 422


def test_move_once_then_cancel_returns_to_order_template(env):
    c = login(env["c"])
    make_template(c)
    make_mat_template(c)
    r = order(c, "O1", 2, extra={"material": "1.4571"})
    old_job = c.post("/api/jobs/from-source", json={"ref": r[0]}).json()
    assert old_job["template"]["name"] == "tag_plate"
    p = c.post("/api/plan/move", json={"refs": [r[0]], "template_name": "mat_plate", "run_index": 0,
                                        "scope": "once"})
    assert p.status_code == 200, p.text
    it = items(p.json(), "mat_plate")[0]
    assert it["once_template_name"] == "mat_plate" and it["order_template_name"] == "tag_plate"
    assert it["item_template_name"] is None and it["job_id"] is None  # the old job is cancelled
    assert c.get("/api/jobs/%d" % old_job["id"]).json()["status"] == "Cancelled"
    row = queue_rows(env, "template")[-1]
    assert row["note"] == "nur diese Markierung" and old_job["id"] in json.loads(row["new_value"])["cancelled_jobs"]
    job = c.post("/api/jobs/from-source", json={"ref": r[0]}).json()
    assert job["template"]["name"] == "mat_plate"
    assert c.post("/api/jobs/%d/cancel" % job["id"]).status_code == 200
    p = c.get("/api/plan").json()
    assert refs(p) == r and items(p)[0]["once_template_name"] is None
    sys_row = queue_rows(env, "once_template_name")[-1]
    assert sys_row["username"] == "system" and sys_row["old_value"] == "mat_plate" and sys_row["new_value"] is None
    # marking with the once-template also ends it
    c.post("/api/plan/move", json={"refs": [r[1]], "template_name": "mat_plate", "run_index": 0, "scope": "once"})
    job = c.post("/api/jobs/from-source", json={"ref": r[1]}).json()
    c.post("/api/jobs/%d/load" % job["id"])
    c.post("/api/jobs/%d/mark" % job["id"], json={})
    wait_job(c, job["id"], "Marked")
    with env["db"].connect() as conn:
        assert conn.execute("SELECT once_template_name FROM queue_item WHERE ref = ?", (r[1],)).fetchone()[0] is None


def test_values_required_and_saved_and_logged(env):
    c = login(env["c"])
    make_template(c)
    make_mat_template(c)
    r = order(c, "V1", 2)
    resp = c.post("/api/plan/move", json={"refs": [r[1]], "template_name": "mat_plate", "run_index": 0,
                                           "scope": "order", "values": {r[1]: {"material": "1.4404"}}})
    assert resp.status_code == 200, resp.text
    it = items(resp.json(), "mat_plate")[0]
    assert it["ref"] == r[1] and it["item_template_name"] == "mat_plate" and it["once_template_name"] is None
    # the only item of its new template: it keeps its place in the one priority of the queue
    assert it["values"]["material"] == "1.4404" and not it["by_hand"]
    assert refs(resp.json()) == [r[0]]
    with env["db"].connect() as conn:
        row = conn.execute("SELECT * FROM change_log WHERE area = 'order' AND subject = ? AND field = 'values'",
                           (r[1],)).fetchone()
    assert row["username"] == "admin" and "1.4404" in row["new_value"] and "1.4404" not in row["old_value"]
    assert queue_rows(env, "template")[-1]["note"] == "für den Auftrag"
    job = c.post("/api/jobs/from-source", json={"ref": r[1]}).json()
    assert job["template"]["name"] == "mat_plate" and job["values"]["MAT"] == "1.4404"


def test_values_not_editable_for_company_database_items(sql_env):  # noqa: F811
    sql_setup(sql_env)
    a = sql_login(sql_env["office"], "admin", "admin-pass")
    t = a.post("/api/templates", data={"name": "mat_plate"}, files={"file": ("m.ezd", MAT)}).json()
    a.put("/api/templates/%d/fields" % t["id"], json=[{"object_name": "TAG", "source_column": "tag"},
                                                       {"object_name": "MAT", "source_column": "material"}])
    assert a.post("/api/templates/%d/activate" % t["id"]).status_code == 200
    p = a.post("/api/plan/add", json={"refs": ["V26-1/10", "V26-1/20"]}).json()
    its = items(p, "plate")
    assert [it["ref"] for it in its] == ["V26-1/10", "V26-1/20"] and its[0]["source"] == "sql"
    assert its[0]["values"]["serial"] == "SN0001"
    resp = a.post("/api/plan/move", json={"refs": ["V26-1/10"], "template_name": "mat_plate", "run_index": 0,
                                           "scope": "order", "values": {"V26-1/10": {"material": "x"}}})
    assert resp.status_code == 409 and resp.json() == {"error": "values_not_editable", "refs": ["V26-1/10"]}
    # reordering is fine, and nothing is written to the company database
    resp = a.post("/api/plan/move", json={"refs": ["V26-1/20"], "template_name": "plate", "before_ref": "V26-1/10"})
    assert refs(resp.json(), "plate") == ["V26-1/20", "V26-1/10"]
    assert a.post("/api/plan/remove", json={"refs": ["V26-1/20"]}).status_code == 200
    assert refs(a.get("/api/plan").json(), "plate") == ["V26-1/10"]
    # viewers see the board but cannot plan
    v = sql_login(TestClient(sql_env["office"].app), "view", "viewer-pass")
    assert v.get("/api/plan").status_code == 200
    assert v.post("/api/plan/reset", json={"refs": ["V26-1/10"]}).status_code == 403


def test_marked_items_leave_plan(env):
    c = login(env["c"])
    make_template(c)
    r = order(c, "K1", 2)
    job = c.post("/api/jobs/from-source", json={"ref": r[0]}).json()
    assert items(c.get("/api/plan").json())[0]["job_status"] == "Open"
    c.post("/api/jobs/%d/load" % job["id"])
    c.post("/api/jobs/%d/mark" % job["id"], json={})
    wait_job(c, job["id"], "Marked")
    assert refs(c.get("/api/plan").json()) == [r[1]]
    # all positions marked or closed: the order is gone
    c.post("/api/source/items/open", params={"ref": r[1], "open": False})
    assert c.get("/api/plan").json()["groups"] == []
    c.post("/api/source/items/open", params={"ref": r[1], "open": True})  # reopened: back
    assert refs(c.get("/api/plan").json()) == [r[1]]


def test_stale_ref_409(env):
    c = login(env["c"])
    make_template(c)
    r = order(c, "X1", 2)
    c.delete("/api/source/items", params={"ref": r[1]})
    resp = c.post("/api/plan/move", json={"refs": [r[1]], "template_name": "tag_plate", "before_ref": r[0]})
    assert resp.status_code == 409 and resp.json()["error"] == "stale"
    resp = c.post("/api/plan/move", json={"refs": [r[0]], "template_name": "tag_plate", "after_ref": r[1]})
    assert resp.status_code == 409 and resp.json()["error"] == "stale"
    assert c.post("/api/plan/reset", json={"refs": [r[1]]}).json()["error"] == "stale"


def test_template_without_plate_size_capacity_1(env):
    c = login(env["c"])
    make_template(c, layout=False)
    order(c, "N1", 3)
    g = c.get("/api/plan").json()["groups"][0]
    assert g["capacity"] == 1 and "plate size" in g["layout_error"]
    assert [len(r["items"]) for r in g["runs"]] == [1, 1, 1]


def test_each_drop_is_one_change_log_entry(env):
    c = login(env["c"])
    make_template(c)
    r = order(c, "D1", 5)
    before = len(queue_rows(env))
    p = c.post("/api/plan/move", json={"refs": [r[3], r[4]], "template_name": "tag_plate", "before_ref": r[1]}).json()
    assert refs(p) == [r[0], r[3], r[4], r[1], r[2]]
    rows = queue_rows(env)
    assert len(rows) == before + 1
    row = rows[-1]
    new = json.loads(row["new_value"])
    assert row["field"] == "move" and row["subject"] == "D1" and row["username"] == "admin"
    assert new["refs"] == [r[3], r[4]] and new["before_ref"] == r[1] and new["template"] == "tag_plate"
    assert sorted(new["ranked"]) == [r[0], r[1]]
    assert [o["ref"] for o in json.loads(row["old_value"])] == [r[3], r[4]]


def test_upgrade_puts_open_local_items_in_queue_once(tmp_path):
    path = str(tmp_path / "old.sqlite")
    c = sqlite3.connect(path)
    c.executescript("""
        CREATE TABLE part_template (part_type TEXT PRIMARY KEY, template_name TEXT NOT NULL);
        INSERT INTO part_template VALUES ('TAG', 'tag_plate');
        CREATE TABLE source_item (ref TEXT PRIMARY KEY, order_no TEXT NOT NULL, position TEXT NOT NULL,
            part_type TEXT NOT NULL, item_values TEXT NOT NULL DEFAULT '{}', open INTEGER NOT NULL DEFAULT 1,
            created_at REAL NOT NULL, created_by TEXT, updated_at REAL NOT NULL, UNIQUE (order_no, position));
        INSERT INTO source_item VALUES ('A/10', 'A', '10', 'TAG', '{}', 1, 0, 'x', 0);
        INSERT INTO source_item VALUES ('A/20', 'A', '20', 'TAG', '{}', 1, 0, 'x', 0);
        INSERT INTO source_item VALUES ('B/10', 'B', '10', 'BLENDE', '{}', 1, 0, 'x', 0);
        INSERT INTO source_item VALUES ('C/10', 'C', '10', 'TAG', '{}', 0, 0, 'x', 0);
    """)
    c.commit()
    c.close()
    db = Database(path)
    with db.connect() as conn:
        q = {r["ref"]: r["template_name"] for r in conn.execute("SELECT * FROM queue_item")}
        plans = {r["order_no"]: r["template_name"] for r in conn.execute("SELECT * FROM order_plan")}
        log = [dict(r) for r in conn.execute("SELECT * FROM change_log WHERE area = 'queue'")]
        conn.execute("DELETE FROM queue_item WHERE ref = 'A/20'")  # someone takes one out
    assert q == {"A/10": None, "A/20": None, "B/10": None}  # closed C/10 stays out
    assert plans == {"A": "tag_plate", "B": None}
    assert len(log) == 2 and {r["username"] for r in log} == {"system"}
    Database(path)  # next start: not again
    with db.connect() as conn:
        assert sorted(r[0] for r in conn.execute("SELECT ref FROM queue_item")) == ["A/10", "B/10"]
        assert conn.execute("SELECT COUNT(*) FROM change_log WHERE area = 'queue'").fetchone()[0] == 2


def test_move_to_another_template_refused_while_the_position_is_marking(env):
    c = login(env["c"])
    make_template(c)
    make_mat_template(c)
    r = order(c, "B1", 2, extra={"material": "1.4571"})
    job = c.post("/api/jobs/from-source", json={"ref": r[0]}).json()
    env["driver"].mark_seconds = 2
    assert c.post("/api/jobs/%d/load" % job["id"]).status_code == 200
    assert c.post("/api/jobs/%d/mark" % job["id"], json={}).status_code == 200
    try:
        resp = c.post("/api/plan/move", json={"refs": [r[0]], "template_name": "mat_plate", "run_index": 0,
                                               "scope": "once"})
        assert resp.status_code == 409 and "being marked right now" in resp.json()["error"]
        assert c.get("/api/jobs/%d" % job["id"]).json()["status"] != "Cancelled"
        # Within its own group it may still move (nothing about the position changes).
        resp = c.post("/api/plan/move", json={"refs": [r[0]], "template_name": "tag_plate", "after_ref": r[1]})
        assert resp.status_code == 200, resp.text
    finally:
        env["ctl"].stop()
