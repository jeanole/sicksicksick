"""Portal logic: templates, jobs, marking, recovery and history (spec sections 5-8)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import math
import os
import re
import shutil
import sqlite3
import threading
import time
import uuid
import zipfile
from typing import Dict, List, Optional, Tuple

from .. import __version__
from ..common import ezd_edit
from ..common import ezd_thumb
from ..common import io_signals
from ..common import states as S
from ..common import fill as fill_rules
from ..common import pens as pen_rules
from ..common.preview import field_svg, layout_svg, values_svg
from ..common.validation import KINDS, FieldSpec, validate_fields
from . import dxf as dxf_tools
from . import pens as pen_tools
from . import plan as P
from .agent_client import AgentClient, AgentRefused, AgentUnavailable
from .changelog import csv_cell, log_change, query_changes
from .db import Database
from .photos import MarkPhotos
from .source import LocalSource, SourceAdapter, SourceUnavailable

log = logging.getLogger("laserportal.backend")

# Field settings added in 0.8.23 (default value, units, fixed width): copied like the others.
FIELD_EXTRAS = ("default_value", "units", "fit_width")
# A variable is a name with its type: the name is the value a position gives (its column), the
# units and default value say how it is marked. A field linked to it ("@druck") takes these from it.
VAR_TYPE_KEYS = ("default_value", "units")
VAR_FIELD_KEYS = ("source_column",) + VAR_TYPE_KEYS
VAR_KEYS = VAR_TYPE_KEYS + ("note",)
LAYOUT_KEYS = ("plate_width_mm", "plate_height_mm", "gap_mm", "max_cols", "max_rows")
ALIGN_KEYS = ("align_dx_mm", "align_dy_mm", "align_angle_deg", "align_cx_mm", "align_cy_mm")
# A CSV import writes for at most this long at a time, then leaves the database to others for the
# gap (longer than SQLite's longest wait between two tries, 100 ms).
IMPORT_CHUNK_S, IMPORT_GAP_S = 0.3, 0.12
JOB_STATUS_FOR_RESULT = {S.RESULT_MARKED: "Marked", S.RESULT_FAILED: "Failed", S.RESULT_STOPPED: "Failed"}
# Status of a whole order. Only ready and progress are in the Warteschlange.
ORDER_STATUSES = ("review", "hold", "ready", "progress", "done")
ORDER_IN_QUEUE = ("ready", "progress")
# The order status (In Prüfung, Zurückgestellt, Bereit, In Arbeit, Erledigt) is taken out for now (Dec 2026):
# every open order is in the queue, and new orders start "ready". The status is still stored and kept up
# to date by marking, so turning this on again (here and ORDER_STATUS_ON in static/app.js) brings it back.
ORDER_STATUS_ON = False


def text_turn(box: List[float], curves: List) -> tuple:
    """Which way a text reads in its box: (0, 90, 180 or 270 degrees, whether that is known). A text's
    lines come letter by letter: from the first to the last is the way it reads. Without lines a wide
    box is taken as upright, a tall one as turned clockwise."""
    w, h = box[2] - box[0], box[3] - box[1]
    wide = w >= h
    if len(curves) > 1:
        k = 0 if wide else 1
        first, last = ((min(p[k] for p in c) + max(p[k] for p in c)) / 2 for c in (curves[0], curves[-1]))
        if abs(last - first) > 0.4 * max(w, h):
            return ((0 if last > first else 180) if wide else (90 if last > first else 270)), True
    return (0, True) if wide else (270, False)


class PortalError(Exception):
    """body: the exact JSON answer, for errors the browser acts on (plan moves); else
    {"error": message, "detail": detail}."""

    def __init__(self, status_code: int, message: str, detail=None, body: Optional[Dict] = None):
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.detail = detail
        self.body = body


def _uname(user: Optional[Dict]) -> str:
    return (user or {}).get("username") or "system"


BASE_KEYS = ("ref", "order_no", "position", "part_type")


def _item_values(values: Dict) -> Dict:
    return {k: v for k, v in (values or {}).items() if k not in BASE_KEYS}


def _subject(order_nos) -> str:
    orders = sorted({o for o in order_nos if o})
    return orders[0] if len(orders) == 1 else ", ".join(orders)


_hash_cache: Dict[str, tuple] = {}  # path -> (mtime_ns, size, sha256)
_hash_lock = threading.Lock()


def file_hash(path: str) -> str:
    """SHA-256 of the file. Kept per path while its size and time of change stay the same: the
    template list asks for every version's hash, and every job and run page for its template's."""
    st = os.stat(path)
    key = (st.st_mtime_ns, st.st_size)
    with _hash_lock:
        got = _hash_cache.get(path)
    if got is not None and got[:2] == key:
        return got[2]
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    digest = h.hexdigest()
    with _hash_lock:
        if len(_hash_cache) > 5000:
            _hash_cache.clear()
        _hash_cache[path] = (key[0], key[1], digest)
    return digest


def _row(r: Optional[sqlite3.Row]) -> Optional[Dict]:
    return None if r is None else dict(r)


class Portal:
    def __init__(self, db: Database, agent: AgentClient, source: SourceAdapter, template_dir: str,
                 field_width_mm: float = 100.0, field_height_mm: float = 100.0):
        self.field_width_mm = float(field_width_mm)
        self.field_height_mm = float(field_height_mm)
        self.db = db
        self.agent = agent
        self.source = source
        self.template_dir = os.path.abspath(template_dir)
        os.makedirs(self.template_dir, exist_ok=True)
        # A photo after each marking, in the data folder (next to the templates). The camera station
        # gives it its camera; without one the photos there are still shown.
        self.photos = MarkPhotos(os.path.join(os.path.dirname(self.template_dir), "photos"))
        self._watching = set()
        self._watch_lock = threading.Lock()
        self._stop_bg = threading.Event()
        self._fields_lock = threading.Lock()
        self._template_lock = threading.RLock()
        # Who loaded what is on the laser now: {"job_id", "username", "at"}. Kept in memory: the agent
        # keeps its job when the portal restarts, so then the loaded job's owner is unknown
        # (_take_over asks before replacing it). Loading over another person's job asks first.
        self.loaded_by: Optional[Dict] = None
        # Who released the laser last (Freigeben / Zurücksetzen), shown at the station until it is
        # connected again: the operator then sees why the laser went offline.
        self.released: Optional[Dict] = None
        self._load_lock = threading.Lock()
        # Stop presses so far: a mark or a camera measurement begun before one does not go on after it.
        self.stop_count = 0
        self._stop_count_lock = threading.Lock()
        # The camera is measuring: the alignment on the laser is a temporary one (begin_measuring).
        self.camera_measuring = False
        # Fonts SIC Laser PC's DLL knows ([{"name", "kinds"}]), read on every connect; None = not
        # known (laser not connected since the portal started, or the DLL cannot list them).
        self.fonts: Optional[List[Dict]] = None
        self._fonts_tried = 0.0

    # ================================================================ templates

    def _fields(self, conn, template_id: int) -> List[Dict]:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM template_field WHERE template_id = ? ORDER BY object_name", (template_id,))]

    # ---------------------------------------------------------------- variables (all templates)

    @staticmethod
    def _variables(conn) -> Dict[str, Dict]:
        """name (lower case) -> the variable's row."""
        return {r["name"].lower(): dict(r) for r in conn.execute("SELECT * FROM variable_def")}

    def _resolve_fields(self, conn, fields: List[Dict]) -> List[Dict]:
        """Fields as the portal fills them. One linked to a variable ("@druck") is filled from the
        position's value of that name (column druck), with the variable's default value and units; "own" keeps what is stored in the field itself (what the
        editors show, the package exports and a new version copies). var_missing: the variable does
        not exist (any more): the field cannot be filled, activation says so."""
        refs = [fill_rules.var_ref(f.get("source_column")) for f in fields]
        if not any(refs):
            return fields
        defs = self._variables(conn)
        for f, name in zip(fields, refs):
            if not name:
                continue
            v = defs.get(name.lower())
            f["own"] = {k: f.get(k) for k in VAR_FIELD_KEYS}
            f["var_name"] = v["name"] if v else name
            f["var_missing"] = v is None
            if v:
                f.update({k: v[k] for k in VAR_TYPE_KEYS}, source_column=v["name"])
        return fields

    @staticmethod
    def _stored(f: Dict, k: str):
        """A field's setting as stored in the field (not the linked variable's)."""
        return (f.get("own") or {}).get(k, f.get(k)) if k in VAR_FIELD_KEYS else f.get(k)

    @staticmethod
    def _variable_use(conn) -> Dict[str, List[Dict]]:
        """name (lower case) -> the template fields linked to it, every version."""
        out: Dict[str, List[Dict]] = {}
        for r in conn.execute("SELECT t.id, t.name, t.version, t.active, f.object_name, f.source_column"
                              " FROM template_field f JOIN template t ON t.id = f.template_id"
                              " WHERE f.source_column LIKE ? ORDER BY t.name, t.version DESC, f.object_name",
                              (fill_rules.VAR_PREFIX + "%",)):
            name = fill_rules.var_ref(r["source_column"])
            if name:
                out.setdefault(name.lower(), []).append({
                    "template_id": r["id"], "template": r["name"], "version": r["version"],
                    "active": bool(r["active"]), "object_name": r["object_name"]})
        return out

    def list_variables(self) -> List[Dict]:
        with self.db.connect() as conn:
            defs = sorted(self._variables(conn).values(), key=lambda v: v["name"].lower())
            used = self._variable_use(conn)
        for v in defs:
            v.pop("source_column", None)  # always the name (the column the position gives)
            v["used_by"] = used.get(v["name"].lower(), [])
        return defs

    def save_variable(self, name: str, data: Dict, user: Optional[Dict] = None, create: bool = False) -> Dict:
        """Create (create=True: refused if the name exists) or change a variable. A change applies at
        once to every template linked to it, from the next value filled."""
        name = str(name or "").strip()
        if not re.fullmatch(fill_rules.VAR_NAME_RE, name):
            raise PortalError(422, "variable name: a letter, then letters, digits or _ (at most 40 characters)")
        if create:
            self._check_var_name(name)
        sets = {}
        for k in VAR_KEYS:
            if k not in data:
                continue
            v = data[k]
            if v is not None and not isinstance(v, str):
                raise PortalError(422, "variable %s: %s must be text" % (name, k))
            sets[k] = (v or "").strip() or None
        with self.db.connect() as conn:
            old = conn.execute("SELECT * FROM variable_def WHERE name = ?", (name,)).fetchone()
            old = dict(old) if old else None
            if create and old:
                raise PortalError(409, "there is a variable %s already" % old["name"])
            if not create and not old:
                raise PortalError(404, "no variable %s" % name)
            new = {k: (old or {}).get(k) for k in VAR_KEYS}
            new.update(sets)
            self._check_field("variable " + name, {"default_value": new["default_value"], "units": new["units"]})
            now = time.time()
            if old:
                name = old["name"]  # as first written (the name is not case-sensitive)
                # source_column: always the name (0.8.25 let a variable read another column).
                conn.execute("UPDATE variable_def SET source_column = ?, default_value = ?, units = ?, note = ?,"
                             " updated_at = ?, updated_by = ? WHERE name = ?",
                             (name, new["default_value"], new["units"], new["note"], now, _uname(user), name))
                for k in VAR_KEYS:
                    if old.get(k) != new[k]:
                        log_change(conn, _uname(user), "variable", name, k, old.get(k), new[k])
            else:
                conn.execute("INSERT INTO variable_def (name, source_column, default_value, units, note, updated_at,"
                             " updated_by) VALUES (?, ?, ?, ?, ?, ?, ?)",
                             (name, name, new["default_value"], new["units"], new["note"], now, _uname(user)))
                log_change(conn, _uname(user), "variable", name, "create", None,
                           {k: new[k] for k in VAR_KEYS if new[k] is not None})
        return next(v for v in self.list_variables() if v["name"].lower() == name.lower())

    @staticmethod
    def _check_var_name(name: str) -> None:
        if name.lower() in fill_rules.DATE_KEYS + BASE_KEYS:
            raise PortalError(422, "variable %s: this name stands for the date or the order already" % name)

    def delete_variable(self, name: str, user: Optional[Dict] = None) -> Dict:
        """Refused while the active or the newest version of a template is linked to it; older
        versions linked to it can then no longer be activated."""
        with self.db.connect() as conn:
            old = conn.execute("SELECT * FROM variable_def WHERE name = ?", (str(name or "").strip(),)).fetchone()
            if old is None:
                raise PortalError(404, "no variable %s" % name)
            newest = {r[0]: r[1] for r in conn.execute("SELECT name, MAX(version) FROM template GROUP BY name")}
            using = sorted({"%s v%d" % (u["template"], u["version"])
                            for u in self._variable_use(conn).get(old["name"].lower(), [])
                            if u["active"] or newest.get(u["template"]) == u["version"]})
            if using:
                raise PortalError(409, "variable %s is still used by %s: give those fields another source first"
                                  % (old["name"], ", ".join(using)))
            conn.execute("DELETE FROM variable_def WHERE name = ?", (old["name"],))
            log_change(conn, _uname(user), "variable", old["name"], "delete",
                       {k: old[k] for k in VAR_KEYS if old[k] is not None}, None)
        return {"ok": True}

    def _import_variables(self, package: List[Dict], user: Dict) -> Dict[str, List[str]]:
        """The variables a template package brings: a missing one is created; one of the same name
        that differs is kept as it is here (the package's fields then use the local one)."""
        created, differ = [], []
        with self.db.connect() as conn:
            here = self._variables(conn)
        for v in package:
            have = here.get(v["name"].lower())
            if have is None:
                self.save_variable(v["name"], {k: v.get(k) for k in VAR_KEYS}, user, create=True)
                created.append(v["name"])
            elif any((have.get(k) or None) != ((v.get(k) or "").strip() or None) for k in VAR_TYPE_KEYS):
                differ.append(have["name"])
        return {"created": created, "differ": differ}

    def _template(self, conn, template_id: int) -> Dict:
        t = _row(conn.execute("SELECT * FROM template WHERE id = ?", (template_id,)).fetchone())
        if t is None:
            raise PortalError(404, "template not found")
        t["fields"] = self._resolve_fields(conn, self._fields(conn, template_id))
        path = os.path.join(self.template_dir, t["ezd_file"])
        t["file_missing"] = not os.path.isfile(path)
        t["changed_on_disk"] = (not t["file_missing"]) and file_hash(path) != t["file_hash"]
        t["problems"] = self._activation_problems(t)
        try:
            t["inspection"] = json.loads(t["inspection"]) if t.get("inspection") else None
        except ValueError:
            t["inspection"] = None
        ents = (t["inspection"] or {}).get("entities")
        t["pens"] = sorted({e["pen"] for e in ents or [] if e.get("pen") is not None})
        plate = {"w": t["plate_width_mm"], "h": t["plate_height_mm"]} if t.get("plate_width_mm") else None
        try:
            run = self._layout(t) if plate else None
        except PortalError:
            run = None
        t["layout_warnings"] = dxf_tools.layout_warnings(ents, self._field(), plate, run)
        prev_v, prev_pens = self._previous_pens(conn, t["name"], t["version"])
        t["pen_table"] = pen_tools.table((t["inspection"] or {}).get("pens"), ents, prev_pens)
        t["pen_prev_version"] = prev_v if prev_pens is not None else None
        t["pen_warnings"] = pen_tools.warnings(t["pen_table"])
        try:
            t["pen_limits"] = json.loads(t["pen_limits"]) if t.get("pen_limits") else {}
        except ValueError:
            t["pen_limits"] = {}
        t["pen_adjust"] = pen_tools.adjustable(t["pen_table"], t["pen_limits"])
        t["object_info"] = {o["name"]: {"barcode": o.get("barcode"), "font": o.get("font")}
                            for o in (t["inspection"] or {}).get("objects") or []}
        t["object_warnings"] = self._object_warnings(t)
        return t

    def _object_warnings(self, t: Dict) -> List[Dict]:
        """What the DLL told about a field's text object that its settings here do not fit:
        a barcode kept as plain text (its capacity is not checked), a font the DLL does not know
        (SIC Laser PC's fonts, as last read from the connected laser)."""
        out = []
        fields = {f["object_name"]: f for f in t["fields"]}
        known = {f["name"] for f in self.fonts or []} if self.fonts is not None else None
        for name, info in sorted(t["object_info"].items()):
            f = fields.get(name)
            if f is None:
                continue
            if info.get("barcode") and f["kind"] == "text":
                out.append({"code": "barcode_as_text", "object": name})
            font = (info.get("font") or {}).get("font")
            if font and known is not None and font not in known:
                out.append({"code": "font_unknown", "object": name, "font": font})
        return out

    @staticmethod
    def _previous_pens(conn, name: str, version: int):
        """(version, pens) of the newest earlier version whose pens were read; (None, None) if none."""
        for r in conn.execute("SELECT version, inspection FROM template WHERE name = ? AND version < ?"
                              " AND inspection IS NOT NULL ORDER BY version DESC", (name, version)):
            try:
                pens = (json.loads(r["inspection"]) or {}).get("pens")
            except ValueError:
                continue
            if pens:
                return r["version"], pens
        return None, None

    def _pen_note(self, conn, template_id: int) -> str:
        t = self._template(conn, template_id)
        return pen_tools.note(t["pen_table"], t["pen_prev_version"])

    def _field(self) -> Dict:
        return {"w": self.field_width_mm, "h": self.field_height_mm}

    @staticmethod
    def _inspection(found: Dict) -> Optional[str]:
        """What the agent found besides the text objects, as stored in template.inspection."""
        if found.get("entities") is None and not found.get("renamed"):
            return None
        # Per text object what the DLL tells beyond its name: barcode, font settings (object_info).
        objects = [{k: o.get(k) for k in ("name", "barcode", "font")} for o in found.get("objects") or []
                   if o.get("barcode") is not None or o.get("font")]
        return json.dumps({"entities": found.get("entities"), "renamed": found.get("renamed") or [],
                           "naming": found.get("naming"), "pens": found.get("pens"), "objects": objects or None,
                           "original": found.get("original"), "at": time.time()})

    # The drawn lines of a version's objects (lmc1_GetAllCurveFromLib), for the preview: kept next to
    # the .ezd, not in template.inspection, which every template list reads (they can be large).
    LINES_SUFFIX = ".lines.json"

    def _keep_lines(self, ezd_file: str, found: Dict) -> None:
        curves = found.get("curves")
        path = os.path.join(self.template_dir, ezd_file)
        try:
            if curves is None:
                if os.path.exists(path + self.LINES_SUFFIX):
                    os.remove(path + self.LINES_SUFFIX)
                return
            with open(path + self.LINES_SUFFIX, "w", encoding="utf-8") as f:
                json.dump({"file_hash": file_hash(path), "curves": curves}, f, separators=(",", ":"))
        except OSError as e:
            log.warning("drawn lines of %s not kept: %s", ezd_file, e)

    def _lines(self, t: Dict) -> Optional[List]:
        """The kept lines of this version, if they belong to its file as it is."""
        path = os.path.join(self.template_dir, t["ezd_file"]) + self.LINES_SUFFIX
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return None
        if not isinstance(data, dict) or data.get("file_hash") != t.get("file_hash"):
            return None
        return data.get("curves")

    def list_templates(self) -> Dict:
        with self.db.connect() as conn:
            ids = [r["id"] for r in conn.execute("SELECT id FROM template ORDER BY name, version DESC")]
            templates = [self._template(conn, i) for i in ids]
        for t in templates:
            try:
                t["layout"] = self._layout(t)
            except PortalError as e:
                t["layout"], t["layout_error"] = None, e.message
        with self.db.connect() as conn:
            parts = [dict(r) for r in conn.execute("SELECT * FROM part_template ORDER BY part_type")]
        return {"templates": templates, "part_types": parts}

    def _next_version(self, name: str):
        name = name.strip()
        if not re.fullmatch(r"[A-Za-z0-9_\-]{1,60}", name):
            raise PortalError(422, "template name: letters, digits, - and _ only, up to 60 characters")
        with self.db.connect() as conn:
            prev = _row(conn.execute("SELECT * FROM template WHERE name = ? ORDER BY version DESC LIMIT 1",
                                     (name,)).fetchone())
        version = (prev["version"] + 1) if prev else 1
        return name, prev, version, "%s_v%d.ezd" % (name, version)

    def upload_template(self, name: str, data: bytes, user: Dict) -> Dict:
        """Keep the file whatever the laser is doing; its fields are read now if the agent is
        Idle, otherwise as soon as it is (read_template_fields)."""
        # One upload at a time: two of the same name would both take version N+1, the second
        # overwriting the first's file, and fail on the database's unique version.
        with self._template_lock:
            name, prev, version, filename = self._next_version(name)
            with open(os.path.join(self.template_dir, filename), "wb") as f:
                f.write(data)
            try:
                # Unnamed text objects get names (T1, T2, ...) and the agent saves the file: only
                # named objects can be filled. The version's file is the one with the names.
                found = self.agent.inspect_template(filename, name_texts=True)
            except (AgentUnavailable, AgentRefused) as e:
                log.info("fields of %s not read yet: %s", filename, e)
                found = {"objects": None}
                read_error = self._read_error(e)
            else:
                read_error = None
            out = self._register_template(name, version, filename, prev, user, found.get("objects"), found)
            self._keep_lines(filename, found)
        if read_error:
            self._set_read_error(out["id"], read_error)
            with self.db.connect() as conn:
                out = self._template(conn, out["id"])
        return out

    @staticmethod
    def _read_error(e: Exception) -> Optional[str]:
        """The agent tried to read the .ezd and the DLL could not (or its driver process died on it).
        None: the laser was only not ready (busy, not connected), so the fields are read later."""
        if isinstance(e, AgentRefused) and (e.status_code == 422 or e.status_code >= 500):
            msg = e.body.get("error") if isinstance(e.body, dict) else None
            return msg or str(e)
        return None

    def _set_read_error(self, template_id: int, why: Optional[str]) -> None:
        with self.db.connect() as conn:
            conn.execute("UPDATE template SET read_error = ? WHERE id = ?", (why, template_id))

    # A real .ezd made once in SIC Laser PC and shipped with the program: the test template then
    # needs no laser. Its named text objects must be exactly these (name, text in the file).
    BUILTIN_TEST_EZD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_template", "test.ezd")
    BUILTIN_TEST_OBJECTS = [{"name": "TAG", "text": "{tag}", "variable": False},
                            {"name": "DN", "text": "DN{dn} PN{pn}", "variable": False}]

    def create_test_template(self, user: Dict) -> Dict:
        """A template "test" with named text objects TAG and DN: the built-in .ezd if the program
        has one (no laser needed), else written by the DLL."""
        with self._template_lock:  # see upload_template
            return self._create_test_template(user)

    def _create_test_template(self, user: Dict) -> Dict:
        name, prev, version, filename = self._next_version("test")
        if os.path.isfile(self.BUILTIN_TEST_EZD):
            shutil.copyfile(self.BUILTIN_TEST_EZD, os.path.join(self.template_dir, filename))
            return self._register_template(name, version, filename, prev, user,
                                           [dict(o) for o in self.BUILTIN_TEST_OBJECTS])
        try:
            objects = self.agent.make_test_template(filename)["objects"]
        except AgentUnavailable as e:
            raise PortalError(503, "the agent is not running", str(e))
        except AgentRefused as e:
            if e.status_code in (409, 422, 501):
                agent_msg = e.body.get("error") if isinstance(e.body, dict) else None
                if e.status_code == 409 and "not allowed in state" in (agent_msg or ""):
                    raise PortalError(409, "the laser must be connected and Idle (Station → Verbinden): "
                                           "the DLL writes the test file", agent_msg)
                raise PortalError(e.status_code, agent_msg or str(e))
            raise PortalError(502, "the test file could not be created", str(e))
        return self._register_template(name, version, filename, prev, user, objects)

    # Layouts that come with the program (shipped/<name>.json): their texts, which the laser's DLL
    # writes as an .ezd at the machine, and where they belong on the part (for the camera).
    SHIPPED_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shipped")

    def shipped_templates(self) -> List[Dict]:
        """The layouts that come with the program: [{"name", "exists"}]."""
        try:
            names = sorted(n[:-5] for n in os.listdir(self.SHIPPED_DIR) if n.endswith(".json"))
        except OSError:
            return []
        with self.db.connect() as conn:
            have = {r["name"].lower() for r in conn.execute("SELECT DISTINCT name FROM template")}
        return [{"name": n, "exists": n.lower() in have} for n in names]

    def create_shipped(self, name: str, user: Dict) -> Dict:
        """A template from a layout that comes with the program: the DLL writes its .ezd now (laser
        connected and Idle). Only while there is none of that name: a later version of one's own is
        never covered by it. Inactive until activated, like any upload."""
        known = {s["name"]: s for s in self.shipped_templates()}
        if name not in known:
            raise PortalError(404, "no such layout comes with the program")
        with open(os.path.join(self.SHIPPED_DIR, name + ".json"), encoding="utf-8") as f:
            layout = json.load(f)
        with self._template_lock:  # see upload_template
            name_, prev, version, filename = self._next_version(name)
            if prev or known[name]["exists"]:
                raise PortalError(409, "there is a template %s already" % name)
            if os.path.exists(os.path.join(self.template_dir, filename)):
                log.warning("removing %s, left behind by a failed try", filename)
                self._remove_quietly(os.path.join(self.template_dir, filename))
            try:
                found = self.agent.lay_template(filename, layout["texts"])
            except AgentUnavailable as e:
                raise PortalError(503, "the agent is not running", str(e))
            except AgentRefused as e:
                msg = e.body.get("error") if isinstance(e.body, dict) else None
                if e.status_code == 409 and "not allowed in state" in (msg or ""):
                    raise PortalError(409, "the laser must be connected and Idle (Station → Verbinden): "
                                           "the DLL writes the template", msg)
                raise PortalError(e.status_code if e.status_code < 500 else 502, msg or str(e),
                                  e.body.get("detail") if isinstance(e.body, dict) else None)
            self._keep_lines(filename, found)
            out = self._register_template(name_, version, filename, None, user, found["objects"], found,
                                          action="shipped", note="layout that comes with the program")
            target = layout.get("camera")
            if target:
                value = dict(target, objects=self.object_boxes(out), at=time.time(), by=_uname(user))
                with self.db.connect() as conn:  # never over what somebody taught
                    conn.execute("INSERT OR IGNORE INTO camera_data (key, value, updated_at, updated_by) VALUES (?, ?, ?, ?)",
                                 ("target:" + name_, json.dumps(value), time.time(), _uname(user)))
        return out

    @staticmethod
    def object_boxes(t: Dict) -> Dict[str, List[float]]:
        """The named objects of a template's file and where they are in it, as designed (mm)."""
        return {e["name"]: [round(float(v), 3) for v in e["box"]]
                for e in (t.get("inspection") or {}).get("entities") or [] if e.get("box") and e.get("name")}

    @staticmethod
    def _measured(st: Dict, t: Dict) -> List[Dict]:
        """The template's objects with a size; the texts of a single plate as long as they really are
        with its values (the agent measures them when it loads the job)."""
        job = st.get("job") or {}
        real = (job.get("boxes") or {}) if len(job.get("slots") or []) == 1 else {}
        return [dict(e, box=real.get(e.get("name")) if e.get("text") and real.get(e.get("name")) else e["box"])
                for e in (t.get("inspection") or {}).get("entities") or [] if e.get("box")]

    def loaded_box(self, st: Dict, t: Dict) -> Optional[List[float]]:
        """The whole layout of the loaded job in the template's mm: what the red light goes round."""
        ents = self._measured(st, t)
        return [f(e["box"][i] for e in ents) for i, f in enumerate((min, min, max, max))] if ents else None

    def _register_template(self, name: str, version: int, filename: str, prev: Optional[Dict], user: Dict,
                           objects: Optional[List[Dict]], found: Optional[Dict] = None,
                           copy_from: Optional[Dict] = None, action: Optional[str] = None,
                           note: str = "", field_renames: Optional[Dict[str, str]] = None) -> Dict:
        """objects None: fields not read yet (laser not connected). found: the agent's whole answer
        (sizes, names given). copy_from: the version whose mapping, plate size and alignment the new
        one takes; default the newest version of the name."""
        path = os.path.join(self.template_dir, filename)
        base = copy_from or prev
        renamed = (found or {}).get("renamed") or []
        limits, limits_note = self._carried_pen_limits(base, found)
        with self.db.connect() as conn:
            cur = conn.execute(
                "INSERT INTO template (name, ezd_file, file_hash, version, active, created_at, created_by,"
                " fields_read, inspection, pen_limits, %s) VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?, ?, %s)"
                % (", ".join(LAYOUT_KEYS + ALIGN_KEYS), ", ".join("?" * len(LAYOUT_KEYS + ALIGN_KEYS))),
                (name, filename, file_hash(path), version, time.time(), user["username"], int(objects is not None),
                 self._inspection(found or {}), limits,
                 *(base.get(k) if base else None for k in LAYOUT_KEYS + ALIGN_KEYS)),
            )
            tid = cur.lastrowid
            if objects is not None:
                prev_fields = None
                if field_renames and base:  # the editor renamed objects: their mapping goes with them
                    old_fields = {f["object_name"]: f for f in self._fields(conn, base["id"])}
                    prev_fields = {k: v for k, v in old_fields.items() if k not in field_renames.values()}
                    prev_fields.update({new: old_fields[old] for new, old in field_renames.items()
                                        if old in old_fields})
                self._store_fields(conn, tid, objects, base["id"] if base else None, prev_fields)
            pens = self._pen_note(conn, tid)
            log_change(conn, _uname(user), "template", name, action or ("new version" if prev else "upload"),
                       ("v%d" % prev["version"]) if prev else None, "v%d" % version,
                       note=filename + ("" if objects is not None else " (fields not read yet)")
                       + ("; unnamed text objects named %s" % ", ".join(renamed) if renamed else "")
                       + (("; " + note) if note else "") + (("; " + pens) if pens else "")
                       + (("; " + limits_note) if limits_note else ""))
            t = self._template(conn, tid)
        t["renamed"] = renamed
        return t

    @staticmethod
    def _carried_pen_limits(base: Optional[Dict], found: Optional[Dict]):
        """(pen_limits JSON for the new version or None, change-log note). The base's ranges are taken
        over only for settings the new file has unchanged (pen_tools.carry_limits)."""
        limits = (base or {}).get("pen_limits")
        insp = (base or {}).get("inspection")
        try:  # copy_from is a _template() dict (parsed), prev a raw row (JSON text)
            if isinstance(limits, str):
                limits = json.loads(limits)
            if isinstance(insp, str):
                insp = json.loads(insp)
        except ValueError:
            limits, insp = None, None
        if not isinstance(limits, dict) or not limits:
            return None, ""
        kept, dropped = pen_tools.carry_limits(limits, (insp or {}).get("pens"), (found or {}).get("pens"))
        notes = []
        if kept:
            notes.append("station pen ranges taken over from v%s" % base.get("version"))
        if dropped:
            notes.append("station pen ranges not taken over (pen settings changed or not read): %s"
                         % ", ".join(dropped))
        return (json.dumps(kept) if kept else None), "; ".join(notes)

    def _store_fields(self, conn, template_id: int, objects: List[Dict], prev_id: Optional[int],
                      prev_fields: Optional[Dict[str, Dict]] = None) -> None:
        if prev_fields is None:
            prev_fields = {f["object_name"]: f for f in self._fields(conn, prev_id)} if prev_id else {}
        seen = set()
        for o in objects:
            # One field per name: several objects of one name are filled together by the DLL, and an
            # agent before 0.8.7 lists each of them (the second would break the unique field name).
            if o["name"] in seen:
                continue
            seen.add(o["name"])
            p = prev_fields.get(o["name"], {})
            variable = None if o.get("variable") is None else int(bool(o["variable"]))
            # A placeholder designed into the text object ({tag}, DN{dn} PN{pn}) wins over the
            # mapping of the previous version: the designer changed it on purpose.
            source = fill_rules.from_placeholder_text(o.get("text")) or p.get("source_column")
            conn.execute(
                "INSERT INTO template_field (template_id, object_name, source_column, max_length, required,"
                " example, kind, charset, variable, default_value, units, fit_width)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (template_id, o["name"], source, p.get("max_length"), p.get("required", 1),
                 o.get("text") or p.get("example"), p.get("kind", "text"), p.get("charset"), variable,
                 p.get("default_value"), p.get("units"), p.get("fit_width")),
            )

    def reread_template_fields(self, template_id: int, user: Optional[Dict] = None) -> Dict:
        """Read the text objects of this version's .ezd again; the mapping of objects still there is kept.

        If an active version then has open problems it is deactivated (the queue must not use it).
        """
        with self.db.connect() as conn:
            t = self._template(conn, template_id)
        if t["file_missing"] or t["changed_on_disk"]:
            raise PortalError(409, "the .ezd file is missing or was changed outside the portal: upload it as a new version")
        with self.db.connect() as conn:
            # A version that has marked parts keeps its file exactly as it was: naming would save
            # it through the DLL, and the history would point at a file that is not the one marked.
            marked_with = conn.execute("SELECT 1 FROM mark_log WHERE template_id = ? LIMIT 1",
                                       (template_id,)).fetchone() is not None
        try:
            found = self.agent.inspect_template(t["ezd_file"], name_texts=not marked_with)
        except (AgentUnavailable, AgentRefused) as e:
            why = self._read_error(e)
            if why:  # the file, not the laser: say so (the version keeps the fields it had)
                raise PortalError(422, "the laser DLL cannot read this .ezd", why)
            raise PortalError(409, "the laser must be connected and Idle to read the fields (Station → Verbinden)", str(e))
        self._keep_lines(t["ezd_file"], found)  # after naming: hashed as the file now is
        if marked_with:
            unnamed = sum(1 for e in found.get("entities") or [] if not e.get("name") and e.get("text"))
            if unnamed:
                found["naming"] = ("%d unnamed text object(s) not named: this version has been marked with, so "
                                   "its .ezd stays as it is. Upload the .ezd again as a new version to name them."
                                   % unnamed)
        objects, renamed = found["objects"], found.get("renamed") or []
        with self._fields_lock, self.db.connect() as conn:
            keep = {f["object_name"]: f for f in self._fields(conn, template_id)}
            conn.execute("DELETE FROM template_field WHERE template_id = ?", (template_id,))
            self._store_fields(conn, template_id, objects, None, keep)
            # Names given to unnamed text objects are saved in the file: its new hash is the version's.
            # Nothing marked changes (those objects could not be filled before), so it stays this version.
            conn.execute("UPDATE template SET fields_read = 1, inspection = ?, file_hash = ?, read_error = NULL"
                         " WHERE id = ?", (self._inspection(found),
                                           file_hash(os.path.join(self.template_dir, t["ezd_file"])), template_id))
            t = self._template(conn, template_id)
            deactivated = False
            if t["active"] and t["problems"]:
                conn.execute("UPDATE template SET active = 0 WHERE id = ?", (template_id,))
                t = self._template(conn, template_id)
                deactivated = True
            before, after = set(keep), {o["name"] for o in objects}
            log_change(conn, _uname(user), "template", "%s v%d" % (t["name"], t["version"]), "fields",
                       sorted(before), sorted(after), note="read again from the .ezd"
                       + ("; unnamed text objects named %s" % ", ".join(renamed) if renamed else "")
                       + ("; deactivated (open problems)" if deactivated else ""))
        t["reread"] = {"added": sorted(after - before), "removed": sorted(before - after)}
        t["renamed"] = renamed
        return t

    def read_template_fields(self, template_id: Optional[int] = None) -> Dict:
        """Read the fields of templates uploaded while the laser was not connected.

        Runs on Connect, every 30 s in the background, and from the Templates screen. With a
        template_id, a laser that is not ready is an error; otherwise it just waits for the next try.
        """
        with self._fields_lock:
            with self.db.connect() as conn:
                # A file the DLL could not read is tried again only when asked (Felder lesen), not
                # every 30 s: each try reloads the station's job in the DLL.
                sql = ("SELECT id, name, version, ezd_file, file_hash FROM template WHERE fields_read = 0"
                       + ("" if template_id else " AND read_error IS NULL"))
                rows = [dict(r) for r in conn.execute(sql + (" AND id = ?" if template_id else "") + " ORDER BY id",
                                                      (template_id,) if template_id else ())]
            done = []
            for t in rows:
                if not os.path.isfile(os.path.join(self.template_dir, t["ezd_file"])):
                    continue
                path = os.path.join(self.template_dir, t["ezd_file"])
                if file_hash(path) != t["file_hash"]:
                    continue  # changed outside the portal: the Templates screen says so
                try:
                    found = self.agent.inspect_template(t["ezd_file"], name_texts=True)
                except (AgentUnavailable, AgentRefused) as e:
                    why = self._read_error(e)
                    if why:
                        self._set_read_error(t["id"], why)
                        log.warning("fields of %s cannot be read: %s", t["ezd_file"], why)
                        if template_id:
                            raise PortalError(422, "the laser DLL cannot read this .ezd", why)
                        continue
                    if template_id:
                        raise PortalError(409, "the laser must be connected and Idle to read the fields "
                                               "(Station → Verbinden)", str(e))
                    break
                objects, renamed = found["objects"], found.get("renamed") or []
                self._keep_lines(t["ezd_file"], found)
                with self.db.connect() as conn:
                    prev = conn.execute("SELECT id FROM template WHERE name = ? AND version < ? AND fields_read = 1"
                                        " ORDER BY version DESC LIMIT 1", (t["name"], t["version"])).fetchone()
                    self._store_fields(conn, t["id"], objects, prev["id"] if prev else None)
                    conn.execute("UPDATE template SET fields_read = 1, inspection = ?, file_hash = ?, read_error = NULL"
                                 " WHERE id = ?", (self._inspection(found), file_hash(path), t["id"]))
                    pens = self._pen_note(conn, t["id"])
                    log_change(conn, "system", "template", "%s v%d" % (t["name"], t["version"]), "fields", None,
                               sorted(o["name"] for o in objects), note="read from the .ezd"
                               + ("; unnamed text objects named %s" % ", ".join(renamed) if renamed else "")
                               + (("; " + pens) if pens else ""))
                self._apply_package_fields(t["id"])
                self._activate_if_asked(t["id"])
                done.append(t["id"])
                log.info("fields of %s read: %d object(s)", t["ezd_file"], len(objects))
            with self.db.connect() as conn:
                pending = conn.execute("SELECT COUNT(*) FROM template WHERE fields_read = 0").fetchone()[0]
        return {"read": done, "pending": pending}

    def _activate_if_asked(self, template_id: int) -> None:
        """Fields just read: activate the version if that was asked for while they were missing
        (see activate_template). With other problems it stays inactive; the Templates screen lists them."""
        with self.db.connect() as conn:
            r = conn.execute("SELECT activate_when_read FROM template WHERE id = ?", (template_id,)).fetchone()
            if not r or not r["activate_when_read"]:
                return
            conn.execute("UPDATE template SET activate_when_read = NULL WHERE id = ?", (template_id,))
        try:
            self.activate_template(template_id, {"username": r["activate_when_read"]},
                                   note="by itself, once its fields were read")
        except PortalError as e:
            log.info("template %s not activated after reading its fields: %s %s", template_id, e.message, e.detail or "")

    def _apply_package_fields(self, template_id: int) -> None:
        """The mapping of a package imported while the laser was not connected, now the fields are known."""
        with self.db.connect() as conn:
            r = conn.execute("SELECT package_fields FROM template WHERE id = ?", (template_id,)).fetchone()
            conn.execute("UPDATE template SET package_fields = NULL WHERE id = ?", (template_id,))
            t = self._template(conn, template_id)
        if not r or not r["package_fields"]:
            return
        try:
            updates = self._package_field_updates(t["fields"], json.loads(r["package_fields"]))
            if updates:
                self.update_fields(template_id, updates, None)
        except (ValueError, PortalError) as e:
            log.warning("field settings of the package for %s v%d not applied: %s", t["name"], t["version"], e)

    # -- template files: export / import ------------------------------------------------

    PACKAGE_FORMAT = "laserportal-template"

    def export_template(self, template_id: int) -> tuple:
        """One .zip: template.ezd and template.json (field mapping, plate layout, part types)."""
        with self.db.connect() as conn:
            t = self._template(conn, template_id)
            parts = [r["part_type"] for r in conn.execute(
                "SELECT part_type FROM part_template WHERE template_name = ? ORDER BY part_type", (t["name"],))]
            defs = self._variables(conn)
            linked = sorted({f["var_name"].lower() for f in t["fields"] if f.get("var_name")})
            # source_column: the name, for a 0.8.25 portal importing the package
            variables = [dict({k: defs[n][k] for k in ("name",) + VAR_KEYS}, source_column=defs[n]["name"])
                         for n in linked if n in defs]
        path = os.path.join(self.template_dir, t["ezd_file"])
        if t["file_missing"]:
            raise PortalError(409, "the .ezd file is missing from the template folder")
        with open(path, "rb") as f:
            ezd = f.read()
        meta = {
            "format": self.PACKAGE_FORMAT, "format_version": 1, "app_version": __version__,
            "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "name": t["name"], "version": t["version"],
            "ezd_file": "template.ezd", "ezd_sha256": hashlib.sha256(ezd).hexdigest(),
            "fields": [{k: self._stored(f, k) for k in ("object_name", "source_column", "max_length", "required",
                                                        "example", "kind", "charset", "variable") + FIELD_EXTRAS}
                       for f in t["fields"]],
            # The variables its fields are linked to ("@druck"): an import creates the missing ones.
            "variables": variables,
            "layout": {k: t.get(k) for k in LAYOUT_KEYS},
            "align": {k: t.get(k) for k in ALIGN_KEYS},
            "part_types": parts,
        }
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("template.json", json.dumps(meta, ensure_ascii=False, indent=2))
            z.writestr("template.ezd", ezd)
        return buf.getvalue(), "%s_v%d.zip" % (t["name"], t["version"])

    def import_template(self, data: bytes, user: Dict, name: Optional[str] = None,
                        assign_part_types: bool = False) -> Dict:
        """Load a template package as a new version (inactive), with its mapping and layout."""
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                meta = json.loads(z.read("template.json").decode("utf-8"))
                if not isinstance(meta, dict):
                    raise ValueError("template.json is not an object")
                ezd = z.read(str(meta.get("ezd_file") or "template.ezd"))
        except (zipfile.BadZipFile, KeyError, ValueError) as e:
            raise PortalError(422, "not a template package (.zip with template.json and the .ezd): %s" % e)
        # Its shape is checked before anything is stored, so a broken package is a 422, not a 500
        # with a half-imported version left behind.
        fields_ok = isinstance(meta.get("fields", []), list) and all(
            isinstance(f, dict) and isinstance(f.get("object_name"), str) for f in meta.get("fields", []))
        parts_ok = isinstance(meta.get("part_types", []), list) and all(
            isinstance(p, str) for p in meta.get("part_types", []))
        dicts_ok = all(isinstance(meta.get(k) or {}, dict) for k in ("layout", "align"))
        pkg_vars = meta.get("variables") or []
        vars_ok = isinstance(pkg_vars, list) and all(
            isinstance(v, dict) and isinstance(v.get("name"), str)
            and all(v.get(k) is None or isinstance(v.get(k), str) for k in VAR_KEYS) for v in pkg_vars)
        if not (fields_ok and parts_ok and dicts_ok and vars_ok) or not isinstance(name or meta.get("name"), str):
            raise PortalError(422, "the template package's template.json is damaged (name, fields, part_types, "
                                   "layout, align or variables)")
        for v in pkg_vars:  # checked before anything is stored, as the rest
            if not re.fullmatch(fill_rules.VAR_NAME_RE, v["name"].strip()):
                raise PortalError(422, "the template package's variable %r is not valid" % v["name"])
            self._check_var_name(v["name"].strip())
            self._check_field("variable " + v["name"], {k: v.get(k) for k in VAR_TYPE_KEYS})
        if len({v["name"].strip().lower() for v in pkg_vars}) < len(pkg_vars):
            raise PortalError(422, "the template package has the same variable twice")
        if meta.get("format") != self.PACKAGE_FORMAT:
            raise PortalError(422, "not a SickShitServer template package")
        if meta.get("ezd_sha256") and hashlib.sha256(ezd).hexdigest() != meta["ezd_sha256"]:
            raise PortalError(422, "the .ezd in the package does not match its checksum")
        t = self.upload_template(name or meta["name"], ezd, user)
        # The package's values are checked as they are stored (fields, layout, alignment, part
        # types), each in its own step: if one is refused, the version just made is taken away
        # again, so a bad package leaves nothing behind and a second try makes no second version.
        try:
            by_name = {f["object_name"]: f for f in meta.get("fields", [])}
            here = {f["object_name"] for f in t["fields"]}
            if t["fields_read"]:
                updates = self._package_field_updates(t["fields"], meta.get("fields", []))
                if updates:
                    self.update_fields(t["id"], updates, user)
            elif by_name:
                # Laser not connected: the fields are read later (read_template_fields), and the package's
                # mapping is applied then; until that, nothing can be said about its objects.
                here = set(by_name)
                with self.db.connect() as conn:
                    conn.execute("UPDATE template SET package_fields = ? WHERE id = ?",
                                 (json.dumps(meta.get("fields", []), ensure_ascii=False), t["id"]))
            layout = {k: v for k, v in (meta.get("layout") or {}).items() if k in LAYOUT_KEYS and v is not None}
            if layout:
                self.update_layout(t["id"], layout, user)
            a = meta.get("align") or {}
            if any(a.get(k) for k in ALIGN_KEYS):
                self.save_align(t["id"], {"dx": a.get("align_dx_mm"), "dy": a.get("align_dy_mm"),
                                          "angle": a.get("align_angle_deg"), "cx": a.get("align_cx_mm"),
                                          "cy": a.get("align_cy_mm")}, user)
            assigned = []
            if assign_part_types:
                for pt in meta.get("part_types", []):
                    self.assign_part_type(pt, t["name"], user)
                    assigned.append(pt)
        except PortalError:
            self._drop_new_version(t)
            raise
        pkg_report = self._import_variables(pkg_vars, user)
        with self.db.connect() as conn:
            out = self._template(conn, t["id"])
        out["import_report"] = {
            # Variables the package brought: created here, or kept as they are here (they differ).
            "variables_created": pkg_report["created"],
            "variables_differ": pkg_report["differ"],
            "from": "%s v%s" % (meta.get("name"), meta.get("version")),
            "objects_not_in_package": sorted(here - set(by_name)),
            "package_fields_not_in_ezd": sorted(set(by_name) - here),
            "part_types_in_package": meta.get("part_types", []),
            "part_types_assigned": assigned,
            # Laser not connected: the mapping is applied once the fields are read from the .ezd.
            "fields_pending": not t["fields_read"],
        }
        return out

    def _drop_new_version(self, t: Dict) -> None:
        """Take away a version that was only just created by an import that failed: nothing refers
        to it yet (no job, no mark). Its rows and its file go; older versions are not touched."""
        with self.db.connect() as conn:
            used = conn.execute("SELECT (SELECT COUNT(*) FROM job WHERE template_id = ?) + (SELECT COUNT(*) FROM batch"
                                " WHERE template_id = ?) + (SELECT COUNT(*) FROM template WHERE id = ? AND active = 1)",
                                (t["id"], t["id"], t["id"])).fetchone()[0]
            if used:
                return  # never the case for a new version; nothing in use is ever removed
            conn.execute("DELETE FROM template_field WHERE template_id = ?", (t["id"],))
            conn.execute("DELETE FROM template WHERE id = ?", (t["id"],))
        for path in (os.path.join(self.template_dir, t["ezd_file"]),
                     os.path.join(self.template_dir, t["ezd_file"]) + self.LINES_SUFFIX):
            try:
                os.remove(path)
            except OSError:
                pass
        log.info("template %s v%s removed again: its package was refused", t["name"], t["version"])

    @staticmethod
    def _package_field_updates(fields: List[Dict], package: List[Dict]) -> List[Dict]:
        """update_fields entries that give the template's FIELDS a package's settings."""
        by_name = {f["object_name"]: f for f in package if isinstance(f, dict)}
        updates = []
        for f in fields:
            m = by_name.get(f["object_name"])
            if m is None:
                continue
            u = {k: m.get(k) for k in ("max_length", "required", "kind", "charset") + FIELD_EXTRAS if k in m}
            if not f["source_column"] and m.get("source_column"):  # a placeholder in the .ezd still wins
                u["source_column"] = m["source_column"]
            if f["variable"] is None and m.get("variable") is not None:
                u["variable"] = m["variable"]
            u["object_name"] = f["object_name"]
            updates.append(u)
        return updates

    def update_fields(self, template_id: int, fields: List[Dict], user: Optional[Dict] = None) -> Dict:
        allowed = ("source_column", "max_length", "required", "example", "kind", "charset", "variable") + FIELD_EXTRAS
        with self.db.connect() as conn:
            t = self._template(conn, template_id)
            # As stored: a field linked to a variable keeps "@name" (not the variable's source) here.
            by_name = {f["object_name"]: {k: self._stored(f, k) for k in f} for f in t["fields"]}
            subject = "%s v%d" % (t["name"], t["version"])
            before = t["problems"]
            for f in fields:
                if f.get("object_name") not in by_name:
                    raise PortalError(422, "no text object %r in this template" % f.get("object_name"))
                sets = {k: f[k] for k in allowed if k in f}
                if not sets:
                    continue
                self._check_field(f["object_name"], sets)
                conn.execute(
                    "UPDATE template_field SET %s WHERE template_id = ? AND object_name = ?"
                    % ", ".join("%s = ?" % k for k in sets),
                    list(sets.values()) + [template_id, f["object_name"]],
                )
                old = by_name[f["object_name"]]
                for k, v in sets.items():
                    if old.get(k) != v:
                        log_change(conn, _uname(user), "template", subject, "%s.%s" % (f["object_name"], k),
                                   old.get(k), v)
            t = self._template(conn, template_id)
            if t["active"]:   # marked with at once: a source that cannot be filled is not stored
                given = {f["object_name"] for f in fields if f.get("source_column")}
                bad = {k: v for k, v in t["problems"].items() if k in given and k not in before}
                if bad:
                    raise PortalError(422, "this version is in use: the change is not saved", bad)
            return t

    @staticmethod
    def _check_field(name: str, sets: Dict) -> None:
        """Refuse field settings that would break later: every job, the Orders screen or the database."""
        for k in ("required", "kind"):  # NOT NULL columns (variable may be None: "not confirmed yet")
            if k in sets and sets[k] is None:
                raise PortalError(422, "%s: %s must be set" % (name, k))
        if "kind" in sets and sets["kind"] not in KINDS:
            raise PortalError(422, "%s: kind must be one of %s" % (name, ", ".join(KINDS)))
        if sets.get("charset"):
            try:
                re.compile(sets["charset"])
            except (re.error, TypeError) as e:
                raise PortalError(422, "%s: allowed characters are not a valid pattern: %s" % (name, e))
        if sets.get("max_length") is not None:
            try:
                ok = int(sets["max_length"]) >= 0
            except (TypeError, ValueError):
                ok = False
            if not ok:
                raise PortalError(422, "%s: max_length must be a whole number >= 0" % name)
        if sets.get("fit_width") is not None:
            try:
                ok = 0 < float(sets["fit_width"]) < 1000
            except (TypeError, ValueError):
                ok = False
            if not ok:
                raise PortalError(422, "%s: the fixed width must be a number of mm above 0" % name)
        for k in ("default_value", "units"):
            if sets.get(k) is not None and not isinstance(sets[k], str):
                raise PortalError(422, "%s: %s must be text" % (name, k))
        if sets.get("default_value") and ("{" in sets["default_value"] or "}" in sets["default_value"]):
            why = fill_rules.check("=" + sets["default_value"])
            if why:
                raise PortalError(422, "%s: default value: %s" % (name, why))
        src = sets.get("source_column")
        if src is not None and not isinstance(src, str):
            raise PortalError(422, "%s: source_column must be text" % name)
        # A =composed value with a mistake may be saved (work in progress): activation refuses it,
        # and every reader of it (fill.names_used / fill.fill) copes with it until then.

    def update_layout(self, template_id: int, layout: Dict, user: Optional[Dict] = None) -> Dict:
        """Plate size and gap (mm), optionally the jig's columns and rows: for several plates per run."""
        vals = {}
        for k in LAYOUT_KEYS:
            v = layout.get(k)
            if v in ("", None):
                vals[k] = None
                continue
            try:
                v = float(v) if k.endswith("_mm") else int(v)
            except (TypeError, ValueError, OverflowError):
                raise PortalError(422, "%s must be a number" % k)
            self._finite(k, v)
            if v > 10000:
                raise PortalError(422, "%s is beyond %d" % (k, 10000))
            if v < 0 or (v == 0 and k != "gap_mm"):
                raise PortalError(422, "%s must be greater than 0" % k)
            vals[k] = v
        with self.db.connect() as conn:
            old = self._template(conn, template_id)
            conn.execute("UPDATE template SET %s WHERE id = ?" % ", ".join("%s = ?" % k for k in vals),
                         list(vals.values()) + [template_id])
            for k, v in vals.items():
                if old.get(k) != v:
                    log_change(conn, _uname(user), "template", "%s v%d" % (old["name"], old["version"]),
                               "layout." + k, old.get(k), v)
            t = self._template(conn, template_id)
        try:
            t["layout"] = self._layout(t)
        except PortalError as e:
            t["layout_error"] = e.message
        return t

    @staticmethod
    def template_align(t: Dict) -> Dict[str, float]:
        return {"dx": t.get("align_dx_mm") or 0.0, "dy": t.get("align_dy_mm") or 0.0,
                "angle": t.get("align_angle_deg") or 0.0, "cx": t.get("align_cx_mm") or 0.0,
                "cy": t.get("align_cy_mm") or 0.0}

    def save_align(self, template_id: int, align: Dict, user: Optional[Dict] = None) -> Dict:
        """Keep an alignment as the template's default (the jig needs aligning only once)."""
        cols = {"dx": "align_dx_mm", "dy": "align_dy_mm", "angle": "align_angle_deg",
                "cx": "align_cx_mm", "cy": "align_cy_mm"}
        vals = {}
        for k, col in cols.items():
            if align.get(k) is not None:
                try:
                    vals[col] = float(align[k])
                except (TypeError, ValueError):
                    raise PortalError(422, "%s must be a number" % k)
                self._finite(k, vals[col])   # infinity in the database breaks every page with templates
                limit = 45.0 if k == "angle" else 50.0 if k in ("dx", "dy") else 1000.0   # as the agent's
                if abs(vals[col]) > limit:
                    raise PortalError(422, "%s is beyond %g" % (k, limit))
        with self.db.connect() as conn:
            old = self._template(conn, template_id)
            if vals:
                conn.execute("UPDATE template SET %s WHERE id = ?" % ", ".join("%s = ?" % c for c in vals),
                             list(vals.values()) + [template_id])
                log_change(conn, _uname(user), "template", "%s v%d" % (old["name"], old["version"]), "align",
                           {c: old.get(c) for c in vals}, vals)
            return self._template(conn, template_id)

    def align(self, values: Dict) -> Dict:
        """Nudge the alignment of the job loaded on the station (red light shows it)."""
        for k, v in values.items():
            self._finite(k, v)
        with self._load_lock:
            self._not_measuring()
            return self._agent(self.agent.align, values)

    @staticmethod
    def _finite(what: str, v) -> None:
        if isinstance(v, float) and not math.isfinite(v):
            raise PortalError(422, "%s must be a finite number" % what)

    # -- the camera measures: it moves the layout and switches the red light meanwhile

    def begin_measuring(self) -> int:
        """The camera takes the laser for a measurement; returns the count of Stops so far. Under the
        load lock: a mark being fired or a job being loaded is finished first."""
        with self._load_lock:
            self.camera_measuring = True
            return self.stop_count

    def end_measuring(self) -> None:
        self.camera_measuring = False

    def _not_measuring(self) -> None:
        """Refuses what would fire with, or change, the camera's temporary alignment."""
        if self.camera_measuring:
            raise PortalError(409, "the camera is measuring: wait until it is done, or press Stop")

    def _count_stop(self) -> None:
        with self._stop_count_lock:
            self.stop_count += 1

    def save_pen_limits(self, template_id: int, limits: Dict, user: Optional[Dict] = None) -> Dict:
        """The ranges in which the station may change this template's pen settings for a run:
        {"1": {"power": [60, 90], "speed": [500, 1500]}}. A pen or setting left out cannot be changed."""
        if not isinstance(limits, dict):
            raise PortalError(422, "pen ranges must be an object: pen number -> setting -> [from, to]")
        with self.db.connect() as conn:
            t = self._template(conn, template_id)
            pens = {r["no"]: r for r in t["pen_table"]}
            clean: Dict[str, Dict[str, list]] = {}
            for k, fields_ in limits.items():
                try:
                    no = int(k)
                except (TypeError, ValueError):
                    raise PortalError(422, "pen %r is not a number" % (k,))
                if no not in pens:
                    raise PortalError(422, "pen %d is not used in this template version" % no)
                if pens[no].get("disabled"):
                    raise PortalError(422, "pen %d is switched off in the template: it cannot be adjusted" % no)
                if not isinstance(fields_, dict):
                    raise PortalError(422, "pen %d: ranges must be an object" % no)
                out = {}
                for f, rng in fields_.items():
                    if rng is None:
                        continue
                    if not isinstance(rng, (list, tuple)) or len(rng) != 2:
                        raise PortalError(422, "pen %d %s: give a range [from, to]" % (no, f))
                    try:
                        lo, hi = pen_rules.clean(f, rng[0]), pen_rules.clean(f, rng[1])
                    except ValueError as e:
                        raise PortalError(422, "pen %d: %s" % (no, e))
                    if lo > hi:
                        raise PortalError(422, "pen %d %s: from %g is above to %g" % (no, f, lo, hi))
                    if lo < hi:  # a range of one value changes nothing
                        out[f] = [lo, hi]
                if out:
                    clean[str(no)] = out
            before = t["pen_limits"]
            conn.execute("UPDATE template SET pen_limits = ? WHERE id = ?",
                         (json.dumps(clean) if clean else None, template_id))
            if clean != before:
                log_change(conn, _uname(user), "template", "%s v%d" % (t["name"], t["version"]), "pen ranges",
                           before or None, clean or None)
            return self._template(conn, template_id)

    def _loaded_template(self, st: Dict) -> Dict:
        """The template of the job or run loaded on the agent."""
        key = (st.get("job") or {}).get("job_id") or ""
        if key.startswith("B"):
            return self.get_batch(int(key[1:]))["template"]
        if key.isdigit():
            return self.get_job(int(key))["template"]
        raise PortalError(409, "no job loaded")

    def set_pens(self, pens: Dict, user: Optional[Dict] = None) -> Dict:
        """Change pen settings of the job loaded on the station for this run, within the template's
        ranges; settings left out go back to the template's. The red light is switched off first."""
        with self._load_lock:  # the loaded job must not change under this check
            self._not_measuring()
            st = self._agent(self.agent.status)
            if st["state"] not in (S.LOADED, S.PREVIEW):
                raise PortalError(409, "load a job on the station first")
            t = self._loaded_template(st)
            allowed = {str(p["no"]): p for p in t["pen_adjust"]}
            try:
                want = pen_rules.clean_request(pens or {})
            except ValueError as e:
                raise PortalError(422, str(e))
            send: Dict[str, Dict[str, float]] = {}
            for no, vals in want.items():
                spec = allowed.get(str(no))
                for f, v in vals.items():
                    rng = (spec or {}).get("limits", {}).get(f)
                    if v == (spec or {}).get("params", {}).get(f):
                        continue  # the template's own value: nothing to change
                    if not rng:
                        raise PortalError(422, "pen %d %s cannot be changed at the station (no range set on the "
                                               "Templates screen)" % (no, f))
                    if not pen_rules.in_range(v, rng):
                        raise PortalError(422, "pen %d %s must be %g..%g" % (no, f, rng[0], rng[1]))
                    send.setdefault(str(no), {})[f] = v
            if st["state"] == S.PREVIEW:
                self._agent(self.agent.preview_stop)
            out = self._agent(self.agent.set_pens, send)
        log.info("pens for the loaded job set by %s: %s", _uname(user), send or "as in the template")
        return out

    @staticmethod
    def _activation_problems(t: Dict) -> Dict[str, str]:
        """What stops this template version from being activated (empty = ready). Keys: "file",
        "fields" or a text object's name."""
        problems: Dict[str, str] = {}
        if t["file_missing"]:
            problems["file"] = "the .ezd file is missing from the template folder"
        elif t["changed_on_disk"]:
            problems["file"] = "the .ezd file was changed outside the portal; upload it as a new version"
        if not t["fields_read"] and t.get("read_error"):
            problems["fields"] = ("the laser DLL cannot read this .ezd (%s): open it in SIC Laser PC, save it "
                                  "and upload it again" % t["read_error"])
        elif not t["fields_read"]:
            problems["fields"] = ("the fields have not been read from the .ezd yet: connect the laser "
                                  "(Station → Verbinden), they are then read automatically")
        elif not t["fields"]:
            problems["fields"] = ("the template has no named text objects: name the texts in SIC Laser PC "
                                  "(object name) and upload the file again")
        for f in t["fields"]:
            if not f["source_column"]:
                continue  # fixed text: marked as it is in the .ezd, nothing to fill or confirm
            if f.get("var_missing"):
                problems[f["object_name"]] = ("there is no variable %s (any more): create it, or give the "
                                              "field another source" % f["var_name"])
            elif fill_rules.check(f["source_column"]):
                problems[f["object_name"]] = fill_rules.check(f["source_column"])
            elif f["variable"] is None:
                problems[f["object_name"]] = "confirm this is not a serial/date object filled by SIC Laser PC"
            elif f["variable"]:
                problems[f["object_name"]] = ("filled by SIC Laser PC itself (serial/date); change it to plain "
                                              "named text in SIC Laser PC first")
        return problems

    def activate_template(self, template_id: int, user: Optional[Dict] = None, note: Optional[str] = None) -> Dict:
        with self.db.connect() as conn:
            t = self._template(conn, template_id)
            problems = self._activation_problems(t)
            if set(problems) == {"fields"} and not t["fields_read"] and not t.get("read_error"):
                # Only the fields are missing, and they are read once the laser is connected: done
                # then, by itself (read_template_fields), instead of being forgotten.
                if t.get("activate_when_read") != _uname(user):
                    conn.execute("UPDATE template SET activate_when_read = ? WHERE id = ?", (_uname(user), template_id))
                    log_change(conn, _uname(user), "template", "%s v%d" % (t["name"], t["version"]),
                               "activate_when_read", None, True, note="activated once its fields are read")
                return self._template(conn, template_id)
            if problems:
                raise PortalError(422, "template cannot be activated", problems)
            was = conn.execute("SELECT version FROM template WHERE name = ? AND active = 1", (t["name"],)).fetchone()
            conn.execute("UPDATE template SET active = 0 WHERE name = ?", (t["name"],))
            conn.execute("UPDATE template SET active = 1, activate_when_read = NULL WHERE id = ?", (template_id,))
            if not was or was["version"] != t["version"]:
                log_change(conn, _uname(user), "template", t["name"], "active",
                           ("v%d" % was["version"]) if was else None, "v%d" % t["version"], note=note)
            return self._template(conn, template_id)

    def assign_part_type(self, part_type: str, template_name: str, user: Optional[Dict] = None) -> None:
        """Add a part/template pair (a part may use several templates)."""
        part_type = str(part_type or "").strip()
        if not part_type:
            raise PortalError(422, "give the part type")
        with self.db.connect() as conn:
            if not conn.execute("SELECT 1 FROM template WHERE name = ?", (template_name,)).fetchone():
                raise PortalError(404, "no template named %r" % template_name)
            if conn.execute("INSERT OR IGNORE INTO part_template (part_type, template_name) VALUES (?, ?)",
                            (part_type, template_name)).rowcount:
                log_change(conn, _uname(user), "template", template_name, "part_type", None, part_type,
                           note="part assigned")

    def remove_part_type(self, part_type: str, template_name: str, user: Optional[Dict] = None) -> None:
        with self.db.connect() as conn:
            if not conn.execute("DELETE FROM part_template WHERE part_type = ? AND template_name = ?",
                                (part_type, template_name)).rowcount:
                raise PortalError(404, "part type %r is not assigned to template %r" % (part_type, template_name))
            log_change(conn, _uname(user), "template", template_name, "part_type", part_type, None,
                       note="part removed")

    @staticmethod
    def _part_templates(conn, part_type: Optional[str]) -> List[str]:
        if not part_type:
            return []
        return [r["template_name"] for r in conn.execute(
            "SELECT template_name FROM part_template WHERE part_type = ? ORDER BY template_name", (part_type,))]

    def _part_only(self, conn, part_type: Optional[str]) -> Optional[str]:
        names = self._part_templates(conn, part_type)
        return names[0] if len(names) == 1 else None

    def _effective_name(self, conn, ref: str, rec) -> Optional[str]:
        """The template an item is marked with: once, item, order, the part's only template."""
        q = conn.execute("SELECT template_name, once_template_name FROM queue_item WHERE ref = ?", (ref,)).fetchone()
        op = conn.execute("SELECT template_name FROM order_plan WHERE order_no = ?", (rec.order_no,)).fetchone()
        return P.effective_template(q["once_template_name"] if q else None, q["template_name"] if q else None,
                                    op["template_name"] if op else None, self._part_only(conn, rec.part_type))

    @staticmethod
    def units_of(f: Dict) -> List[str]:
        """A field's units, the default first ("bar, barg" -> ["bar", "barg"])."""
        return [u.strip() for u in str(f.get("units") or "").split(",") if u.strip()]

    @staticmethod
    def _reads(f: Dict) -> List[str]:
        """The value columns a field reads (no date names, not the order number and the like)."""
        if f.get("var_missing"):
            return []  # "@name" is no column; activation refuses the field
        src = f.get("source_column")
        dates = fill_rules.date_names(src)
        return [n for n in fill_rules.names_used(src) if n not in dates and n not in BASE_KEYS]

    @classmethod
    def unit_columns(cls, fields: List[Dict]) -> Dict[str, str]:
        """Object name -> the column in which a position says the unit of that field's value.

        Named after the value's column ("druck_einheit" for the value druck): the unit belongs to the
        value and stays with it when the template or the field's name changes. After the text object
        only where no single value is read, or another field reads the same value in other units."""
        out: Dict[str, str] = {}
        units_by: Dict[str, frozenset] = {}
        for f in cls.filled(fields):
            units = frozenset(cls.units_of(f))
            if not units or f.get("var_missing"):
                continue
            read = cls._reads(f)
            base = read[0] if len(read) == 1 and units_by.setdefault(read[0], units) == units else f["object_name"]
            out[f["object_name"]] = "%s_einheit" % base
        return out

    @classmethod
    def _unit_chosen(cls, f: Dict, column: str, record: Dict[str, str]) -> str:
        """The unit a position has for a field: in its own column, under the text object's name (up to
        0.8.28), or the one given with the value for another field. One this field does not have is
        asked for (missing_of)."""
        read = cls._reads(f)
        names = [column, "%s_einheit" % f["object_name"]] + (["%s_einheit" % read[0]] if len(read) == 1 else [])
        return next((v for v in (str(record.get(n) or "").strip() for n in names) if v), "")

    @classmethod
    def _unit_written(cls, f: Dict, text: str) -> str:
        """The field's unit a text ends with already ("300 barg"), or ""."""
        return max((u for u in cls.units_of(f) if text.rstrip().endswith(u)), key=len, default="")

    @classmethod
    def _record(cls, fields: List[Dict], record: Dict[str, str]) -> Dict[str, str]:
        """The record with the values of variables under the variable's own spelling: their names are
        not case-sensitive, columns are (an order imported with "Druck" for the variable druck). A
        column of the right spelling that is there but empty stays empty: missing_of asks."""
        out = record
        for f in fields:
            name = None if f.get("var_missing") else f.get("var_name")
            for key in (name, name + "_einheit") if name else ():
                other = None if key in record else cls._respelled(record, key)
                if other is not None:
                    out = dict(out, **{key: record[other]})
        return out

    @staticmethod
    def _respelled(record: Dict[str, str], key: str) -> Optional[str]:
        """The column that is KEY in other capitals and has a value."""
        return next((k for k in record if k != key and k.lower() == key.lower() and str(record[k] or "").strip()), None)

    @classmethod
    def _text(cls, f: Dict, record: Dict[str, str]) -> Tuple[str, bool]:
        """A field's text without its unit, and whether all it reads has a value. The default value
        stands in when none has."""
        read = cls._reads(f)
        empty = [c for c in read if not str(record.get(c) or "").strip()]
        text = fill_rules.fill(f["source_column"], record)[0]
        if str(f.get("default_value") or "").strip() and (not text.strip() or (read and len(empty) == len(read))):
            return fill_rules.fill_default(f["default_value"], record), True
        return text, not empty

    @classmethod
    def missing_of(cls, fields: List[Dict], record: Dict[str, str], unclear_only: bool = False) -> List[str]:
        """The columns a position still has to fill in: required values without a value, the rest of a
        text of several values of which some are there, and a unit that is not one of the field's (any
        more) or not the one written with the value: it is asked for, never replaced by another.

        UNCLEAR_ONLY: only what the finished text does not show (a required text that is empty
        altogether is refused by the field check anyway)."""
        out: List[str] = []
        given, record, cols = record, cls._record(fields, record), cls.unit_columns(fields)
        for f in cls.filled(fields):
            if f.get("var_missing"):
                continue
            read = cls._reads(f)
            empty = [c for c in read if not str(record.get(c) or "").strip()]
            default = bool(str(f.get("default_value") or "").strip())
            text, col = cls._text(f, record)[0], cols.get(f["object_name"])
            shown = bool(text.strip())
            if not empty:
                ask = False
            elif default:
                ask = len(empty) < len(read)
            elif f.get("required"):
                ask = shown or not unclear_only
            else:
                ask = shown and bool(col)   # a text with a unit, which is not added to half a text
            if ask:
                out += [c for c in empty if c not in out]
            name = f.get("var_name")
            if name and name in given and not str(given[name] or "").strip() and cls._respelled(given, name) and name not in out:
                out.append(name)   # empty on purpose, or is it the value in the other spelling?
            chosen = cls._unit_chosen(f, col, record) if text.strip() else ""
            written = cls._unit_written(f, text) if chosen else ""
            if chosen and (chosen not in cls.units_of(f) or (written and written != chosen)) and col not in out:
                out.append(col)
        return out

    @classmethod
    def _refuse_unclear(cls, fields: List[Dict], record: Dict[str, str], what: str) -> None:
        """Nothing is loaded or marked with a text somebody still has to decide about."""
        for f in cls.filled(fields):
            broken = "no variable %s" % f["var_name"] if f.get("var_missing") else fill_rules.check(f["source_column"])
            if broken:
                raise PortalError(422, "the template's field %s has no usable source: %s" % (f["object_name"], broken))
        cols = cls.missing_of(fields, record, unclear_only=True)
        if cols:
            raise PortalError(422, "%s: fill in or choose %s" % (what, ", ".join(cols)))

    @classmethod
    def _columns_of(cls, fields: List[Dict], required_only: bool = False) -> List[str]:
        cols, units = [], cls.unit_columns(fields)
        for f in fields:
            if not f.get("source_column"):
                continue
            # A field with a default value is never missing: the default fills it.
            if required_only and (not f.get("required") or str(f.get("default_value") or "").strip()):
                continue
            cols += [n for n in cls._reads(f) if n not in cols]
            col = units.get(f["object_name"])
            if not required_only and len(cls.units_of(f)) > 1 and col and col not in cols:
                cols.append(col)
        return cols

    def template_info(self, name: str) -> Dict:
        """What to ask for with a position of this template (active, else newest version): "columns",
        "choices" (unit column -> its units), "unit_of" (unit column -> the value it belongs to, so
        both are asked for in one field), "unit_old" (the name a unit column had up to 0.8.28 -> its
        name now), "units" (every unit column, also with one unit only), "defaults" (values that may
        be left empty: the default is marked)."""
        with self.db.connect() as conn:
            t = self._active_template(conn, name)
            if t is None:
                r = conn.execute("SELECT id FROM template WHERE name = ? ORDER BY version DESC LIMIT 1",
                                 (name,)).fetchone()
                if r is None:
                    raise PortalError(404, "no template named %r" % name)
                t = self._template(conn, r["id"])
        fields, unit_of = t["fields"], self._unit_of(t["fields"])
        names, cols = self.unit_columns(fields), self._columns_of(fields)
        strict = {c for f in self.filled(fields) if not str(f.get("default_value") or "").strip()
                  or len(self._reads(f)) > 1 for c in self._reads(f)}
        return {"columns": cols, "choices": self._choices(fields), "unit_of": unit_of,
                "unit_old": {"%s_einheit" % o: c for o, c in names.items()
                             if c in unit_of and c != "%s_einheit" % o and "%s_einheit" % o not in cols},
                "units": self._choices(fields, 1),
                "defaults": [c for c in cols if c not in strict and c not in names.values()]}

    @classmethod
    def _choices(cls, fields: List[Dict], least: int = 2) -> Dict[str, List[str]]:
        """Unit column -> the units to choose from, of the fields with at least LEAST units."""
        names, out = cls.unit_columns(fields), {}
        for f in cls.filled(fields):
            if f["object_name"] in names and len(cls.units_of(f)) >= least:
                out.setdefault(names[f["object_name"]], cls.units_of(f))
        return out

    @classmethod
    def _unit_of(cls, fields: List[Dict]) -> Dict[str, str]:
        """Unit column -> the value column it belongs to. Left out: a unit of a text composed of
        several columns, and a second unit for the same column."""
        names = cls.unit_columns(fields)
        units = {names[f["object_name"]] for f in cls.filled(fields) if f["object_name"] in names and len(cls.units_of(f)) > 1}
        out: Dict[str, str] = {}
        for f in cls.filled(fields):
            col, read = names.get(f["object_name"]), cls._reads(f)
            if col not in units or col in out or len(cls.units_of(f)) < 2:
                continue
            if len(read) == 1 and read[0] not in units and read[0] not in out.values():
                out[col] = read[0]
        return out

    def parts(self) -> List[Dict]:
        """Known part types with their templates (pairs, plus parts used on orders)."""
        out: Dict[str, List[str]] = {}
        with self.db.connect() as conn:
            for r in conn.execute("SELECT part_type, template_name FROM part_template ORDER BY part_type, template_name"):
                out.setdefault(r["part_type"], []).append(r["template_name"])
            for r in conn.execute("SELECT DISTINCT part_type FROM source_item WHERE part_type != ''"):
                out.setdefault(r["part_type"], [])
        return [{"part_type": k, "templates": out[k]} for k in sorted(out)]

    def _active_template(self, conn, name: str) -> Optional[Dict]:
        r = conn.execute("SELECT id FROM template WHERE name = ? AND active = 1", (name,)).fetchone()
        return self._template(conn, r["id"]) if r else None

    @staticmethod
    def filled(fields: List[Dict]) -> List[Dict]:
        """The fields the portal fills. A text object without a source is fixed text: it is marked
        as designed in the .ezd, gets no value and is not asked for with an order."""
        return [f for f in fields if f.get("source_column")]

    @classmethod
    def fill_values(cls, fields: List[Dict], record: Dict[str, str]) -> Dict[str, str]:
        """Template field values from one source record (common/fill.py: column or =composed); an
        empty one takes the field's default value; then the unit (the position's choice in the
        unit column, else the first) after a space, unless the value ends with one already or a part
        of the text has no value yet. What is not clear is not decided here: missing_of."""
        out = {}
        record, cols = cls._record(fields, record), cls.unit_columns(fields)
        for f in cls.filled(fields):
            v, whole = cls._text(f, record)
            units = cls.units_of(f)
            if units and whole and v.strip() and not cls._unit_written(f, v):
                v = "%s %s" % (v.rstrip(), cls._unit_chosen(f, cols.get(f["object_name"], ""), record) or units[0])
            out[f["object_name"]] = v
        return out

    @classmethod
    def typed_values(cls, fields: List[Dict], values: Dict[str, str], units: Optional[Dict[str, str]] = None) -> Dict[str, str]:
        """Texts typed by hand (object name -> text), completed as a position's are: an empty one
        takes the default value, one without a unit the one chosen in UNITS, else the field's first."""
        out = dict(values)
        for f in cls.filled(fields):
            v = str(values.get(f["object_name"]) or "")
            if not v.strip() and str(f.get("default_value") or "").strip():
                v = fill_rules.fill_default(f["default_value"], {})
            if v.strip() and cls.units_of(f) and not cls._unit_written(f, v):
                unit = str((units or {}).get(f["object_name"]) or "").strip() or cls.units_of(f)[0]
                if unit not in cls.units_of(f):
                    raise PortalError(422, "field validation failed", {f["object_name"]: ["no unit %s" % unit]})
                v = "%s %s" % (v.rstrip(), unit)
            if v.strip() or f["object_name"] in out:
                out[f["object_name"]] = v
        return out

    @classmethod
    def _specs(cls, fields: List[Dict]) -> List[FieldSpec]:
        return [FieldSpec(f["object_name"], f["max_length"], bool(f["required"]), f["kind"], f["charset"],
                          f.get("fit_width") or None)
                for f in cls.filled(fields)]

    # ================================================================ queue and jobs

    def queue(self, text: str = "") -> Dict:
        try:
            records = self.source.search(text)
        except SourceUnavailable as e:
            # Section 9: manual entry keeps working when the source database is down.
            return {"source": self.source.name, "source_ok": False, "error": str(e), "records": []}
        with self.db.connect() as conn:
            out = []
            for r in records:
                j = conn.execute("SELECT id, status FROM job WHERE source_ref = ? AND status != 'Cancelled' "
                                 "ORDER BY id DESC LIMIT 1", (r.ref,)).fetchone()
                name = self._effective_name(conn, r.ref, r)
                pt = conn.execute("SELECT id FROM template WHERE name = ? AND active = 1", (name,)).fetchone() \
                    if name else None
                out.append({"ref": r.ref, "order_no": r.order_no, "position": r.position,
                            "part_type": r.part_type, "values": r.values,
                            "default_template_id": pt["id"] if pt else None,
                            "job_id": j["id"] if j else None, "job_status": j["status"] if j else None})
        return {"source": self.source.name, "source_ok": True, "error": None, "records": out}

    def job_from_source(self, ref: str, user: Dict, template_id: Optional[int] = None) -> Dict:
        try:
            rec = self.source.get(ref)
        except SourceUnavailable as e:
            raise PortalError(503, "source database unreachable; use manual entry", str(e))
        if rec is None:
            raise PortalError(404, "no source record %r" % ref)
        with self.db.connect() as conn:
            if template_id is not None:
                # Chosen on the Queue screen: any active template, whatever the part type.
                t = self._template(conn, template_id)
                if not t["active"]:
                    raise PortalError(409, "template %s v%d is not the active version" % (t["name"], t["version"]))
            else:
                # The item's effective template (queue, order, or the part's only template).
                name = self._effective_name(conn, ref, rec)
                if name is None:
                    if len(self._part_templates(conn, rec.part_type)) > 1:
                        raise PortalError(409, "part type %r has several templates; choose one" % rec.part_type)
                    raise PortalError(409, "no template assigned to part type %r; choose one" % rec.part_type)
                t = self._active_template(conn, name)
                if t is None:
                    raise PortalError(409, "template %r has no active version" % name)
            values = self.fill_values(t["fields"], rec.values)
            # Look up and create as one step: two people opening the same position at the same
            # moment must get the same job, not two open ones.
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT id, status FROM job WHERE source_ref = ? AND template_id = ? AND status != 'Cancelled' "
                "ORDER BY id DESC LIMIT 1", (ref, t["id"])).fetchone()
            if existing:
                job_id = existing["id"]
                if existing["status"] in ("Open", "Failed"):
                    # Not marked yet: take the source's current values. Every attempt's log
                    # entry keeps the exact strings it was marked with anyway.
                    conn.execute("UPDATE job SET field_values = ? WHERE id = ?", (json.dumps(values), job_id))
            else:
                job_id = conn.execute(
                    "INSERT INTO job (source_ref, order_no, position, part_type, template_id, field_values, status,"
                    " manual, created_by, created_at) VALUES (?, ?, ?, ?, ?, ?, 'Open', 0, ?, ?)",
                    (ref, rec.order_no, rec.position, rec.part_type, t["id"], json.dumps(values),
                     user["username"], time.time()),
                ).lastrowid
        return self.get_job(job_id)

    def manual_job(self, template_id: int, values: Dict[str, str], order_no: str, user: Dict,
                   units: Optional[Dict[str, str]] = None) -> Dict:
        with self.db.connect() as conn:
            t = self._template(conn, template_id)
            if not t["active"]:
                raise PortalError(409, "template version is not active")
            values = self.typed_values(t["fields"], values, units)
            check = validate_fields(values, self._specs(t["fields"]))
            if not check.ok:
                raise PortalError(422, "field validation failed", check.errors)
            job_id = conn.execute(
                "INSERT INTO job (source_ref, order_no, position, part_type, template_id, field_values, status,"
                " manual, created_by, created_at) VALUES (NULL, ?, NULL, NULL, ?, ?, 'Open', 1, ?, ?)",
                (order_no or None, template_id, json.dumps(values), user["username"], time.time()),
            ).lastrowid
        return self.get_job(job_id)

    TEST_VALUES = {"TAG": "TEST", "DN": "DN50 PN40"}

    def test_job(self, user: Dict) -> Dict:
        """A logged job on the test template (made by the DLL if missing), for trying the laser.

        The test template need not be active: it never appears in the queue.
        """
        with self.db.connect() as conn:
            ids = [r["id"] for r in conn.execute("SELECT id FROM template WHERE name = 'test' AND fields_read = 1"
                                                 " ORDER BY version DESC")]
            usable = [t for t in (self._template(conn, i) for i in ids)
                      if t["fields"] and not t["file_missing"] and not t["changed_on_disk"]]
        t = usable[0] if usable else self.create_test_template(user)
        values = {f["object_name"]: self.TEST_VALUES.get(f["object_name"], "TEST") for f in self.filled(t["fields"])}
        with self.db.connect() as conn:
            job_id = conn.execute(
                "INSERT INTO job (source_ref, order_no, position, part_type, template_id, field_values, status,"
                " manual, created_by, created_at) VALUES (NULL, 'TEST', NULL, NULL, ?, ?, 'Open', 1, ?, ?)",
                (t["id"], json.dumps(values), user["username"], time.time()),
            ).lastrowid
        return self.get_job(job_id)

    def get_job(self, job_id: int, next_ref: bool = True) -> Dict:
        """NEXT_REF False: without the order's next position, which asks the order source (seconds each
        time while the company database is slow or down)."""
        with self.db.connect() as conn:
            job = _row(conn.execute("SELECT * FROM job WHERE id = ?", (job_id,)).fetchone())
            if job is None:
                raise PortalError(404, "job not found")
            job["values"] = json.loads(job.pop("field_values"))
            t = self._template(conn, job["template_id"])
            job["template"] = {k: t[k] for k in ("id", "name", "version", "active", "ezd_file", "changed_on_disk", "pen_adjust")}
            job["fields"] = t["fields"]
            job["validation"] = validate_fields(job["values"], self._specs(t["fields"])).errors
            job["attempts"] = self._attempts(conn, "WHERE s.job_id = ?", (job_id,))
            # Marked is a property of the position, not of this job: a job for the same position on
            # another template (version) may already have marked it, and marking again needs a reason.
            # A mark of one object alone (Station) leaves the rest of the plate unmarked: it does not count.
            job["already_marked"] = any(a["result"] == S.RESULT_MARKED and not a.get("entity")
                                        for a in job["attempts"]) or bool(
                job["source_ref"] and conn.execute(
                    "SELECT 1 FROM job WHERE source_ref = ? AND id != ? AND status = 'Marked'",
                    (job["source_ref"], job_id)).fetchone())
            # A 'started' entry without its result: the laser may be marking this job right now.
            job["marking"] = bool(conn.execute(
                "SELECT 1 FROM mark_log s LEFT JOIN mark_log r ON r.attempt_id = s.attempt_id AND r.entry = 'result' "
                "WHERE s.job_id = ? AND s.entry = 'started' AND r.id IS NULL", (job_id,)).fetchone())
        job["next_ref"] = self._next_ref(job) if next_ref else None
        return job

    def _next_ref(self, job: Dict) -> Optional[str]:
        """Next item of the same order that is not yet marked (operator workflow, step 5)."""
        if job["manual"] or not job["order_no"]:
            return None
        try:
            records = self.source.order_records(job["order_no"])
        except SourceUnavailable:
            return None
        refs = [r.ref for r in records]
        if job["source_ref"] not in refs:
            return None
        # The portal's own orders are planned in queue_item and can be set aside; an outside
        # database only lists what is open, and has no queue of the portal's.
        local = isinstance(self.source, LocalSource)
        with self.db.connect() as conn:
            for ref in refs[refs.index(job["source_ref"]) + 1:]:
                # Only a position the queue shows: in the queue, not set aside, and not marked. A
                # cancelled job does not make it done (its template was changed, or it was made again).
                if local and not conn.execute("SELECT 1 FROM queue_item WHERE ref = ?", (ref,)).fetchone():
                    continue
                last = conn.execute("SELECT status FROM job WHERE source_ref = ? AND status != 'Cancelled' "
                                    "ORDER BY id DESC LIMIT 1", (ref,)).fetchone()
                if last is not None and last["status"] == "Marked":
                    continue
                if local and not self.source.is_open(ref, conn=conn):
                    continue
                return ref
        return None

    def cancel_job(self, job_id: int, user: Optional[Dict] = None) -> Dict:
        before = self.get_job(job_id)
        if before["marking"]:
            raise PortalError(409, "this job is being marked; stop the laser first")
        with self.db.connect() as conn:
            r = conn.execute("UPDATE job SET status = 'Cancelled' WHERE id = ? AND status IN ('Open', 'Failed')",
                             (job_id,))
            if r.rowcount == 0:
                raise PortalError(409, "only open or failed jobs can be cancelled")
            # Logged: an audit row, and other browsers see the change (rev() grows).
            log_change(conn, _uname(user), "job", before["source_ref"] or "#%d" % job_id, "status",
                       before["status"], "Cancelled", note="job #%d" % job_id)
            j = conn.execute("SELECT j.source_ref, t.name FROM job j JOIN template t ON t.id = j.template_id "
                             "WHERE j.id = ?", (job_id,)).fetchone()
            if j["source_ref"]:
                self._clear_once(conn, j["source_ref"], j["name"], "job #%d cancelled" % job_id)
        return self.get_job(job_id)

    @staticmethod
    def _clear_once(conn, ref: str, template_name: Optional[str], note: str) -> None:
        """"Nur für diese Markierung" ends: the item is back on its own template (logged as system).

        template_name: only if the once-template is that one (None: whatever it is)."""
        q = conn.execute("SELECT once_template_name FROM queue_item WHERE ref = ?", (ref,)).fetchone()
        if q is None or not q["once_template_name"]:
            return
        if template_name is not None and q["once_template_name"] != template_name:
            return
        conn.execute("UPDATE queue_item SET once_template_name = NULL WHERE ref = ?", (ref,))
        log_change(conn, "system", "queue", ref, "once_template_name", q["once_template_name"], None, note=note)

    # ================================================================ station: load, preview, mark

    def _agent(self, fn, *args):
        try:
            return fn(*args)
        except AgentUnavailable as e:
            raise PortalError(503, "agent not reachable", str(e))
        except AgentRefused as e:
            raise PortalError(e.status_code if e.status_code < 500 else 502,
                              e.body.get("error", "agent refused"), e.body.get("detail"))

    def current_values(self, job: Dict) -> Optional[Dict[str, str]]:
        """What the job's values would be now (the position's current ones), without storing them:
        the station page compares them with the values on the laser and offers to load again.
        None when they cannot change (marked, manual) or the source cannot be read."""
        if job.get("manual") or not job.get("source_ref") or job["status"] not in ("Open", "Failed"):
            return None
        try:
            rec = self.source.get(job["source_ref"])
        except SourceUnavailable:
            return None
        return None if rec is None else self.fill_values(job["fields"], rec.values)

    def _refresh_values(self, job: Dict) -> Dict:
        """A job of an order position takes the position's current values before it is loaded or
        marked: the office may have changed them after the job was opened. Not once marked (the
        values are then fixed), not for manual jobs, and not when the source cannot be read (the
        values stored are used then)."""
        if job.get("manual") or not job.get("source_ref") or job["status"] not in ("Open", "Failed"):
            return job
        try:
            rec = self.source.get(job["source_ref"])
        except SourceUnavailable as e:
            log.info("values of job %s not refreshed, source unreachable: %s", job["id"], e)
            return job
        if rec is None:
            return job
        self._refuse_unclear(job["fields"], rec.values, rec.ref)
        values = self.fill_values(job["fields"], rec.values)
        if values == job["values"]:
            return job
        with self.db.connect() as conn:
            conn.execute("UPDATE job SET field_values = ? WHERE id = ? AND status IN ('Open', 'Failed')",
                         (json.dumps(values), job["id"]))
        log.info("job %s takes the changed values of %s", job["id"], job["source_ref"])
        return self.get_job(job["id"])

    def _stale(self, loaded: Dict[str, str], job: Dict) -> List[str]:
        """Fields whose value on the laser is not the position's current one (see _refresh_values)."""
        now = self._refresh_values(job)["values"]
        return sorted(k for k in set(loaded) | set(now) if str(loaded.get(k, "")) != str(now.get(k, "")))

    def load_job(self, job_id: int, user: Optional[Dict] = None, force: bool = False) -> Dict:
        job = self._refresh_values(self.get_job(job_id, next_ref=False))
        if job["status"] in ("Cancelled", "Unknown"):
            raise PortalError(409, "job is %s" % job["status"])
        if job["template"]["changed_on_disk"]:
            raise PortalError(409, "template file changed outside the portal")
        with self._load_lock:  # two people pressing Laden at once: one after the other
            self._not_measuring()
            self._take_over(str(job_id), user, force)
            specs = [s.to_dict() for s in self._specs(job["fields"])]
            slots = [{"key": str(job_id), "values": job["values"], "dx": 0.0, "dy": 0.0}]
            with self.db.connect() as conn:
                align = self.template_align(self._template(conn, job["template"]["id"]))
            out = self._agent(self.agent.load_job, str(job_id), job["template"]["ezd_file"], specs, slots, None, align)
            self.loaded_by = {"job_id": str(job_id), "username": _uname(user), "at": time.time()}
            return out

    def _take_over(self, key: str, user: Optional[Dict], force: bool) -> None:
        """Before loading KEY: if another person's job is loaded (also with the red light on), refuse
        unless force; then switch the red light off and unload."""
        st = self._agent(self.agent.status)
        cur = (st.get("job") or {}).get("job_id")
        if st["state"] in (S.LOADED, S.PREVIEW) and cur and cur != key and not force:
            lb = self.loaded_by if self.loaded_by and self.loaded_by["job_id"] == cur else None
            if lb is None:
                # Loaded before the portal restarted (the agent keeps its job): whose it is is not
                # known, so it may be someone else's: ask (by None) instead of replacing it silently.
                raise PortalError(409, "loaded_by_other", body={
                    "error": "loaded_by_other", "job_id": cur, "by": None, "at": None})
            if lb["username"] != _uname(user):
                raise PortalError(409, "loaded_by_other", body={
                    "error": "loaded_by_other", "job_id": cur, "by": lb["username"], "at": lb["at"]})
        if st["state"] == S.PREVIEW:
            self._agent(self.agent.preview_stop)
            st = self._agent(self.agent.status)
        if st["state"] == S.LOADED:
            self._agent(self.agent.unload_job)

    def _unload_if_loaded(self) -> None:
        st = self._agent(self.agent.status)
        if st["state"] == S.LOADED:
            self._agent(self.agent.unload_job)

    def preview_start(self, mode: Optional[str] = None, entity: Optional[str] = None) -> Dict:
        """Red light on; while on, switch its mode or the one object shown ("" = the whole layout)."""
        with self._load_lock:
            self._not_measuring()
            if mode is None and entity is None:
                return self._agent(self.agent.preview_start)
            return self._agent(self.agent.preview_start, mode, entity)

    def set_pens_off(self, pens: List[int], user: Optional[Dict] = None) -> Dict:
        """Switch pens off for the run loaded on the station: their objects are not marked. The mark
        log notes it. The red light is switched off first (its loop holds the DLL)."""
        if not isinstance(pens, list):
            raise PortalError(422, "pens must be a list of pen numbers")
        with self._load_lock:
            self._not_measuring()
            st = self._agent(self.agent.status)
            if st["state"] not in (S.LOADED, S.PREVIEW):
                raise PortalError(409, "load a job on the station first")
            if st["state"] == S.PREVIEW:
                self._agent(self.agent.preview_stop)
            out = self._agent(self.agent.set_pens_off, pens)
        log.info("pens off for the loaded job set by %s: %s", _uname(user), pens or "none")
        return out

    def refresh_board(self) -> Dict:
        return self._agent(self.agent.refresh_board)

    def read_fonts(self) -> List[Dict]:
        """Fonts of SIC Laser PC's DLL, read again from the laser (Idle or Loaded)."""
        self.fonts = self._agent(self.agent.fonts).get("fonts") or []
        return self.fonts

    def test_burn(self, kind: str, params: Dict, user: Dict, by_camera: bool = False) -> Dict:
        """A test pattern without a template (Station, admins): logged in the change log, not the mark
        log, since no part is marked. BY_CAMERA: the crosses of the camera's own calibration, which has the
        laser to itself then."""
        if not isinstance(params, dict):
            raise PortalError(422, "params must be an object")
        if not by_camera:
            self._not_measuring()
        st = self._agent(self.agent.status)
        if st["state"] == S.PREVIEW:
            self._agent(self.agent.preview_stop)
        try:
            out = self._agent(self.agent.test_burn, kind, params)
        except PortalError as e:
            with self.db.connect() as conn:
                log_change(conn, _uname(user), "laser", "test burn", kind, None, params,
                           note="refused or failed: %s" % e.message)
            raise
        with self.db.connect() as conn:
            log_change(conn, _uname(user), "laser", "test burn", kind, None, params, note=out.get("result"))
        return out

    def preview_stop(self) -> Dict:
        if self.camera_measuring:
            self._count_stop()   # red light off means off: the camera must not switch it on again
        return self._agent(self.agent.preview_stop)

    def stop(self) -> Dict:
        """Counted before the agent is asked: a mark this portal is still preparing (waiting for the order
        source or the database) is unknown to the agent and must not be sent after this."""
        self._count_stop()
        return self._agent(self.agent.stop)

    @staticmethod
    def _check_markable(job: Dict, remark_reason: Optional[str]) -> None:
        name = job.get("order_no") or "#%s" % job["id"]
        if job["status"] == "Unknown":
            raise PortalError(409, "%s: the last attempt has no result; inspect the part and record it first" % name)
        if job["status"] == "Cancelled":
            raise PortalError(409, "%s is cancelled" % name)
        if (job["status"] == "Marked" or job["already_marked"]) and not remark_reason:
            raise PortalError(409, "already marked; re-mark needs a reason", {"already_marked": True})

    def mark(self, job_id: int, user: Dict, remark_reason: Optional[str] = None,
             entity: Optional[str] = None) -> Dict:
        """Mark the loaded job; with ENTITY only that named object. Marking one object does not change
        the job's status (the rest of the plate is not marked) and the job stays loaded."""
        remark_reason = (remark_reason or "").strip() or None
        entity = (entity or "").strip() or None
        stops = self.stop_count
        job = self.get_job(job_id, next_ref=False)
        self._check_markable(job, remark_reason)
        # Under the load lock: someone else's Laden (with take-over) must not swap the loaded job
        # between this check and the agent firing, or the result would be logged on the wrong job.
        with self._load_lock:
            self._not_measuring()
            st = self._agent(self.agent.status)
            if st["state"] != S.LOADED or not st.get("job") or st["job"]["job_id"] != str(job_id):
                raise PortalError(409, "load this job on the station first")
            # Never the old values while the order says otherwise: changed after loading, load again.
            stale = self._stale(st["job"].get("values") or {}, job)
            if stale:
                raise PortalError(409, "values_changed", body={
                    "error": "values_changed", "fields": stale, "refs": [job["source_ref"]]})
            out = self._fire(st, {str(job_id): job}, user, remark_reason, entity=entity, stops=stops)
        out["job_id"] = job_id
        return out

    def _fire(self, st: Dict, jobs: Dict[str, Dict], user: Dict, remark_reason: Optional[str],
              entity: Optional[str] = None, stops: Optional[int] = None) -> Dict:
        """Log a 'started' entry for every plate loaded on the agent, then fire the run. STOPS:
        stop_count when the mark was asked for; a Stop since then and nothing is fired.

        jobs: job by slot key. The values logged are the exact strings the agent holds.
        """
        attempt_id = uuid.uuid4().hex
        slots = st["job"].get("slots") or [{"key": st["job"]["job_id"], "values": st["job"]["values"]}]
        a = st["job"].get("align") or {}
        notes = []
        if entity:
            notes.append("only object %s" % entity)
        if any(a.get(k) for k in ("dx", "dy", "angle")):
            notes.append("aligned dx=%+.2f mm dy=%+.2f mm angle=%+.2f deg"
                         % (a.get("dx", 0), a.get("dy", 0), a.get("angle", 0)))
        pens = pen_tools.run_note(st["job"].get("pens"))
        if pens:
            notes.append(pens)
        off = st["job"].get("pens_off") or []
        if off:
            notes.append("pens switched off for this run: %s" % ", ".join(str(p) for p in off))
        note = "; ".join(notes) or None
        # Watched from before its 'started' rows exist: the recovery tick must not find them in the
        # moment before the agent knows the attempt, ask it, get "unknown attempt" and set the jobs
        # to Unknown.
        with self._watch_lock:
            self._watching.add(attempt_id)
        try:
            self._log_started(attempt_id, slots, jobs, user, remark_reason, note, entity)
        except BaseException:
            with self._watch_lock:
                self._watching.discard(attempt_id)
            raise
        # The agent's own count of Stops (and presses of the machine's Stop button) from before all this:
        # it refuses when there was one since, also in the moment between the check here and its own.
        kw = {"stop_seq": st["stop_seq"]} if st.get("stop_seq") is not None else {}
        try:
            if stops is not None and self.stop_count != stops:
                raise AgentRefused(409, {"error": "stopped before the mark started: nothing was marked"})
            if entity:
                self.agent.mark(attempt_id, entity, **kw)
            else:
                self.agent.mark(attempt_id, **kw)
        except AgentRefused as e:
            if e.status_code >= 500 and self._agent_has_attempt(attempt_id):
                # An error inside the agent after it took the attempt: the laser may have fired.
                # Not logged as "not fired": the watcher or recovery settles it with the real result.
                self._watch(attempt_id, reserved=True)
                raise PortalError(503, "agent error; the attempt is open until its result is known",
                                  e.body.get("error", ""))
            # The agent refused before firing (door open, wrong state): close every plate's attempt.
            try:
                for i in range(len(slots)):
                    self._record_not_fired("%s.%d" % (attempt_id, i), "not fired: %s" % e.body.get("error", ""))
            finally:
                # Whatever happens: an id left here is skipped by recover() for ever, and the position
                # stays "being marked".
                with self._watch_lock:
                    self._watching.discard(attempt_id)
            raise PortalError(409, e.body.get("error", "agent refused"), e.body.get("detail"))
        except AgentUnavailable as e:
            # It may or may not have fired: the watcher or recovery settles it.
            self._watch(attempt_id, reserved=True)
            raise PortalError(503, "agent not reachable; the attempt is open until it answers", str(e))
        except BaseException:
            # Anything else (a bad answer): the attempt is open; the watcher or recovery settles it.
            self._watch(attempt_id, reserved=True)
            raise
        self._watch(attempt_id, reserved=True)
        return {"attempt_id": attempt_id, "plates": len(slots)}

    def _record_not_fired(self, plate_attempt_id: str, note: str) -> None:
        """Tried again while the database is locked: unrecorded, the job would end as Unknown although
        it is known that nothing fired."""
        for left in (2, 1, 0):
            try:
                self._record_result(plate_attempt_id, S.RESULT_FAILED, 0, None, None, note=note, set_job_status=False)
                return
            except sqlite3.OperationalError:
                if not left:
                    raise
                log.warning("result of %s not written yet, trying again", plate_attempt_id)

    def _agent_has_attempt(self, attempt_id: str) -> bool:
        """After an error answer to Mark: whether the agent took the attempt all the same. Only its
        404 (the agent registers an attempt in the step that starts the mark) proves it did not."""
        try:
            self.agent.attempt(attempt_id)
        except AgentRefused as e:
            return e.status_code != 404
        except AgentUnavailable:
            return True  # not known: treated as possibly fired
        return True

    def _log_started(self, attempt_id: str, slots, jobs: Dict[str, Dict], user: Dict,
                     remark_reason: Optional[str], note: Optional[str], entity: Optional[str] = None) -> None:
        with self.db.connect() as conn:
            # As one step with the check: an office edit of the same position either sees these
            # 'started' rows and waits for the mark, or its new values are seen here and the run is
            # refused (load again). Never marked with values the order no longer has.
            conn.execute("BEGIN IMMEDIATE")
            self._check_still_current(conn, slots, jobs)
            for i, sl in enumerate(slots):
                job = jobs[sl["key"]]
                conn.execute(
                    "INSERT INTO mark_log (job_id, attempt_id, entry, timestamp, operator, template_id,"
                    " template_version, values_marked, remark_reason, manual, app_version, note, entity)"
                    " VALUES (?, ?, 'started', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (job["id"], "%s.%d" % (attempt_id, i), time.time(), user["username"], job["template"]["id"],
                     job["template"]["version"], json.dumps(sl["values"], ensure_ascii=False), remark_reason,
                     job["manual"], __version__, note, entity),
                )

    def _check_still_current(self, conn, slots, jobs: Dict[str, Dict]) -> None:
        """Inside _log_started's transaction: every plate's job still open and its values still the
        position's. Only the local source is edited here; an external one is not checked again."""
        stale_refs, fields = [], set()
        for sl in slots:
            job = jobs[sl["key"]]
            row = conn.execute("SELECT status FROM job WHERE id = ?", (job["id"],)).fetchone()
            if row is None or row["status"] == "Cancelled":
                raise PortalError(409, "%s was changed in the office meanwhile: load again"
                                  % (job.get("order_no") or "#%s" % job["id"]))
            if job.get("manual") or not job.get("source_ref") or not getattr(self.source, "writable", False) \
                    or row["status"] not in ("Open", "Failed"):
                continue
            rec = self.source.get(job["source_ref"], conn=conn)
            if rec is None:
                continue
            if self.source.is_open(job["source_ref"], conn=conn) is False \
                    and not self._ref_state(job["source_ref"], conn)["marked"]:
                raise PortalError(409, "position %s was set aside in the office: reopen it first" % job["source_ref"])
            now, loaded = self.fill_values(job["fields"], rec.values), sl.get("values") or {}
            diff = [k for k in set(loaded) | set(now) if str(loaded.get(k, "")) != str(now.get(k, ""))]
            if diff:
                stale_refs.append(job["source_ref"])
                fields.update(diff)
        if stale_refs:
            raise PortalError(409, "values_changed", body={
                "error": "values_changed", "fields": sorted(fields), "refs": stale_refs})

    @staticmethod
    def _cancel_jobs(conn, where: str, args) -> List[int]:
        """Cancel the jobs WHERE selects; returns their ids for the change log."""
        ids = [r["id"] for r in conn.execute("SELECT id FROM job WHERE " + where, args)]
        if ids:
            conn.execute("UPDATE job SET status = 'Cancelled' WHERE id IN (%s)" % ",".join("?" * len(ids)), ids)
        return ids

    @staticmethod
    def _hold(conn) -> None:
        """Take the write lock before a busy check, so a mark cannot start between check and write
        (see _log_started)."""
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE")

    # ================================================================ batches: several plates in one run

    def _layout(self, t: Dict) -> Dict:
        w, h, gap = t.get("plate_width_mm"), t.get("plate_height_mm"), t.get("gap_mm") or 0.0
        if not w or not h:
            raise PortalError(409, "template %s has no plate size: set it on the Templates screen" % t["name"])
        px, py = w + gap, h + gap
        cols = int((self.field_width_mm - w) // px) + 1 if w <= self.field_width_mm else 0
        rows = int((self.field_height_mm - h) // py) + 1 if h <= self.field_height_mm else 0
        if t.get("max_cols"):
            cols = min(cols, int(t["max_cols"]))
        if t.get("max_rows"):
            rows = min(rows, int(t["max_rows"]))
        if cols < 1 or rows < 1:
            raise PortalError(409, "a %.0f x %.0f mm plate does not fit the %.0f x %.0f mm field"
                              % (w, h, self.field_width_mm, self.field_height_mm))
        return {"cols": cols, "rows": rows, "capacity": cols * rows, "pitch_x": px, "pitch_y": py,
                "plate": {"w": w, "h": h}, "field": {"w": self.field_width_mm, "h": self.field_height_mm}}

    @staticmethod
    def _slot_offset(layout: Dict, slot: int) -> tuple:
        col, row = slot % layout["cols"], slot // layout["cols"]
        return col * layout["pitch_x"], -row * layout["pitch_y"]  # EzCad's y axis points up

    def template_layout(self, template_id: int) -> Dict:
        with self.db.connect() as conn:
            return self._layout(self._template(conn, template_id))

    def template_preview(self, template_id: int, lang: str = "de") -> bytes:
        """SVG of one run with this template, drawn here (the laser is not touched).

        The plates carry the values of open entries whose part type uses this template, filled
        exactly as a mark would; without such entries the example texts from the .ezd.
        """
        with self.db.connect() as conn:
            t = self._template(conn, template_id)
            part_types = [r["part_type"] for r in conn.execute(
                "SELECT part_type FROM part_template WHERE template_name = ?", (t["name"],))]
        try:
            layout = self._layout(t)
        except PortalError:
            layout = None
        capacity = layout["capacity"] if layout else 1
        records = []
        if part_types:
            try:
                records = [r for r in self.source.search("", limit=500) if r.part_type in part_types][:capacity]
            except SourceUnavailable:
                records = []
        de = lang != "en"
        examples = {f["object_name"]: f.get("example") or "" for f in t["fields"]}
        if records:
            # Fixed texts show as in the .ezd; the entries fill only the mapped ones.
            samples = [dict(examples, **self.fill_values(t["fields"], r.values)) for r in records]
            orders = sorted({r.order_no for r in records if r.order_no})
            caption = ("%s v%d · Werte aus %s" if de else "%s v%d · values from %s") % (
                t["name"], t["version"], ", ".join(orders) or ("offenen Einträgen" if de else "open entries"))
        else:
            samples = [examples]
            caption = ("%s v%d · Beispieltexte aus der .ezd (keine offenen Einträge)" if de
                       else "%s v%d · example texts from the .ezd (no open entries)") % (t["name"], t["version"])
        drawn = self._template_drawing(t, layout, samples, caption, de, plate_values=samples if records else None)
        if drawn is not None:
            return drawn
        if not layout:
            return values_svg(samples[0], caption=caption + (" · keine Plattengröße" if de else " · no plate size"))
        slots = []
        for slot in range(layout["capacity"]):
            dx, dy = self._slot_offset(layout, slot)
            if not records:
                values = samples[0]  # example texts on every plate
            else:
                values = samples[slot] if slot < len(samples) else {}  # empty plate: no more entries
            slots.append({"dx": dx, "dy": dy, "values": values})
        caption += " · %d × %d %s" % (layout["cols"], layout["rows"], "je Lauf" if de else "per run")
        return layout_svg(slots, layout["plate"], caption=caption)

    def _template_drawing(self, t: Dict, layout: Optional[Dict], samples: List[Dict], caption: str,
                          de: bool, plate_values: Optional[List[Optional[Dict]]] = None) -> Optional[bytes]:
        """The template as it is laid out (objects to scale, logos and curves as drawn lines or the
        file's picture) with samples[0] in its texts; None when its objects have not been measured."""
        all_ents = (t.get("inspection") or {}).get("entities") or []
        ents = [e for e in all_ents if e.get("box")]
        if not ents:
            return None
        picture, lines = None, None
        if not t.get("file_missing") and not t.get("changed_on_disk"):
            lines = self._lines(t)
        if lines is None and len(ents) == len(all_ents) and not t.get("file_missing") \
                and not t.get("changed_on_disk"):
            # The file's own picture covers the box around all its objects: a fixed marking
            # (logo, curves, text on an arc) then shows as it looks, not as a grey box.
            found = ezd_thumb.read_thumbnail(os.path.join(self.template_dir, t["ezd_file"]))
            box = [min(e["box"][0] for e in ents), min(e["box"][1] for e in ents),
                   max(e["box"][2] for e in ents), max(e["box"][3] for e in ents)]
            if found and ezd_thumb.fits(found[1], found[2], box):
                picture = {"png": found[0], "box": box}
        return self._boxes_svg(t, ents, layout, samples, caption, de, picture=picture, lines=lines,
                               plate_values=plate_values)

    def loaded_shapes(self, st: Dict, t: Dict) -> Optional[Dict]:
        """What the loaded job marks, as shapes in the template's mm, for drawing it onto a camera
        picture: {"box": the whole layout, "slots": [{"dx", "dy", "texts", "lines", "boxes"}]}; None
        when the template's objects were not measured. Texts carry the value on the laser."""
        ents = self._measured(st, t)
        if not ents:
            return None
        lines = None if t.get("file_missing") or t.get("changed_on_disk") else self._lines(t)
        curves = [i[1] for i in lines or [] if len(i) > 1 and len(i[1]) > 1]
        examples = {f["object_name"]: f.get("example") or "" for f in t["fields"]}

        def within(pts, b, tol=0.05):
            return all(b[0] - tol <= x <= b[2] + tol and b[1] - tol <= y <= b[3] + tol for x, y in pts)

        texts, others = [e for e in ents if e.get("text")], [e for e in ents if not e.get("text")]
        turns = {e["index"]: text_turn(e["box"], [c for c in curves if within(c, e["box"])]) for e in texts}
        free = [c for c in curves if not any(within(c, e["box"]) for e in texts)]
        bare = [e["box"] for e in others if not any(within(c, e["box"]) for c in free)]
        slots = []
        for sl in st["job"].get("slots") or []:
            values = dict(examples, **(sl.get("values") or {}))
            slots.append({"dx": sl["dx"], "dy": sl["dy"], "lines": free, "boxes": bare, "texts": [
                {"box": e["box"], "value": str(values.get(e.get("name")) or ""), "turn": turns[e["index"]][0],
                 "turn_known": turns[e["index"]][1]} for e in texts]})
        return {"box": [f(e["box"][i] for e in ents) for i, f in enumerate((min, min, max, max))], "slots": slots}

    def job_preview(self, job_id: int, lang: str = "de") -> tuple:
        """One job drawn on its template, with the values it marks: those on the laser while it is
        loaded there, else the position's current ones (or the stored ones). Fixed texts as in the
        .ezd. Needs no laser; without measured objects (fields read before 0.8.9) the laser's own
        preview, or the values as a list."""
        job = self.get_job(job_id)
        try:
            st = self.agent.status()
        except (AgentUnavailable, AgentRefused):
            st = {}
        loaded = (st.get("job") or {}).get("job_id") == str(job_id)
        values = (st["job"].get("values") if loaded else None) or self.current_values(job) or job["values"]
        with self.db.connect() as conn:
            t = self._template(conn, job["template_id"])
        de = lang != "en"
        sample = dict({f["object_name"]: f.get("example") or "" for f in t["fields"]}, **values)
        head = " / ".join(x for x in (job.get("order_no"), job.get("position")) if x) or "#%d" % job_id
        caption = "%s · %s v%d" % (head, t["name"], t["version"])
        # One plate: the job's own place (the plate outline and size come from the template).
        drawn = self._template_drawing(t, None, [sample], caption, de)
        if drawn is not None:
            return drawn, "image/svg+xml"
        if loaded:
            return self._agent(self.agent.preview)
        return values_svg(values, caption=caption), "image/svg+xml"

    def batch_preview(self, batch_id: int, lang: str = "de") -> tuple:
        """A run drawn on its template, every plate with its own values (those on the laser while the
        run is loaded there, else the positions' current ones); fixed texts as in the .ezd. Needs no
        laser; without measured objects the laser's own preview, or the plates with their values."""
        b = self.get_batch(batch_id)
        try:
            st = self.agent.status()
        except (AgentUnavailable, AgentRefused):
            st = {}
        loaded = (st.get("job") or {}).get("job_id") == "B%d" % batch_id
        on_laser = {str(sl.get("key")): sl.get("values") for sl in (st["job"].get("slots") or [])} if loaded else {}
        with self.db.connect() as conn:
            t = self._template(conn, b["template"]["id"])
        examples = {f["object_name"]: f.get("example") or "" for f in t["fields"]}
        layout = dict(b["layout"], capacity=b["layout"]["cols"] * b["layout"]["rows"])
        plates: List[Optional[Dict]] = [None] * layout["capacity"]
        for j in b["jobs"]:
            if j["status"] == "Cancelled" or j["slot"] >= len(plates):
                continue
            values = on_laser.get(str(j["id"])) or self.current_values(
                {**j, "fields": b["fields"], "manual": False}) or j["values"]
            plates[j["slot"]] = dict(examples, **values)
        de = lang != "en"
        caption = "%s %d · %s v%d" % ("Lauf" if de else "Run", batch_id, t["name"], t["version"])
        drawn = self._template_drawing(t, layout, [plates[0] or examples], caption, de, plate_values=plates)
        if drawn is not None:
            return drawn, "image/svg+xml"
        if loaded:
            return self._agent(self.agent.preview)
        slots = []
        for slot, vals in enumerate(plates):
            dx, dy = self._slot_offset(layout, slot)
            slots.append({"dx": dx, "dy": dy, "values": vals or {}})
        return layout_svg(slots, layout["plate"], caption=caption), "image/svg+xml"

    def _boxes_svg(self, t: Dict, ents: List[Dict], layout: Optional[Dict], samples: List[Dict], caption: str,
                   de: bool, extra: Optional[List[Dict]] = None, paths: Optional[List] = None,
                   picture: Optional[Dict] = None, lines: Optional[List] = None,
                   plate_values: Optional[List[Optional[Dict]]] = None) -> bytes:
        """The template's objects to scale in the lens field (sizes from lmc1_GetEntSize), the plate
        around them, and the objects' places on the run's other plates.

        plate_values: one dict per plate of the run (None: an empty plate): every plate is drawn
        with its own values and its drawn lines; without, plate 1 shows samples[0] and the other
        plates only the objects' outlines."""
        if plate_values:
            samples = [plate_values[0] or {}]
        bad = {(w.get("index"), w.get("object")) for w in t.get("layout_warnings") or [] if w["code"] == "outside_field"}
        boxes = []
        for e in ents:
            value = samples[0].get(e["name"]) if e.get("text") and e.get("name") else None
            boxes.append({"box": e["box"], "label": e.get("name") or ("(ohne Namen)" if de else "(unnamed)"),
                          "value": value, "kind": "text" if e.get("text") else "other",
                          "bad": (e.get("index"), e.get("name") or None) in bad})
        boxes += extra or []
        whole = [min(b["box"][0] for b in boxes), min(b["box"][1] for b in boxes),
                 max(b["box"][2] for b in boxes), max(b["box"][3] for b in boxes)] if boxes else [0.0, 0.0, 0.0, 0.0]
        plates, ghosts, more_lines = [], [], []
        first = boxes[:len(ents)]
        if t.get("plate_width_mm") and t.get("plate_height_mm"):
            cx, cy = (whole[0] + whole[2]) / 2, (whole[1] + whole[3]) / 2  # where the plate is: unknown, so around the layout
            pw, ph = t["plate_width_mm"], t["plate_height_mm"]
            for slot in range(layout["capacity"] if layout else 1):
                dx, dy = self._slot_offset(layout, slot) if layout else (0.0, 0.0)
                plates.append([cx - pw / 2 + dx, cy - ph / 2 + dy, cx + pw / 2 + dx, cy + ph / 2 + dy])
                if not slot:
                    continue
                vals = plate_values[slot] if plate_values and slot < len(plate_values) else None
                if vals is None:
                    ghosts += [[b["box"][0] + dx, b["box"][1] + dy, b["box"][2] + dx, b["box"][3] + dy] for b in first]
                    continue
                for e, b in zip(ents, first):
                    moved = [b["box"][0] + dx, b["box"][1] + dy, b["box"][2] + dx, b["box"][3] + dy]
                    boxes.append(dict(b, box=moved, label="", bad=False,
                                      value=vals.get(e["name"]) if e.get("text") and e.get("name") else None))
                more_lines += [[item[0], [[q[0] + dx, q[1] + dy] for q in item[1]]] + list(item[2:])
                               for item in lines or [] if len(item) > 1]
            caption += " · %d × %d %s" % (layout["cols"], layout["rows"], "je Lauf" if de else "per run") if layout else ""
        else:
            caption += " · keine Plattengröße" if de else " · no plate size"
        return field_svg(self._field(), boxes, plates, ghosts, paths, caption=caption, picture=picture,
                         lines=(list(lines or []) + more_lines) if more_lines else lines)

    # -- DXF -> template --------------------------------------------------------------------

    DXF_MAX_BYTES = 20 * 1024 * 1024

    @staticmethod
    def _remove_quietly(path: str) -> None:
        """Delete a file the portal wrote; on Windows the DLL may still hold it (after a hang)."""
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        except OSError as e:
            log.warning("could not remove %s: %s", path, e)

    @staticmethod
    def _dxf_params(p: Dict) -> Dict:
        out = {}
        for k, default in (("x", 0.0), ("y", 0.0), ("ratio", None)):
            v = p.get(k)
            try:
                out[k] = default if v in (None, "") else float(v)
            except (TypeError, ValueError):
                raise PortalError(422, "%s must be a number" % k)
            if out[k] is not None and not math.isfinite(out[k]):  # "nan" passes every range test
                raise PortalError(422, "%s must be a number" % k)
        if out["ratio"] is not None and not 0 < out["ratio"] <= 1000:
            raise PortalError(422, "scale must be greater than 0")
        for k, default, top in (("align", 8, 8), ("pen", 0, 255)):
            v = p.get(k)
            try:
                out[k] = default if v in (None, "") else int(v)
            except (TypeError, ValueError):
                raise PortalError(422, "%s must be a whole number" % k)
            if not 0 <= out[k] <= top:
                raise PortalError(422, "%s must be 0..%d" % (k, top))
        out["hatch"] = str(p.get("hatch")).lower() in ("1", "true", "on", "yes")
        name = (p.get("object_name") or "").strip()
        if name and not re.fullmatch(r"[A-Za-z0-9_\-]{1,60}", name):
            raise PortalError(422, "object name: letters, digits, - and _ only, up to 60 characters")
        out["object_name"] = name
        return out

    def _dxf_plan(self, data: bytes, base_id: int, params: Dict, lang: str = "de") -> Dict:
        """Read the DXF, place it on the base template and say what to look out for."""
        if len(data) > self.DXF_MAX_BYTES:
            raise PortalError(413, "the DXF is larger than %d MB" % (self.DXF_MAX_BYTES // (1024 * 1024)))
        with self.db.connect() as conn:
            t = self._template(conn, base_id)
        p = self._dxf_params(params)
        try:
            info = dxf_tools.read_dxf(data)
        except dxf_tools.DxfError as e:
            raise PortalError(422, str(e))
        ents = (t.get("inspection") or {}).get("entities") or []
        taken = {e.get("name") for e in ents} | {f["object_name"] for f in t["fields"]}
        obj = p["object_name"] or next("DXF%d" % i for i in range(1, 1000) if "DXF%d" % i not in taken)
        if obj in taken:
            raise PortalError(409, "the template already has an object named %s" % obj)
        suggested = dxf_tools.suggested_ratio(info)
        ratio = p["ratio"] if p["ratio"] is not None else suggested
        placed = dxf_tools.placement(info, p["x"], p["y"], p["align"], ratio)
        try:
            layout = self._layout(t)
        except PortalError:
            layout = None
        plate = {"w": t["plate_width_mm"], "h": t["plate_height_mm"]} if t.get("plate_width_mm") else None
        new = {"index": None, "name": obj, "box": placed["box"], "text": False}
        warnings = dxf_tools.import_warnings(info, placed, self._field())
        warnings += dxf_tools.layout_warnings([e for e in ents if e.get("box")] + [new], self._field(), plate, layout)
        if t["pens"] and p["pen"] not in t["pens"]:
            warnings.append({"code": "pen_unused", "pen": p["pen"], "pens": t["pens"]})
        if not ents:
            warnings.append({"code": "base_unmeasured"})
        for w in warnings:
            w["message"] = dxf_tools.message(w) if w["code"] not in ("pen_unused", "base_unmeasured") else (
                "pen %d is not used in the base template (pens used: %s)" % (w["pen"], ", ".join(map(str, w["pens"])))
                if w["code"] == "pen_unused" else "the base template's object sizes are not known: read its fields "
                                                  "again with the laser connected")
        de = lang != "en"
        bad = any(w["code"] == "outside_field" and w.get("object") == obj for w in warnings)
        samples = [{f["object_name"]: f.get("example") or "" for f in t["fields"]}]
        caption = "%s v%d + DXF %.1f × %.1f mm" % (t["name"], t["version"], placed["size"][0], placed["size"][1])
        svg = self._boxes_svg(t, [e for e in ents if e.get("box")], layout, samples, caption, de,
                              extra=[{"box": placed["box"], "label": obj, "kind": "new", "bad": bad}],
                              paths=placed["paths"])
        return {"base": {k: t[k] for k in ("id", "name", "version", "ezd_file")}, "template": t,
                "dxf": {k: info[k] for k in ("units", "insunits", "unit_mm", "extents", "size", "counts", "entities",
                                             "dxf_version", "truncated")},
                "params": dict(p, ratio=ratio, object_name=obj), "suggested_ratio": suggested,
                "box": dxf_tools.r1(placed["box"]), "size": dxf_tools.r1(placed["size"]), "pens": t["pens"],
                "warnings": warnings, "svg": svg.decode("utf-8")}

    def dxf_check(self, data: bytes, base_id: int, params: Dict, lang: str = "de") -> Dict:
        """What importing this DXF into the base template would give, without touching the laser."""
        plan = self._dxf_plan(data, base_id, params, lang)
        plan.pop("template")
        return plan

    def dxf_import(self, data: bytes, base_id: int, params: Dict, user: Dict, target_name: str = "",
                   lang: str = "de") -> Dict:
        """New template version = base version + the DXF as one object (the agent: lmc1_AddFileToLib).

        The new version takes the base version's field mapping, plate size and alignment. Its source
        DXF is kept next to its .ezd. Inactive until activated, like any upload.
        """
        plan = self._dxf_plan(data, base_id, params, lang)
        t, p = plan["template"], plan["params"]
        if t["file_missing"] or t["changed_on_disk"]:
            raise PortalError(409, "the base template's .ezd is missing or was changed outside the portal")
        with self._template_lock:  # see upload_template
            name, prev, version, filename = self._next_version(target_name or t["name"])
            src = filename[:-4] + ".dxf"
            src_path = os.path.join(self.template_dir, src)
            out_path = os.path.join(self.template_dir, filename)
            if os.path.exists(out_path):
                # No version has this file (it is the next one): left behind by an import that failed
                # after the DLL saved it. The agent refuses to overwrite, so every retry would fail.
                log.warning("removing %s, left behind by a failed import", filename)
                self._remove_quietly(out_path)
            with open(src_path, "wb") as f:
                f.write(data)
            try:
                found = self.agent.import_file(t["ezd_file"], src, filename, p["object_name"], p["x"], p["y"],
                                               p["align"], p["ratio"], p["pen"], p["hatch"])
            except AgentUnavailable as e:
                self._remove_quietly(src_path)
                raise PortalError(503, "the agent is not running", str(e))
            except AgentRefused as e:
                self._remove_quietly(src_path)
                msg = e.body.get("error") if isinstance(e.body, dict) else None
                if e.status_code == 409 and "not allowed in state" in (msg or ""):
                    raise PortalError(409, "the laser must be connected and Idle (Station → Verbinden): "
                                           "the DLL adds the DXF to the template", msg)
                raise PortalError(e.status_code if e.status_code < 500 else 502, msg or str(e),
                                  e.body.get("detail") if isinstance(e.body, dict) else None)
            note = ("from %s v%d + %s (sha256 %s): object %s at x %g y %g, align %d, scale %g, pen %d, %s"
                    % (t["name"], t["version"], src, hashlib.sha256(data).hexdigest()[:12], p["object_name"], p["x"],
                       p["y"], p["align"], p["ratio"], p["pen"], "hatched" if p["hatch"] else "not hatched"))
            out = self._register_template(name, version, filename, prev, user, found["objects"], found,
                                          copy_from=t, action="dxf import", note=note)
        out["dxf_warnings"] = plan["warnings"]
        return out

    # -- the template editor ---------------------------------------------------------------

    def _edit_plan(self, base_id: int, ops: List[Dict]) -> Dict:
        with self.db.connect() as conn:
            t = self._template(conn, base_id)
        ents = (t.get("inspection") or {}).get("entities")
        if not ents:
            raise PortalError(409, "the objects of this version have not been measured: connect the laser and "
                                   "read its fields again (Felder neu lesen)")
        texts = {f["object_name"]: f.get("example") or "" for f in t["fields"]}
        try:
            ops = ezd_edit.normalise(ops)
            expected = ezd_edit.expect(ents, texts, ops, estimate=True)
            pen_sets = ezd_edit.pen_changes(expected, ops)
        except ezd_edit.EditError as e:
            raise PortalError(422, str(e))
        return {"template": t, "ops": ops, "expected": expected, "texts": texts, "pen_sets": pen_sets}

    def edit_check(self, base_id: int, ops: List[Dict], lang: str = "de") -> Dict:
        """What the editor's changes would give, drawn in the lens field; nothing is saved, no laser needed."""
        plan = self._edit_plan(base_id, ops)
        t, exp = plan["template"], plan["expected"]
        de = lang != "en"
        try:
            layout = self._layout(t)
        except PortalError:
            layout = None
        plate = {"w": t["plate_width_mm"], "h": t["plate_height_mm"]} if t.get("plate_width_mm") else None
        drawn = [{"name": x["name"], "box": x["box"], "text": x["is_text"], "index": x["index"]} for x in exp if x["box"]]
        warnings = dxf_tools.layout_warnings(drawn, self._field(), plate, layout)
        for w in warnings:
            w["message"] = dxf_tools.message(w)
        bad = {w.get("object") for w in warnings if w["code"] == "outside_field"}
        samples = [{x["name"]: x["text"] if x["text"] is not None else plan["texts"].get(x["was"], "")
                    for x in exp if x["name"]}]
        caption = "%s v%d %s" % (t["name"], t["version"], "bearbeitet" if de else "edited")
        untouched = [{"name": x["name"], "box": x["box"], "text": x["is_text"], "index": x["index"]}
                     for x in exp if x["box"] and not x["touched"]]
        svg = self._boxes_svg(dict(t, layout_warnings=warnings), untouched, layout, samples, caption, de,
                              extra=[{"box": x["box"], "label": x["name"] or "-", "kind": "new",
                                      "value": samples[0].get(x["name"]) if x["is_text"] else None,
                                      "bad": x["name"] in bad} for x in exp if x["box"] and x["touched"]])
        objects = [{k: x[k] for k in ("name", "box", "pen", "is_text", "text", "was", "touched", "new", "approx",
                                      "index")} for x in exp]
        pens_used = sorted({x["pen"] for x in exp if x["pen"] is not None})
        return {"base": {k: t[k] for k in ("id", "name", "version", "ezd_file")}, "ops": plan["ops"],
                "objects": objects, "warnings": warnings, "summary": ezd_edit.summary(plan["ops"]),
                "pens_used": pens_used, "pen_sets": {str(k): v for k, v in plan["pen_sets"].items()},
                "svg": svg.decode("utf-8")}

    def edit_template(self, base_id: int, ops: List[Dict], user: Dict) -> Dict:
        """New template version = base version with the editor's changes (the agent: lmc1_MoveEnt & co.,
        then the saved file is checked against the base). Mapping, plate size and alignment are taken
        over (a renamed object keeps its mapping). Inactive until activated, like any upload."""
        plan = self._edit_plan(base_id, ops)
        t, ops = plan["template"], plan["ops"]
        if t["file_missing"] or t["changed_on_disk"]:
            raise PortalError(409, "the base template's .ezd is missing or was changed outside the portal")
        with self._template_lock:  # see upload_template
            name, prev, version, filename = self._next_version(t["name"])
            out_path = os.path.join(self.template_dir, filename)
            if os.path.exists(out_path):
                log.warning("removing %s, left behind by a failed edit", filename)
                self._remove_quietly(out_path)
            try:
                found = self.agent.edit_template(t["ezd_file"], filename, ops)
            except AgentUnavailable as e:
                raise PortalError(503, "the agent is not running", str(e))
            except AgentRefused as e:
                msg = e.body.get("error") if isinstance(e.body, dict) else None
                if e.status_code == 409 and "not allowed in state" in (msg or ""):
                    raise PortalError(409, "the laser must be connected and Idle (Station → Verbinden): "
                                           "the DLL changes the template", msg)
                raise PortalError(e.status_code if e.status_code < 500 else 502, msg or str(e),
                                  e.body.get("detail") if isinstance(e.body, dict) else None)
            note = "edited from %s v%d: %s" % (t["name"], t["version"], ezd_edit.summary(ops))
            out = self._register_template(name, version, filename, prev, user, found["objects"], found,
                                          copy_from=t, action="edit", note=note,
                                          field_renames=ezd_edit.renames(ops))
        return out

    def create_batches(self, refs: List[str], template_id: int, user: Dict) -> Dict:
        """Jobs for the selected entries, laid out side by side; split into runs if they do not all fit."""
        refs = list(dict.fromkeys(r for r in refs if r))
        if not refs:
            raise PortalError(422, "select at least one entry")
        with self.db.connect() as conn:
            t = self._template(conn, template_id)
        if not t["active"]:
            raise PortalError(409, "template %s v%d is not the active version" % (t["name"], t["version"]))
        layout = self._layout(t)
        for ref in refs:
            state = self._ref_state(ref)
            if state["busy"]:
                raise self._busy_refusal(ref, state)
        # Under the load lock: a run being loaded or marked at the station keeps its plates. Taking
        # one into a new run would leave the station with a run whose plates are no longer its own.
        with self._load_lock:
            job_ids = [self.job_from_source(ref, user, template_id)["id"] for ref in refs]
            on_laser = self._loaded_run()
            if on_laser is not None:
                with self.db.connect() as conn:
                    taken = conn.execute(
                        "SELECT source_ref, order_no, position FROM job WHERE batch_id = ? AND id IN (%s) "
                        "ORDER BY slot LIMIT 1" % ",".join("?" * len(job_ids)), [on_laser] + job_ids).fetchone()
                if taken:
                    raise PortalError(409, "position %s is in run %d loaded at the laser: plan it after that run"
                                      % (taken["source_ref"], on_laser))
            return self._write_batches(job_ids, refs, t, layout, user)

    def _loaded_run(self) -> Optional[int]:
        """The run (batch id) loaded at the station, None if a single job, nothing, or the agent is
        not reachable (it cannot mark then either)."""
        try:
            st = self.agent.status()
        except (AgentUnavailable, AgentRefused):
            return None
        key = str((st.get("job") or {}).get("job_id") or "")
        if st.get("state") in (S.LOADED, S.PREVIEW, S.MARKING) and key.startswith("B") and key[1:].isdigit():
            return int(key[1:])
        return None

    def _write_batches(self, job_ids: List[int], refs: List[str], t: Dict, layout: Dict, user: Dict) -> Dict:
        template_id = t["id"]
        batches = []
        with self.db.connect() as conn:
            group = None
            for start in range(0, len(job_ids), layout["capacity"]):
                chunk = job_ids[start:start + layout["capacity"]]
                bid = conn.execute(
                    "INSERT INTO batch (group_id, template_id, cols, rows, pitch_x, pitch_y, created_by, created_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (group, template_id, layout["cols"], layout["rows"], layout["pitch_x"], layout["pitch_y"],
                     user["username"], time.time())).lastrowid
                if group is None:
                    group = bid
                    conn.execute("UPDATE batch SET group_id = ? WHERE id = ?", (bid, bid))
                for slot, jid in enumerate(chunk):
                    conn.execute("UPDATE job SET batch_id = ?, slot = ? WHERE id = ?", (bid, slot, jid))
                batches.append(bid)
            orders = [r["order_no"] for r in conn.execute(
                "SELECT order_no FROM job WHERE id IN (%s)" % ",".join("?" * len(job_ids)), job_ids)]
            log_change(conn, _uname(user), "job", _subject(orders), "run",
                       None, {"runs": batches, "refs": refs, "template": "%s v%d" % (t["name"], t["version"])})
        return {"batches": batches, "capacity": layout["capacity"], "plates": len(job_ids)}

    def get_batch(self, batch_id: int) -> Dict:
        with self.db.connect() as conn:
            b = _row(conn.execute("SELECT * FROM batch WHERE id = ?", (batch_id,)).fetchone())
            if b is None:
                raise PortalError(404, "batch not found")
            ids = [r["id"] for r in conn.execute("SELECT id FROM job WHERE batch_id = ? ORDER BY slot", (batch_id,))]
            nxt = conn.execute(
                "SELECT b.id FROM batch b WHERE b.group_id = ? AND b.id > ? AND EXISTS (SELECT 1 FROM job j "
                "WHERE j.batch_id = b.id AND j.status NOT IN ('Marked', 'Cancelled')) ORDER BY b.id LIMIT 1",
                (b["group_id"], batch_id)).fetchone()
            t = self._template(conn, b["template_id"])
        layout = {"cols": b["cols"], "rows": b["rows"], "pitch_x": b["pitch_x"], "pitch_y": b["pitch_y"],
                  "plate": {"w": t.get("plate_width_mm"), "h": t.get("plate_height_mm")}}
        jobs, last = [], None
        for jid in ids:
            j = self.get_job(jid, next_ref=False)
            for a in j["attempts"][:1]:  # the newest first
                if last is None or a["started_at"] > last["started_at"]:
                    last = a
            dx, dy = self._slot_offset(layout, j["slot"])
            jobs.append({"id": j["id"], "slot": j["slot"], "dx": dx, "dy": dy, "order_no": j["order_no"],
                         "position": j["position"], "source_ref": j["source_ref"], "status": j["status"],
                         "values": j["values"], "validation": j["validation"], "already_marked": j["already_marked"]})
        return {"id": batch_id, "group_id": b["group_id"], "next_batch_id": nxt["id"] if nxt else None,
                "template": {k: t[k] for k in ("id", "name", "version", "active", "ezd_file", "changed_on_disk", "pen_adjust")},
                "fields": t["fields"], "layout": layout, "jobs": jobs,
                "last": last and {k: last[k] for k in ("run", "photo", "started_at", "operator", "result")},
                "created_by": b["created_by"], "created_at": b["created_at"]}

    def load_batch(self, batch_id: int, include_marked: bool = False, user: Optional[Dict] = None,
                   force: bool = False) -> Dict:
        """Load the run on the agent. Plates already marked stay out unless asked (re-mark)."""
        b = self.get_batch(batch_id)
        changed = False
        for j in b["jobs"]:
            full = self.get_job(j["id"], next_ref=False)
            changed = self._refresh_values(full) is not full or changed  # a new dict: the values changed
        if changed:
            b = self.get_batch(batch_id)  # with the positions' current values
        if b["template"]["changed_on_disk"]:
            raise PortalError(409, "template file changed outside the portal")
        unknown = [j for j in b["jobs"] if j["status"] == "Unknown"]
        if unknown:
            raise PortalError(409, "plate %d has an attempt without result; resolve it first" % (unknown[0]["slot"] + 1))
        todo = [j for j in b["jobs"] if j["status"] != "Cancelled" and (include_marked or j["status"] != "Marked")]
        if not todo:
            raise PortalError(409, "every plate of this run is marked or cancelled")
        key = "B%d" % batch_id
        with self._load_lock:
            self._not_measuring()
            self._take_over(key, user, force)
            specs = [s.to_dict() for s in self._specs(b["fields"])]
            slots = [{"key": str(j["id"]), "values": j["values"], "dx": j["dx"], "dy": j["dy"]} for j in todo]
            with self.db.connect() as conn:
                align = self.template_align(self._template(conn, b["template"]["id"]))
            out = self._agent(self.agent.load_job, key, b["template"]["ezd_file"], specs, slots,
                              b["layout"]["plate"], align)
            self.loaded_by = {"job_id": key, "username": _uname(user), "at": time.time()}
            return out

    def mark_batch(self, batch_id: int, user: Dict, remark_reason: Optional[str] = None) -> Dict:
        remark_reason = (remark_reason or "").strip() or None
        stops = self.stop_count
        with self._load_lock:  # see mark()
            self._not_measuring()
            st = self._agent(self.agent.status)
            if st["state"] != S.LOADED or not st.get("job") or st["job"]["job_id"] != "B%d" % batch_id:
                raise PortalError(409, "load this run on the station first")
            jobs, stale = {}, []
            for sl in st["job"]["slots"]:
                job = self.get_job(int(sl["key"]), next_ref=False)
                self._check_markable(job, remark_reason)
                if self._stale(sl.get("values") or {}, job):  # see mark()
                    stale.append(job["source_ref"] or "#%d" % job["id"])
                jobs[sl["key"]] = job
            if stale:
                raise PortalError(409, "values_changed", body={"error": "values_changed", "refs": stale})
            out = self._fire(st, jobs, user, remark_reason, stops=stops)
        out["batch_id"] = batch_id
        return out

    # ================================================================ results, watcher, recovery

    @staticmethod
    def _status_after(conn, job_id: int, result: str) -> str:
        """A job's status after a whole-plate RESULT: Marked stays Marked once a mark was logged."""
        done = conn.execute("SELECT 1 FROM mark_log WHERE job_id = ? AND entry = 'result' AND result = ?"
                            " AND entity IS NULL", (job_id, S.RESULT_MARKED)).fetchone()
        return "Marked" if done else JOB_STATUS_FOR_RESULT[result]

    def _record_result(self, attempt_id: str, result: str, duration_ms: Optional[int], error_code: Optional[int],
                       error: Optional[str], note: Optional[str] = None, set_job_status: bool = True) -> bool:
        """Append the result entry of one plate's attempt. Returns False if it was already logged."""
        with self.db.connect() as conn:
            s = conn.execute("SELECT * FROM mark_log WHERE attempt_id = ? AND entry = 'started'",
                             (attempt_id,)).fetchone()
            if s is None:
                log.error("result for unknown attempt %s", attempt_id)
                return False
            try:
                conn.execute(
                    "INSERT INTO mark_log (job_id, attempt_id, entry, timestamp, operator, template_id,"
                    " template_version, values_marked, result, duration_ms, remark_reason, agent_error_code,"
                    " agent_error, manual, app_version, note, entity) VALUES (?, ?, 'result', ?, ?, ?, ?, ?, ?, ?, ?,"
                    " ?, ?, ?, ?, ?, ?)",
                    (s["job_id"], attempt_id, time.time(), s["operator"], s["template_id"], s["template_version"],
                     s["values_marked"], result, duration_ms, s["remark_reason"], error_code, error, s["manual"],
                     __version__, note, s["entity"]),
                )
            except sqlite3.IntegrityError:
                return False
            # One object only (Station): the rest of the plate is not marked, so the job keeps its status.
            set_job_status = set_job_status and not s["entity"]
            if set_job_status:
                # A failed or stopped result never revives a job someone cancelled meanwhile; a mark
                # is a fact and always shows: marking the part again and failing does not undo it.
                conn.execute("UPDATE job SET status = ? WHERE id = ? AND (status != 'Cancelled' OR ? = 'Marked')",
                             (self._status_after(conn, s["job_id"], result), s["job_id"], JOB_STATUS_FOR_RESULT[result]))
            ref = conn.execute("SELECT source_ref FROM job WHERE id = ?", (s["job_id"],)).fetchone()["source_ref"]
            if set_job_status and result == S.RESULT_MARKED and ref:
                self._clear_once(conn, ref, None, "marked (job #%d)" % s["job_id"])
            local = isinstance(self.source, LocalSource)
            if set_job_status and result == S.RESULT_MARKED and ref and local and self.source.close_on_mark:
                # The portal's own orders: the position leaves the queue in the same step as the job
                # becomes Marked, so no page ever shows one without the other.
                if self.source.is_open(ref, conn=conn):
                    self.source.set_open(ref, False, conn=conn)
                    log_change(conn, "system", "order", ref, "open", True, False, note="marked")
        if set_job_status and result == S.RESULT_MARKED and ref and not local:
            try:
                self.source.on_marked(ref)  # an external source: read-only (nothing happens) or its own way
            except Exception:  # noqa: BLE001 - the log entry is what matters
                log.exception("source could not record the mark of %s", ref)
        if set_job_status and result == S.RESULT_MARKED and ref:
            try:
                with self.db.connect() as conn:
                    j = conn.execute("SELECT order_no FROM job WHERE source_ref = ? AND order_no IS NOT NULL LIMIT 1",
                                     (ref,)).fetchone()
                    if j:
                        self._auto_order_status(conn, j["order_no"], "marked: %s" % ref)
            except Exception:  # noqa: BLE001 - the order status must not break logging the mark
                log.exception("order status after the mark of %s", ref)
        return True

    @staticmethod
    def _run_id(plate_attempt_id: str) -> str:
        """'<run>.<slot>' -> '<run>'; ids from before runs had slots have no dot."""
        return plate_attempt_id.split(".", 1)[0]

    def _plate_ids(self, run_id: str) -> List[str]:
        with self.db.connect() as conn:
            return [r["attempt_id"] for r in conn.execute(
                "SELECT attempt_id FROM mark_log WHERE entry = 'started' AND (attempt_id = ? OR attempt_id LIKE ?)",
                (run_id, run_id + ".%"))]

    def _settle(self, att: Dict) -> None:
        # Under the load lock: a Laden pressed the moment the result shows (Nachmarkieren) comes
        # after the unload below, not before it (it would be unloaded again). Settled all the same
        # if the lock is not had in time; only the unload is left out then.
        locked = self._load_lock.acquire(timeout=30)
        try:
            if self._settle_locked(att) and locked:
                self._unload_after_mark(att)
        finally:
            if locked:
                self._load_lock.release()

    def _settle_locked(self, att: Dict) -> bool:
        """Log the run's results and ack it; False if the ack did not go through."""
        run_id = att["attempt_id"]
        by_slot = {str(rec["slot"]): rec for rec in att.get("slots") or []}
        for plate_id in self._plate_ids(run_id):
            rec = by_slot.get(plate_id.split(".", 1)[1] if "." in plate_id else "0")
            if rec is None:  # older single-plate attempt
                rec = {"result": att["result"], "error_code": att.get("error_code"),
                       "error_message": att.get("error_message"), "started_at": att.get("started_at"),
                       "finished_at": att.get("finished_at")}
            duration = (int(round((rec["finished_at"] - rec["started_at"]) * 1000))
                        if rec.get("started_at") and rec.get("finished_at") else None)
            if rec["result"] == "not_fired":
                self._record_result(plate_id, S.RESULT_FAILED, 0, None, None,
                                    note="not fired: the run ended before this plate", set_job_status=False)
            else:  # one object only (mark_log.entity): _record_result leaves the job's status alone
                self._record_result(plate_id, rec["result"], duration, rec.get("error_code"),
                                    rec.get("error_message"))
        try:
            self.agent.ack(run_id)  # only now does the agent take the next job
        except (AgentUnavailable, AgentRefused) as e:
            log.warning("ack of %s failed (%s); recovery retries", run_id, e)
            return False
        return True

    def _unload_after_mark(self, att: Dict) -> None:
        """A job or run marked in full is done: off the laser, so that START (or Mark on a screen
        still open) cannot mark the same plate a second time. Marking it again means loading it
        again (Nachmarkieren, with a reason). One object marked alone: the plate is not done, the
        job stays loaded for the rest. Called with the load lock held."""
        if att.get("result") != S.RESULT_MARKED or att.get("entity"):
            return
        key = att.get("job_id")
        try:
            st = self.agent.status()
            if st.get("state") != S.LOADED or (st.get("job") or {}).get("job_id") != key:
                return
            self.agent.unload_job()
            if self.loaded_by and self.loaded_by.get("job_id") == key:
                self.loaded_by = None
            log.info("job %s marked in full: unloaded from the laser", key)
        except (AgentUnavailable, AgentRefused) as e:
            log.warning("unload of %s after its mark failed: %s", key, e)

    def _set_unknown(self, run_id: str) -> None:
        with self.db.connect() as conn:
            for plate_id in self._plate_ids(run_id):
                done = conn.execute("SELECT 1 FROM mark_log WHERE attempt_id = ? AND entry = 'result'",
                                    (plate_id,)).fetchone()
                if not done:
                    # Not if a later attempt of the job has its result already (its status stays).
                    changed = conn.execute(
                        "UPDATE job SET status = 'Unknown' WHERE id = (SELECT job_id FROM mark_log "
                        "WHERE attempt_id = ? AND entry = 'started') AND status NOT IN ('Cancelled', 'Unknown') "
                        "AND NOT EXISTS (SELECT 1 FROM mark_log r WHERE r.job_id = job.id AND r.entry = 'result' "
                        "AND r.timestamp > (SELECT timestamp FROM mark_log WHERE attempt_id = ? AND entry = 'started'))",
                        (plate_id, plate_id)).rowcount
                    if changed:  # logged once: other browsers show it, and it is on record
                        j = conn.execute("SELECT j.id, j.source_ref FROM job j JOIN mark_log s ON s.job_id = j.id "
                                         "WHERE s.attempt_id = ? AND s.entry = 'started'", (plate_id,)).fetchone()
                        log_change(conn, "system", "job", j["source_ref"] or "#%d" % j["id"], "status", None,
                                   "Unknown", note="no result from the agent for attempt %s" % plate_id)
        log.warning("run %s has plates without result; their jobs are set to Unknown", run_id)

    def _watch(self, run_id: str, reserved: bool = False) -> None:
        """reserved: _fire put the run in _watching before logging it (so recovery leaves it alone)."""
        with self._watch_lock:
            if run_id in self._watching and not reserved:
                return
            self._watching.add(run_id)
        threading.Thread(target=self._watch_loop, args=(run_id,), name="watch-" + run_id[:8], daemon=True).start()

    def _watch_loop(self, run_id: str) -> None:
        taken = False
        try:
            deadline = time.time() + 1800  # a run of many plates may take long
            while time.time() < deadline and not self._stop_bg.is_set():
                self.photos.expect(run_id)
                try:
                    att = self.agent.attempt(run_id, wait=20)
                except AgentUnavailable:
                    time.sleep(2)
                    continue
                except AgentRefused as e:
                    if e.status_code == 404:  # agent restarted: the outcome is lost
                        self._set_unknown(run_id)
                    return
                except Exception:  # noqa: BLE001 - keep watching; recovery is the fallback
                    log.exception("watching run %s", run_id)
                    time.sleep(2)
                    continue
                if att.get("finished"):
                    self.photos.take(run_id, att)  # at once: the operator takes the part out next
                    taken = True
                    try:
                        self._settle(att)
                    except Exception:  # noqa: BLE001 - recovery retries in 30 s
                        log.exception("settling run %s", run_id)
                    return
        finally:
            if not taken:
                self.photos.forget(run_id)
            with self._watch_lock:
                self._watching.discard(run_id)

    def dangling_attempts(self) -> List[str]:
        """Plate attempts with a 'started' entry and no result."""
        with self.db.connect() as conn:
            return [r["attempt_id"] for r in conn.execute(
                "SELECT s.attempt_id FROM mark_log s LEFT JOIN mark_log r "
                "ON r.attempt_id = s.attempt_id AND r.entry = 'result' "
                "WHERE s.entry = 'started' AND r.id IS NULL")]

    def recover(self) -> None:
        """Settle runs without a result, after a back-end restart or a lost agent connection."""
        for run_id in list(dict.fromkeys(self._run_id(a) for a in self.dangling_attempts())):
            with self._watch_lock:
                if run_id in self._watching:
                    continue
            try:
                att = self.agent.attempt(run_id)
            except AgentUnavailable:
                return
            except AgentRefused as e:
                if e.status_code == 404:
                    self._set_unknown(run_id)
                continue
            if att["finished"]:
                self._settle(att)
            else:
                self._watch(run_id)
        # A result we logged whose ack was lost.
        try:
            st = self.agent.status()
        except (AgentUnavailable, AgentRefused):
            return
        unacked = st.get("unacked_attempt")
        if unacked:
            plates = self._plate_ids(unacked)
            with self.db.connect() as conn:
                logged = all(conn.execute("SELECT 1 FROM mark_log WHERE attempt_id = ? AND entry = 'result'",
                                          (p,)).fetchone() for p in plates) if plates else False
            if logged:
                try:
                    self.agent.ack(unacked)
                except (AgentUnavailable, AgentRefused):
                    pass

    def resolve_unknown(self, job_id: int, result: str, user: Dict, note: str = "") -> Dict:
        """The operator inspected the part after a crash and records what it shows."""
        if result not in (S.RESULT_MARKED, S.RESULT_FAILED):
            raise PortalError(422, "result must be 'marked' or 'failed'")
        job = self.get_job(job_id)
        if job["status"] != "Unknown":
            raise PortalError(409, "job is not Unknown")
        with self.db.connect() as conn:
            open_ = conn.execute(
                "SELECT s.attempt_id, s.entity FROM mark_log s LEFT JOIN mark_log r ON r.attempt_id = s.attempt_id "
                "AND r.entry = 'result' WHERE s.entry = 'started' AND r.id IS NULL AND s.job_id = ?",
                (job_id,)).fetchall()
        text = "resolved by inspection by %s%s" % (user["username"], (": " + note) if note else "")
        for r in open_:
            self._record_result(r["attempt_id"], result, None, None, None, note=text)
        # One object only (mark_log.entity) says nothing about the rest of the plate: the job then goes
        # back to what its last whole-plate mark says (Marked, else Open), not to this object's result.
        whole = not open_ or any(not r["entity"] for r in open_)
        with self.db.connect() as conn:
            status = self._status_after(conn, job_id, result)
            if not whole:
                done = conn.execute("SELECT 1 FROM mark_log WHERE job_id = ? AND entry = 'result' AND result = ?"
                                    " AND entity IS NULL", (job_id, S.RESULT_MARKED)).fetchone()
                status = "Marked" if done else "Open"
            conn.execute("UPDATE job SET status = ? WHERE id = ?", (status, job_id))
        return self.get_job(job_id)

    def start_background(self, interval: float = 30.0) -> None:
        def loop():
            while not self._stop_bg.is_set():
                try:
                    self.recover()
                except Exception:  # noqa: BLE001
                    log.exception("recovery failed")
                try:
                    self.read_template_fields()
                except Exception:  # noqa: BLE001
                    log.exception("reading pending template fields failed")
                self._stop_bg.wait(interval)

        threading.Thread(target=loop, name="recovery", daemon=True).start()

    def stop_background(self) -> None:
        self._stop_bg.set()

    # ================================================================ local source (Orders screen)

    def _local(self) -> LocalSource:
        if not getattr(self.source, "writable", False):
            raise PortalError(409, "the source is an external database and read-only here")
        return self.source

    def source_columns(self) -> Dict:
        try:
            cols = self.source.columns()
        except SourceUnavailable:
            cols = []
        with self.db.connect() as conn:
            # The test template's {tag} / DN{dn} PN{pn} are the program's own example, not columns of
            # this site: they must not be suggested for every template.
            defs = sorted(self._variables(conn).values(), key=lambda v: v["name"].lower())
            rules = [r["source_column"] for r in conn.execute(
                "SELECT DISTINCT f.source_column FROM template_field f JOIN template t"
                " ON t.id = f.template_id WHERE f.source_column IS NOT NULL AND t.name != 'test'")]
            for src in rules:
                if fill_rules.var_ref(src):
                    continue  # "@druck" is a variable, no column (offered below)
                for n in fill_rules.names_used(src):
                    if n not in cols and n not in fill_rules.DATE_KEYS:
                        cols.append(n)
        return {"source": self.source.name, "writable": bool(getattr(self.source, "writable", False)),
                "columns": sorted(cols), "date_keys": list(fill_rules.DATE_KEYS),
                # Shared by all templates; a field links to one with "@name".
                "variables": [{k: v[k] for k in ("name",) + VAR_TYPE_KEYS} for v in defs]}

    def part_type_columns(self, part_type: str) -> List[str]:
        """Columns the active templates of a part type read (all its templates together)."""
        cols = []
        with self.db.connect() as conn:
            for name in self._part_templates(conn, part_type):
                t = self._active_template(conn, name)
                for c in (self._columns_of(t["fields"]) if t else []):
                    if c not in cols:
                        cols.append(c)
        return cols

    def _ref_state(self, ref: str, conn=None) -> Dict:
        """CONN: read inside the caller's transaction (BEGIN IMMEDIATE), so a mark cannot start
        between this check and the caller's write."""
        if conn is None:
            with self.db.connect() as c:
                return self._ref_state(ref, c)
        rows = conn.execute("SELECT id, status FROM job WHERE source_ref = ?", (ref,)).fetchall()
        marking = conn.execute(
            "SELECT 1 FROM job j JOIN mark_log s ON s.job_id = j.id AND s.entry = 'started' "
            "LEFT JOIN mark_log r ON r.attempt_id = s.attempt_id AND r.entry = 'result' "
            "WHERE j.source_ref = ? AND r.id IS NULL", (ref,)).fetchone()
        unknown = any(r["status"] == "Unknown" for r in rows)
        return {"marked": any(r["status"] == "Marked" for r in rows),
                # Being marked right now, or Unknown: its values and template must not change.
                "marking": bool(marking), "unknown": unknown and not marking,
                "busy": unknown or bool(marking)}

    @staticmethod
    def _busy_refusal(ref: str, state: Dict) -> "PortalError":
        """The two cases need different things from the user: wait, or settle the attempt."""
        if state.get("marking"):
            return PortalError(409, "position %s is being marked right now: change it after the mark" % ref)
        return PortalError(409, "position %s has an attempt without result; resolve it first" % ref)

    def source_items(self, text: str = "", include_closed: bool = False, limit: int = 1000) -> List[Dict]:
        """At most LIMIT positions (the caller asks for one more than it shows, to say the list is cut)."""
        src = self._local()
        items = []
        with self.db.connect() as conn:
            plans = {r["order_no"]: r for r in conn.execute("SELECT order_no, laser_date, template_name, status FROM order_plan")}
            own = {r["ref"]: r["template_name"] for r in conn.execute(
                "SELECT ref, template_name FROM queue_item WHERE template_name IS NOT NULL")}
            for r in src.search(text, limit=limit, include_closed=include_closed):
                j = conn.execute("SELECT id, status FROM job WHERE source_ref = ? AND status != 'Cancelled' "
                                 "ORDER BY id DESC LIMIT 1", (r.ref,)).fetchone()
                op = plans.get(r.order_no)
                items.append({"ref": r.ref, "order_no": r.order_no, "position": r.position,
                              "part_type": r.part_type, "open": bool(src.is_open(r.ref, conn=conn)),
                              "values": _item_values(r.values),
                              "laser_date": op["laser_date"] if op else None,
                              "status": (op["status"] if op else None) or "ready",  # of the whole order
                              "template_name": op["template_name"] if op else None,
                              # None = the order's template (also when the own one is the same)
                              "item_template_name": own.get(r.ref) if own.get(r.ref) != (op["template_name"] if op else None) else None,
                              "job_id": j["id"] if j else None, "job_status": j["status"] if j else None})
        return items

    def _save_item(self, conn, order_no, position, part_type, values: Dict, user: Optional[Dict],
                   open_: Optional[bool] = None, note: Optional[str] = None) -> Dict:
        """Create or change one local item on CONN, with its change-log rows. OPEN_ None: a new item is
        open, an existing one keeps its state (a set-aside position does not come back by itself)."""
        src = self._local()
        ref = LocalSource.make_ref(str(order_no or "").strip(), str(position or "").strip())
        self._hold(conn)
        state = self._ref_state(ref, conn)
        if state["busy"]:
            raise self._busy_refusal(ref, state)
        old = src.get(ref, conn=conn)
        if state["marked"] and old is not None:
            if old.part_type != str(part_type or "").strip() or _item_values(old.values) \
                    != {k: str(v).strip() for k, v in (values or {}).items()}:
                raise PortalError(409, "position %s is already marked; its values can no longer change" % ref)
        was_open = src.is_open(ref, conn=conn)
        if open_ is None:
            open_ = bool(was_open) if old is not None else True
        try:
            rec, created = src.upsert(order_no, position, part_type, values, _uname(user), open_, conn=conn)
        except ValueError as e:
            raise PortalError(422, str(e))
        u = _uname(user)
        if created:
            log_change(conn, u, "order", rec.ref, "create", None,
                       {"part_type": rec.part_type, "values": _item_values(rec.values), "open": bool(open_)}, note=note)
        else:
            if old.part_type != rec.part_type:
                log_change(conn, u, "order", rec.ref, "part_type", old.part_type, rec.part_type, note=note)
            if _item_values(old.values) != _item_values(rec.values):
                log_change(conn, u, "order", rec.ref, "values", _item_values(old.values), _item_values(rec.values),
                           note=note)
            if bool(was_open) != bool(open_):
                log_change(conn, u, "order", rec.ref, "open", bool(was_open), bool(open_), note=note)
        return {"ref": rec.ref, "created": created}

    def _queue_add(self, conn, pairs, user: Optional[Dict], note: Optional[str] = None) -> List[str]:
        """Put (ref, order_no) pairs into the queue if not there yet; one log row per order."""
        added: Dict[str, List[str]] = {}
        now = time.time()
        for ref, order_no in pairs:
            if conn.execute("INSERT OR IGNORE INTO queue_item (ref, order_no, added_at, added_by) VALUES (?, ?, ?, ?)",
                            (ref, order_no, now, _uname(user))).rowcount:
                added.setdefault(order_no, []).append(ref)
        for order_no, refs in added.items():
            log_change(conn, _uname(user), "queue", order_no, "add", None, refs, note=note)
        return [r for refs in added.values() for r in refs]

    def source_save(self, order_no: str, position: str, part_type: str, values: Dict, user: Dict,
                    open_: bool = True) -> Dict:
        with self.db.connect() as conn:
            out = self._save_item(conn, order_no, position, part_type, values, user, open_)
            if out["created"] and open_:
                self._queue_add(conn, [(out["ref"], str(order_no).strip())], user)
        return out

    def source_order(self, order_no: str, positions: List[Dict], user: Dict, part_type: str = "",
                     template_name: Optional[str] = None, laser_date: Optional[str] = None,
                     status: Optional[str] = None, replace: bool = False) -> Dict:
        """An order from the Orders screen: its positions, its plan (template, laser date, part) and
        its items in the queue, in one transaction. template_name None: not given (the part's only
        template is used if it has one). A position that already exists is only replaced with
        REPLACE: an order number typed a second time must not overwrite the first order's values."""
        src = self._local()
        order_no = str(order_no or "").strip()
        if not order_no:
            raise PortalError(422, "missing order_no")
        for p in positions:
            if not isinstance(p, dict) or not isinstance(p.get("values") or {}, dict):
                raise PortalError(422, "a position must be {\"position\": ..., \"values\": {...}}")
        part_type = str(part_type or "").strip()
        changes: Dict = {}
        if template_name is not None:
            if not str(template_name).strip():
                raise PortalError(422, "choose a template")
            changes["template_name"] = template_name
        if laser_date is not None:
            changes["laser_date"] = laser_date
        if part_type:
            changes["part_type"] = part_type
        with self.db.connect() as conn:
            # Before the checks: two people adding the same position at once come one after the other, and
            # the second is told it exists instead of replacing the first one's values.
            self._hold(conn)
            if not replace:
                there = []
                for p in positions:
                    ref = LocalSource.make_ref(order_no, str(p.get("position", "") or "").strip())
                    if ref not in there and src.get(ref, conn=conn) is not None:
                        there.append(ref)
                if there:
                    raise PortalError(409, "positions_exist", body={"error": "positions_exist", "refs": there})
            new_order = not conn.execute("SELECT 1 FROM source_item WHERE order_no = ? LIMIT 1", (order_no,)).fetchone()
            if new_order:
                # Status only for a new order: the form always sends one, and adding positions to an
                # existing order must not set it back (e.g. "In Arbeit" to "In Prüfung", out of the queue).
                # someone releases it to "Bereit zum Lasern"; without the status every order is ready
                changes["status"] = status or ("review" if ORDER_STATUS_ON else "ready")
            if changes:
                self._set_plan_fields(conn, order_no, changes, user)
            saved = []
            for p in positions:
                vals = {str(k): "" if v is None else str(v) for k, v in (p.get("values") or {}).items()}
                saved.append(self._save_item(conn, order_no, str(p.get("position", "")), part_type, vals, user))
            created = [s["ref"] for s in saved if s["created"]]
            if created:
                log_change(conn, _uname(user), "order", order_no, "create" if new_order else "positions added",
                           None, {"positions": created, **{k: changes.get(k) for k in changes}})
            # Into the queue: the open ones (a set-aside position saved again stays set aside).
            self._queue_add(conn, [(s["ref"], order_no) for s in saved if src.is_open(s["ref"], conn=conn)], user)
            # A position may have its own template ("template_name" in the position; empty = the order's).
            for p, s in zip(positions, saved):
                if "template_name" in p:
                    self._set_item_template(conn, s["ref"], p.get("template_name"), user)
            if not new_order and created:
                self._auto_order_status(conn, order_no, "positions added")
        return {"saved": saved}

    def _set_plan_fields(self, conn, order_no: str, changes: Dict, user: Optional[Dict],
                         note: Optional[str] = None) -> Dict:
        """Laser date, template, part, status of one order (order_plan); returns the changed fields."""
        row = conn.execute("SELECT * FROM order_plan WHERE order_no = ?", (order_no,)).fetchone()
        old = dict(row) if row else {}
        new = {}
        if "laser_date" in changes:
            try:
                new["laser_date"] = P.valid_date(changes["laser_date"])
            except ValueError:
                raise PortalError(422, "laser_date must be a date YYYY-MM-DD")
        if "template_name" in changes:
            name = str(changes["template_name"] or "").strip() or None
            if name and not conn.execute("SELECT 1 FROM template WHERE name = ? AND active = 1", (name,)).fetchone():
                raise PortalError(422, "template %r has no active version" % name)
            new["template_name"] = name
        if "part_type" in changes:
            new["part_type"] = str(changes["part_type"] or "").strip() or None
        if "status" in changes:
            st = str(changes["status"] or "").strip()
            if st not in ORDER_STATUSES:
                raise PortalError(422, "status must be one of %s" % ", ".join(ORDER_STATUSES))
            new["status"] = st
        if row is not None:
            old["status"] = old.get("status") or "ready"  # NULL = ready
        diff = {k: v for k, v in new.items() if old.get(k) != v}
        now = time.time()
        if row is None:
            conn.execute("INSERT INTO order_plan (order_no, laser_date, template_name, part_type, status, created_at,"
                         " created_by, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (order_no, new.get("laser_date"), new.get("template_name"), new.get("part_type"),
                          new.get("status"), now, _uname(user), now))
        elif diff:
            conn.execute("UPDATE order_plan SET %s, updated_at = ? WHERE order_no = ?"
                         % ", ".join("%s = ?" % k for k in diff), list(diff.values()) + [now, order_no])
        for k, v in diff.items():
            log_change(conn, _uname(user), "order", order_no, k, old.get(k), v, note=note)
        if diff.get("template_name"):
            # A position's own template that is now the order's: it simply follows the order (same
            # effective template, so nothing to log).
            conn.execute("UPDATE queue_item SET template_name = NULL WHERE order_no = ? AND template_name = ?",
                         (order_no, diff["template_name"]))
        return diff

    def _auto_order_status(self, conn, order_no: str, note: str) -> None:
        """In Arbeit once a position is marked, Erledigt when none is open any more (marked or set
        aside), back to Bereit if reopened before anything was marked. In Prüfung and Zurückgestellt
        are only changed by hand. Local orders only (the company database has no open flag here)."""
        if not getattr(self.source, "writable", False):
            return
        row = conn.execute("SELECT status FROM order_plan WHERE order_no = ?", (order_no,)).fetchone()
        cur = (row["status"] if row else None) or "ready"
        if cur in ("review", "hold"):
            return
        items = conn.execute("SELECT ref, open FROM source_item WHERE order_no = ?", (order_no,)).fetchall()
        if not items:
            return
        marked = conn.execute("SELECT 1 FROM job WHERE status = 'Marked' AND source_ref IN (SELECT ref FROM source_item"
                              " WHERE order_no = ?) LIMIT 1", (order_no,)).fetchone() is not None
        if all(not r["open"] for r in items):
            new = "done"
        elif marked:
            new = "progress"
        else:
            new = "ready"
        if new != cur:
            self._set_plan_fields(conn, order_no, {"status": new}, None, note=note)  # logged as "system"

    def set_order_plan(self, order_no: str, changes: Dict, user: Dict) -> Dict:
        """Aufträge screen: laser date, template (active template name or none) and part of an order."""
        order_no = str(order_no or "").strip()
        changes = {k: v for k, v in (changes or {}).items()
                   if k in ("laser_date", "template_name", "part_type", "status") and (k != "status" or v is not None)}
        try:
            records = self.source.order_records(order_no)
        except SourceUnavailable:
            records = []
        with self.db.connect() as conn:
            if not (records or conn.execute("SELECT 1 FROM order_plan WHERE order_no = ?", (order_no,)).fetchone()
                    or conn.execute("SELECT 1 FROM queue_item WHERE order_no = ?", (order_no,)).fetchone()):
                raise PortalError(404, "no order %r" % order_no)
            self._hold(conn)
            diff = self._set_plan_fields(conn, order_no, changes, user)
            if diff.get("template_name"):
                self._drop_jobs_of_other_templates(conn, order_no, diff["template_name"], user)
            skipped: List[str] = []
            if "part_type" in diff and getattr(self.source, "writable", False):
                part = diff["part_type"] or ""
                refs = [r["ref"] for r in conn.execute(
                    "SELECT ref FROM source_item WHERE order_no = ? AND part_type != ? AND ref NOT IN "
                    "(SELECT source_ref FROM job WHERE status = 'Marked' AND source_ref IS NOT NULL)", (order_no, part))]
                self._hold(conn)
                for ref in refs:
                    if self._ref_state(ref, conn)["busy"]:
                        # Being marked or without result: it keeps its part until that is settled.
                        skipped.append(ref)
                        continue
                    old = conn.execute("SELECT part_type FROM source_item WHERE ref = ?", (ref,)).fetchone()["part_type"]
                    conn.execute("UPDATE source_item SET part_type = ?, updated_at = ? WHERE ref = ?",
                                 (part, time.time(), ref))
                    log_change(conn, _uname(user), "order", ref, "part_type", old, part, note="part of the order")
        return {"ok": True, "skipped": skipped} if skipped else {"ok": True}

    def _drop_jobs_of_other_templates(self, conn, order_no: str, name: str, user: Optional[Dict]) -> None:
        """The order's template is NAME now: jobs opened (perhaps loaded) with another one are cancelled,
        as when a single position's template changes, so the laser cannot mark with the old one. Not the
        positions with a template of their own, nor one that is being marked or has no result yet."""
        for r in conn.execute("SELECT DISTINCT j.source_ref AS ref FROM job j LEFT JOIN queue_item q ON q.ref = j.source_ref "
                              "WHERE j.order_no = ? AND j.source_ref IS NOT NULL AND j.status IN ('Open', 'Failed') "
                              "AND q.template_name IS NULL AND q.once_template_name IS NULL", (order_no,)).fetchall():
            if self._ref_state(r["ref"], conn)["busy"]:
                continue
            ids = self._cancel_jobs(conn, "source_ref = ? AND status IN ('Open', 'Failed') "
                                    "AND template_id NOT IN (SELECT id FROM template WHERE name = ?)", (r["ref"], name))
            if ids:
                log_change(conn, _uname(user), "order", r["ref"], "cancel_jobs", None, ids, note="template %s instead" % name)

    def _set_item_template(self, conn, ref: str, name: Optional[str], user: Optional[Dict],
                           note: Optional[str] = None) -> List[str]:
        """One position's own template (None or the order's template = follow the order). Clears a
        one-off change, cancels open jobs of another template, logs it. Returns the columns the
        position's template needs that it has no value for (it can still be saved)."""
        name = str(name or "").strip() or None
        rec = self._local().get(ref, conn=conn)
        if rec is None:
            raise PortalError(404, "no position %r" % ref)
        self._hold(conn)
        state = self._ref_state(ref, conn)
        if state["marked"]:
            raise PortalError(409, "position %s is already marked" % ref)
        if state["busy"]:
            raise self._busy_refusal(ref, state)
        if name and not conn.execute("SELECT 1 FROM template WHERE name = ? AND active = 1", (name,)).fetchone():
            raise PortalError(422, "template %r has no active version" % name)
        op = conn.execute("SELECT template_name FROM order_plan WHERE order_no = ?", (rec.order_no,)).fetchone()
        order_tpl = op["template_name"] if op else None
        store = None if name == order_tpl else name
        conn.execute("INSERT OR IGNORE INTO queue_item (ref, order_no, added_at, added_by) VALUES (?, ?, ?, ?)",
                     (ref, rec.order_no, time.time(), _uname(user)))
        row = conn.execute("SELECT template_name, once_template_name FROM queue_item WHERE ref = ?", (ref,)).fetchone()
        if row["template_name"] != store or row["once_template_name"]:
            conn.execute("UPDATE queue_item SET template_name = ?, once_template_name = NULL WHERE ref = ?", (store, ref))
            log_change(conn, _uname(user), "order", ref, "template_name", row["template_name"] or order_tpl,
                       store or order_tpl, note=note or ("follows the order" if store is None else "own template"))
        effective = store or order_tpl
        if not effective:
            return []
        cancelled = self._cancel_jobs(conn, "source_ref = ? AND status IN ('Open', 'Failed') "
                                      "AND template_id NOT IN (SELECT id FROM template WHERE name = ?)", (ref, effective))
        if cancelled:
            log_change(conn, _uname(user), "order", ref, "cancel_jobs", None, cancelled,
                       note="template %s instead" % effective)
        t = self._active_template(conn, effective)
        return self.missing_of(t["fields"], rec.values) if t else []

    def set_item_template(self, ref: str, template_name: Optional[str], user: Dict) -> Dict:
        """Aufträge screen: a position's own template (empty = the order's)."""
        with self.db.connect() as conn:
            missing = self._set_item_template(conn, ref, template_name, user)
        return {"ok": True, "missing": missing}

    def source_set_open(self, ref: str, open_: bool, user: Optional[Dict] = None) -> None:
        src = self._local()
        with self.db.connect() as conn:
            was = src.is_open(ref, conn=conn)
            if was is None:
                raise PortalError(404, "no position %r" % ref)
            src.set_open(ref, open_, conn=conn)
            if was != bool(open_):
                log_change(conn, _uname(user), "order", ref, "open", was, bool(open_),
                           note="reopened" if open_ else "closed")
                rec = src.get(ref, conn=conn)
                if rec is not None:
                    self._auto_order_status(conn, rec.order_no, "position %s %s" % (ref, "reopened" if open_ else "closed"))

    @staticmethod
    def next_position(taken: List[str]) -> str:
        """The position after the highest numbered one, at least 3 digits (001, 002, ...)."""
        nums = [p for p in taken if re.fullmatch(r"\d+", p or "")]
        if not nums:
            return "001"
        top = max(nums, key=int)
        return str(int(top) + 1).zfill(max(3, len(top)))

    def source_duplicate(self, ref: str, user: Optional[Dict] = None) -> Dict:
        """A copy of a position as the next position of its order: values, part and own template
        (also of a marked or closed one). The copy is open and in the queue."""
        src = self._local()
        rec = src.get(ref)
        if rec is None:
            raise PortalError(404, "no position %r" % ref)
        with self.db.connect() as conn:
            self._hold(conn)
            taken = [r["position"] for r in conn.execute("SELECT position FROM source_item WHERE order_no = ?",
                                                         (rec.order_no,))]
            position = self.next_position(taken)
            own = conn.execute("SELECT template_name FROM queue_item WHERE ref = ?", (ref,)).fetchone()
            saved = self._save_item(conn, rec.order_no, position, rec.part_type, _item_values(rec.values), user,
                                    open_=True, note="copy of %s" % ref)
            self._queue_add(conn, [(saved["ref"], rec.order_no)], user)
            if own and own["template_name"]:
                self._set_item_template(conn, saved["ref"], own["template_name"], user)
            self._auto_order_status(conn, rec.order_no, "positions added")
        return {"ref": saved["ref"], "position": position}

    def source_delete(self, ref: str, user: Optional[Dict] = None) -> None:
        src = self._local()
        with self.db.connect() as conn:
            self._hold(conn)
            state = self._ref_state(ref, conn)
            if state["marked"]:
                raise PortalError(409, "position %s is marked: close it instead of deleting it" % ref)
            if state["busy"]:
                raise self._busy_refusal(ref, state)
            old = src.get(ref, conn=conn)
            if old is None or not src.delete(ref, conn=conn):
                raise PortalError(404, "no position %r" % ref)
            cancelled = self._cancel_jobs(conn, "source_ref = ? AND status IN ('Open', 'Failed')", (ref,))
            queued = conn.execute("DELETE FROM queue_item WHERE ref = ?", (ref,)).rowcount
            notes = (["removed from the queue"] if queued else []) + (
                ["cancelled jobs %s" % ", ".join("#%d" % i for i in cancelled)] if cancelled else [])
            log_change(conn, _uname(user), "order", ref, "delete",
                       {"part_type": old.part_type, "values": _item_values(old.values)}, None,
                       note="; ".join(notes) or None)
            self._auto_order_status(conn, old.order_no, "position %s deleted" % ref)

    def source_import(self, data: bytes, user: Dict) -> Dict:
        self._local()
        try:
            rows = LocalSource.parse_csv(data)
        except (ValueError, csv.Error) as e:  # csv.Error: NUL bytes, a field over the size limit
            raise PortalError(422, "CSV: %s" % e)
        report = {"created": 0, "updated": 0, "skipped": []}
        with self.db.connect() as conn:
            known = {r["order_no"] for r in conn.execute("SELECT order_no FROM source_item UNION SELECT order_no FROM order_plan")}
            new = []

            def queue_new():
                # With every part written: an import that ends half-way (database busy, the program
                # ended) must not leave open positions that are not in the queue.
                self._queue_add(conn, new, user, note="CSV import")
                # New orders start "In Prüfung", like those entered on the Orders screen.
                for order_no in sorted({o for _r, o in new} - known) if ORDER_STATUS_ON else ():
                    self._set_plan_fields(conn, order_no, {"status": "review"}, user, note="CSV import")
                known.update(o for _r, o in new)
                del new[:]

            chunk = time.monotonic()
            for line, row in enumerate(rows, start=2):
                if time.monotonic() - chunk > IMPORT_CHUNK_S:
                    # Written in parts with a gap between: a big file must not hold the database for
                    # longer than others wait (10 s), or a mark's log entries and Stop fail meanwhile.
                    queue_new()
                    conn.commit()
                    time.sleep(IMPORT_GAP_S)
                    chunk = time.monotonic()
                values = {k: v for k, v in row.items() if k not in ("order_no", "position", "part_type", "open")}
                # The "open" column of an exported file: without it (or empty), a position keeps its state.
                flag = str(row.get("open") or "").strip().lower()
                if flag in ("", "-"):
                    open_ = None
                elif flag in ("1", "true", "yes", "ja", "x", "offen", "open"):
                    open_ = True
                elif flag in ("0", "false", "no", "nein", "zu", "closed", "geschlossen"):
                    open_ = False
                else:
                    report["skipped"].append({"line": line, "reason": "open: %r is neither 1 nor 0" % row.get("open")})
                    continue
                part_type = row.get("part_type")
                old = self.source.get(LocalSource.make_ref(str(row.get("order_no") or "").strip(),
                                                           str(row.get("position") or "").strip()), conn=conn)
                if old is not None:
                    # A file with some columns changes those: the part type and the other values stay
                    # (like the open column). An empty cell for a value the position does not have is
                    # not a value: an exported file has a cell for every column on every line.
                    if "part_type" not in row:
                        part_type = old.part_type
                    values = dict(_item_values(old.values), **{k: v for k, v in values.items()
                                                               if str(v).strip() or k in old.values})
                else:
                    values = {k: v for k, v in values.items() if str(v).strip()}
                try:
                    out = self._save_item(conn, row.get("order_no"), row.get("position"), part_type,
                                          values, user, open_, note="CSV import")
                except PortalError as e:
                    report["skipped"].append({"line": line, "reason": e.message})
                    continue
                report["created" if out["created"] else "updated"] += 1
                if out["created"] and open_ is not False:
                    new.append((out["ref"], str(row.get("order_no") or "").strip()))
            queue_new()
            log_change(conn, _uname(user), "order", "import", "import", None, report, note="CSV import")
        return report

    # ================================================================ planning board (Warteschlange)

    def _source_records(self, refs: List[str]) -> Dict[str, tuple]:
        """ref -> (record, open). Raises SourceUnavailable."""
        if isinstance(self.source, LocalSource):
            return self.source.get_many(refs)
        out = {}
        for ref in refs:
            rec = self.source.get(ref)
            if rec is not None:
                out[ref] = (rec, True)
        return out

    def _group_info(self, conn, name: Optional[str], cache: Dict) -> Dict:
        if name in cache:
            return cache[name]
        info = {"template_id": None, "version": None, "capacity": 1, "layout_error": None}
        if name is not None:
            t = self._active_template(conn, name)
            if t is None:
                info["layout_error"] = "template %s has no active version" % name
            else:
                info.update(template_id=t["id"], version=t["version"])
                try:
                    info["capacity"] = self._layout(t)["capacity"]
                except PortalError as e:
                    info["layout_error"] = e.message
        cache[name] = info
        return info

    def _plan_full(self) -> tuple:
        """(groups, recs, base) of the whole queue. recs: ref -> source record; base: ref -> the
        item's template without the one-off change. Raises SourceUnavailable."""
        with self.db.connect() as conn:
            qis = [dict(r) for r in conn.execute("SELECT * FROM queue_item")]
            ops = {r["order_no"]: dict(r) for r in conn.execute("SELECT * FROM order_plan")}
            only = {r["part_type"]: r["name"] for r in conn.execute(
                "SELECT part_type, MIN(template_name) AS name, COUNT(*) AS n FROM part_template GROUP BY part_type")
                if r["n"] == 1}
            jobs = {}
            for r in conn.execute("SELECT j.source_ref, j.id, j.status FROM job j JOIN queue_item q ON q.ref = j.source_ref"
                                  " WHERE j.status != 'Cancelled' ORDER BY j.id"):
                jobs[r["source_ref"]] = r  # the latest one wins
        # Marked positions leave the queue but keep their queue_item row: left out here, before
        # their source records are fetched and parsed, or every request grows with all history.
        qis = [q for q in qis if q["ref"] not in jobs or jobs[q["ref"]]["status"] != "Marked"]
        got = self._source_records([q["ref"] for q in qis])
        kind = "local" if getattr(self.source, "writable", False) else "sql"
        items, recs, base = [], {}, {}
        for q in qis:
            rec, open_ = got.get(q["ref"], (None, False))
            if rec is None or not open_:
                continue  # deleted or closed
            j = jobs.get(q["ref"])
            op = ops.get(rec.order_no) or {}
            if ORDER_STATUS_ON and (op.get("status") or "ready") not in ORDER_IN_QUEUE:
                continue  # In Prüfung, Zurückgestellt (or Erledigt): not planned yet
            b = P.effective_template(None, q["template_name"], op.get("template_name"), only.get(rec.part_type))
            items.append({
                "ref": q["ref"], "order_no": rec.order_no, "position": rec.position, "part_type": rec.part_type or "",
                "values": _item_values(rec.values), "source": kind,
                "template_name": q["once_template_name"] or b,
                "order_template_name": op.get("template_name"), "item_template_name": q["template_name"],
                "once_template_name": q["once_template_name"],
                "hand_rank": q["hand_rank"], "by_hand": q["hand_rank"] is not None,
                "laser_date": op.get("laser_date"), "due": P.due(op.get("laser_date")),
                "job_id": j["id"] if j is not None else None, "job_status": j["status"] if j is not None else None})
            recs[q["ref"]] = rec
            base[q["ref"]] = b
        cache: Dict = {}
        cols_cache: Dict = {}
        with self.db.connect() as conn:
            # What each position's template reads ("needs") and which required values are empty.
            for it in items:
                name = it["template_name"]
                if name not in cols_cache:
                    t = self._active_template(conn, name) if name else None
                    cols_cache[name] = (self._columns_of(t["fields"]), t["fields"]) if t else ([], [])
                needs, fields = cols_cache[name]
                it["needs"] = needs
                it["missing"] = self.missing_of(fields, recs[it["ref"]].values)
            groups = P.build_groups(items, lambda name: self._group_info(conn, name, cache))
        return groups, recs, base

    def plan(self, q: str = "") -> Dict:
        """The queue as a board: template groups -> runs -> items (orders are shown from the items)."""
        try:
            groups, _recs, _base = self._plan_full()
        except SourceUnavailable as e:
            return {"source_ok": False, "error": str(e), "groups": [], "runs": []}
        return {"source_ok": True, "error": None, "groups": P.filter_groups(groups, q),
                "runs": P.filter_runs(P.flat_runs(groups), q)}

    @staticmethod
    def _refs(refs) -> List[str]:
        out = list(dict.fromkeys(str(r) for r in (refs or []) if r))
        if not out:
            raise PortalError(422, "give the items (refs)")
        return out

    def plan_move(self, body: Dict, user: Dict) -> Dict:
        """One drop: refs into group template_name, before/after an item or into a run."""
        refs = self._refs(body.get("refs"))
        target = body.get("template_name") or None
        scope = body.get("scope") or None
        if scope not in (None, "order", "once"):
            raise PortalError(422, "scope must be 'order' or 'once'")
        before, after, run_index = body.get("before_ref") or None, body.get("after_ref") or None, body.get("run_index")
        if sum(x is not None for x in (before, after, run_index)) != 1:
            raise PortalError(422, "give exactly one of before_ref, after_ref, run_index")
        try:
            groups, recs, base = self._plan_full()
        except SourceUnavailable as e:
            raise PortalError(503, "source database unreachable", str(e))
        where = {}
        for g in groups:
            for r in g["runs"]:
                for it in r["items"]:
                    where[it["ref"]] = (g, r["index"], it)
        # before_ref / after_ref: any item of the queue (one priority for all templates).
        anchors = [x for x in (before, after) if x]
        stale = [r for r in refs + anchors if r not in where]
        if stale:
            raise PortalError(409, "stale", body={"error": "stale", "refs": stale})
        change = [r for r in refs if where[r][2]["template_name"] != target]
        # Like the position's own template setting: not while an attempt has no result (it may be
        # marking right now, and its job would be cancelled under it). A move within the group is fine.
        states = {r: self._ref_state(r) for r in change}
        busy = [r for r in change if states[r]["busy"]]
        if busy:
            raise self._busy_refusal(busy[0], states[busy[0]])
        need: Dict[str, List[str]] = {}
        supplied = body.get("values") or {}
        if change:
            if target is None:
                raise PortalError(422, "items cannot be moved into the group without template")
            with self.db.connect() as conn:
                t = self._active_template(conn, target)
            if t is None:
                raise PortalError(409, "template %r has no active version" % target)
            missing = {r: self.missing_of(t["fields"], recs[r].values) for r in change}
            choices = self._choices(t["fields"], 1)
            if scope is None:
                raise PortalError(409, "scope_required", body={"error": "scope_required", "missing": missing,
                                                               "choices": choices})
            need = {r: m for r, m in missing.items() if m}
            fixed = [r for r in need if where[r][2]["source"] != "local"]
            if fixed:
                raise PortalError(409, "values_not_editable", body={"error": "values_not_editable", "refs": fixed})
            still = {}
            for r, m in need.items():
                left = [c for c in m if not str((supplied.get(r) or {}).get(c) or "").strip()]
                if left:
                    still[r] = left
            if still:
                raise PortalError(409, "values_required", body={"error": "values_required", "missing": still,
                                                                "choices": choices})
        everything = P.global_order(groups)
        try:
            b, a = before, after
            if run_index is not None:
                # Into a run of the target template: an anchor in that template's order, then
                # placed in the one priority of the whole queue.
                tgt = next((g for g in groups if g["template_name"] == target), None)
                order = [it for r in (tgt["runs"] if tgt else []) for it in r["items"]]
                b, a = P.into_run(order, refs, int(run_index), tgt["capacity"] if tgt else 1)
            if b is None and a is None:
                ranks = {}  # no other item of this template: the items keep their place in the priority
            else:
                ranks = P.place(everything, [], refs, b, a)
        except P.PlaceError as e:
            raise PortalError(422, str(e))
        u = _uname(user)
        cancelled = []
        with self.db.connect() as conn:
            if need or change:
                # Values written back are read again inside this write: someone may have changed
                # another value of the position since this request read it (lost update). And a
                # mark may have started since the check above: checked again under the lock.
                conn.execute("BEGIN IMMEDIATE")
            for r in change:
                state = self._ref_state(r, conn)
                if state["busy"]:
                    raise self._busy_refusal(r, state)
            for r in need:
                rec = self._local().get(r, conn=conn) or recs[r]
                vals = _item_values(rec.values)
                vals.update({str(k): "" if v is None else str(v) for k, v in (supplied.get(r) or {}).items()})
                self._save_item(conn, rec.order_no, rec.position, rec.part_type, vals, user, True,
                                note="needed by template %s (queue)" % target)
            for r in change:
                it = where[r][2]
                if scope == "order":
                    conn.execute("UPDATE queue_item SET template_name = ?, once_template_name = NULL WHERE ref = ?",
                                 (None if target == it["order_template_name"] else target, r))
                else:
                    conn.execute("UPDATE queue_item SET once_template_name = ? WHERE ref = ?",
                                 (None if target == base[r] else target, r))
                # A job is per template: an open job of the old template is cancelled.
                ids = [j["id"] for j in conn.execute(
                    "SELECT j.id FROM job j JOIN template t ON t.id = j.template_id WHERE j.source_ref = ? "
                    "AND j.status IN ('Open', 'Failed') AND t.name != ?", (r, target))]
                for jid in ids:
                    conn.execute("UPDATE job SET status = 'Cancelled' WHERE id = ?", (jid,))
                cancelled += ids
            for r, v in ranks.items():
                conn.execute("UPDATE queue_item SET hand_rank = ? WHERE ref = ?", (v, r))
            old = [{"ref": r, "template": where[r][0]["template_name"], "run": where[r][1],
                    "hand_rank": where[r][2]["hand_rank"]} for r in refs]
            new = {"refs": refs, "template": target}
            new.update({k: v for k, v in (("before_ref", before), ("after_ref", after), ("run_index", run_index))
                        if v is not None})
            if change:
                new["scope"] = scope
            ranked = [r for r in ranks if r not in refs]
            if ranked:
                new["ranked"] = ranked
            if cancelled:
                new["cancelled_jobs"] = cancelled
            note = None
            if change:
                note = "nur diese Markierung" if scope == "once" else "für den Auftrag"
            log_change(conn, u, "queue", _subject(recs[r].order_no for r in refs), "template" if change else "move",
                       old, new, note=note)
        return self.plan()

    def plan_reset(self, refs, user: Dict) -> Dict:
        """Back to laser-date order."""
        refs = self._refs(refs)
        with self.db.connect() as conn:
            rows = {r["ref"]: r for r in conn.execute(
                "SELECT ref, order_no, hand_rank FROM queue_item WHERE ref IN (%s)" % ",".join("?" * len(refs)), refs)}
            stale = [r for r in refs if r not in rows]
            if stale:
                raise PortalError(409, "stale", body={"error": "stale", "refs": stale})
            ranked = {r: rows[r]["hand_rank"] for r in refs if rows[r]["hand_rank"] is not None}
            for r in ranked:
                conn.execute("UPDATE queue_item SET hand_rank = NULL WHERE ref = ?", (r,))
            if ranked:
                log_change(conn, _uname(user), "queue", _subject(rows[r]["order_no"] for r in ranked), "reset",
                           ranked, None, note="back to laser-date order")
        return self.plan()

    def plan_add(self, refs, user: Dict) -> Dict:
        """Put source items into the queue (e.g. a company-database hit found by search/scan)."""
        refs = self._refs(refs)
        pairs = []
        for ref in refs:
            try:
                rec = self.source.get(ref)
            except SourceUnavailable as e:
                raise PortalError(503, "source database unreachable", str(e))
            if rec is None:
                raise PortalError(404, "no source record %r" % ref)
            pairs.append((ref, rec.order_no))
        with self.db.connect() as conn:
            self._queue_add(conn, pairs, user)
        return self.plan()

    def plan_remove(self, refs, user: Dict) -> Dict:
        refs = self._refs(refs)
        with self.db.connect() as conn:
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM queue_item WHERE ref IN (%s)" % ",".join("?" * len(refs)), refs)]
            for r in rows:
                conn.execute("DELETE FROM queue_item WHERE ref = ?", (r["ref"],))
            if rows:
                log_change(conn, _uname(user), "queue", _subject(r["order_no"] for r in rows), "remove",
                           [{k: r[k] for k in ("ref", "template_name", "once_template_name", "hand_rank")} for r in rows],
                           None)
        return self.plan()

    # ================================================================ change log

    def changes(self, date_from: Optional[float] = None, date_to: Optional[float] = None,
                user: Optional[str] = None, subject: Optional[str] = None, limit: int = 2000) -> List[Dict]:
        with self.db.connect() as conn:
            return query_changes(conn, date_from, date_to, user, subject, limit)

    def log(self, user: Optional[Dict], area: str, subject: str, field: str, old, new, note: Optional[str] = None):
        """A change made outside the portal tables (settings file)."""
        with self.db.connect() as conn:
            log_change(conn, _uname(user), area, subject, field, old, new, note)

    def source_export(self) -> str:
        return self._local().export_csv()

    # ================================================================ history

    def _attempts(self, conn, where: str, args, limit: Optional[int] = None) -> List[Dict]:
        rows = conn.execute(
            "SELECT s.attempt_id, s.job_id, s.timestamp AS started_at, s.operator, s.template_id,"
            " s.template_version, s.values_marked, s.remark_reason, s.manual, s.app_version, s.entity,"
            " r.timestamp AS finished_at, r.result, r.duration_ms, r.agent_error_code, r.agent_error,"
            " TRIM(COALESCE(s.note, '') || CASE WHEN s.note IS NOT NULL AND r.note IS NOT NULL THEN '; ' ELSE '' END"
            " || COALESCE(r.note, '')) AS note,"
            " j.order_no, j.position, j.source_ref, t.name AS template_name "
            "FROM mark_log s LEFT JOIN mark_log r ON r.attempt_id = s.attempt_id AND r.entry = 'result' "
            "JOIN job j ON j.id = s.job_id JOIN template t ON t.id = s.template_id "
            + where + (" AND " if where else "WHERE ") + "s.entry = 'started' ORDER BY s.timestamp DESC"
            + ("" if limit is None else " LIMIT %d" % int(limit)),  # only the rows the page shows are read
            args,
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["values_marked"] = json.loads(d["values_marked"])
            d["run"] = self._run_id(d["attempt_id"])
            d["photo"] = self.photos.state(d["run"])  # true, "pending" or false
            out.append(d)
        return out

    def photo_file(self, run_id: str) -> str:
        """The photo taken after this marking."""
        p = self.photos.path(run_id)
        if p is None:
            raise PortalError(404, "no photo of this marking")
        return p

    def history(self, date_from: Optional[float] = None, date_to: Optional[float] = None,
                order_no: Optional[str] = None, operator: Optional[str] = None,
                result: Optional[str] = None, limit: int = 500) -> List[Dict]:
        where, args = [], []
        if date_from is not None:
            where.append("s.timestamp >= ?")
            args.append(date_from)
        if date_to is not None:
            where.append("s.timestamp < ?")
            args.append(date_to)
        if order_no:
            where.append("j.order_no LIKE ?")
            args.append("%" + order_no + "%")
        if operator:  # part of the name, like the order filter: "mei" finds "Meier"
            where.append("s.operator LIKE ?")
            args.append("%" + operator + "%")
        if result == "open":
            where.append("r.id IS NULL")
        elif result:
            where.append("r.result = ?")
            args.append(result)
        with self.db.connect() as conn:
            rows = self._attempts(conn, ("WHERE " + " AND ".join(where)) if where else "", args, limit=limit)
        return rows[:limit]

    @staticmethod
    def history_csv(rows: List[Dict]) -> str:
        buf = io.StringIO()
        cols = ["started_at", "finished_at", "order_no", "position", "source_ref", "template_name",
                "template_version", "operator", "result", "duration_ms", "remark_reason", "manual",
                "agent_error_code", "agent_error", "note", "values_marked", "attempt_id", "app_version"]
        w = csv.writer(buf, delimiter=";")
        w.writerow(cols)
        for r in rows:
            out = dict(r)
            for k in ("started_at", "finished_at"):
                out[k] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(out[k])) if out[k] else ""
            out["values_marked"] = json.dumps(out["values_marked"], ensure_ascii=False)
            w.writerow([csv_cell(out.get(c)) for c in cols])
        return buf.getvalue()

    # ================================================================ station

    def station(self) -> Dict:
        try:
            agent = self.agent.status()
            error = None
        except (AgentUnavailable, AgentRefused) as e:
            agent, error = None, str(e)
        job = (agent or {}).get("job") or {}
        lb = self.loaded_by if self.loaded_by and job.get("job_id") == self.loaded_by["job_id"] else None
        if (self.fonts is None and agent and agent.get("state") in (S.IDLE, S.LOADED)
                and time.time() - self._fonts_tried > 300):
            # The agent connects on its own at start: read the fonts the first time it is seen ready.
            self._fonts_tried = time.time()
            try:
                self.read_fonts()
            except Exception as e:  # noqa: BLE001 - the Station screen must show whatever happens
                log.info("fonts not read: %s", e)
        return {"portal_version": __version__, "agent": agent, "agent_error": error,
                "source": self.source.name, "dangling_attempts": len(self.dangling_attempts()),
                "loaded_by": lb, "released": self.released, "field": self._field(), "fonts": None if self.fonts is None else len(self.fonts)}

    def rev(self) -> int:
        """Grows with every change and every mark: browsers compare it to see that others changed something."""
        with self.db.connect() as conn:
            return int(conn.execute("SELECT (SELECT IFNULL(MAX(id), 0) FROM change_log)"
                                    " + (SELECT IFNULL(MAX(id), 0) FROM mark_log)").fetchone()[0])

    def source_patch(self, ref: str, values: Optional[Dict] = None, part_type: Optional[str] = None,
                     user: Optional[Dict] = None) -> Dict:
        """Change some values (and/or the part) of one position, keeping all others as they are now
        in the database, not as an older page had them: two people editing one order lose nothing."""
        src = self._local()
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")  # read and write as one step: a save at the same moment waits
            rec = src.get(ref, conn=conn)
            if rec is None:
                raise PortalError(404, "no position %r" % ref)
            vals = _item_values(rec.values)
            vals.update({str(k): "" if v is None else str(v) for k, v in (values or {}).items()})
            part = rec.part_type if part_type is None else str(part_type).strip()
            open_ = bool(src.is_open(ref, conn=conn))
            self._save_item(conn, rec.order_no, rec.position, part, vals, user, open_)
        return {"ok": True, "values": vals, "part_type": part}

    def connect(self) -> Dict:
        st = self._agent(self.agent.connect)
        self.released = None
        try:
            self.read_fonts()
        except PortalError as e:  # an older DLL cannot list them: no font warnings
            log.info("fonts not read: %s", e.message)
        except Exception:  # noqa: BLE001 - connecting must not fail because of this
            log.exception("reading the fonts failed")
        try:
            self.read_template_fields()
        except Exception:  # noqa: BLE001 - connecting must not fail because of this
            log.exception("reading pending template fields failed")
        return st

    def _release(self, action: str, call, user: Optional[Dict], at_station: bool, force: bool) -> Dict:
        """Freigeben / Zurücksetzen. From an office PC, a job loaded at the station (or its red
        light on) is someone's work in progress: refused unless confirmed (FORCE)."""
        st = self._agent(self.agent.status)
        job = (st.get("job") or {}).get("job_id")
        if not at_station and not force and st.get("state") in (S.LOADED, S.PREVIEW) and job:
            lb = self.loaded_by if self.loaded_by and self.loaded_by["job_id"] == job else None
            raise PortalError(409, "laser_in_use", body={
                "error": "laser_in_use", "state": st["state"], "job_id": job,
                "label": self._job_label(job), "by": lb["username"] if lb else None})
        out = self._agent(call)
        self.released = {"action": action, "by": _uname(user), "at": time.time(), "at_station": at_station,
                         "job": self._job_label(job) if job else None}
        if job:
            self.loaded_by = None
        log.info("laser %s by %s (%s)%s", action, _uname(user), "station" if at_station else "office",
                 ", job %s was loaded" % job if job else "")
        return out

    def _job_label(self, key: str) -> str:
        """A loaded job key as people know it: the order and position, or the run."""
        key = str(key)
        if key.startswith("B") and key[1:].isdigit():
            return "Lauf %s" % key[1:]
        try:
            j = self.get_job(int(key))
        except (ValueError, PortalError):
            return key
        return " / ".join(x for x in (j.get("order_no"), j.get("position")) if x) or "#%s" % key

    def disconnect(self, user: Optional[Dict] = None, at_station: bool = True, force: bool = False) -> Dict:
        return self._release("disconnect", self.agent.disconnect, user, at_station, force)

    def reset(self, user: Optional[Dict] = None, at_station: bool = True, force: bool = False) -> Dict:
        return self._release("reset", self.agent.reset, user, at_station, force)

    def reconnect(self) -> Dict:
        """After an error: release the board, then connect again (one button for the operator)."""
        st = self._agent(self.agent.status)
        if st.get("state") == "Error":
            self._agent(self.agent.reset)
        elif st.get("state") not in ("Offline",):
            self._agent(self.agent.disconnect)
        return self.connect()

    def close_door(self) -> Dict:
        return self._agent(self.agent.close_door)

    def pulse_output(self, bit: int, ms: int) -> Dict:
        return self._agent(self.agent.pulse_output, bit, ms)

    def watch_inputs(self, seconds: float) -> Dict:
        return self._agent(self.agent.watch_inputs, seconds)

    def set_io_signals(self, signals: Dict, user: Dict, save=None) -> Dict:
        """New assignment of the machine's buttons and switches: checked, saved in the settings
        (SAVE, when the portal has a settings file), noted in the change log, and taken over by the
        agent at once."""
        try:
            signals = io_signals.normalize(signals)
        except ValueError as e:
            raise PortalError(422, str(e))
        before = None
        try:
            st = self._agent(self.agent.status)
            before = st.get("signals") or None
        except PortalError:
            st = {}
        if st.get("state") == S.MARKING:  # refused before anything is saved (the agent refuses too)
            raise PortalError(409, "buttons and switches cannot be changed while marking: after the mark")
        if save is not None:
            save(signals)
            # Saved is changed: on record even if the agent cannot take it over right now.
            with self.db.connect() as conn:
                log_change(conn, _uname(user), "laser", "buttons and switches", "io_signals",
                           None if before is None else {s["role"]: s["bit"] for s in before},
                           {k: v["bit"] for k, v in signals.items()})
        out = self._agent(self.agent.set_io_signals, signals)
        if save is None:
            with self.db.connect() as conn:
                log_change(conn, _uname(user), "laser", "buttons and switches", "io_signals",
                           None if before is None else {s["role"]: s["bit"] for s in before},
                           {k: v["bit"] for k, v in signals.items()})
        return out

    def outputs_off(self, user: Dict) -> Dict:
        out = self._agent(self.agent.outputs_off)
        with self.db.connect() as conn:
            log_change(conn, _uname(user), "laser", "outputs", "all off", None,
                       None if out.get("outputs") is None else format(out["outputs"], "016b"))
        return out
