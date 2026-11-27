"""Portal logic: templates, jobs, marking, recovery and history (spec sections 5-8)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import os
import re
import shutil
import sqlite3
import threading
import time
import uuid
import zipfile
from typing import Dict, List, Optional

from .. import __version__
from ..common import states as S
from ..common import fill as fill_rules
from ..common.preview import layout_svg, values_svg
from ..common.validation import FieldSpec, validate_fields
from .agent_client import AgentClient, AgentRefused, AgentUnavailable
from .db import Database
from .source import LocalSource, SourceAdapter, SourceUnavailable

log = logging.getLogger("laserportal.backend")

LAYOUT_KEYS = ("plate_width_mm", "plate_height_mm", "gap_mm", "max_cols", "max_rows")
ALIGN_KEYS = ("align_dx_mm", "align_dy_mm", "align_angle_deg", "align_cx_mm", "align_cy_mm")
JOB_STATUS_FOR_RESULT = {S.RESULT_MARKED: "Marked", S.RESULT_FAILED: "Failed", S.RESULT_STOPPED: "Failed"}


class PortalError(Exception):
    def __init__(self, status_code: int, message: str, detail=None):
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.detail = detail


def file_hash(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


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
        self._watching = set()
        self._watch_lock = threading.Lock()
        self._stop_bg = threading.Event()
        self._fields_lock = threading.Lock()

    # ================================================================ templates

    def _fields(self, conn, template_id: int) -> List[Dict]:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM template_field WHERE template_id = ? ORDER BY object_name", (template_id,))]

    def _template(self, conn, template_id: int) -> Dict:
        t = _row(conn.execute("SELECT * FROM template WHERE id = ?", (template_id,)).fetchone())
        if t is None:
            raise PortalError(404, "template not found")
        t["fields"] = self._fields(conn, template_id)
        path = os.path.join(self.template_dir, t["ezd_file"])
        t["file_missing"] = not os.path.isfile(path)
        t["changed_on_disk"] = (not t["file_missing"]) and file_hash(path) != t["file_hash"]
        t["problems"] = self._activation_problems(t)
        return t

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
        name, prev, version, filename = self._next_version(name)
        with open(os.path.join(self.template_dir, filename), "wb") as f:
            f.write(data)
        try:
            objects = self.agent.inspect_template(filename)["objects"]
        except (AgentUnavailable, AgentRefused) as e:
            log.info("fields of %s not read yet: %s", filename, e)
            objects = None
        return self._register_template(name, version, filename, prev, user, objects)

    # A real .ezd made once in SIC Laser PC and shipped with the program: the test template then
    # needs no laser. Its named text objects must be exactly these (name, text in the file).
    BUILTIN_TEST_EZD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_template", "test.ezd")
    BUILTIN_TEST_OBJECTS = [{"name": "TAG", "text": "{tag}", "variable": False},
                            {"name": "DN", "text": "DN{dn} PN{pn}", "variable": False}]

    def create_test_template(self, user: Dict) -> Dict:
        """A template "test" with named text objects TAG and DN: the built-in .ezd if the program
        has one (no laser needed), else written by the DLL."""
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

    def _register_template(self, name: str, version: int, filename: str, prev: Optional[Dict], user: Dict,
                           objects: Optional[List[Dict]]) -> Dict:
        """objects None: fields not read yet (laser not connected)."""
        path = os.path.join(self.template_dir, filename)
        with self.db.connect() as conn:
            cur = conn.execute(
                "INSERT INTO template (name, ezd_file, file_hash, version, active, created_at, created_by,"
                " fields_read, %s) VALUES (?, ?, ?, ?, 0, ?, ?, ?, %s)"
                % (", ".join(LAYOUT_KEYS + ALIGN_KEYS), ", ".join("?" * len(LAYOUT_KEYS + ALIGN_KEYS))),
                (name, filename, file_hash(path), version, time.time(), user["username"], int(objects is not None),
                 *(prev.get(k) if prev else None for k in LAYOUT_KEYS + ALIGN_KEYS)),
            )
            tid = cur.lastrowid
            if objects is not None:
                self._store_fields(conn, tid, objects, prev["id"] if prev else None)
            return self._template(conn, tid)

    def _store_fields(self, conn, template_id: int, objects: List[Dict], prev_id: Optional[int],
                      prev_fields: Optional[Dict[str, Dict]] = None) -> None:
        if prev_fields is None:
            prev_fields = {f["object_name"]: f for f in self._fields(conn, prev_id)} if prev_id else {}
        for o in objects:
            p = prev_fields.get(o["name"], {})
            variable = None if o.get("variable") is None else int(bool(o["variable"]))
            # A placeholder designed into the text object ({tag}, DN{dn} PN{pn}) wins over the
            # mapping of the previous version: the designer changed it on purpose.
            source = fill_rules.from_placeholder_text(o.get("text")) or p.get("source_column")
            conn.execute(
                "INSERT INTO template_field (template_id, object_name, source_column, max_length, required,"
                " example, kind, charset, variable) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (template_id, o["name"], source, p.get("max_length"), p.get("required", 1),
                 o.get("text") or p.get("example"), p.get("kind", "text"), p.get("charset"), variable),
            )

    def reread_template_fields(self, template_id: int) -> Dict:
        """Read the text objects of this version's .ezd again; the mapping of objects still there is kept.

        If an active version then has open problems it is deactivated (the queue must not use it).
        """
        with self.db.connect() as conn:
            t = self._template(conn, template_id)
        if t["file_missing"] or t["changed_on_disk"]:
            raise PortalError(409, "the .ezd file is missing or was changed outside the portal: upload it as a new version")
        try:
            objects = self.agent.inspect_template(t["ezd_file"])["objects"]
        except (AgentUnavailable, AgentRefused) as e:
            raise PortalError(409, "the laser must be connected and Idle to read the fields (Station → Verbinden)", str(e))
        with self._fields_lock, self.db.connect() as conn:
            keep = {f["object_name"]: f for f in self._fields(conn, template_id)}
            conn.execute("DELETE FROM template_field WHERE template_id = ?", (template_id,))
            self._store_fields(conn, template_id, objects, None, keep)
            conn.execute("UPDATE template SET fields_read = 1 WHERE id = ?", (template_id,))
            t = self._template(conn, template_id)
            if t["active"] and t["problems"]:
                conn.execute("UPDATE template SET active = 0 WHERE id = ?", (template_id,))
                t = self._template(conn, template_id)
        before, after = set(keep), {o["name"] for o in objects}
        t["reread"] = {"added": sorted(after - before), "removed": sorted(before - after)}
        return t

    def read_template_fields(self, template_id: Optional[int] = None) -> Dict:
        """Read the fields of templates uploaded while the laser was not connected.

        Runs on Connect, every 30 s in the background, and from the Templates screen. With a
        template_id, a laser that is not ready is an error; otherwise it just waits for the next try.
        """
        with self._fields_lock:
            with self.db.connect() as conn:
                sql = "SELECT id, name, version, ezd_file FROM template WHERE fields_read = 0"
                rows = [dict(r) for r in conn.execute(sql + (" AND id = ?" if template_id else "") + " ORDER BY id",
                                                      (template_id,) if template_id else ())]
            done = []
            for t in rows:
                if not os.path.isfile(os.path.join(self.template_dir, t["ezd_file"])):
                    continue
                try:
                    objects = self.agent.inspect_template(t["ezd_file"])["objects"]
                except (AgentUnavailable, AgentRefused) as e:
                    if template_id:
                        raise PortalError(409, "the laser must be connected and Idle to read the fields "
                                               "(Station → Verbinden)", str(e))
                    break
                with self.db.connect() as conn:
                    prev = conn.execute("SELECT id FROM template WHERE name = ? AND version < ? AND fields_read = 1"
                                        " ORDER BY version DESC LIMIT 1", (t["name"], t["version"])).fetchone()
                    self._store_fields(conn, t["id"], objects, prev["id"] if prev else None)
                    conn.execute("UPDATE template SET fields_read = 1 WHERE id = ?", (t["id"],))
                done.append(t["id"])
                log.info("fields of %s read: %d object(s)", t["ezd_file"], len(objects))
            with self.db.connect() as conn:
                pending = conn.execute("SELECT COUNT(*) FROM template WHERE fields_read = 0").fetchone()[0]
        return {"read": done, "pending": pending}

    # -- template files: export / import ------------------------------------------------

    PACKAGE_FORMAT = "laserportal-template"

    def export_template(self, template_id: int) -> tuple:
        """One .zip: template.ezd and template.json (field mapping, plate layout, part types)."""
        with self.db.connect() as conn:
            t = self._template(conn, template_id)
            parts = [r["part_type"] for r in conn.execute(
                "SELECT part_type FROM part_template WHERE template_name = ? ORDER BY part_type", (t["name"],))]
        path = os.path.join(self.template_dir, t["ezd_file"])
        if t["file_missing"]:
            raise PortalError(409, "the .ezd file is missing from the template folder")
        with open(path, "rb") as f:
            ezd = f.read()
        meta = {
            "format": self.PACKAGE_FORMAT, "format_version": 1, "app_version": __version__,
            "exported_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "name": t["name"], "version": t["version"],
            "ezd_file": "template.ezd", "ezd_sha256": hashlib.sha256(ezd).hexdigest(),
            "fields": [{k: f[k] for k in ("object_name", "source_column", "max_length", "required", "example",
                                          "kind", "charset", "variable")} for f in t["fields"]],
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
                ezd = z.read(meta.get("ezd_file") or "template.ezd")
        except (zipfile.BadZipFile, KeyError, ValueError) as e:
            raise PortalError(422, "not a template package (.zip with template.json and the .ezd): %s" % e)
        if meta.get("format") != self.PACKAGE_FORMAT:
            raise PortalError(422, "not a SickShitServer template package")
        if meta.get("ezd_sha256") and hashlib.sha256(ezd).hexdigest() != meta["ezd_sha256"]:
            raise PortalError(422, "the .ezd in the package does not match its checksum")
        t = self.upload_template(name or meta["name"], ezd, user)
        by_name = {f["object_name"]: f for f in meta.get("fields", [])}
        here = {f["object_name"] for f in t["fields"]}
        updates = []
        for f in t["fields"]:
            m = by_name.get(f["object_name"])
            if m is None:
                continue
            u = {k: m.get(k) for k in ("max_length", "required", "kind", "charset") if k in m}
            if not f["source_column"] and m.get("source_column"):  # a placeholder in the .ezd still wins
                u["source_column"] = m["source_column"]
            if f["variable"] is None and m.get("variable") is not None:
                u["variable"] = m["variable"]
            u["object_name"] = f["object_name"]
            updates.append(u)
        if updates:
            self.update_fields(t["id"], updates)
        layout = {k: v for k, v in (meta.get("layout") or {}).items() if k in LAYOUT_KEYS and v is not None}
        if layout:
            self.update_layout(t["id"], layout)
        a = meta.get("align") or {}
        if any(a.get(k) for k in ALIGN_KEYS):
            self.save_align(t["id"], {"dx": a.get("align_dx_mm"), "dy": a.get("align_dy_mm"),
                                      "angle": a.get("align_angle_deg"), "cx": a.get("align_cx_mm"),
                                      "cy": a.get("align_cy_mm")})
        assigned = []
        if assign_part_types:
            for pt in meta.get("part_types", []):
                self.assign_part_type(pt, t["name"])
                assigned.append(pt)
        with self.db.connect() as conn:
            out = self._template(conn, t["id"])
        out["import_report"] = {
            "from": "%s v%s" % (meta.get("name"), meta.get("version")),
            "objects_not_in_package": sorted(here - set(by_name)),
            "package_fields_not_in_ezd": sorted(set(by_name) - here),
            "part_types_in_package": meta.get("part_types", []),
            "part_types_assigned": assigned,
        }
        return out

    def update_fields(self, template_id: int, fields: List[Dict]) -> Dict:
        allowed = ("source_column", "max_length", "required", "example", "kind", "charset", "variable")
        with self.db.connect() as conn:
            t = self._template(conn, template_id)
            names = {f["object_name"] for f in t["fields"]}
            for f in fields:
                if f.get("object_name") not in names:
                    raise PortalError(422, "no text object %r in this template" % f.get("object_name"))
                sets = {k: f[k] for k in allowed if k in f}
                if not sets:
                    continue
                conn.execute(
                    "UPDATE template_field SET %s WHERE template_id = ? AND object_name = ?"
                    % ", ".join("%s = ?" % k for k in sets),
                    list(sets.values()) + [template_id, f["object_name"]],
                )
            return self._template(conn, template_id)

    def update_layout(self, template_id: int, layout: Dict) -> Dict:
        """Plate size and gap (mm), optionally the jig's columns and rows: for several plates per run."""
        vals = {}
        for k in LAYOUT_KEYS:
            v = layout.get(k)
            if v in ("", None):
                vals[k] = None
                continue
            try:
                v = float(v) if k.endswith("_mm") else int(v)
            except (TypeError, ValueError):
                raise PortalError(422, "%s must be a number" % k)
            if v < 0 or (v == 0 and k != "gap_mm"):
                raise PortalError(422, "%s must be greater than 0" % k)
            vals[k] = v
        with self.db.connect() as conn:
            self._template(conn, template_id)
            conn.execute("UPDATE template SET %s WHERE id = ?" % ", ".join("%s = ?" % k for k in vals),
                         list(vals.values()) + [template_id])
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

    def save_align(self, template_id: int, align: Dict) -> Dict:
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
        with self.db.connect() as conn:
            self._template(conn, template_id)
            if vals:
                conn.execute("UPDATE template SET %s WHERE id = ?" % ", ".join("%s = ?" % c for c in vals),
                             list(vals.values()) + [template_id])
            return self._template(conn, template_id)

    def align(self, values: Dict) -> Dict:
        """Nudge the alignment of the job loaded on the station (red light shows it)."""
        return self._agent(self.agent.align, values)

    @staticmethod
    def _activation_problems(t: Dict) -> Dict[str, str]:
        """What stops this template version from being activated (empty = ready). Keys: "file",
        "fields" or a text object's name."""
        problems: Dict[str, str] = {}
        if t["file_missing"]:
            problems["file"] = "the .ezd file is missing from the template folder"
        elif t["changed_on_disk"]:
            problems["file"] = "the .ezd file was changed outside the portal; upload it as a new version"
        if not t["fields_read"]:
            problems["fields"] = ("the fields have not been read from the .ezd yet: connect the laser "
                                  "(Station → Verbinden), they are then read automatically")
        elif not t["fields"]:
            problems["fields"] = ("the template has no named text objects: name the texts in SIC Laser PC "
                                  "(object name) and upload the file again")
        for f in t["fields"]:
            if not f["source_column"]:
                problems[f["object_name"]] = "needs a source column or a =composed value"
            elif fill_rules.check(f["source_column"]):
                problems[f["object_name"]] = fill_rules.check(f["source_column"])
            elif f["variable"] is None:
                problems[f["object_name"]] = "confirm this is not a serial/date object filled by SIC Laser PC"
            elif f["variable"]:
                problems[f["object_name"]] = ("filled by SIC Laser PC itself (serial/date); change it to plain "
                                              "named text in SIC Laser PC first")
        return problems

    def activate_template(self, template_id: int) -> Dict:
        with self.db.connect() as conn:
            t = self._template(conn, template_id)
            problems = self._activation_problems(t)
            if problems:
                raise PortalError(422, "template cannot be activated", problems)
            conn.execute("UPDATE template SET active = 0 WHERE name = ?", (t["name"],))
            conn.execute("UPDATE template SET active = 1 WHERE id = ?", (template_id,))
            return self._template(conn, template_id)

    def assign_part_type(self, part_type: str, template_name: str) -> None:
        with self.db.connect() as conn:
            if not conn.execute("SELECT 1 FROM template WHERE name = ?", (template_name,)).fetchone():
                raise PortalError(404, "no template named %r" % template_name)
            conn.execute("INSERT OR REPLACE INTO part_template VALUES (?, ?)", (part_type, template_name))

    def _active_template(self, conn, name: str) -> Optional[Dict]:
        r = conn.execute("SELECT id FROM template WHERE name = ? AND active = 1", (name,)).fetchone()
        return self._template(conn, r["id"]) if r else None

    @staticmethod
    def fill_values(fields: List[Dict], record: Dict[str, str]) -> Dict[str, str]:
        """Template field values from one source record (common/fill.py: column or =composed)."""
        return {f["object_name"]: fill_rules.fill(f["source_column"], record)[0] for f in fields}

    @staticmethod
    def _specs(fields: List[Dict]) -> List[FieldSpec]:
        return [FieldSpec(f["object_name"], f["max_length"], bool(f["required"]), f["kind"], f["charset"])
                for f in fields]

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
                pt = conn.execute("SELECT t.id FROM part_template p JOIN template t ON t.name = p.template_name "
                                  "AND t.active = 1 WHERE p.part_type = ?", (r.part_type,)).fetchone()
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
                pt = conn.execute("SELECT template_name FROM part_template WHERE part_type = ?",
                                  (rec.part_type,)).fetchone()
                if pt is None:
                    raise PortalError(409, "no template assigned to part type %r; choose one" % rec.part_type)
                t = self._active_template(conn, pt["template_name"])
                if t is None:
                    raise PortalError(409, "template %r has no active version" % pt["template_name"])
            values = self.fill_values(t["fields"], rec.values)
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

    def manual_job(self, template_id: int, values: Dict[str, str], order_no: str, user: Dict) -> Dict:
        with self.db.connect() as conn:
            t = self._template(conn, template_id)
            if not t["active"]:
                raise PortalError(409, "template version is not active")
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
        values = {f["object_name"]: self.TEST_VALUES.get(f["object_name"], "TEST") for f in t["fields"]}
        with self.db.connect() as conn:
            job_id = conn.execute(
                "INSERT INTO job (source_ref, order_no, position, part_type, template_id, field_values, status,"
                " manual, created_by, created_at) VALUES (NULL, 'TEST', NULL, NULL, ?, ?, 'Open', 1, ?, ?)",
                (t["id"], json.dumps(values), user["username"], time.time()),
            ).lastrowid
        return self.get_job(job_id)

    def get_job(self, job_id: int) -> Dict:
        with self.db.connect() as conn:
            job = _row(conn.execute("SELECT * FROM job WHERE id = ?", (job_id,)).fetchone())
            if job is None:
                raise PortalError(404, "job not found")
            job["values"] = json.loads(job.pop("field_values"))
            t = self._template(conn, job["template_id"])
            job["template"] = {k: t[k] for k in ("id", "name", "version", "active", "ezd_file", "changed_on_disk")}
            job["fields"] = t["fields"]
            job["validation"] = validate_fields(job["values"], self._specs(t["fields"])).errors
            job["attempts"] = self._attempts(conn, "WHERE s.job_id = ?", (job_id,))
            job["already_marked"] = any(a["result"] == S.RESULT_MARKED for a in job["attempts"])
        job["next_ref"] = self._next_ref(job)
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
        with self.db.connect() as conn:
            for ref in refs[refs.index(job["source_ref"]) + 1:]:
                done = conn.execute("SELECT 1 FROM job WHERE source_ref = ? AND status IN ('Marked', 'Cancelled')",
                                    (ref,)).fetchone()
                if not done:
                    return ref
        return None

    def cancel_job(self, job_id: int) -> Dict:
        with self.db.connect() as conn:
            r = conn.execute("UPDATE job SET status = 'Cancelled' WHERE id = ? AND status IN ('Open', 'Failed')",
                             (job_id,))
            if r.rowcount == 0:
                raise PortalError(409, "only open or failed jobs can be cancelled")
        return self.get_job(job_id)

    # ================================================================ station: load, preview, mark

    def _agent(self, fn, *args):
        try:
            return fn(*args)
        except AgentUnavailable as e:
            raise PortalError(503, "agent not reachable", str(e))
        except AgentRefused as e:
            raise PortalError(e.status_code if e.status_code < 500 else 502,
                              e.body.get("error", "agent refused"), e.body.get("detail"))

    def load_job(self, job_id: int) -> Dict:
        job = self.get_job(job_id)
        if job["status"] in ("Cancelled", "Unknown"):
            raise PortalError(409, "job is %s" % job["status"])
        if job["template"]["changed_on_disk"]:
            raise PortalError(409, "template file changed outside the portal")
        self._unload_if_loaded()
        specs = [s.to_dict() for s in self._specs(job["fields"])]
        slots = [{"key": str(job_id), "values": job["values"], "dx": 0.0, "dy": 0.0}]
        with self.db.connect() as conn:
            align = self.template_align(self._template(conn, job["template"]["id"]))
        return self._agent(self.agent.load_job, str(job_id), job["template"]["ezd_file"], specs, slots, None, align)

    def _unload_if_loaded(self) -> None:
        st = self._agent(self.agent.status)
        if st["state"] == S.LOADED:
            self._agent(self.agent.unload_job)

    def preview_image(self, job_id) -> tuple:
        """job_id: a job's id, or "B<batch id>" for a batch."""
        st = self._agent(self.agent.status)
        if not st.get("job") or st["job"]["job_id"] != str(job_id):
            raise PortalError(409, "this job is not loaded")
        return self._agent(self.agent.preview)

    def preview_start(self) -> Dict:
        return self._agent(self.agent.preview_start)

    def preview_stop(self) -> Dict:
        return self._agent(self.agent.preview_stop)

    def stop(self) -> Dict:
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

    def mark(self, job_id: int, user: Dict, remark_reason: Optional[str] = None) -> Dict:
        remark_reason = (remark_reason or "").strip() or None
        job = self.get_job(job_id)
        self._check_markable(job, remark_reason)
        st = self._agent(self.agent.status)
        if st["state"] != S.LOADED or not st.get("job") or st["job"]["job_id"] != str(job_id):
            raise PortalError(409, "load this job on the station first")
        out = self._fire(st, {str(job_id): job}, user, remark_reason)
        out["job_id"] = job_id
        return out

    def _fire(self, st: Dict, jobs: Dict[str, Dict], user: Dict, remark_reason: Optional[str]) -> Dict:
        """Log a 'started' entry for every plate loaded on the agent, then fire the run.

        jobs: job by slot key. The values logged are the exact strings the agent holds.
        """
        attempt_id = uuid.uuid4().hex
        slots = st["job"].get("slots") or [{"key": st["job"]["job_id"], "values": st["job"]["values"]}]
        a = st["job"].get("align") or {}
        note = ("aligned dx=%+.2f mm dy=%+.2f mm angle=%+.2f deg" % (a.get("dx", 0), a.get("dy", 0), a.get("angle", 0))
                if any(a.get(k) for k in ("dx", "dy", "angle")) else None)
        with self.db.connect() as conn:
            for i, sl in enumerate(slots):
                job = jobs[sl["key"]]
                conn.execute(
                    "INSERT INTO mark_log (job_id, attempt_id, entry, timestamp, operator, template_id,"
                    " template_version, values_marked, remark_reason, manual, app_version, note)"
                    " VALUES (?, ?, 'started', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (job["id"], "%s.%d" % (attempt_id, i), time.time(), user["username"], job["template"]["id"],
                     job["template"]["version"], json.dumps(sl["values"], ensure_ascii=False), remark_reason,
                     job["manual"], __version__, note),
                )
        try:
            self.agent.mark(attempt_id)
        except AgentRefused as e:
            # The agent refused before firing (door open, wrong state): close every plate's attempt.
            for i in range(len(slots)):
                self._record_result("%s.%d" % (attempt_id, i), S.RESULT_FAILED, 0, None, None,
                                    note="not fired: %s" % e.body.get("error", ""), set_job_status=False)
            raise PortalError(409, e.body.get("error", "agent refused"), e.body.get("detail"))
        except AgentUnavailable as e:
            # It may or may not have fired: the watcher or recovery settles it.
            self._watch(attempt_id)
            raise PortalError(503, "agent not reachable; the attempt is open until it answers", str(e))
        self._watch(attempt_id)
        return {"attempt_id": attempt_id, "plates": len(slots)}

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
        if records:
            samples = [self.fill_values(t["fields"], r.values) for r in records]
            orders = sorted({r.order_no for r in records if r.order_no})
            caption = ("%s v%d · Werte aus %s" if de else "%s v%d · values from %s") % (
                t["name"], t["version"], ", ".join(orders) or ("offenen Einträgen" if de else "open entries"))
        else:
            samples = [{f["object_name"]: f.get("example") or "" for f in t["fields"]}]
            caption = ("%s v%d · Beispieltexte aus der .ezd (keine offenen Einträge)" if de
                       else "%s v%d · example texts from the .ezd (no open entries)") % (t["name"], t["version"])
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
        job_ids = [self.job_from_source(ref, user, template_id)["id"] for ref in refs]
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
        jobs = []
        for jid in ids:
            j = self.get_job(jid)
            dx, dy = self._slot_offset(layout, j["slot"])
            jobs.append({"id": j["id"], "slot": j["slot"], "dx": dx, "dy": dy, "order_no": j["order_no"],
                         "position": j["position"], "source_ref": j["source_ref"], "status": j["status"],
                         "values": j["values"], "validation": j["validation"], "already_marked": j["already_marked"]})
        return {"id": batch_id, "group_id": b["group_id"], "next_batch_id": nxt["id"] if nxt else None,
                "template": {k: t[k] for k in ("id", "name", "version", "active", "ezd_file", "changed_on_disk")},
                "fields": t["fields"], "layout": layout, "jobs": jobs,
                "created_by": b["created_by"], "created_at": b["created_at"]}

    def load_batch(self, batch_id: int, include_marked: bool = False) -> Dict:
        """Load the run on the agent. Plates already marked stay out unless asked (re-mark)."""
        b = self.get_batch(batch_id)
        if b["template"]["changed_on_disk"]:
            raise PortalError(409, "template file changed outside the portal")
        unknown = [j for j in b["jobs"] if j["status"] == "Unknown"]
        if unknown:
            raise PortalError(409, "plate %d has an attempt without result; resolve it first" % (unknown[0]["slot"] + 1))
        todo = [j for j in b["jobs"] if j["status"] != "Cancelled" and (include_marked or j["status"] != "Marked")]
        if not todo:
            raise PortalError(409, "every plate of this run is marked or cancelled")
        self._unload_if_loaded()
        specs = [s.to_dict() for s in self._specs(b["fields"])]
        slots = [{"key": str(j["id"]), "values": j["values"], "dx": j["dx"], "dy": j["dy"]} for j in todo]
        with self.db.connect() as conn:
            align = self.template_align(self._template(conn, b["template"]["id"]))
        return self._agent(self.agent.load_job, "B%d" % batch_id, b["template"]["ezd_file"], specs, slots,
                           b["layout"]["plate"], align)

    def mark_batch(self, batch_id: int, user: Dict, remark_reason: Optional[str] = None) -> Dict:
        remark_reason = (remark_reason or "").strip() or None
        st = self._agent(self.agent.status)
        if st["state"] != S.LOADED or not st.get("job") or st["job"]["job_id"] != "B%d" % batch_id:
            raise PortalError(409, "load this run on the station first")
        jobs = {}
        for sl in st["job"]["slots"]:
            job = self.get_job(int(sl["key"]))
            self._check_markable(job, remark_reason)
            jobs[sl["key"]] = job
        out = self._fire(st, jobs, user, remark_reason)
        out["batch_id"] = batch_id
        return out

    # ================================================================ results, watcher, recovery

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
                    " agent_error, manual, app_version, note) VALUES (?, ?, 'result', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,"
                    " ?, ?, ?)",
                    (s["job_id"], attempt_id, time.time(), s["operator"], s["template_id"], s["template_version"],
                     s["values_marked"], result, duration_ms, s["remark_reason"], error_code, error, s["manual"],
                     __version__, note),
                )
            except sqlite3.IntegrityError:
                return False
            if set_job_status:
                conn.execute("UPDATE job SET status = ? WHERE id = ?", (JOB_STATUS_FOR_RESULT[result], s["job_id"]))
            ref = conn.execute("SELECT source_ref FROM job WHERE id = ?", (s["job_id"],)).fetchone()["source_ref"]
        if set_job_status and result == S.RESULT_MARKED and ref:
            try:
                self.source.on_marked(ref)  # the local source takes the item out of the queue
            except Exception:  # noqa: BLE001 - the log entry is what matters
                log.exception("source could not record the mark of %s", ref)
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
            else:
                self._record_result(plate_id, rec["result"], duration, rec.get("error_code"),
                                    rec.get("error_message"))
        try:
            self.agent.ack(run_id)  # only now does the agent take the next job
        except (AgentUnavailable, AgentRefused) as e:
            log.warning("ack of %s failed (%s); recovery retries", run_id, e)

    def _set_unknown(self, run_id: str) -> None:
        with self.db.connect() as conn:
            for plate_id in self._plate_ids(run_id):
                done = conn.execute("SELECT 1 FROM mark_log WHERE attempt_id = ? AND entry = 'result'",
                                    (plate_id,)).fetchone()
                if not done:
                    conn.execute("UPDATE job SET status = 'Unknown' WHERE id = (SELECT job_id FROM mark_log "
                                 "WHERE attempt_id = ? AND entry = 'started')", (plate_id,))
        log.warning("run %s has plates without result; their jobs are set to Unknown", run_id)

    def _watch(self, run_id: str) -> None:
        with self._watch_lock:
            if run_id in self._watching:
                return
            self._watching.add(run_id)
        threading.Thread(target=self._watch_loop, args=(run_id,), name="watch-" + run_id[:8], daemon=True).start()

    def _watch_loop(self, run_id: str) -> None:
        try:
            deadline = time.time() + 1800  # a run of many plates may take long
            while time.time() < deadline and not self._stop_bg.is_set():
                try:
                    att = self.agent.attempt(run_id, wait=20)
                except AgentUnavailable:
                    time.sleep(2)
                    continue
                except AgentRefused as e:
                    if e.status_code == 404:  # agent restarted: the outcome is lost
                        self._set_unknown(run_id)
                    return
                if att["finished"]:
                    self._settle(att)
                    return
        finally:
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
            ids = [r["attempt_id"] for r in conn.execute(
                "SELECT s.attempt_id FROM mark_log s LEFT JOIN mark_log r ON r.attempt_id = s.attempt_id "
                "AND r.entry = 'result' WHERE s.entry = 'started' AND r.id IS NULL AND s.job_id = ?", (job_id,))]
        text = "resolved by inspection by %s%s" % (user["username"], (": " + note) if note else "")
        for attempt_id in ids:
            self._record_result(attempt_id, result, None, None, None, note=text)
        with self.db.connect() as conn:
            conn.execute("UPDATE job SET status = ? WHERE id = ?", (JOB_STATUS_FOR_RESULT[result], job_id))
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
            for r in conn.execute("SELECT DISTINCT source_column FROM template_field WHERE source_column IS NOT NULL"):
                for n in fill_rules.names_used(r["source_column"]):
                    if n not in cols and n not in fill_rules.DATE_KEYS:
                        cols.append(n)
        return {"source": self.source.name, "writable": bool(getattr(self.source, "writable", False)),
                "columns": sorted(cols), "date_keys": list(fill_rules.DATE_KEYS)}

    def part_type_columns(self, part_type: str) -> List[str]:
        """Columns the active template of a part type reads: the fields to ask for on the Orders screen."""
        with self.db.connect() as conn:
            pt = conn.execute("SELECT template_name FROM part_template WHERE part_type = ?", (part_type,)).fetchone()
            t = self._active_template(conn, pt["template_name"]) if pt else None
        cols = []
        for f in (t["fields"] if t else []):
            for n in fill_rules.names_used(f["source_column"]):
                if n not in cols and n not in fill_rules.DATE_KEYS:
                    cols.append(n)
        return cols

    def _ref_state(self, ref: str) -> Dict:
        with self.db.connect() as conn:
            rows = conn.execute("SELECT id, status FROM job WHERE source_ref = ?", (ref,)).fetchall()
        return {"marked": any(r["status"] == "Marked" for r in rows),
                "busy": any(r["status"] == "Unknown" for r in rows)}

    def source_items(self, text: str = "", include_closed: bool = False) -> List[Dict]:
        src = self._local()
        items = []
        with self.db.connect() as conn:
            for r in src.search(text, limit=1000, include_closed=include_closed):
                j = conn.execute("SELECT id, status FROM job WHERE source_ref = ? AND status != 'Cancelled' "
                                 "ORDER BY id DESC LIMIT 1", (r.ref,)).fetchone()
                items.append({"ref": r.ref, "order_no": r.order_no, "position": r.position,
                              "part_type": r.part_type, "open": bool(src.is_open(r.ref)),
                              "values": {k: v for k, v in r.values.items()
                                         if k not in ("ref", "order_no", "position", "part_type")},
                              "job_id": j["id"] if j else None, "job_status": j["status"] if j else None})
        return items

    def source_save(self, order_no: str, position: str, part_type: str, values: Dict, user: Dict,
                    open_: bool = True) -> Dict:
        src = self._local()
        ref = LocalSource.make_ref(str(order_no).strip(), str(position).strip())
        state = self._ref_state(ref)
        if state["busy"]:
            raise PortalError(409, "position %s has an attempt without result; resolve it first" % ref)
        if state["marked"] and src.get(ref) is not None:
            old = src.get(ref)
            if old.part_type != str(part_type).strip() or {k: v for k, v in old.values.items()
                                                           if k not in ("ref", "order_no", "position", "part_type")} \
                    != {k: str(v).strip() for k, v in (values or {}).items()}:
                raise PortalError(409, "position %s is already marked; its values can no longer change" % ref)
        try:
            rec, created = src.upsert(order_no, position, part_type, values, user["username"], open_)
        except ValueError as e:
            raise PortalError(422, str(e))
        return {"ref": rec.ref, "created": created}

    def source_set_open(self, ref: str, open_: bool) -> None:
        src = self._local()
        if src.get(ref) is None:
            raise PortalError(404, "no position %r" % ref)
        src.set_open(ref, open_)

    def source_delete(self, ref: str) -> None:
        src = self._local()
        if self._ref_state(ref)["marked"]:
            raise PortalError(409, "position %s is marked: close it instead of deleting it" % ref)
        if not src.delete(ref):
            raise PortalError(404, "no position %r" % ref)
        with self.db.connect() as conn:
            conn.execute("UPDATE job SET status = 'Cancelled' WHERE source_ref = ? AND status IN ('Open', 'Failed')",
                         (ref,))

    def source_import(self, data: bytes, user: Dict) -> Dict:
        self._local()
        try:
            rows = LocalSource.parse_csv(data)
        except ValueError as e:
            raise PortalError(422, "CSV: %s" % e)
        report = {"created": 0, "updated": 0, "skipped": []}
        for line, row in enumerate(rows, start=2):
            values = {k: v for k, v in row.items() if k not in ("order_no", "position", "part_type")}
            try:
                out = self.source_save(row.get("order_no"), row.get("position"), row.get("part_type"), values, user)
            except PortalError as e:
                report["skipped"].append({"line": line, "reason": e.message})
                continue
            report["created" if out["created"] else "updated"] += 1
        return report

    def source_export(self) -> str:
        return self._local().export_csv()

    # ================================================================ history

    def _attempts(self, conn, where: str, args) -> List[Dict]:
        rows = conn.execute(
            "SELECT s.attempt_id, s.job_id, s.timestamp AS started_at, s.operator, s.template_id,"
            " s.template_version, s.values_marked, s.remark_reason, s.manual, s.app_version,"
            " r.timestamp AS finished_at, r.result, r.duration_ms, r.agent_error_code, r.agent_error,"
            " TRIM(COALESCE(s.note, '') || CASE WHEN s.note IS NOT NULL AND r.note IS NOT NULL THEN '; ' ELSE '' END"
            " || COALESCE(r.note, '')) AS note,"
            " j.order_no, j.position, j.source_ref, t.name AS template_name "
            "FROM mark_log s LEFT JOIN mark_log r ON r.attempt_id = s.attempt_id AND r.entry = 'result' "
            "JOIN job j ON j.id = s.job_id JOIN template t ON t.id = s.template_id "
            + where + (" AND " if where else "WHERE ") + "s.entry = 'started' ORDER BY s.timestamp DESC",
            args,
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["values_marked"] = json.loads(d["values_marked"])
            out.append(d)
        return out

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
        if operator:
            where.append("s.operator = ?")
            args.append(operator)
        if result == "open":
            where.append("r.id IS NULL")
        elif result:
            where.append("r.result = ?")
            args.append(result)
        with self.db.connect() as conn:
            rows = self._attempts(conn, ("WHERE " + " AND ".join(where)) if where else "", args)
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
            w.writerow(["" if out.get(c) is None else out.get(c) for c in cols])
        return buf.getvalue()

    # ================================================================ station

    def station(self) -> Dict:
        try:
            agent = self.agent.status()
            error = None
        except (AgentUnavailable, AgentRefused) as e:
            agent, error = None, str(e)
        return {"portal_version": __version__, "agent": agent, "agent_error": error,
                "source": self.source.name, "dangling_attempts": len(self.dangling_attempts())}

    def connect(self) -> Dict:
        st = self._agent(self.agent.connect)
        try:
            self.read_template_fields()
        except Exception:  # noqa: BLE001 - connecting must not fail because of this
            log.exception("reading pending template fields failed")
        return st

    def disconnect(self) -> Dict:
        return self._agent(self.agent.disconnect)

    def reset(self) -> Dict:
        return self._agent(self.agent.reset)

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
