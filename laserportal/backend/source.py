"""Link to the source database that holds the values to mark (spec section 7).

Which database this is remains open question 1 in section 2. The adapter interface is
fixed; `SqliteSource` is a stand-in for development and for the pilot until the real
product is known. The link is read-only: no adapter writes back.
"""

from __future__ import annotations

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


def make_source(spec: str, table: str) -> SourceAdapter:
    if not spec or spec == "none":
        return SourceAdapter()
    if spec.startswith("sqlite:"):
        return SqliteSource(spec[len("sqlite:"):], table)
    raise ValueError("unknown source %r" % spec)
