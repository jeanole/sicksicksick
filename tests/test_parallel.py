"""Several people on one laser: no lost edits, no silent take-over of a loaded job, changes seen."""

from fastapi.testclient import TestClient

from laserportal.backend.app import create_app
from laserportal.backend.auth import Auth
from tests.test_local_and_batches import env, login, make_template  # noqa: F401


def second_client(env, user="op", pw="operator-pass"):
    """Another browser on the same portal (and the same laser)."""
    return login(TestClient(create_app(env["portal"], Auth(env["db"], 12), ["testclient"])), user, pw)


def new_order(c, no="P1"):
    body = {"order_no": no, "part_type": "TAG", "template_name": "tag_plate", "status": "ready", "positions": [
        {"position": "10", "values": {"tag": "A", "dn": "50", "pn": "16"}},
        {"position": "20", "values": {"tag": "B", "dn": "50", "pn": "16"}}]}
    assert c.post("/api/source/orders", json=body).status_code == 200


def values(c, ref):
    return next(i for i in c.get("/api/source/items").json() if i["ref"] == ref)["values"]


def test_two_people_edit_different_values_of_one_position(env):
    a = login(env["c"])
    b = second_client(env)
    make_template(a)
    new_order(a)
    # both opened the page with tag A, dn 50; a changes tag, then b (page not reloaded) changes dn
    assert a.patch("/api/source/items/values", json={"ref": "P1/10", "values": {"tag": "A-NEW"}}).status_code == 200
    assert b.patch("/api/source/items/values", json={"ref": "P1/10", "values": {"dn": "80"}}).status_code == 200
    assert values(a, "P1/10") == {"tag": "A-NEW", "dn": "80", "pn": "16"}
    # the part alone, without touching any value
    assert b.patch("/api/source/items/values", json={"ref": "P1/10", "part_type": "Flansch"}).status_code == 200
    it = next(i for i in a.get("/api/source/items").json() if i["ref"] == "P1/10")
    assert it["part_type"] == "Flansch" and it["values"]["tag"] == "A-NEW"
    users = [r["username"] for r in a.get("/api/changes?subject=P1/10").json() if r["field"] in ("values", "part_type")]
    assert sorted(users) == ["admin", "op", "op"]


def test_loading_over_another_persons_job_asks_first(env):
    a = login(env["c"])
    b = second_client(env)
    make_template(a)
    new_order(a)
    j1 = a.post("/api/jobs/from-source", json={"ref": "P1/10"}).json()["id"]
    j2 = b.post("/api/jobs/from-source", json={"ref": "P1/20"}).json()["id"]
    assert a.post("/api/jobs/%d/load" % j1).status_code == 200
    st = b.get("/api/station").json()
    assert st["loaded_by"]["username"] == "admin" and st["loaded_by"]["job_id"] == str(j1)
    r = b.post("/api/jobs/%d/load" % j2)
    assert r.status_code == 409 and r.json()["error"] == "loaded_by_other" and r.json()["by"] == "admin"
    assert b.get("/api/station").json()["agent"]["job"]["job_id"] == str(j1)  # a's job is still loaded
    # also while a has the red light on
    assert a.post("/api/preview/start").status_code == 200
    assert b.post("/api/jobs/%d/load" % j2).status_code == 409
    # b decides to take over
    r = b.post("/api/jobs/%d/load?force=true" % j2)
    assert r.status_code == 200, r.text
    st = b.get("/api/station").json()
    assert st["agent"]["job"]["job_id"] == str(j2) and st["loaded_by"]["username"] == "op"
    # a's page still offers Markieren for j1: refused, nothing fires
    assert a.post("/api/jobs/%d/mark" % j1, json={}).status_code == 409
    # the same person reloading their own choice is not asked
    assert b.post("/api/jobs/%d/load" % j2).status_code == 200


def test_changes_raise_the_revision_others_watch(env):
    a = login(env["c"])
    b = second_client(env)
    make_template(a)
    r0 = b.get("/api/rev").json()["rev"]
    new_order(a)
    r1 = b.get("/api/rev").json()["rev"]
    assert r1 > r0
    a.put("/api/orders/P1/plan", json={"status": "hold"})
    assert b.get("/api/rev").json()["rev"] > r1
