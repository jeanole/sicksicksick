"""Link to the source of the values to mark (spec section 7).

Which company database this is remains open question 1 in section 2. The adapter
interface is fixed, so the source is exchanged by configuration only:
- "local"            LocalSource: orders kept in the portal's own database (default)
- "sql:<dsn>"        SqlSource: any database with a Python DB-API driver, read-only
- "sqlite:<path>"    SqliteSource: a read-only SQLite file (development)
- "none"             no source; manual entry only
External sources are read-only: the portal never writes back to them.
"""

from __future__ import annotations

import contextlib
import csv
import io
import json
import logging
import re
import sqlite3
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

log = logging.getLogger("laserportal.source")


class SourceUnavailable(Exception):
    pass


@dataclass
class SourceRecord:
    ref: str                      # stable key of the record, stored as job.source_ref
    order_no: str
    position: str
    part_type: str
    values: Dict[str, str] = field(default_factory=dict)  # column -> value


class SourceAdapter:
    name = "none"
    writable = False  # True only for the portal's own local source

    def columns(self) -> List[str]:
        """Value columns a template field can map to, as far as the adapter knows."""
        return []

    def on_marked(self, ref: str) -> None:
        """Called after a successful mark. External sources stay read-only."""

    def search(self, text: str = "", limit: int = 100) -> List[SourceRecord]:
        return []

    def get(self, ref: str) -> Optional[SourceRecord]:
        return None

    def order_records(self, order_no: str) -> List[SourceRecord]:
        return []


class SqliteSource(SourceAdapter):
    """Reads a table with columns ref, order_no, position, part_type, plus any value columns.

    Rows with a column `open` = 0 are left out of the queue, if that column exists.
    """

    name = "sqlite"

    def __init__(self, path: str, table: str = "marking_queue"):
        if not table.replace("_", "").isalnum():
            raise ValueError("invalid table name")
        self.path = path
        self.table = table

    def _query(self, sql: str, args=()) -> List[SourceRecord]:
        try:
            conn = sqlite3.connect("file:%s?mode=ro" % self.path, uri=True, timeout=5)
        except sqlite3.Error as e:
            raise SourceUnavailable(str(e))
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(sql, args).fetchall()
        except sqlite3.Error as e:
            raise SourceUnavailable(str(e))
        finally:
            conn.close()
        out = []
        for r in rows:
            d = {k: ("" if r[k] is None else str(r[k])) for k in r.keys()}
            out.append(SourceRecord(d.get("ref", ""), d.get("order_no", ""), d.get("position", ""),
                                    d.get("part_type", ""), d))
        return out

    def _open_filter(self) -> str:
        try:
            conn = sqlite3.connect("file:%s?mode=ro" % self.path, uri=True, timeout=5)
            try:
                cols = [r[1] for r in conn.execute("PRAGMA table_info(%s)" % self.table)]
            finally:
                conn.close()
        except sqlite3.Error as e:
            raise SourceUnavailable(str(e))
        return " AND open = 1" if "open" in cols else ""

    def search(self, text: str = "", limit: int = 100) -> List[SourceRecord]:
        like = "%" + text + "%"
        return self._query(
            "SELECT * FROM %s WHERE (order_no LIKE ? OR part_type LIKE ? OR ref LIKE ?)%s "
            "ORDER BY order_no, position LIMIT ?" % (self.table, self._open_filter()),
            (like, like, like, int(limit)),
        )

    def get(self, ref: str) -> Optional[SourceRecord]:
        rows = self._query("SELECT * FROM %s WHERE ref = ?" % self.table, (ref,))
        return rows[0] if rows else None

    def order_records(self, order_no: str) -> List[SourceRecord]:
        return self._query("SELECT * FROM %s WHERE order_no = ? ORDER BY position" % self.table, (order_no,))


