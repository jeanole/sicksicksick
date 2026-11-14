"""How a template field gets its value from a source record (spec section 7, template_field).

template_field.source_column holds either
- a column name, e.g. "serial"            -> the record's value of that column, or
- a composed value starting with "=", e.g. "=DN{dn} PN{pn}" or "=Charge {batch}/{year}"
  -> {name} is replaced by that column's value; "{{" and "}}" give literal braces.

Besides the record's columns, composed values can use the date of filling:
{today} (2026-11-14), {date} (14.11.2026), {year} (2026), {yy} (26), {month} (11),
{day} (14), {week} (46, ISO week). Unknown names fill as empty text and are reported.
"""

from __future__ import annotations

import datetime as dt
import string
from typing import Dict, List, Optional, Tuple

DATE_KEYS = ("today", "date", "year", "yy", "month", "day", "week")


def date_values(now: Optional[dt.date] = None) -> Dict[str, str]:
    d = now or dt.date.today()
    return {"today": d.isoformat(), "date": d.strftime("%d.%m.%Y"), "year": "%04d" % d.year,
            "yy": "%02d" % (d.year % 100), "month": "%02d" % d.month, "day": "%02d" % d.day,
            "week": "%02d" % d.isocalendar()[1]}


def is_composed(source: Optional[str]) -> bool:
    return bool(source) and source.startswith("=")


def names_used(source: Optional[str]) -> List[str]:
    """Columns (and date keys) a field refers to."""
    if not source:
        return []
    if not is_composed(source):
        return [source]
    out = []
    for _lit, name, _spec, _conv in string.Formatter().parse(source[1:]):
        if name is not None and name != "" and name not in out:
            out.append(name)
    return out


def check(source: Optional[str]) -> Optional[str]:
    """Problem with the expression itself, or None."""
    if not is_composed(source):
        return None
    try:
        for _lit, name, spec, conv in string.Formatter().parse(source[1:]):
            if name == "" or (name is not None and not name.replace("_", "").isalnum()):
                return "use {column} with a column name"
            if spec or conv:
                return "formats like {x:...} or {x!r} are not supported"
    except ValueError as e:
        return str(e)
    return None


def fill(source: Optional[str], record: Dict[str, str], now: Optional[dt.date] = None) -> Tuple[str, List[str]]:
    """Value for one field, and the names that had no value in the record."""
    if not source:
        return "", []
    if not is_composed(source):
        return ("" if record.get(source) is None else str(record.get(source))), (
            [] if source in record else [source])
    values = dict(date_values(now))
    values.update({k: "" if v is None else str(v) for k, v in record.items()})
    missing = [n for n in names_used(source) if n not in values]
    out = []
    for lit, name, _spec, _conv in string.Formatter().parse(source[1:]):
        out.append(lit)
        if name is not None:
            out.append(values.get(name, ""))
    return "".join(out), missing
