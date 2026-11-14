"""Link to the source database that holds the values to mark (spec section 7).

Which database this is remains open question 1 in section 2. The adapter interface is
fixed; `SqliteSource` is a stand-in for development and for the pilot until the real
product is known. The link is read-only: no adapter writes back.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from typing import Dict, List, Optional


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
            cols = [r[1] for r in conn.execute("PRAGMA table_info(%s)" % self.table)]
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

        # '::type' casts are left alone; do not write ':name' inside string literals.
        out = re.sub(r"(?<![:\w]):([A-Za-z_]\w*)", repl, sql)
        if style in ("named", "pyformat"):
            return out, {n: params[n] for n in names}
        return out, tuple(params[n] for n in names)

    def _query(self, key: str, params: Dict) -> List[SourceRecord]:
        sql, args = self._convert(self.queries[key], params)
        try:
            conn = self.module.connect(self.dsn, **self.connect_kwargs)
        except Exception as e:  # noqa: BLE001 - each driver has its own error classes
            raise SourceUnavailable("cannot connect: %s" % e)
        try:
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


def make_source(spec: str, table: str, driver: str = "", queries: Optional[Dict[str, str]] = None,
                connect_kwargs: Optional[Dict] = None) -> SourceAdapter:
    if not spec or spec == "none":
        return SourceAdapter()
    if spec.startswith("sqlite:"):
        return SqliteSource(spec[len("sqlite:"):], table)
    if spec.startswith("sql:"):
        return SqlSource(driver, spec[len("sql:"):], queries or {}, connect_kwargs)
    raise ValueError("unknown source %r" % spec)
