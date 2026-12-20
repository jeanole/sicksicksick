"""How a template field gets its value from a source record (spec section 7, template_field).

template_field.source_column holds either
- a column name, e.g. "serial"            -> the record's value of that column, or
- a composed value starting with "=", e.g. "=DN{dn} PN{pn}" or "=Charge {batch}/{year}"
  -> {name} is replaced by that column's value; "{{" and "}}" give literal braces.

Besides the record's columns, composed values can use the date of filling:
{today} (2026-11-14), {date} (14.11.2026), {year} or {yyyy} (2026), {yy} (26), {month} or {mm} (11),
{day} or {dd} (14), {week} (46, ISO week). Unknown names fill as empty text and are reported.
A field's default value may use them too: "{mm}/{yyyy}" gives 11/2026 on the day of filling.
{mm} or {dd} as the only date name of a composed value is a column of that name ("=DN{dn} x {mm}": a
size), never the month or the day.
"""

from __future__ import annotations

import datetime as dt
import string
from typing import Dict, List, Optional, Tuple

DATE_KEYS = ("today", "date", "year", "yy", "month", "day", "week", "yyyy", "mm", "dd")

# "@druck": the field is filled from the position's value druck, with the default value and units of
# the variable druck, which all templates share (backend: table variable_def).
VAR_PREFIX = "@"
VAR_NAME_RE = r"[A-Za-z][A-Za-z0-9_]{0,39}"


def var_ref(source: Optional[str]) -> Optional[str]:
    """The variable a field's source refers to ("@druck" -> "druck"), or None."""
    if not source or not source.startswith(VAR_PREFIX):
        return None
    return source[len(VAR_PREFIX):].strip() or None


def date_values(now: Optional[dt.date] = None) -> Dict[str, str]:
    d = now or dt.date.today()
    return {"today": d.isoformat(), "date": d.strftime("%d.%m.%Y"), "year": "%04d" % d.year,
            "yy": "%02d" % (d.year % 100), "month": "%02d" % d.month, "day": "%02d" % d.day,
            "week": "%02d" % d.isocalendar()[1], "yyyy": "%04d" % d.year, "mm": "%02d" % d.month,
            "dd": "%02d" % d.day}


def is_composed(source: Optional[str]) -> bool:
    return bool(source) and source.startswith("=")


def names_used(source: Optional[str]) -> List[str]:
    """Columns (and date keys) a field refers to."""
    if not source:
        return []
    if not is_composed(source):
        return [source]
    out = []
    try:
        for _lit, name, _spec, _conv in string.Formatter().parse(source[1:]):
            if name is not None and name != "" and name not in out:
                out.append(name)
    except ValueError:  # unbalanced braces: check() names the problem; nothing is read
        return []
    return out


def date_names(source: Optional[str]) -> List[str]:
    """The names in a composed value that stand for the day of filling, not for a column."""
    found = [n for n in names_used(source) if n in DATE_KEYS] if is_composed(source) else []
    return [] if len(found) == 1 and found[0] in ("mm", "dd") else found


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


def fill_default(default: Optional[str], record: Dict[str, str], now: Optional[dt.date] = None) -> str:
    """A field's default value: as written, with {yyyy}, {mm}, ... (and columns) filled in. A date
    name is the date here, whatever columns the record has."""
    text = str(default or "")
    if "{" not in text and "}" not in text:
        return text
    return _compose("=" + text, dict(record, **date_values(now)))[0]


def fill(source: Optional[str], record: Dict[str, str], now: Optional[dt.date] = None) -> Tuple[str, List[str]]:
    """Value for one field, and the names that had no value in the record."""
    if not source:
        return "", []
    if not is_composed(source):
        return ("" if record.get(source) is None else str(record.get(source))), (
            [] if source in record else [source])
    dates = date_values(now)
    return _compose(source, dict({k: dates[k] for k in date_names(source)}, **record))


def _compose(source: str, record: Dict[str, str]) -> Tuple[str, List[str]]:
    values = {k: "" if v is None else str(v) for k, v in record.items()}
    missing = [n for n in names_used(source) if n not in values]
    out = []
    try:
        for lit, name, _spec, _conv in string.Formatter().parse(source[1:]):
            out.append(lit)
            if name is not None:
                out.append(values.get(name, ""))
    except ValueError:  # unbalanced braces (saved before they were checked): the text as written
        return source[1:], missing
    return "".join(out), missing


def from_placeholder_text(text: Optional[str]) -> Optional[str]:
    """Mapping taken from a text object designed with placeholders in SIC Laser PC.

    "{tag}" -> "tag" (a plain column); "DN{dn} PN{pn}" -> "=DN{dn} PN{pn}"; text without
    placeholders -> None (nothing to take over).
    """
    if not text or "{" not in text:
        return None
    try:
        parts = list(string.Formatter().parse(text))
    except ValueError:
        return None
    names = [name for _lit, name, _spec, _conv in parts if name]
    if not names:
        return None
    if len(parts) == 1 and parts[0][0] == "" and parts[0][1] and not parts[0][2] and not parts[0][3]:
        return parts[0][1]
    return "=" + text
