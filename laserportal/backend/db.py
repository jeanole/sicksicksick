"""Portal database: one SQLite file (spec section 9).

The four portal tables of section 7 (template, template_field, job, mark_log) plus users,
sessions, the part/template pairs, the queue plan and the change log. mark_log and change_log
are append-only, enforced by triggers.
"""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import time
from typing import Iterator

from ..common import fill as fill_rules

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

-- A name with its type, shared by all templates: a field whose source_column is "@<name>" is filled
-- from the position's value <name>, with default_value and units from here (common/fill.py).
-- source_column: the name (0.8.25 let a variable read another column; no longer used).
CREATE TABLE IF NOT EXISTS variable_def (
    name          TEXT PRIMARY KEY COLLATE NOCASE,
    source_column TEXT NOT NULL,
    default_value TEXT,
    units         TEXT,
    note          TEXT,
    updated_at    REAL NOT NULL,
    updated_by    TEXT
);

-- Which templates a part type can use: one part several templates, one template several parts.
CREATE TABLE IF NOT EXISTS part_template (
    part_type     TEXT NOT NULL,
    template_name TEXT NOT NULL,
    PRIMARY KEY (part_type, template_name)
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

-- Planning per order (Warteschlange): laser date and the order's template (by name; the active
-- version is used when a job is made). Works for local and company-database orders alike.
CREATE TABLE IF NOT EXISTS order_plan (
    order_no      TEXT PRIMARY KEY,
    laser_date    TEXT,
    template_name TEXT,
    part_type     TEXT,
    created_at    REAL NOT NULL,
    created_by    TEXT,
    updated_at    REAL NOT NULL
);

-- One row per position in the queue, keyed by the source ref. template_name NULL = the order's
-- template; once_template_name = "only for this marking"; hand_rank NULL = by laser date.
CREATE TABLE IF NOT EXISTS queue_item (
    ref                TEXT PRIMARY KEY,
    order_no           TEXT NOT NULL,
    template_name      TEXT,
    once_template_name TEXT,
    hand_rank          REAL,
    added_at           REAL NOT NULL,
    added_by           TEXT
);
CREATE INDEX IF NOT EXISTS queue_item_order ON queue_item(order_no);

-- Every change made in the portal (orders, queue, templates, users, settings). Append-only.
CREATE TABLE IF NOT EXISTS change_log (
    id          INTEGER PRIMARY KEY,
    ts          REAL NOT NULL,
    username    TEXT NOT NULL,
    area        TEXT NOT NULL,
    subject     TEXT NOT NULL DEFAULT '',
    field       TEXT,
    old_value   TEXT,
    new_value   TEXT,
    note        TEXT,
    app_version TEXT
);
CREATE INDEX IF NOT EXISTS change_log_ts ON change_log(ts);
CREATE INDEX IF NOT EXISTS change_log_subject ON change_log(subject);

-- What the camera at the station has learnt: "calibration" (pixel -> field mm), "target:<template>"
-- (where the red-light frame sits on a part of that template). JSON values.
CREATE TABLE IF NOT EXISTS camera_data (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at REAL NOT NULL,
    updated_by TEXT
);

-- Every detection of a part by the camera, good or not (camera_library.py): DATA the numbers, PICTURE its file.
CREATE TABLE IF NOT EXISTS detection (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    at       REAL NOT NULL,
    part     TEXT,
    template TEXT,
    action   TEXT NOT NULL,
    outcome  TEXT NOT NULL,
    message  TEXT,
    who      TEXT,
    data     TEXT NOT NULL,
    picture  TEXT
);
CREATE INDEX IF NOT EXISTS detection_part ON detection(part, id);
CREATE INDEX IF NOT EXISTS detection_template ON detection(template, id);

