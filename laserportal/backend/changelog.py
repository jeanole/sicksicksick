"""Change log: every change made in the portal, with time, user and old -> new value.

The table change_log is append-only (triggers in db.py, like mark_log). Marking itself is not
written here: mark_log keeps it. Callers write their rows on the connection of the change, so
the change and its log entry are one transaction.
"""

from __future__ import annotations

import csv
import io
import json
import time
from typing import Any, Dict, List, Optional

from .. import __version__

COLUMNS = ("id", "ts", "username", "area", "subject", "field", "old_value", "new_value", "note")


def _text(v: Any) -> Optional[str]:
    if v is None:
        return None
    if isinstance(v, str):
        return v
    if isinstance(v, (dict, list, tuple, bool)):
        return json.dumps(v, ensure_ascii=False, sort_keys=isinstance(v, dict))
    return str(v)


def log_change(conn, username: str, area: str, subject: str, field: str, old: Any, new: Any,
               note: Optional[str] = None) -> None:
    """One row. old/new are stored as text: dicts and lists as JSON, None as NULL."""
    conn.execute(
        "INSERT INTO change_log (ts, username, area, subject, field, old_value, new_value, note, app_version)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (time.time(), username or "system", area, "" if subject is None else str(subject), field,
         _text(old), _text(new), note, __version__),
    )


def query_changes(conn, date_from: Optional[float] = None, date_to: Optional[float] = None,
                  user: Optional[str] = None, subject: Optional[str] = None, limit: int = 2000) -> List[Dict]:
    """Newest first. date_from/date_to: epoch seconds (inclusive); subject: prefix match."""
    where, args = [], []
    if date_from is not None:
        where.append("ts >= ?")
        args.append(float(date_from))
    if date_to is not None:
        where.append("ts <= ?")
        args.append(float(date_to))
    if user:
        where.append("username = ?")
        args.append(user)
    if subject:
        where.append("substr(subject, 1, ?) = ?")
        args += [len(subject), subject]
    sql = "SELECT %s FROM change_log" % ", ".join(COLUMNS)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY ts DESC, id DESC LIMIT ?"
    args.append(int(limit))
    return [dict(r) for r in conn.execute(sql, args)]


# A cell starting with one of these is read by Excel as a formula ("=DN{dn} PN{pn}" is a normal
# field source here, and order values are typed by people).
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def csv_cell(v: Any) -> Any:
    """A value for a CSV cell that Excel shows as text, never runs as a formula."""
    if v is None:
        return ""
    if isinstance(v, str) and v.startswith(_FORMULA_START):
        return "'" + v
    return v


def changes_csv(rows: List[Dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    cols = ["ts", "username", "area", "subject", "field", "old_value", "new_value", "note", "id"]
    w.writerow(cols)
    for r in rows:
        out = dict(r)
        out["ts"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(out["ts"])) if out.get("ts") else ""
        w.writerow([csv_cell(out.get(c)) for c in cols])
    return buf.getvalue()
