"""Change log table: append-only, the part/template migration, querying."""

import sqlite3

import pytest

from laserportal.backend.changelog import changes_csv, log_change, query_changes
from laserportal.backend.db import Database


def test_change_log_rejects_update_and_delete(tmp_path):
    db = Database(str(tmp_path / "p.sqlite"))
    with db.connect() as conn:
        log_change(conn, "anna", "order", "V26-1/10", "values", {"tag": "A"}, {"tag": "B"}, note="n")
        log_change(conn, "anna", "order", "V26-1", "laser_date", None, "2026-12-01")
    with pytest.raises(sqlite3.IntegrityError):
        with db.connect() as conn:
            conn.execute("UPDATE change_log SET username = 'x'")
    with pytest.raises(sqlite3.IntegrityError):
        with db.connect() as conn:
            conn.execute("DELETE FROM change_log")
    with db.connect() as conn:
        rows = query_changes(conn)
    assert len(rows) == 2 and rows[0]["field"] == "laser_date"  # newest first
    assert rows[0]["old_value"] is None and rows[0]["new_value"] == "2026-12-01"
    assert rows[1]["old_value"] == '{"tag": "A"}' and rows[1]["username"] == "anna" and rows[1]["note"] == "n"
    with db.connect() as conn:
        assert conn.execute("SELECT app_version FROM change_log").fetchone()[0]


def test_part_template_migrates_to_pairs(tmp_path):
    path = str(tmp_path / "old.sqlite")
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE part_template (part_type TEXT PRIMARY KEY, template_name TEXT NOT NULL)")
    c.executemany("INSERT INTO part_template VALUES (?, ?)", [("TAG", "tag_plate"), ("BLENDE", "blende")])
    c.commit()
    c.close()
    db = Database(path)
    with db.connect() as conn:
        pairs = [tuple(r) for r in conn.execute("SELECT part_type, template_name FROM part_template ORDER BY 1")]
        pk = sorted(r[1] for r in conn.execute("PRAGMA table_info(part_template)") if r[5])
        rows = query_changes(conn)
        # a part may now have several templates
        conn.execute("INSERT INTO part_template VALUES ('TAG', 'other')")
    assert pairs == [("BLENDE", "blende"), ("TAG", "tag_plate")]
    assert pk == ["part_type", "template_name"]
    assert len(rows) == 1 and rows[0]["username"] == "system" and rows[0]["area"] == "template"
    assert "tag_plate" in rows[0]["new_value"] and "blende" in rows[0]["new_value"]
    Database(path)  # second start: nothing more to migrate
    with db.connect() as conn:
        assert len(query_changes(conn)) == 1
        assert conn.execute("SELECT COUNT(*) FROM part_template").fetchone()[0] == 3


def test_query_changes_filters_by_user_date_subject_prefix(tmp_path):
    db = Database(str(tmp_path / "p.sqlite"))
    rows = [(100.0, "anna", "V26-1/10"), (200.0, "bert", "V26-1"), (300.0, "anna", "V27-1/10"),
            (400.0, "anna", "V26-1/20")]
    with db.connect() as conn:
        for ts, user, subject in rows:
            conn.execute("INSERT INTO change_log (ts, username, area, subject, field) VALUES (?, ?, 'order', ?, 'x')",
                         (ts, user, subject))
        q = lambda **kw: [(r["ts"], r["subject"]) for r in query_changes(conn, **kw)]  # noqa: E731
        assert q(user="anna") == [(400.0, "V26-1/20"), (300.0, "V27-1/10"), (100.0, "V26-1/10")]
        assert q(date_from=200, date_to=300) == [(300.0, "V27-1/10"), (200.0, "V26-1")]
        assert q(subject="V26-1") == [(400.0, "V26-1/20"), (200.0, "V26-1"), (100.0, "V26-1/10")]
        assert q(subject="V26-1/", user="anna", date_to=399) == [(100.0, "V26-1/10")]
        assert q(limit=1) == [(400.0, "V26-1/20")]
        out = changes_csv(query_changes(conn, subject="V27"))
    lines = out.strip().splitlines()
    assert lines[0].startswith("ts;username;area;subject;field") and len(lines) == 2 and "V27-1/10" in lines[1]


def test_csv_cells_that_excel_would_run_as_formulas_are_text():
    from laserportal.backend.changelog import csv_cell
    from laserportal.backend.service import Portal

    assert csv_cell("=DN{dn} PN{pn}") == "'=DN{dn} PN{pn}"
    assert [csv_cell(v) for v in ("+1", "-x", "@SUM(A1)", "\tx", "FT-1", "", None, -5, 3.5)] == \
        ["'+1", "'-x", "'@SUM(A1)", "'\tx", "FT-1", "", "", -5, 3.5]
    out = changes_csv([{"ts": 0, "username": "anna", "area": "template", "subject": "plate", "field": "source_column",
                        "old_value": None, "new_value": '=HYPERLINK("http://x","y")', "note": None, "id": 1}])
    import csv
    import io

    row = list(csv.reader(io.StringIO(out), delimiter=";"))[1]
    assert row[6] == '\'=HYPERLINK("http://x","y")'
    hist = Portal.history_csv([{"started_at": 0, "finished_at": None, "order_no": "=1+1", "values_marked": {"T": "x"}}])
    assert ";'=1+1;" in hist.splitlines()[1]