CREATE TRIGGER IF NOT EXISTS mark_log_no_update BEFORE UPDATE ON mark_log
BEGIN SELECT RAISE(ABORT, 'mark_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS mark_log_no_delete BEFORE DELETE ON mark_log
BEGIN SELECT RAISE(ABORT, 'mark_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS change_log_no_update BEFORE UPDATE ON change_log
BEGIN SELECT RAISE(ABORT, 'change_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS change_log_no_delete BEFORE DELETE ON change_log
BEGIN SELECT RAISE(ABORT, 'change_log is append-only'); END;
"""

PART_TEMPLATE_PAIRS = """
CREATE TABLE part_template (
    part_type     TEXT NOT NULL,
    template_name TEXT NOT NULL,
    PRIMARY KEY (part_type, template_name)
)"""


# Columns added after the first release; created on start-up when missing.
MIGRATIONS = {
    "template": [("plate_width_mm", "REAL"), ("plate_height_mm", "REAL"), ("gap_mm", "REAL"),
                 ("max_cols", "INTEGER"), ("max_rows", "INTEGER"),
                 # Alignment saved for the template (jig): shift mm, rotation degrees about a centre.
                 ("align_dx_mm", "REAL"), ("align_dy_mm", "REAL"), ("align_angle_deg", "REAL"),
                 ("align_cx_mm", "REAL"), ("align_cy_mm", "REAL"),
                 # 0 = uploaded while the laser was not connected: fields still to be read.
                 ("fields_read", "INTEGER NOT NULL DEFAULT 1"),
                 # JSON from the agent when it read the .ezd: every object's size and pen, the names it
                 # gave unnamed text objects. For the layout warnings and the preview; NULL = not known.
                 ("inspection", "TEXT"),
                 # JSON: per pen, the range each setting may be set to for a run at the station,
                 # {"1": {"power": [60, 90]}}. NULL = nothing adjustable.
                 ("pen_limits", "TEXT"),
                 # JSON: the field settings of a template package imported while the laser was not
                 # connected, applied once the fields are read from the .ezd. NULL = none waiting.
                 ("package_fields", "TEXT"),
                 # Why the laser DLL could not read the .ezd (damaged, newer EzCad): the background
                 # reading then leaves it alone instead of trying it every 30 s. NULL = no error.
                 ("read_error", "TEXT"),
                 # Saved to be activated while its fields were not read yet (laser not connected):
                 # who asked. It is activated as soon as they are read, if nothing else stops it.
                 ("activate_when_read", "TEXT")],
    "job": [("batch_id", "INTEGER REFERENCES batch(id)"), ("slot", "INTEGER")],
    # Per field: the value when the position has none; its units ("bar, barg, psi": the first is
    # the default, the position may choose another in the column <value>_einheit), appended with a
    # space; a fixed width in mm a longer text is squeezed to. NULL = none.
    "template_field": [("default_value", "TEXT"), ("units", "TEXT"), ("fit_width", "REAL")],
    # Order status: review, hold, ready, progress, done. NULL = ready (orders from before it existed).
    "order_plan": [("status", "TEXT")],
    # Only this named object of the layout was marked (Station: one object); NULL = the whole layout.
    # Such an attempt does not make the plate marked.
    "mark_log": [("entity", "TEXT")],
}


class Database:
    def __init__(self, path: str):
        self.path = path
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            had_queue = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'queue_item'"
                                     ).fetchone() is not None
            conn.executescript(SCHEMA)
            for table, cols in MIGRATIONS.items():
                have = {r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)}
                for name, decl in cols:
                    if name not in have:
                        conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, name, decl))
            if not conn.in_transaction:  # the table copy below is one step
                conn.execute("BEGIN")
            self._migrate_part_template(conn)
            if conn.execute("PRAGMA user_version").fetchone()[0] < 1:
                self._migrate_variables(conn)
                self._migrate_units(conn)
                conn.execute("PRAGMA user_version = 1")
            if not had_queue:
                self._seed_queue(conn)

    @staticmethod
    def _migrate_part_template(conn) -> None:
        """Before: one template per part type (part_type PRIMARY KEY). Now: pairs."""
        pk = [r[1] for r in sorted(conn.execute("PRAGMA table_info(part_template)"), key=lambda r: r[5]) if r[5]]
        if pk != ["part_type"]:
            return
        from .changelog import log_change

        conn.execute("ALTER TABLE part_template RENAME TO part_template_old")
        conn.execute(PART_TEMPLATE_PAIRS)
        conn.execute("INSERT OR IGNORE INTO part_template (part_type, template_name) "
                     "SELECT part_type, template_name FROM part_template_old")
        conn.execute("DROP TABLE part_template_old")
        pairs = [{"part_type": r[0], "template_name": r[1]}
                 for r in conn.execute("SELECT part_type, template_name FROM part_template ORDER BY part_type")]
        log_change(conn, "system", "template", "part_template", "migrate", None, pairs,
                   note="one template per part type -> part/template pairs")

    @staticmethod
    def _migrate_variables(conn) -> None:
        """0.8.25 let a variable read a column of another name; since then it reads its own. A field
        linked to such a variable gets that column, the default value and the units itself, so it goes
        on marking what it did."""
        from .changelog import log_change

        for v in conn.execute("SELECT * FROM variable_def WHERE source_column <> name COLLATE NOCASE").fetchall():
            n = conn.execute("UPDATE template_field SET source_column = ?, default_value = ?, units = ?"
                             " WHERE LOWER(TRIM(source_column)) = ?",
                             (v["source_column"], v["default_value"], v["units"], "@" + v["name"].lower())).rowcount
            conn.execute("UPDATE variable_def SET source_column = name WHERE name = ?", (v["name"],))
            if n:
                Database._move_values(conn, v["name"], v["source_column"])
                log_change(conn, "system", "variable", v["name"], "source_column", v["source_column"], v["name"],
                           note="upgrade: the %d fields linked to it read %s themselves now" % (n, v["source_column"]))

    @staticmethod
    def _move_values(conn, name: str, column: str) -> None:
        """Values and units entered since 0.8.26 under a variable's name go to the column its fields
        read now. Where that has another value already, the one marked up to now counts; the other is
        kept in the change log."""
        from .changelog import log_change

        pairs = {name.lower(): column, name.lower() + "_einheit": column + "_einheit"}
        for r in conn.execute("SELECT ref, item_values FROM source_item").fetchall():
            try:
                values = json.loads(r["item_values"])
            except ValueError:
                continue
            for k in [k for k in values if k.lower() in pairs and str(values[k] or "").strip()]:
                to = pairs[k.lower()]
                if k == to or values.get(to) == values[k]:
                    continue
                log_change(conn, "system", "order", r["ref"], to, values.get(to), values[k],
                           note="upgrade: entered for the variable %s" % name)
                values[to] = values[k]
                conn.execute("UPDATE source_item SET item_values = ? WHERE ref = ?",
                             (json.dumps(values, ensure_ascii=False), r["ref"]))

    @staticmethod
    def _migrate_units(conn) -> None:
        """Up to 0.8.28 a position kept a value's unit under the text object's name; it now belongs to
        the value (Portal.unit_columns). Copied, not moved, and only where it says the same for every
        field that reads the value: else it is still read under the object's name."""
        reads: dict = {}    # unit column of a value -> {old column: the field's units}
        owner: dict = {}    # old column -> the values its objects read
        for f in conn.execute("SELECT object_name, source_column, units FROM template_field WHERE units <> ''"):
            used = [n for n in fill_rules.names_used(f["source_column"])
                    if n not in fill_rules.date_names(f["source_column"])]
            units = tuple(u.strip() for u in f["units"].split(",") if u.strip())
            if len(used) == 1 and units and not fill_rules.var_ref(used[0]):
                old = f["object_name"] + "_einheit"
                reads.setdefault(used[0] + "_einheit", {}).setdefault(old, set()).add(units)
                owner.setdefault(old, set()).add(used[0] + "_einheit")
        for r in conn.execute("SELECT ref, item_values FROM source_item WHERE item_values LIKE '%\\_einheit\"%' ESCAPE '\\'"
                              ).fetchall():
            try:
                values = json.loads(r["item_values"])
            except ValueError:
                continue
            said = lambda c: str(values.get(c) or "").strip()  # noqa: E731
            more, gone = {}, set()
            for name, olds in reads.items():
                if len(set().union(*olds.values())) != 1 or any(len(owner[o]) > 1 for o in olds):
                    continue   # other units for another field, or one object name with two values
                default = next(iter(next(iter(olds.values()))))[0]
                units = {said(o) or default for o in olds}
                # The column may hold the unit of another value, whose object has this value's name.
                foreign = name in owner and owner[name] != {name}
                if len(units) == 1 and any(said(o) for o in olds) and (foreign or not said(name)):
                    more[name] = units.pop()
                elif foreign and said(name):
                    gone.add(name)
            # ... then it is moved out of the way, if its own place is known.
            gone = {n for n in gone if all(o in more or said(o) for o in owner[n])}
            if more or gone:
                values = {k: v for k, v in values.items() if k not in gone}
                conn.execute("UPDATE source_item SET item_values = ? WHERE ref = ?",
                             (json.dumps(dict(values, **more), ensure_ascii=False), r["ref"]))

    @staticmethod
    def _seed_queue(conn) -> None:
        """First start with the queue tables: the open local items go into the queue, once.

        Template from the part type if it has exactly one, else none ("Ohne Vorlage").
        """
        from .changelog import log_change

        rows = conn.execute("SELECT ref, order_no, part_type FROM source_item WHERE open = 1 "
                            "ORDER BY order_no, CAST(position AS INTEGER), position").fetchall()
        if not rows:
            return
        only = {}
        for r in conn.execute("SELECT part_type, MIN(template_name), COUNT(*) FROM part_template GROUP BY part_type"):
            if r[2] == 1:
                only[r[0]] = r[1]
        orders: dict = {}
        for r in rows:
            orders.setdefault(r["order_no"], []).append(r)
        now = time.time()
        for order_no, items in orders.items():
            names = {only.get(r["part_type"]) for r in items}
            parts = {r["part_type"] for r in items}
            order_tpl = names.pop() if len(names) == 1 else None
            if not conn.execute("SELECT 1 FROM order_plan WHERE order_no = ?", (order_no,)).fetchone():
                conn.execute("INSERT INTO order_plan (order_no, laser_date, template_name, part_type, created_at,"
                             " created_by, updated_at) VALUES (?, NULL, ?, ?, ?, 'system', ?)",
                             (order_no, order_tpl, parts.pop() if len(parts) == 1 else None, now, now))
            for r in items:
                tpl = only.get(r["part_type"])
                conn.execute("INSERT OR IGNORE INTO queue_item (ref, order_no, template_name, once_template_name,"
                             " hand_rank, added_at, added_by) VALUES (?, ?, ?, NULL, NULL, ?, 'system')",
                             (r["ref"], order_no, None if tpl == order_tpl else tpl, now))
            log_change(conn, "system", "queue", order_no, "add", None, [r["ref"] for r in items],
                       note="upgrade: open order put into the queue (template: %s)" % (order_tpl or "none"))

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
