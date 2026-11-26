"""Portal database: one SQLite file (spec section 9).

The four portal tables of section 7 (template, template_field, job, mark_log) plus users,
sessions and the part-type assignment. mark_log is append-only, enforced by triggers.
"""

from __future__ import annotations

import contextlib
import os
import sqlite3
from typing import Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('viewer', 'operator', 'admin')),
    language      TEXT NOT NULL DEFAULT 'de' CHECK (language IN ('de', 'en')),
    active        INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id),
    created_at REAL NOT NULL,
    last_seen  REAL NOT NULL
);

-- One row per .ezd layout version; the hash detects files changed outside the portal.
CREATE TABLE IF NOT EXISTS template (
    id         INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    ezd_file   TEXT NOT NULL,
    file_hash  TEXT NOT NULL,
    version    INTEGER NOT NULL,
    active     INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    created_by TEXT,
    UNIQUE (name, version)
);

-- Maps each named text object to a source value.
CREATE TABLE IF NOT EXISTS template_field (
    id            INTEGER PRIMARY KEY,
    template_id   INTEGER NOT NULL REFERENCES template(id),
    object_name   TEXT NOT NULL,
    source_column TEXT,
    max_length    INTEGER,
    required      INTEGER NOT NULL DEFAULT 1,
    example       TEXT,
    kind          TEXT NOT NULL DEFAULT 'text' CHECK (kind IN ('text', 'datamatrix', 'qr')),
    charset       TEXT,
    -- 1 = SIC Laser PC fills it itself (serial, date, time); NULL = not yet confirmed.
    variable      INTEGER,
    UNIQUE (template_id, object_name)
);

CREATE TABLE IF NOT EXISTS part_template (
    part_type     TEXT PRIMARY KEY,
    template_name TEXT NOT NULL
);

-- One planned mark.
CREATE TABLE IF NOT EXISTS job (
    id           INTEGER PRIMARY KEY,
    source_ref   TEXT,
    order_no     TEXT,
    position     TEXT,
    part_type    TEXT,
    template_id  INTEGER NOT NULL REFERENCES template(id),
    field_values TEXT NOT NULL,
    status       TEXT NOT NULL CHECK (status IN ('Open', 'Marked', 'Failed', 'Unknown', 'Cancelled')),
    manual       INTEGER NOT NULL DEFAULT 0,
    created_by   TEXT,
    created_at   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS job_source ON job(source_ref);

-- Permanent record of every attempt: a 'started' entry before the laser fires and a
-- 'result' entry when it ends. Rows are never updated or deleted.
CREATE TABLE IF NOT EXISTS mark_log (
    id               INTEGER PRIMARY KEY,
    job_id           INTEGER NOT NULL REFERENCES job(id),
    attempt_id       TEXT NOT NULL,
    entry            TEXT NOT NULL CHECK (entry IN ('started', 'result')),
    timestamp        REAL NOT NULL,
    operator         TEXT NOT NULL,
    template_id      INTEGER NOT NULL,
    template_version INTEGER NOT NULL,
    values_marked    TEXT NOT NULL,
    result           TEXT CHECK (result IN ('marked', 'failed', 'stopped')),
    duration_ms      INTEGER,
    remark_reason    TEXT,
    agent_error_code INTEGER,
    agent_error      TEXT,
    manual           INTEGER NOT NULL DEFAULT 0,
    app_version      TEXT NOT NULL,
    note             TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS mark_log_once ON mark_log(attempt_id, entry);
CREATE INDEX IF NOT EXISTS mark_log_job ON mark_log(job_id);

-- Several plates marked in one run (Queue: select entries + a template). Each plate is
-- still its own job (job.batch_id, job.slot) with its own mark_log entries.
CREATE TABLE IF NOT EXISTS batch (
    id          INTEGER PRIMARY KEY,
    group_id    INTEGER,
    template_id INTEGER NOT NULL REFERENCES template(id),
    cols        INTEGER NOT NULL,
    rows        INTEGER NOT NULL,
    pitch_x     REAL NOT NULL,
    pitch_y     REAL NOT NULL,
    created_by  TEXT,
    created_at  REAL NOT NULL
);

-- Local source of values to mark (source = "local"): stands in for the company database
-- until open question 1 is settled. values = JSON object column -> value; the template
-- mapping (template_field.source_column) refers to those keys.
CREATE TABLE IF NOT EXISTS source_item (
    ref        TEXT PRIMARY KEY,
    order_no   TEXT NOT NULL,
    position   TEXT NOT NULL,
    part_type  TEXT NOT NULL,
    item_values TEXT NOT NULL DEFAULT '{}',
    open       INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    created_by TEXT,
    updated_at REAL NOT NULL,
    UNIQUE (order_no, position)
);
CREATE INDEX IF NOT EXISTS source_item_order ON source_item(order_no, position);

CREATE TRIGGER IF NOT EXISTS mark_log_no_update BEFORE UPDATE ON mark_log
BEGIN SELECT RAISE(ABORT, 'mark_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS mark_log_no_delete BEFORE DELETE ON mark_log
BEGIN SELECT RAISE(ABORT, 'mark_log is append-only'); END;
"""


# Columns added after the first release; created on start-up when missing.
MIGRATIONS = {
    "template": [("plate_width_mm", "REAL"), ("plate_height_mm", "REAL"), ("gap_mm", "REAL"),
                 ("max_cols", "INTEGER"), ("max_rows", "INTEGER"),
                 # Alignment saved for the template (jig): shift mm, rotation degrees about a centre.
                 ("align_dx_mm", "REAL"), ("align_dy_mm", "REAL"), ("align_angle_deg", "REAL"),
                 ("align_cx_mm", "REAL"), ("align_cy_mm", "REAL"),
                 # 0 = uploaded while the laser was not connected: fields still to be read.
                 ("fields_read", "INTEGER NOT NULL DEFAULT 1")],
    "job": [("batch_id", "INTEGER REFERENCES batch(id)"), ("slot", "INTEGER")],
}


class Database:
    def __init__(self, path: str):
        self.path = path
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA)
            for table, cols in MIGRATIONS.items():
                have = {r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)}
                for name, decl in cols:
                    if name not in have:
                        conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, name, decl))

    @contextlib.contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def backup_to(self, target_path: str) -> None:
        """Consistent copy while the portal runs (SQLite online backup)."""
        src = sqlite3.connect(self.path)
        dst = sqlite3.connect(target_path)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