class SqlSource(SourceAdapter):
    """Any database with a Python DB-API driver (pyodbc, oracledb, psycopg, sqlite3, ...).

    The three queries come from the configuration and use :name placeholders, which are
    converted to the driver's own parameter style. Each must return the columns
    ref, order_no, position, part_type; every other column becomes a value that a
    template field can map to (template_field.source_column).

        search: open records matching :text (wrapped in % for LIKE), at most :limit rows
        get:    the record with ref = :ref
        order:  all records of order :order_no, in marking order

    Connect with a database user that can only read: the portal never writes back.
    """

    name = "sql"
    REQUIRED = ("ref", "order_no", "position", "part_type")

    def __init__(self, driver: str, dsn: str, queries: Dict[str, str], connect_kwargs: Optional[Dict] = None):
        import importlib

        missing = [q for q in ("search", "get", "order") if not queries.get(q)]
        if missing:
            raise ValueError("source_queries needs %s" % ", ".join(missing))
        self.module = importlib.import_module(driver)
        self.dsn = dsn
        self.queries = queries
        self.connect_kwargs = dict(connect_kwargs or {})
        self.name = "sql:" + driver

    def _convert(self, sql: str, params: Dict) -> tuple:
        """':name' placeholders -> the driver's paramstyle."""
        style = getattr(self.module, "paramstyle", "qmark")
        names = []

        def repl(m):
            names.append(m.group(1))
            if style == "qmark":
                return "?"
            if style == "format":
                return "%s"
            if style == "pyformat":
                return "%%(%s)s" % m.group(1)
            if style == "numeric":
                return ":%d" % len(names)
            return ":" + m.group(1)  # named

        if style in ("format", "pyformat"):
            # These drivers read '%' as the start of a parameter: a literal one (LIKE 'X%') is '%%'.
            sql = sql.replace("%", "%%")
        # '::type' casts are left alone; do not write ':name' inside string literals.
        out = re.sub(r"(?<![:\w]):([A-Za-z_]\w*)", repl, sql)
        unknown = [n for n in names if n not in params]
        if unknown:
            raise SourceUnavailable("query uses :%s, which is not one of %s"
                                    % (unknown[0], ", ".join(":" + k for k in params)))
        if style in ("named", "pyformat"):
            return out, {n: params[n] for n in names}
        return out, tuple(params[n] for n in names)

    QUERY_TIMEOUT_S = 30

    def _limit_time(self, conn) -> None:
        """A company database that hangs must not hold the portal's request threads for ever: a query
        time limit where the driver has one (a connect timeout only limits the login)."""
        try:
            if self.module.__name__ == "pyodbc":
                conn.timeout = self.QUERY_TIMEOUT_S  # seconds, per statement
            elif hasattr(conn, "call_timeout"):  # oracledb / cx_Oracle: milliseconds
                conn.call_timeout = self.QUERY_TIMEOUT_S * 1000
        except Exception as e:  # noqa: BLE001 - best effort, driver specific
            log.debug("no query time limit: %s", e)

    def _query(self, key: str, params: Dict) -> List[SourceRecord]:
        sql, args = self._convert(self.queries[key], params)
        try:
            conn = self.module.connect(self.dsn, **self.connect_kwargs)
        except Exception as e:  # noqa: BLE001 - each driver has its own error classes
            raise SourceUnavailable("cannot connect: %s" % e)
        try:
            self._limit_time(conn)
            cur = conn.cursor()
            cur.execute(sql, args)
            cols = [d[0].lower() for d in cur.description]
            rows = cur.fetchall()
        except Exception as e:  # noqa: BLE001
            raise SourceUnavailable("query %r failed: %s" % (key, e))
        finally:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
        absent = [c for c in self.REQUIRED if c not in cols]
        if absent:
            raise SourceUnavailable("query %r must return the column(s) %s" % (key, ", ".join(absent)))
        out = []
        for r in rows:
            d = {c: ("" if v is None else str(v).strip()) for c, v in zip(cols, r)}
            out.append(SourceRecord(d["ref"], d["order_no"], d["position"], d["part_type"], d))
        return out

    def search(self, text: str = "", limit: int = 100) -> List[SourceRecord]:
        return self._query("search", {"text": "%" + text + "%", "limit": int(limit)})

    def get(self, ref: str) -> Optional[SourceRecord]:
        rows = self._query("get", {"ref": ref})
        return rows[0] if rows else None

    def order_records(self, order_no: str) -> List[SourceRecord]:
        return self._query("order", {"order_no": order_no})


