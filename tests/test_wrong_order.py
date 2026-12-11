"""The new-order form must not overwrite positions that are already there without a question."""

from test_local_and_batches import env, login, make_template  # noqa: F401 - env is a fixture


def values(c):
    return {it["ref"]: (it["part_type"], it["values"]) for it in c.get("/api/source/items").json()}


def test_order_form_refuses_positions_that_exist_unless_replace(env):  # noqa: F811
    c = login(env["c"])
    make_template(c)
    first = {"order_no": "S1", "part_type": "TAG", "template_name": "tag_plate",
             "positions": [{"position": "001", "values": {"tag": "A", "dn": "50", "pn": "16"}}]}
    assert c.post("/api/source/orders", json=first).status_code == 200
    before = values(c)

    # The same order number typed again: its position 001 is there, and a new 002 comes with it.
    again = dict(first, part_type="", positions=[{"position": "001", "values": {"tag": "Z"}},
                                                 {"position": "002", "values": {"tag": "B", "dn": "50", "pn": "16"}}])
    r = c.post("/api/source/orders", json=again)
    assert r.status_code == 409 and r.json() == {"error": "positions_exist", "refs": ["S1/001"]}
    assert values(c) == before  # nothing written, not even the new position

    # Positions that are all new are added as before.
    more = dict(first, positions=[{"position": "002", "values": {"tag": "B", "dn": "50", "pn": "16"}}])
    assert c.post("/api/source/orders", json=more).status_code == 200
    assert values(c)["S1/001"] == before["S1/001"]

    # Asked and confirmed: replaced.
    assert c.post("/api/source/orders", json=dict(first, replace=True, positions=[
        {"position": "001", "values": {"tag": "Z", "dn": "50", "pn": "16"}}])).status_code == 200
    assert values(c)["S1/001"][1]["tag"] == "Z"
