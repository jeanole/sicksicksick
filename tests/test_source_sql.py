import sqlite3
import types

import pytest

from laserportal.backend.source import SourceUnavailable, SqlSource, make_source

QUERIES = {
    "search": "SELECT a.auftrag AS order_no, a.pos AS position, a.auftrag || '/' || a.pos AS ref, "
              "a.typ AS part_type, a.serial, a.tag FROM auftrag a "
              "WHERE a.erledigt = 0 AND (a.auftrag LIKE :text OR a.tag LIKE :text) ORDER BY a.auftrag, a.pos LIMIT :limit",
    "get": "SELECT auftrag AS order_no, pos AS position, auftrag || '/' || pos AS ref, typ AS part_type, serial, tag "
           "FROM auftrag WHERE auftrag || '/' || pos = :ref",
    "order": "SELECT auftrag AS order_no, pos AS position, auftrag || '/' || pos AS ref, typ AS part_type, serial, tag "
             "FROM auftrag WHERE auftrag = :order_no ORDER BY pos",
}


@pytest.fixture
def db(tmp_path):
    path = str(tmp_path / "erp.sqlite")
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE auftrag (auftrag TEXT, pos TEXT, typ TEXT, serial TEXT, tag TEXT, erledigt INTEGER)")
    c.executemany("INSERT INTO auftrag VALUES (?,?,?,?,?,?)", [
        ("V26-7", "10", "BLENDE", "S1", "FE-1", 0),
        ("V26-7", "20", "BLENDE", "S2", None, 0),
        ("V26-8", "10", "STUTZEN", "S3", "FE-3", 1),
    ])
    c.commit()
    c.close()
    return path


def test_sql_source_with_sqlite3_driver(db):
    src = make_source("sql:" + db, "", "sqlite3", QUERIES)
    hits = src.search("V26")
    assert [h.ref for h in hits] == ["V26-7/10", "V26-7/20"]  # erledigt rows are not open
    assert hits[1].values["tag"] == ""  # NULL becomes empty
    assert src.search("FE-1")[0].values["serial"] == "S1"
    assert src.get("V26-8/10").part_type == "STUTZEN"
    assert src.get("nope") is None
    assert [r.position for r in src.order_records("V26-7")] == ["10", "20"]
    assert src.name == "sql:sqlite3"


def test_missing_columns_and_bad_dsn_are_unavailable(db, tmp_path):
    bad = dict(QUERIES, get="SELECT auftrag FROM auftrag WHERE auftrag = :ref")
    with pytest.raises(SourceUnavailable, match="must return"):
        SqlSource("sqlite3", db, bad).get("x")
    with pytest.raises(SourceUnavailable):
        SqlSource("sqlite3", str(tmp_path / "missing" / "x.sqlite"), QUERIES).search("")


def test_queries_are_required():
    with pytest.raises(ValueError, match="get"):
        SqlSource("sqlite3", ":memory:", {"search": "x", "order": "y"})


@pytest.mark.parametrize("style,sql,args", [
    ("qmark", "a = ? AND b = ? AND c = ?", ("A", "B", "A")),
    ("format", "a = %s AND b = %s AND c = %s", ("A", "B", "A")),
    ("numeric", "a = :1 AND b = :2 AND c = :3", ("A", "B", "A")),
    ("named", "a = :x AND b = :y AND c = :x", {"x": "A", "y": "B"}),
    ("pyformat", "a = %(x)s AND b = %(y)s AND c = %(x)s", {"x": "A", "y": "B"}),
])
def test_placeholder_conversion(monkeypatch, style, sql, args):
    fake = types.ModuleType("fakedb")
    fake.paramstyle = style
    monkeypatch.setitem(__import__("sys").modules, "fakedb", fake)
    src = SqlSource("fakedb", "", {"search": "-", "get": "-", "order": "-"})
    assert src._convert("a = :x AND b = :y AND c = :x", {"x": "A", "y": "B"}) == (sql, args)
    # PostgreSQL casts stay untouched
    assert src._convert("a::text = :x", {"x": 1})[0].startswith("a::text = ")
