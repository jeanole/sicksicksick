"""Portal logic: templates, jobs, marking, recovery and history (spec sections 5-8)."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import os
import re
import sqlite3
import threading
import time
import uuid
from typing import Dict, List, Optional

from .. import __version__
from ..common import states as S
from ..common.validation import FieldSpec, validate_fields
from .agent_client import AgentClient, AgentRefused, AgentUnavailable
from .db import Database
from .source import SourceAdapter, SourceUnavailable

log = logging.getLogger("laserportal.backend")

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
    def __init__(self, db: Database, agent: AgentClient, source: SourceAdapter, template_dir: str):
        self.db = db
        self.agent = agent
        self.source = source
        self.template_dir = os.path.abspath(template_dir)
        os.makedirs(self.template_dir, exist_ok=True)
        self._watching = set()
        self._watch_lock = threading.Lock()
        self._stop_bg = threading.Event()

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
        return t

    def list_templates(self) -> Dict:
        with self.db.connect() as conn:
            ids = [r["id"] for r in conn.execute("SELECT id FROM template ORDER BY name, version DESC")]
            templates = [self._template(conn, i) for i in ids]
            parts = [dict(r) for r in conn.execute("SELECT * FROM part_template ORDER BY part_type")]
        return {"templates": templates, "part_types": parts}

    def upload_template(self, name: str, data: bytes, user: Dict) -> Dict:
        name = name.strip()
        if not re.fullmatch(r"[A-Za-z0-9_\-]{1,60}", name):
            raise PortalError(422, "template name: letters, digits, - and _ only, up to 60 characters")
        with self.db.connect() as conn:
            prev = _row(conn.execute("SELECT * FROM template WHERE name = ? ORDER BY version DESC LIMIT 1",
                                     (name,)).fetchone())
        version = (prev["version"] + 1) if prev else 1
        filename = "%s_v%d.ezd" % (name, version)
        path = os.path.join(self.template_dir, filename)
        with open(path, "wb") as f:
            f.write(data)
        try:
            objects = self.agent.inspect_template(filename)["objects"]
        except (AgentUnavailable, AgentRefused) as e:
            os.remove(path)
            raise PortalError(409, "the agent must be connected and Idle to read the template", str(e))
        with self.db.connect() as conn:
            prev_fields = {f["object_name"]: f for f in self._fields(conn, prev["id"])} if prev else {}
            cur = conn.execute(
                "INSERT INTO template (name, ezd_file, file_hash, version, active, created_at, created_by) "
                "VALUES (?, ?, ?, ?, 0, ?, ?)",
                (name, filename, file_hash(path), version, time.time(), user["username"]),
            )
            tid = cur.lastrowid
            for o in objects:
                p = prev_fields.get(o["name"], {})
                variable = None if o.get("variable") is None else int(bool(o["variable"]))
                conn.execute(
                    "INSERT INTO template_field (template_id, object_name, source_column, max_length, required,"
                    " example, kind, charset, variable) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (tid, o["name"], p.get("source_column"), p.get("max_length"), p.get("required", 1),
                     p.get("example") or o.get("text"), p.get("kind", "text"), p.get("charset"), variable),
                )
            return self._template(conn, tid)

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

    def activate_template(self, template_id: int) -> Dict:
        with self.db.connect() as conn:
            t = self._template(conn, template_id)
            problems = {}
            if t["file_missing"]:
                problems["file"] = "the .ezd file is missing from the template folder"
            elif t["changed_on_disk"]:
                problems["file"] = "the .ezd file was changed outside the portal; upload it as a new version"
            if not t["fields"]:
                problems["fields"] = "the template has no named text objects"
            for f in t["fields"]:
                if not f["source_column"]:
                    problems[f["object_name"]] = "needs a source column"
                elif f["variable"] is None:
                    problems[f["object_name"]] = "confirm this is not a serial/date object filled by SIC Laser PC"
                elif f["variable"]:
                    problems[f["object_name"]] = ("filled by SIC Laser PC itself (serial/date); change it to plain "
                                                  "named text in SIC Laser PC first")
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
                out.append({"ref": r.ref, "order_no": r.order_no, "position": r.position,
                            "part_type": r.part_type, "values": r.values,
                            "job_id": j["id"] if j else None, "job_status": j["status"] if j else None})
        return {"source": self.source.name, "source_ok": True, "error": None, "records": out}

    def job_from_source(self, ref: str, user: Dict) -> Dict:
        try:
            rec = self.source.get(ref)
        except SourceUnavailable as e:
            raise PortalError(503, "source database unreachable; use manual entry", str(e))
        if rec is None:
            raise PortalError(404, "no source record %r" % ref)
        with self.db.connect() as conn:
            pt = conn.execute("SELECT template_name FROM part_template WHERE part_type = ?",
                              (rec.part_type,)).fetchone()
            if pt is None:
                raise PortalError(409, "no template assigned to part type %r" % rec.part_type)
            t = self._active_template(conn, pt["template_name"])
            if t is None:
                raise PortalError(409, "template %r has no active version" % pt["template_name"])
            existing = conn.execute(
                "SELECT id FROM job WHERE source_ref = ? AND template_id = ? AND status != 'Cancelled' "
                "ORDER BY id DESC LIMIT 1", (ref, t["id"])).fetchone()
            if existing:
                job_id = existing["id"]
            else:
                values = {f["object_name"]: rec.values.get(f["source_column"], "") for f in t["fields"]}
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
        st = self._agent(self.agent.status)
        if st["state"] == S.LOADED:
            self._agent(self.agent.unload_job)
        specs = [s.to_dict() for s in self._specs(job["fields"])]
        return self._agent(self.agent.load_job, str(job_id), job["template"]["ezd_file"], job["values"], specs)

    def preview_image(self, job_id: int):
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

    def mark(self, job_id: int, user: Dict, remark_reason: Optional[str] = None) -> Dict:
        remark_reason = (remark_reason or "").strip() or None
        job = self.get_job(job_id)
        if job["status"] == "Unknown":
            raise PortalError(409, "the last attempt has no result; inspect the part and record it first")
        if job["status"] == "Cancelled":
            raise PortalError(409, "job is cancelled")
        if (job["status"] == "Marked" or job["already_marked"]) and not remark_reason:
            raise PortalError(409, "already marked; re-mark needs a reason", {"already_marked": True})
        st = self._agent(self.agent.status)
        if st["state"] != S.LOADED or not st.get("job") or st["job"]["job_id"] != str(job_id):
            raise PortalError(409, "load this job on the station first")
        attempt_id = uuid.uuid4().hex
        values_marked = st["job"]["values"]  # the exact strings held by the agent
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO mark_log (job_id, attempt_id, entry, timestamp, operator, template_id, template_version,"
                " values_marked, remark_reason, manual, app_version) VALUES (?, ?, 'started', ?, ?, ?, ?, ?, ?, ?, ?)",
                (job_id, attempt_id, time.time(), user["username"], job["template"]["id"],
                 job["template"]["version"], json.dumps(values_marked, ensure_ascii=False), remark_reason,
                 job["manual"], __version__),
            )
        try:
            self.agent.mark(attempt_id)
        except AgentRefused as e:
            # The agent refused before firing (door open, wrong state): close the attempt.
            self._record_result(attempt_id, S.RESULT_FAILED, 0, None, None,
                                note="not fired: %s" % e.body.get("error", ""), set_job_status=False)
            raise PortalError(409, e.body.get("error", "agent refused"), e.body.get("detail"))
        except AgentUnavailable as e:
            # It may or may not have fired: the watcher or recovery settles it.
            self._watch(attempt_id)
            raise PortalError(503, "agent not reachable; the attempt is open until it answers", str(e))
        self._watch(attempt_id)
        return {"attempt_id": attempt_id, "job_id": job_id}

    # ================================================================ results, watcher, recovery

    def _record_result(self, attempt_id: str, result: str, duration_ms: Optional[int], error_code: Optional[int],
                       error: Optional[str], note: Optional[str] = None, set_job_status: bool = True) -> bool:
        """Append the result entry of an attempt. Returns False if it was already logged."""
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
        return True

    def _settle(self, att: Dict) -> None:
        self._record_result(att["attempt_id"], att["result"], att.get("duration_ms"), att.get("error_code"),
                            att.get("error_message"))
        try:
            self.agent.ack(att["attempt_id"])  # only now does the agent take the next job
        except (AgentUnavailable, AgentRefused) as e:
            log.warning("ack of %s failed (%s); recovery retries", att["attempt_id"], e)

    def _set_unknown(self, attempt_id: str) -> None:
        with self.db.connect() as conn:
            conn.execute("UPDATE job SET status = 'Unknown' WHERE id = "
                         "(SELECT job_id FROM mark_log WHERE attempt_id = ? AND entry = 'started')", (attempt_id,))
        log.warning("attempt %s has no result; job set to Unknown", attempt_id)

    def _watch(self, attempt_id: str) -> None:
        with self._watch_lock:
            if attempt_id in self._watching:
                return
            self._watching.add(attempt_id)
        threading.Thread(target=self._watch_loop, args=(attempt_id,), name="watch-" + attempt_id[:8],
                         daemon=True).start()

    def _watch_loop(self, attempt_id: str) -> None:
        try:
            deadline = time.time() + 600
            while time.time() < deadline and not self._stop_bg.is_set():
                try:
                    att = self.agent.attempt(attempt_id, wait=20)
                except AgentUnavailable:
                    time.sleep(2)
                    continue
                except AgentRefused as e:
                    if e.status_code == 404:  # agent restarted: the outcome is lost
                        self._set_unknown(attempt_id)
                    return
                if att["finished"]:
                    self._settle(att)
                    return
        finally:
            with self._watch_lock:
                self._watching.discard(attempt_id)

    def dangling_attempts(self) -> List[str]:
        with self.db.connect() as conn:
            return [r["attempt_id"] for r in conn.execute(
                "SELECT s.attempt_id FROM mark_log s LEFT JOIN mark_log r "
                "ON r.attempt_id = s.attempt_id AND r.entry = 'result' "
                "WHERE s.entry = 'started' AND r.id IS NULL")]

    def recover(self) -> None:
        """Settle attempts without a result, after a back-end restart or a lost agent connection."""
        for attempt_id in self.dangling_attempts():
            with self._watch_lock:
                if attempt_id in self._watching:
                    continue
            try:
                att = self.agent.attempt(attempt_id)
            except AgentUnavailable:
                return
            except AgentRefused as e:
                if e.status_code == 404:
                    with self.db.connect() as conn:
                        status = conn.execute(
                            "SELECT j.status FROM job j JOIN mark_log s ON s.job_id = j.id "
                            "WHERE s.attempt_id = ? AND s.entry = 'started'", (attempt_id,)).fetchone()
                    if status and status["status"] != "Unknown":
                        self._set_unknown(attempt_id)
                continue
            if att["finished"]:
                self._settle(att)
            else:
                self._watch(attempt_id)
        # A result we logged whose ack was lost.
        try:
            st = self.agent.status()
        except (AgentUnavailable, AgentRefused):
            return
        unacked = st.get("unacked_attempt")
        if unacked:
            with self.db.connect() as conn:
                logged = conn.execute("SELECT 1 FROM mark_log WHERE attempt_id = ? AND entry = 'result'",
                                      (unacked,)).fetchone()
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
                self._stop_bg.wait(interval)

        threading.Thread(target=loop, name="recovery", daemon=True).start()

    def stop_background(self) -> None:
        self._stop_bg.set()

    # ================================================================ history

    def _attempts(self, conn, where: str, args) -> List[Dict]:
        rows = conn.execute(
            "SELECT s.attempt_id, s.job_id, s.timestamp AS started_at, s.operator, s.template_id,"
            " s.template_version, s.values_marked, s.remark_reason, s.manual, s.app_version,"
            " r.timestamp AS finished_at, r.result, r.duration_ms, r.agent_error_code, r.agent_error, r.note,"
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
        return self._agent(self.agent.connect)

    def disconnect(self) -> Dict:
        return self._agent(self.agent.disconnect)

    def reset(self) -> Dict:
        return self._agent(self.agent.reset)