class LocalSource(SourceAdapter):
    """Orders and positions kept in the portal's own database (table source_item).

    Stands in for the company database until open question 1 is settled; switching later is
    a configuration change (source = "sql:..."), nothing else in the portal depends on it.
    Items are entered on the Orders screen or imported from CSV. A marked item leaves the
    queue (close_on_mark); it can still be re-marked from its job.
    """

    name = "local"
    writable = True
    ALIASES = {"order_no": ("order_no", "order", "auftrag", "auftragsnr", "auftrag_nr"),
               "position": ("position", "pos", "posnr", "pos_nr"),
               "part_type": ("part_type", "parttype", "teiletyp", "typ"),
               # Written by export_csv: whether the position is still open (1) or set aside (0).
               "open": ("open", "offen")}

    def __init__(self, db, close_on_mark: bool = True):
        self.db = db
        self.close_on_mark = close_on_mark

    @staticmethod
    def make_ref(order_no: str, position: str) -> str:
        return "%s/%s" % (order_no, position)

    @staticmethod
    def _record(row) -> SourceRecord:
        values = json.loads(row["item_values"])
        values.update({"ref": row["ref"], "order_no": row["order_no"], "position": row["position"],
                       "part_type": row["part_type"]})
        return SourceRecord(row["ref"], row["order_no"], row["position"], row["part_type"], values)

    _ORDER = " ORDER BY order_no, CAST(position AS INTEGER), position"

    def search(self, text: str = "", limit: int = 100, include_closed: bool = False) -> List[SourceRecord]:
        like = "%" + text + "%"
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM source_item WHERE (order_no LIKE ? OR part_type LIKE ? OR ref LIKE ? "
                "OR item_values LIKE ?)" + ("" if include_closed else " AND open = 1") + self._ORDER + " LIMIT ?",
                (like, like, like, like, int(limit))).fetchall()
        return [self._record(r) for r in rows]

    @contextlib.contextmanager
    def _conn(self, conn=None):
        """CONN: the caller's connection (its transaction, committed by the caller); else a new one."""
        if conn is not None:
            yield conn
        else:
            with self.db.connect() as c:
                yield c

    def get(self, ref: str, conn=None) -> Optional[SourceRecord]:
        with self._conn(conn) as c:
            r = c.execute("SELECT * FROM source_item WHERE ref = ?", (ref,)).fetchone()
        return self._record(r) if r else None

    def get_many(self, refs: List[str], conn=None) -> Dict[str, tuple]:
        """ref -> (record, open) for the refs that exist."""
        refs = list(refs)
        out = {}
        with self._conn(conn) as c:
            for i in range(0, len(refs), 500):
                chunk = refs[i:i + 500]
                for r in c.execute("SELECT * FROM source_item WHERE ref IN (%s)" % ",".join("?" * len(chunk)), chunk):
                    out[r["ref"]] = (self._record(r), bool(r["open"]))
        return out

    def is_open(self, ref: str, conn=None) -> Optional[bool]:
        with self._conn(conn) as c:
            r = c.execute("SELECT open FROM source_item WHERE ref = ?", (ref,)).fetchone()
        return None if r is None else bool(r["open"])

    def order_records(self, order_no: str) -> List[SourceRecord]:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM source_item WHERE order_no = ?" + self._ORDER, (order_no,)).fetchall()
        return [self._record(r) for r in rows]

    def columns(self) -> List[str]:
        cols = set()
        with self.db.connect() as conn:
            for r in conn.execute("SELECT item_values FROM source_item"):
                cols.update(json.loads(r["item_values"]))
        return sorted(cols)

    def on_marked(self, ref: str) -> None:
        if self.close_on_mark:
            self.set_open(ref, False)

    # -- writing (Orders screen, CSV import) ------------------------------------------

    @staticmethod
    def _clean(order_no, position, part_type, values) -> tuple:
        """The part type may be empty: an order can name its template directly."""
        order_no, position, part_type = (str(x or "").strip() for x in (order_no, position, part_type))
        missing = [n for n, v in (("order_no", order_no), ("position", position)) if not v]
        if missing:
            raise ValueError("missing %s" % ", ".join(missing))
        if "/" in position:
            raise ValueError("position must not contain '/'")
        clean = {}
        for k, v in (values or {}).items():
            k = str(k).strip()
            if not k or k in ("ref", "order_no", "position", "part_type"):
                continue
            clean[k] = "" if v is None else str(v).strip()
        return order_no, position, part_type, clean

    def upsert(self, order_no, position, part_type, values: Dict, user: str, open_: bool = True,
               conn=None) -> tuple:
        """Create or replace one item. Returns (record, created)."""
        order_no, position, part_type, values = self._clean(order_no, position, part_type, values)
        ref = self.make_ref(order_no, position)
        now = time.time()
        with self._conn(conn) as c:
            exists = c.execute("SELECT 1 FROM source_item WHERE ref = ?", (ref,)).fetchone()
            if exists:
                c.execute("UPDATE source_item SET part_type = ?, item_values = ?, open = ?, updated_at = ? "
                          "WHERE ref = ?", (part_type, json.dumps(values, ensure_ascii=False), int(open_), now, ref))
            else:
                c.execute("INSERT INTO source_item (ref, order_no, position, part_type, item_values, open,"
                          " created_at, created_by, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                          (ref, order_no, position, part_type, json.dumps(values, ensure_ascii=False),
                           int(open_), now, user, now))
            rec = self.get(ref, conn=c)
        return rec, not exists

    def set_open(self, ref: str, open_: bool, conn=None) -> None:
        with self._conn(conn) as c:
            c.execute("UPDATE source_item SET open = ?, updated_at = ? WHERE ref = ?",
                      (int(open_), time.time(), ref))

    def delete(self, ref: str, conn=None) -> bool:
        with self._conn(conn) as c:
            return c.execute("DELETE FROM source_item WHERE ref = ?", (ref,)).rowcount > 0

    @classmethod
    def parse_csv(cls, data: bytes) -> List[Dict]:
        """CSV with a header row; ';' or ',' separated; UTF-8 or Windows-1252 (Excel)."""
        if data[:2] in (b"\xff\xfe", b"\xfe\xff"):  # Excel's "Unicode text" is UTF-16
            text = data.decode("utf-16")
        else:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("cp1252")
        first = text.splitlines()[0] if text.strip() else ""
        delim = ";" if first.count(";") >= first.count(",") else ","
        if first.count("\t") > first.count(delim):  # Excel "Unicode text" is tab-separated
            delim = "\t"
        reader = csv.DictReader(io.StringIO(text), delimiter=delim)
        if not reader.fieldnames:
            raise ValueError("empty file")
        mapping = {}
        for field_name in reader.fieldnames:
            key = (field_name or "").strip()
            low = key.lower().replace(" ", "_").replace("-", "_").replace(".", "")
            for target, names in cls.ALIASES.items():
                if low in names:
                    key = target
            mapping[field_name] = key
        missing = [t for t in ("order_no", "position") if t not in mapping.values()]  # the part is optional
        if missing:
            raise ValueError("CSV needs the column(s) %s" % ", ".join(missing))
        rows = []
        for raw in reader:
            row = {mapping[k]: (v or "").strip() for k, v in raw.items() if k is not None}
            if any(row.values()):
                rows.append(row)
        return rows

    def export_csv(self, include_closed: bool = True) -> str:
        items = self.search("", limit=1000000, include_closed=include_closed)
        cols = sorted({k for r in items for k in r.values} - {"ref", "order_no", "position", "part_type"})
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";")
        w.writerow(["order_no", "position", "part_type", "open"] + cols)
        with self.db.connect() as conn:  # one read for all, not a connection per line
            opens = {x["ref"]: x["open"] for x in conn.execute("SELECT ref, open FROM source_item")}
        for r in items:
            w.writerow([r.order_no, r.position, r.part_type, int(bool(opens.get(r.ref)))]
                       + [r.values.get(c, "") for c in cols])
        return buf.getvalue()


def make_source(spec: str, table: str, driver: str = "", queries: Optional[Dict[str, str]] = None,
                connect_kwargs: Optional[Dict] = None, db=None) -> SourceAdapter:
    if not spec or spec == "none":
        return SourceAdapter()
    if spec == "local":
        if db is None:
            raise ValueError("the local source needs the portal database")
        return LocalSource(db)
    if spec.startswith("sqlite:"):
        return SqliteSource(spec[len("sqlite:"):], table)
    if spec.startswith("sql:"):
        return SqlSource(driver, spec[len("sql:"):], queries or {}, connect_kwargs)
    raise ValueError("unknown source %r" % spec)
