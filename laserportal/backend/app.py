"""Portal HTTP API and the browser front-end (spec sections 6 and 8)."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import os
import re
import sys
import threading
import time
from typing import Any, Dict, List, Optional

import anyio
import anyio.to_thread
from fastapi import Body, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel

from .. import __version__
from ..common import states as S
from .agent_client import AgentUnavailable
from .auth import Auth, has_role
from .changelog import changes_csv, log_change
from .service import Portal, PortalError

log = logging.getLogger("laserportal.backend")
HISTORY_ROWS = 500  # rows the History page shows; its CSV export has all of them
ORDER_ROWS = 1000   # positions the Orders page shows; more are said to be there (X-More-Rows)

COOKIE = "lp_session"
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")


class EditBody(BaseModel):
    ops: List[Dict[str, Any]]


class LoginBody(BaseModel):
    username: str
    password: str


class MeBody(BaseModel):
    language: str


class UserBody(BaseModel):
    username: str
    password: str
    role: str
    language: str = "de"


class UserPatch(BaseModel):
    role: Optional[str] = None
    active: Optional[bool] = None
    password: Optional[str] = None
    language: Optional[str] = None


class FromSourceBody(BaseModel):
    ref: str
    template_id: Optional[int] = None


class BatchBody(BaseModel):
    refs: List[str]
    template_id: int


class BatchLoadBody(BaseModel):
    include_marked: bool = False


class PensBody(BaseModel):
    """{"1": {"power": 85}}: pen settings for this run (station) or [from, to] ranges (template)."""
    pens: Dict[str, Dict[str, Any]] = {}


class AlignBody(BaseModel):
    dx: Optional[float] = None
    dy: Optional[float] = None
    angle: Optional[float] = None
    cx: Optional[float] = None
    cy: Optional[float] = None


class LayoutBody(BaseModel):
    plate_width_mm: Optional[float] = None
    plate_height_mm: Optional[float] = None
    gap_mm: Optional[float] = None
    max_cols: Optional[int] = None
    max_rows: Optional[int] = None


class SourceItemBody(BaseModel):
    order_no: str
    position: str
    part_type: str = ""
    values: Dict[str, str] = {}
    open: bool = True


class OrderBody(BaseModel):
    order_no: str
    part_type: str = ""  # optional: an order may name its template directly
    template_name: Optional[str] = None  # the order's template (active template name)
    laser_date: Optional[str] = None  # YYYY-MM-DD
    status: Optional[str] = None  # a new order's status; default "review" (In Prüfung)
    positions: List[Dict[str, Any]]  # [{"position": "10", "values": {...}}]
    replace: bool = False  # positions that already exist are replaced; without it they are a 409


class ItemPatchBody(BaseModel):
    ref: str
    values: Optional[Dict[str, Optional[str]]] = None  # only these values change
    part_type: Optional[str] = None  # None = unchanged


class ItemTemplateBody(BaseModel):
    ref: str
    template_name: Optional[str] = None  # None / "" = follow the order's template


class OrderPlanBody(BaseModel):
    laser_date: Optional[str] = None
    template_name: Optional[str] = None
    part_type: Optional[str] = None
    status: Optional[str] = None  # review, hold, ready, progress, done


class RefsBody(BaseModel):
    refs: List[str]


class MoveBody(BaseModel):
    refs: List[str]
    template_name: Optional[str] = None
    before_ref: Optional[str] = None
    after_ref: Optional[str] = None
    run_index: Optional[int] = None
    scope: Optional[str] = None
    values: Optional[Dict[str, Dict[str, Any]]] = None


class ManualBody(BaseModel):
    template_id: int
    values: Dict[str, str]
    order_no: str = ""
    units: Dict[str, str] = {}


class ButtonSeenBody(BaseModel):
    seq: int
    button: str = ""
    action: str = ""      # "mark", "calibrate" or "none"
    reason: str = ""      # why nothing was marked
    page: str = ""        # the screen the station browser had open


class MarkBody(BaseModel):
    remark_reason: Optional[str] = None
    entity: Optional[str] = None  # mark only this named object (the job stays loaded)


class RedLightBody(BaseModel):
    mode: Optional[str] = None    # "frame" or "contour"; None keeps the current one
    entity: Optional[str] = None  # one named object; "" the whole layout; None keeps what is shown


class PensOffBody(BaseModel):
    pens: List[int] = []


class CalibrateBody(BaseModel):
    width_mm: Optional[float] = None   # the part the camera's target is burnt on
    height_mm: Optional[float] = None
    printed: bool = False              # from the printed sheet and the red light instead (nothing burnt)
    started: bool = False              # by a press of START at the machine (after /calibrate/ready)


class CalReadyBody(BaseModel):
    ready: bool = True


class CalLightBody(BaseModel):
    which: str = "target"              # "target": where the crosses are burnt; "sheet": the sheet's box
    width_mm: Optional[float] = None
    height_mm: Optional[float] = None


class BurnBody(BaseModel):
    kind: str
    params: Dict[str, float] = {}


class ResolveBody(BaseModel):
    result: str
    note: str = ""


class FieldPatch(BaseModel):
    object_name: str
    source_column: Optional[str] = None
    max_length: Optional[int] = None
    required: Optional[bool] = None
    example: Optional[str] = None
    kind: Optional[str] = None
    charset: Optional[str] = None
    variable: Optional[bool] = None
    default_value: Optional[str] = None
    units: Optional[str] = None
    fit_width: Optional[float] = None


class VariableBody(BaseModel):
    name: Optional[str] = None  # only when creating
    default_value: Optional[str] = None
    units: Optional[str] = None
    note: Optional[str] = None


class PartTypeBody(BaseModel):
    template_name: str


def _dump(m: BaseModel) -> Dict:
    return m.model_dump(exclude_unset=True) if hasattr(m, "model_dump") else m.dict(exclude_unset=True)


def _day(s: Optional[str], end: bool = False) -> Optional[float]:
    if not s:
        return None
    d = dt.datetime.strptime(s, "%Y-%m-%d")
    try:
        if end:
            d += dt.timedelta(days=1)
        return time.mktime(d.timetuple())
    except (OverflowError, OSError):  # 9999-12-31, or before 1970 on Windows: not a 500
        raise ValueError("date out of range: %s" % s)


def _secret_setting(key: str, *values) -> bool:
    """A setting whose value must not reach the change log (which every viewer can read): passwords,
    keys, and connection strings that may carry one (ODBC ...;PWD=...;)."""
    k = key.lower()
    if any(s in k for s in ("password", "api_key", "secret", "token", "sql_connection", "dsn")):
        return True
    return any(isinstance(v, str) and re.search(r"(?i)\b(pwd|password)\s*=", v) for v in values)


def _when(s: Optional[str], end: bool = False) -> Optional[float]:
    """Epoch seconds, or a day YYYY-MM-DD (end: the whole day included)."""
    if s is None or str(s).strip() == "":
        return None
    try:
        return float(s)
    except ValueError:
        pass
    try:
        v = _day(str(s).strip(), end)
    except ValueError:
        raise HTTPException(422, "date: epoch seconds or YYYY-MM-DD")
    return v - 0.000001 if end else v


def create_app(portal: Portal, auth: Auth, station_hosts: List[str], secure_cookie: bool = False,
               settings_path: Optional[str] = None, log_dir: Optional[str] = None,
               extra_logs: Optional[List[str]] = None, camera=None) -> FastAPI:
    """SETTINGS_PATH: the settings file the Settings screen shows and edits (none in the demo).
    LOG_DIR: the log folder for the Logs page (default: "logs" next to the database); EXTRA_LOGS:
    single log files elsewhere (startup-error.log next to the program).
    CAMERA: the CameraStation (camera in the laser compartment), or None for a portal without one.

    The launcher sets app.state.request_restart once the server runs (restart after a change).
    """
    app = FastAPI(title="SickShitServer", version=__version__)
    app.state.portal = portal
    app.state.camera = camera
    app.state.request_restart = None
    app.state.request_stop = None  # set by the launcher too: an update ends the portal, its helper takes over
    app.state.updater = None

    @app.exception_handler(OverflowError)
    def too_large(_r: Request, exc: OverflowError):   # a number SQLite cannot hold (an id above 64 bits)
        return JSONResponse(status_code=422, content={"error": "a number is too large"})

    @app.exception_handler(PortalError)
    def portal_error(_r: Request, exc: PortalError):
        if exc.body is not None:
            return JSONResponse(status_code=exc.status_code, content=exc.body)
        return JSONResponse(status_code=exc.status_code, content={"error": exc.message, "detail": exc.detail})

    # -------------------------------------------------------------- auth helpers

    def is_station(request: Request) -> bool:
        return request.client is not None and request.client.host in station_hosts

    def current_user(request: Request) -> Dict:
        user = auth.user_for(request.cookies.get(COOKIE))
        if user is None:
            raise HTTPException(401, "sign in first")
        return user

    def role(name: str):
        def dep(user: Dict = Depends(current_user)) -> Dict:
            if not has_role(user, name):
                raise HTTPException(403, "needs role %s" % name)
            return user

        return dep

    def station_operator(request: Request, user: Dict = Depends(role("operator"))) -> Dict:
        # Section 8: the laser can only be started from the station at the machine.
        if not is_station(request):
            raise HTTPException(403, "only the station at the machine can do this")
        return user

    def station_admin(request: Request, user: Dict = Depends(role("admin"))) -> Dict:
        # Settings change how the laser is driven: like firing it, only at the machine.
        if not is_station(request):
            raise HTTPException(403, "settings can only be changed at the laser PC")
        return user

    # -------------------------------------------------------------- session

    @app.post("/api/login")
    def login(body: LoginBody, request: Request, response: Response):
        from .auth import TooManyAttempts

        try:
            token = auth.login(body.username, body.password, request.client.host if request.client else "")
        except TooManyAttempts:
            raise HTTPException(429, "too many wrong passwords; wait a minute")
        if token is None:
            raise HTTPException(401, "wrong user name or password")
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=secure_cookie)
        return {"ok": True}

    @app.post("/api/logout")
    def logout(request: Request, response: Response):
        token = request.cookies.get(COOKIE)
        if token:
            auth.logout(token)
        response.delete_cookie(COOKIE)
        return {"ok": True}

    @app.get("/api/me")
    def me(request: Request, user: Dict = Depends(current_user)):
        return {**user, "is_station": is_station(request), "version": __version__}

    @app.patch("/api/me")
    def me_patch(body: MeBody, user: Dict = Depends(current_user)):
        if body.language not in ("de", "en"):
            raise HTTPException(422, "language must be de or en")
        with portal.db.connect() as conn:
            conn.execute("UPDATE users SET language = ? WHERE id = ?", (body.language, user["id"]))
            if body.language != user.get("language"):
                log_change(conn, user["username"], "user", user["username"], "language", user.get("language"),
                           body.language)
        return {"ok": True}

    # -------------------------------------------------------------- users (admin)

    @app.get("/api/users")
    def users(_u: Dict = Depends(role("admin"))):
        with portal.db.connect() as conn:
            return [dict(r) for r in conn.execute("SELECT id, username, role, language, active FROM users")]

    @app.post("/api/users")
    def user_create(body: UserBody, admin: Dict = Depends(role("admin"))):
        try:
            return {"id": auth.create_user(body.username, body.password, body.role, body.language,
                                           by=admin["username"])}
        except ValueError as e:
            raise HTTPException(422, str(e))

    @app.patch("/api/users/{user_id}")
    def user_patch(user_id: int, body: UserPatch, admin: Dict = Depends(role("admin"))):
        from .auth import ROLES, hash_password

        sets = {}
        if body.role is not None:
            if body.role not in ROLES:
                raise HTTPException(422, "unknown role")
            sets["role"] = body.role
        if body.active is not None:
            sets["active"] = int(body.active)
        if body.language is not None:
            if body.language not in ("de", "en"):
                raise HTTPException(422, "language must be de or en")
            sets["language"] = body.language
        if body.password:
            if len(body.password) < 8:
                raise HTTPException(422, "password must have at least 8 characters")
            sets["password_hash"] = hash_password(body.password)
        if sets:
            with portal.db.connect() as conn:
                old = conn.execute("SELECT username, role, active, language FROM users WHERE id = ?",
                                   (user_id,)).fetchone()
                if old is None:
                    raise HTTPException(404, "no such user")
                demoted = ("role" in sets and sets["role"] != "admin") or body.active is False
                if demoted and old["role"] == "admin" and old["active"] and conn.execute(
                        "SELECT COUNT(*) FROM users WHERE role = 'admin' AND active = 1 AND id != ?",
                        (user_id,)).fetchone()[0] == 0:
                    # Nobody could then manage users or settings except on the command line.
                    raise HTTPException(409, "the last active admin cannot lose the admin role or be deactivated")
                conn.execute("UPDATE users SET %s WHERE id = ?" % ", ".join(k + " = ?" for k in sets),
                             list(sets.values()) + [user_id])
                if body.active is False or body.password:
                    conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
                for k in ("role", "active", "language"):
                    if k in sets and sets[k] != old[k]:
                        o, n = (bool(old[k]), bool(sets[k])) if k == "active" else (old[k], sets[k])
                        log_change(conn, admin["username"], "user", old["username"], k, o, n)
                if "password_hash" in sets:  # the value is never logged
                    log_change(conn, admin["username"], "user", old["username"], "password", None, None,
                               note="password reset")
        return {"ok": True}

    # -------------------------------------------------------------- queue and jobs

    @app.get("/api/queue")
    def queue(q: str = "", _u: Dict = Depends(current_user)):
        return portal.queue(q)

    # -------------------------------------------------------------- planning board (Warteschlange)

    @app.get("/api/plan")
    def plan(q: str = "", _u: Dict = Depends(current_user)):
        return portal.plan(q)

    @app.post("/api/plan/move")
    def plan_move(body: MoveBody, user: Dict = Depends(role("operator"))):
        return portal.plan_move(_dump(body), user)

    @app.post("/api/plan/reset")
    def plan_reset(body: RefsBody, user: Dict = Depends(role("operator"))):
        return portal.plan_reset(body.refs, user)

    @app.post("/api/plan/add")
    def plan_add(body: RefsBody, user: Dict = Depends(role("operator"))):
        return portal.plan_add(body.refs, user)

    @app.post("/api/plan/remove")
    def plan_remove(body: RefsBody, user: Dict = Depends(role("operator"))):
        return portal.plan_remove(body.refs, user)

    @app.put("/api/orders/{order_no:path}/plan")  # :path: order numbers like 2026/17
    def order_plan(order_no: str, body: OrderPlanBody, user: Dict = Depends(role("operator"))):
        return portal.set_order_plan(order_no, _dump(body), user)

    app.put("/api/source/orders/{order_no:path}/plan")(order_plan)  # the spec's name for it

    @app.patch("/api/source/items/values")
    def item_values_patch(body: ItemPatchBody, user: Dict = Depends(role("operator"))):
        """Only the values (and/or part) given change; the rest stays as it is now in the database."""
        return portal.source_patch(body.ref, body.values, body.part_type, user)

    @app.get("/api/rev")
    def rev(_u: Dict = Depends(current_user)):
        """A number that grows with every change: browsers poll it to show what others changed."""
        return {"rev": portal.rev()}

    @app.put("/api/source/items/template")
    def item_template(body: ItemTemplateBody, user: Dict = Depends(role("operator"))):
        """A position's own template; empty = the order's. Answers the columns it still lacks."""
        return portal.set_item_template(body.ref, body.template_name, user)

    @app.get("/api/template-columns")
    def template_columns(name: str, _u: Dict = Depends(current_user)):
        """What to ask for with a position: see Portal.template_info."""
        return portal.template_info(name)

    @app.get("/api/parts")
    def parts(_u: Dict = Depends(current_user)):
        return portal.parts()

    # -------------------------------------------------------------- change log

    @app.get("/api/changes")
    def changes(date_from: Optional[str] = None, date_to: Optional[str] = None, user: Optional[str] = None,
                subject: Optional[str] = None, _u: Dict = Depends(current_user)):
        return portal.changes(_when(date_from), _when(date_to, end=True), user, subject)

    @app.get("/api/changes.csv")
    def changes_export(date_from: Optional[str] = None, date_to: Optional[str] = None, user: Optional[str] = None,
                       subject: Optional[str] = None, _u: Dict = Depends(current_user)):
        rows = portal.changes(_when(date_from), _when(date_to, end=True), user, subject, limit=1000000)
        return Response(content="﻿" + changes_csv(rows), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": "attachment; filename=changes.csv"})

    @app.post("/api/jobs/from-source")
    def from_source(body: FromSourceBody, user: Dict = Depends(role("operator"))):
        return portal.job_from_source(body.ref, user, body.template_id)

    # -------------------------------------------------------------- batches: several plates per run

    @app.post("/api/batches")
    def batches_create(body: BatchBody, user: Dict = Depends(role("operator"))):
        return portal.create_batches(body.refs, body.template_id, user)

    @app.get("/api/batches/{batch_id}")
    def batch_get(batch_id: int, _u: Dict = Depends(current_user)):
        b = portal.get_batch(batch_id)
        fields = b["fields"]
        for j in b["jobs"]:  # see the job's current_values
            j["current_values"] = portal.current_values({**j, "fields": fields, "manual": False})
        return b

    @app.post("/api/batches/{batch_id}/load")
    def batch_load(batch_id: int, body: BatchLoadBody = BatchLoadBody(), force: bool = False,
                   user: Dict = Depends(station_operator)):
        """force: load even though another person's job is loaded (409 loaded_by_other otherwise)."""
        return portal.load_batch(batch_id, body.include_marked, user, force)

    @app.get("/api/batches/{batch_id}/preview")
    def batch_preview(batch_id: int, user: Dict = Depends(current_user)):
        """Drawn by the portal on the run's template; the laser need not have it loaded."""
        data, mime = portal.batch_preview(batch_id, user.get("language") or "de")
        return Response(content=data, media_type=mime, headers={"Cache-Control": "no-store"})

    @app.post("/api/batches/{batch_id}/mark")
    def batch_mark(batch_id: int, body: MarkBody, user: Dict = Depends(station_operator)):
        return portal.mark_batch(batch_id, user, body.remark_reason)

    # -------------------------------------------------------------- local source (Orders screen)

    @app.get("/api/source")
    def source_info(_u: Dict = Depends(current_user)):
        return portal.source_columns()

    @app.get("/api/source/part-type-columns")
    def part_type_columns(part_type: str, _u: Dict = Depends(current_user)):
        return {"part_type": part_type, "columns": portal.part_type_columns(part_type)}

    @app.get("/api/source/items")
    def source_items(q: str = "", closed: bool = False, response: Response = None,
                     _u: Dict = Depends(current_user)):
        rows = portal.source_items(q, closed, limit=ORDER_ROWS + 1)
        if len(rows) > ORDER_ROWS:  # the page says the list is cut, instead of looking complete (as History)
            response.headers["X-More-Rows"] = "1"
            rows = rows[:ORDER_ROWS]
        return rows

    @app.put("/api/source/items")
    def source_item_save(body: SourceItemBody, user: Dict = Depends(role("operator"))):
        return portal.source_save(body.order_no, body.position, body.part_type, body.values, user, body.open)

    @app.post("/api/source/orders")
    def source_order(body: OrderBody, user: Dict = Depends(role("operator"))):
        """Positions, the order's template and laser date, and its items into the queue."""
        return portal.source_order(body.order_no, body.positions, user, body.part_type, body.template_name,
                                   body.laser_date, body.status, replace=body.replace)

    @app.post("/api/source/items/open")
    def source_item_open(ref: str, open: bool, user: Dict = Depends(role("operator"))):
        portal.source_set_open(ref, open, user)
        return {"ok": True}

    @app.post("/api/source/items/duplicate")
    def source_item_duplicate(ref: str, user: Dict = Depends(role("operator"))):
        return portal.source_duplicate(ref, user)

    @app.delete("/api/source/items")
    def source_item_delete(ref: str, user: Dict = Depends(role("admin"))):
        portal.source_delete(ref, user)
        return {"ok": True}

    @app.post("/api/source/import")
    async def source_import(file: UploadFile = File(...), user: Dict = Depends(role("operator"))):
        # Off the event loop: a big CSV takes a while, and Stop and the station screen must get through.
        return await run_in_threadpool(portal.source_import, await file.read(), user)

    @app.get("/api/source/export")
    def source_export(_u: Dict = Depends(current_user)):
        return Response(content="\ufeff" + portal.source_export(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": "attachment; filename=orders.csv"})

    @app.post("/api/jobs/manual")
    def manual(body: ManualBody, user: Dict = Depends(role("operator"))):
        return portal.manual_job(body.template_id, body.values, body.order_no, user, body.units)

    @app.get("/api/jobs")
    def jobs(status: str = "Open", template_id: Optional[int] = None, _u: Dict = Depends(current_user)):
        with portal.db.connect() as conn:
            rows = conn.execute("SELECT id, order_no, position, source_ref, status, manual, created_at FROM job "
                                "WHERE status = ? AND (? IS NULL OR template_id = ?) ORDER BY id DESC LIMIT 200",
                                (status, template_id, template_id))
            return [dict(r) for r in rows]

    @app.get("/api/jobs/{job_id}")
    def job(job_id: int, _u: Dict = Depends(current_user)):
        j = portal.get_job(job_id)
        j["current_values"] = portal.current_values(j)
        return j

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel(job_id: int, user: Dict = Depends(role("operator"))):
        return portal.cancel_job(job_id, user)

    @app.post("/api/jobs/{job_id}/load")
    def load(job_id: int, force: bool = False, user: Dict = Depends(station_operator)):
        """force: load even though another person's job is loaded (409 loaded_by_other otherwise)."""
        return portal.load_job(job_id, user, force)

    @app.get("/api/jobs/{job_id}/preview")
    def preview(job_id: int, user: Dict = Depends(current_user)):
        """Drawn by the portal on the job's template; the laser need not have it loaded."""
        data, mime = portal.job_preview(job_id, user.get("language") or "de")
        return Response(content=data, media_type=mime, headers={"Cache-Control": "no-store"})

    @app.post("/api/jobs/{job_id}/mark")
    def mark(job_id: int, body: MarkBody, user: Dict = Depends(station_operator)):
        return portal.mark(job_id, user, body.remark_reason, body.entity)

    @app.post("/api/jobs/{job_id}/resolve")
    def resolve(job_id: int, body: ResolveBody, user: Dict = Depends(role("operator"))):
        return portal.resolve_unknown(job_id, body.result, user, body.note)

    @app.post("/api/align")
    def align(body: AlignBody, _u: Dict = Depends(station_operator)):
        """Nudge the loaded job's alignment; the running red light shows the new position."""
        return portal.align(_dump(body))

    @app.post("/api/pens")
    def pens(body: PensBody, user: Dict = Depends(station_operator)):
        """Pen settings of the loaded job for this run, within the template's ranges."""
        return portal.set_pens(body.pens, user)

    @app.post("/api/pens-off")
    def pens_off(body: PensOffBody, user: Dict = Depends(station_operator)):
        """Pens switched off for the loaded job's run: their objects are not marked."""
        return portal.set_pens_off(body.pens, user)

    @app.put("/api/templates/{template_id}/pen-limits")
    def template_pen_limits(template_id: int, body: PensBody, user: Dict = Depends(role("admin"))):
        """Ranges in which the station may change this template's pen settings for a run."""
        return portal.save_pen_limits(template_id, body.pens, user)

    @app.put("/api/templates/{template_id}/align")
    def template_align(template_id: int, body: AlignBody, user: Dict = Depends(station_operator)):
        """Keep the current alignment as the template's default (set at the station, with the jig)."""
        return portal.save_align(template_id, _dump(body), user)

    @app.post("/api/preview/start")
    def preview_start(body: Optional[RedLightBody] = None, _u: Dict = Depends(station_operator)):
        """Red light on; while on, the same call switches mode (frame, contour) or the object shown."""
        if body is None:
            return portal.preview_start()
        return portal.preview_start(body.mode, body.entity)

    @app.post("/api/preview/stop")
    def preview_stop(_u: Dict = Depends(current_user)):
        return portal.preview_stop()

    @app.post("/api/station/button-seen")
    def button_seen(body: ButtonSeenBody, request: Request, user: Dict = Depends(current_user)):
        """The station screen says what it did with a press of START at the machine, for the log:
        the agent sees the press, the screen decides, and both sides are then on record."""
        def one_line(v: str, n: int) -> str:  # text from the browser: no line of its own in portal.log
            return re.sub(r"[\x00-\x1f\x7f]", " ", v[:n])

        log.info("button %s press #%d at the station screen (user %s, page %s, station %s): %s%s",
                 one_line(body.button, 20), body.seq, user["username"], one_line(body.page, 80) or "?",
                 is_station(request), {"mark": "marking the job on the screen",
                                       "calibrate": "burning the camera's crosses"}.get(body.action, "NOT marked"),
                 ": " + one_line(body.reason, 200) if body.reason else "")
        return {"ok": True}

    @app.post("/api/stop")
    async def stop(request: Request):
        # Stopping is always allowed, for anyone signed in, from anywhere. In threads of its own: requests
        # that wait for a slow order database use up the server's shared ones, and Stop must not queue
        # behind them.
        if getattr(app.state, "stop_limiter", None) is None:
            app.state.stop_limiter = anyio.CapacityLimiter(8)

        def work():
            current_user(request)
            return portal.stop()

        return await anyio.to_thread.run_sync(work, limiter=app.state.stop_limiter)

    # -------------------------------------------------------------- history

    @app.get("/api/history")
    def history(date_from: Optional[str] = None, date_to: Optional[str] = None, order: Optional[str] = None,
                operator: Optional[str] = None, result: Optional[str] = None, format: str = "json",
                response: Response = None, _u: Dict = Depends(current_user)):
        try:
            day_from, day_to = _day(date_from), _day(date_to, end=True)
        except ValueError:  # e.g. 27.11.2026: a clean 422, not a 500
            raise HTTPException(422, "date: YYYY-MM-DD")
        if format == "csv":  # the export is the whole record, not what fits on the page
            rows = portal.history(day_from, day_to, order, operator, result, limit=1000000)
            return Response(content="﻿" + portal.history_csv(rows), media_type="text/csv; charset=utf-8",
                            headers={"Content-Disposition": "attachment; filename=mark_log.csv"})
        rows = portal.history(day_from, day_to, order, operator, result, limit=HISTORY_ROWS + 1)
        if len(rows) > HISTORY_ROWS:  # the page says the list is cut, instead of looking complete
            response.headers["X-More-Rows"] = "1"
            rows = rows[:HISTORY_ROWS]
        return rows

    # -------------------------------------------------------------- templates (admin)

    @app.get("/api/templates")
    def templates(_u: Dict = Depends(current_user)):
        return portal.list_templates()

    # Variables: a value with its units and default, shared by all templates ("@name" in a field).
    @app.get("/api/variables")
    def variables(_u: Dict = Depends(current_user)):
        return portal.list_variables()

    @app.post("/api/variables")
    def variable_create(body: VariableBody, user: Dict = Depends(role("admin"))):
        d = _dump(body)
        return portal.save_variable(d.pop("name", None) or "", d, user, create=True)

    @app.put("/api/variables/{name}")
    def variable_save(name: str, body: VariableBody, user: Dict = Depends(role("admin"))):
        d = _dump(body)
        d.pop("name", None)
        return portal.save_variable(name, d, user)

    @app.delete("/api/variables/{name}")
    def variable_delete(name: str, user: Dict = Depends(role("admin"))):
        return portal.delete_variable(name, user)

    @app.post("/api/templates")
    async def template_upload(name: str = Form(""), file: UploadFile = File(...),
                              assign_part_types: bool = Form(False), user: Dict = Depends(role("admin"))):
        data = await file.read()
        fname = (file.filename or "").lower()
        # Both ask the agent to read the file (up to a minute): off the event loop, so that Stop and
        # the station screen still get through meanwhile.
        if fname.endswith(".zip"):  # a template package exported from a portal
            return await run_in_threadpool(portal.import_template, data, user, name or None, assign_part_types)
        if not fname.endswith(".ezd"):
            raise HTTPException(422, "expected an .ezd file or a template package (.zip)")
        if not name:
            raise HTTPException(422, "give the template a name")
        return await run_in_threadpool(portal.upload_template, name, data, user)

    def _dxf_form(x, y, align, ratio, pen, hatch, object_name) -> Dict:
        return {"x": x, "y": y, "align": align, "ratio": ratio, "pen": pen, "hatch": hatch, "object_name": object_name}

    @app.post("/api/templates/dxf/check")
    async def template_dxf_check(base_id: int = Form(...), file: UploadFile = File(...), x: str = Form(""),
                                 y: str = Form(""), align: str = Form(""), ratio: str = Form(""), pen: str = Form(""),
                                 hatch: str = Form(""), object_name: str = Form(""),
                                 user: Dict = Depends(role("admin"))):
        """Read a DXF and show where it lands on the base template; nothing is saved, no laser needed."""
        data = await file.read()
        return await run_in_threadpool(portal.dxf_check, data, base_id,
                                       _dxf_form(x, y, align, ratio, pen, hatch, object_name),
                                       user.get("language") or "de")

    @app.post("/api/templates/dxf")
    async def template_dxf_import(base_id: int = Form(...), file: UploadFile = File(...), name: str = Form(""),
                                  x: str = Form(""), y: str = Form(""), align: str = Form(""), ratio: str = Form(""),
                                  pen: str = Form(""), hatch: str = Form(""), object_name: str = Form(""),
                                  user: Dict = Depends(role("admin"))):
        """New template version: the base version plus the DXF as one object (laser connected and Idle)."""
        if not (file.filename or "").lower().endswith(".dxf"):
            raise HTTPException(422, "expected a .dxf file")
        data = await file.read()
        return await run_in_threadpool(portal.dxf_import, data, base_id,
                                       _dxf_form(x, y, align, ratio, pen, hatch, object_name), user, name,
                                       user.get("language") or "de")

    @app.post("/api/templates/{template_id}/edit/check")
    def template_edit_check(template_id: int, body: EditBody, user: Dict = Depends(role("admin"))):
        """Where the editor's changes put the objects; nothing is saved, no laser needed."""
        return portal.edit_check(template_id, body.ops, user.get("language") or "de")

    @app.post("/api/templates/{template_id}/edit")
    def template_edit(template_id: int, body: EditBody, user: Dict = Depends(role("admin"))):
        """New template version with the editor's changes (laser connected and Idle)."""
        return portal.edit_template(template_id, body.ops, user)

    @app.get("/api/templates/shipped")
    def templates_shipped(_u: Dict = Depends(role("admin"))):
        """The layouts that come with the program, and whether a template of that name is there."""
        return portal.shipped_templates()

    @app.post("/api/templates/shipped/{name}")
    def template_shipped(name: str, user: Dict = Depends(role("admin"))):
        """Make a template from a layout that comes with the program (laser connected and Idle)."""
        return portal.create_shipped(name, user)

    @app.post("/api/templates/test")
    def template_test(user: Dict = Depends(role("admin"))):
        """New version of the template "test": the DLL writes an .ezd with named texts TAG and DN."""
        return portal.create_test_template(user)

    @app.post("/api/templates/read-fields")
    def template_read_fields(template_id: Optional[int] = None, _u: Dict = Depends(role("admin"))):
        """Read the fields of templates uploaded while the laser was not connected."""
        return portal.read_template_fields(template_id)

    @app.post("/api/templates/{template_id}/reread")
    def template_reread(template_id: int, user: Dict = Depends(role("admin"))):
        """Read this version's text objects from its .ezd again (keeps the mapping)."""
        return portal.reread_template_fields(template_id, user)

    @app.get("/api/templates/{template_id}/export")
    def template_export(template_id: int, _u: Dict = Depends(role("admin"))):
        data, filename = portal.export_template(template_id)
        return Response(content=data, media_type="application/zip",
                        headers={"Content-Disposition": "attachment; filename=%s" % filename})

    @app.put("/api/templates/{template_id}/fields")
    def template_fields(template_id: int, body: List[FieldPatch], user: Dict = Depends(role("admin"))):
        fields = []
        for f in body:
            d = _dump(f)
            for k in ("required", "variable"):
                if k in d and d[k] is not None:
                    d[k] = int(d[k])
            fields.append(d)
        return portal.update_fields(template_id, fields, user)

    @app.get("/api/templates/{template_id}/preview")
    def template_preview(template_id: int, user: Dict = Depends(current_user)):
        """Drawn by the portal; the laser is not touched."""
        return Response(content=portal.template_preview(template_id, user.get("language") or "de"),
                        media_type="image/svg+xml; charset=utf-8", headers={"Cache-Control": "no-store"})

    @app.put("/api/templates/{template_id}/layout")
    def template_layout(template_id: int, body: LayoutBody, user: Dict = Depends(role("admin"))):
        return portal.update_layout(template_id, _dump(body), user)

    @app.get("/api/templates/{template_id}/columns")
    def template_columns_by_id(template_id: int, _u: Dict = Depends(current_user)):
        with portal.db.connect() as conn:
            t = portal._template(conn, template_id)
        return {"columns": portal._columns_of(t["fields"])}

    @app.post("/api/templates/{template_id}/activate")
    def template_activate(template_id: int, user: Dict = Depends(role("admin"))):
        return portal.activate_template(template_id, user)

    @app.put("/api/part-types/{part_type:path}")
    def part_type(part_type: str, body: PartTypeBody, user: Dict = Depends(role("admin"))):
        """Adds the pair part type - template (a part may use several templates)."""
        portal.assign_part_type(part_type, body.template_name, user)
        return {"ok": True}

    @app.delete("/api/part-types/{part_type:path}")
    def part_type_remove(part_type: str, template_name: str, user: Dict = Depends(role("admin"))):
        portal.remove_part_type(part_type, template_name, user)
        return {"ok": True}

    # -------------------------------------------------------------- station

    @app.get("/api/station")
    def station(request: Request, _u: Dict = Depends(current_user)):
        return {**portal.station(), "is_station": is_station(request)}

    @app.post("/api/station/connect")
    def connect(_u: Dict = Depends(role("admin"))):
        return portal.connect()

    @app.post("/api/station/disconnect")
    def disconnect(request: Request, force: bool = False, u: Dict = Depends(role("admin"))):
        return portal.disconnect(u, is_station(request), force)

    @app.post("/api/station/reset")
    def reset(request: Request, force: bool = False, u: Dict = Depends(role("admin"))):
        return portal.reset(u, is_station(request), force)

    @app.post("/api/station/reconnect")
    def reconnect(_u: Dict = Depends(station_operator)):
        """Error or offline -> connected, in one step; operators may do it at the machine."""
        return portal.reconnect()

    @app.post("/api/station/test-job")
    def test_job(user: Dict = Depends(station_operator)):
        """Open a test job (template "test", values TEST / DN50 PN40): load, red light, mark as usual, logged."""
        return portal.test_job(user)

    @app.post("/api/door/close")
    def close_door(_u: Dict = Depends(station_operator)):
        return portal.close_door()

    @app.post("/api/station/inputs/watch")
    def watch_inputs(seconds: float = 120.0, _u: Dict = Depends(station_admin)):
        """Poll the inputs fast for a while (0 ends it): buttons are being assigned at the machine."""
        return portal.watch_inputs(seconds)

    @app.put("/api/station/io-signals")
    def set_io_signals(body: Dict[str, Any], user: Dict = Depends(station_admin)):
        """Which input is which button, switch or end switch: saved in the settings (when there is a
        settings file) and taken over by the laser at once, no restart."""
        save = None
        if settings_path:
            from .. import station_setup

            def save(signals):
                try:
                    station_setup.save_settings(settings_path, {"laser.io_signals": signals})
                except ValueError as e:
                    raise HTTPException(422, str(e))
        return portal.set_io_signals(body.get("signals") or {}, user, save)

    @app.post("/api/station/outputs/off")
    def outputs_off(user: Dict = Depends(station_admin)):
        """Switches every output of the board off at once (a relay that keeps clicking)."""
        return portal.outputs_off(user)

    @app.post("/api/station/outputs/{bit}/pulse")
    def pulse_output(bit: int, ms: int = 500, _u: Dict = Depends(station_admin)):
        """Switches one output briefly, to find out on site which one closes the door."""
        return portal.pulse_output(bit, ms)

    @app.post("/api/station/board")
    def refresh_board(_u: Dict = Depends(current_user)):
        """Read board and laser status (laser ready, field size, ...) again."""
        return portal.refresh_board()

    @app.post("/api/station/fonts")
    def read_fonts(_u: Dict = Depends(role("admin"))):
        """Read the fonts of SIC Laser PC's DLL again (for the font warnings on the Templates screen)."""
        return {"fonts": portal.read_fonts()}

    @app.post("/api/station/test-burn")
    def test_burn(body: BurnBody, user: Dict = Depends(station_admin)):
        """A test line, point, crosses or the DLL's check pattern, to set up the laser; at the machine only."""
        return portal.test_burn(body.kind, body.params, user)

    @app.get("/api/events")
    async def events(_u: Dict = Depends(current_user)):
        """Relays the agent's live state stream to the browser."""

        # Async, with the blocking reads of the agent's stream in threads of their own limiter: every
        # open browser tab keeps one stream, and they must never use up the server's shared worker
        # threads (then every other request, Stop included, would wait).
        if getattr(app.state, "sse_limiter", None) is None:
            app.state.sse_limiter = anyio.CapacityLimiter(500)
        limiter = app.state.sse_limiter

        async def stream():
            while True:
                it = portal.agent.events()
                try:
                    while True:
                        line = await anyio.to_thread.run_sync(next, it, None, limiter=limiter)
                        if line is None:
                            break
                        if line:
                            yield line + "\n\n"
                except AgentUnavailable:
                    pass
                finally:
                    try:
                        it.close()
                    except Exception:  # noqa: BLE001 - still running in its thread: it ends there
                        pass
                yield "data: %s\n\n" % json.dumps({"type": "agent_offline"})
                await asyncio.sleep(3)

        return StreamingResponse(stream(), media_type="text/event-stream")

    # -------------------------------------------------------------- camera in the laser compartment

    from .camera import BOUNDARY, CameraError, mjpeg_part, probe

    NO_CAMERA = {"source": "off", "enabled": False, "problem": "no camera set (camera.source)", "running": False,
                 "error": None, "size": None, "fps": 0.0, "viewers": 0, "device": 0}

    def cam_station():
        if camera is None or not camera.camera.enabled:
            raise HTTPException(503, "camera: %s" % (NO_CAMERA["problem"] if camera is None else camera.camera.problem))
        return camera

    @app.get("/api/camera")
    def camera_status(request: Request, _u: Dict = Depends(current_user)):
        """Whether there is a camera, whether it gives pictures, its calibration, the last measurement."""
        if camera is None:
            return {"camera": NO_CAMERA, "calibration": None, "calibration_fits": None, "last": None,
                    "is_station": is_station(request)}
        return {**camera.status(), "is_station": is_station(request)}

    @app.get("/api/camera/snapshot.jpg")
    def camera_snapshot(_u: Dict = Depends(current_user)):
        try:
            _seq, jpg = cam_station().camera.jpeg(timeout=6.0)
        except CameraError as e:
            raise HTTPException(503, "camera: %s" % e)
        return Response(jpg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/api/camera/stream")
    async def camera_stream(request: Request, _u: Dict = Depends(current_user)):
        """The live view as motion JPEG (an <img> shows it as it is). Every open view holds one thread
        of the camera's own small pool while it waits for the next picture, never one of the
        server's (Stop must always get through)."""
        cam = cam_station().camera
        if getattr(app.state, "cam_limiter", None) is None:
            app.state.cam_limiter = anyio.CapacityLimiter(12)
        limiter = app.state.cam_limiter
        if limiter.borrowed_tokens >= limiter.total_tokens:
            raise HTTPException(503, "camera: too many live views are open")

        async def stream():
            cam.viewer(True)
            seq = 0
            try:
                while True:
                    try:
                        seq, jpg = await anyio.to_thread.run_sync(cam.jpeg, seq, 3.0, limiter=limiter)
                    except CameraError:
                        # No picture right now (unplugged, still opening): the view stays and goes on
                        # when pictures come again; /api/camera says what is wrong.
                        if await request.is_disconnected():
                            break
                        await asyncio.sleep(0.5)
                        continue
                    yield mjpeg_part(jpg)
                    await asyncio.sleep(0.04)  # the office LAN does not need more than the camera gives
            finally:
                cam.viewer(False)

        return StreamingResponse(stream(), media_type="multipart/x-mixed-replace; boundary=" + BOUNDARY,
                                 headers={"Cache-Control": "no-store"})

    @app.get("/api/camera/devices")
    def camera_devices(_u: Dict = Depends(station_admin)):
        """The USB cameras of this PC, by number (opens each briefly; a few seconds)."""
        if camera is not None and camera.camera.status()["running"]:
            raise HTTPException(409, "camera: close the live view first, the camera in use cannot be opened twice")
        try:
            return {"devices": probe()}
        except CameraError as e:
            raise HTTPException(503, "camera: %s" % e)

    @app.post("/api/camera/calibrate")
    def camera_calibrate(body: Optional[CalibrateBody] = None, user: Dict = Depends(station_admin)):
        """Burns crosses on a part of the size given (the last one's without) and learns pixel -> mm from them."""
        size = (body.width_mm, body.height_mm) if body and body.width_mm and body.height_mm else None
        return cam_station().calibrate(user, size, printed=bool(body and body.printed),
                                       started=bool(body and body.started))

    @app.post("/api/camera/calibrate/ready")
    def camera_calibrate_ready(body: Optional[CalReadyBody] = None, user: Dict = Depends(station_admin)):
        """The screen waits for START at the machine to burn the crosses: the lens is focused beforehand.
        ready false: given up."""
        return cam_station().calibrate_ready(body.ready if body else True, user)

    @app.post("/api/camera/calibrate/light")
    def camera_calibrate_light(body: Optional[CalLightBody] = None, user: Dict = Depends(station_admin)):
        """Red light on where the calibration needs the part (the target's area) or the sheet (its box);
        off again with /api/preview/stop."""
        b = body or CalLightBody()
        size = (b.width_mm, b.height_mm) if b.width_mm and b.height_mm else None
        return cam_station().show_box(b.which, size, user)

    @app.get("/api/camera/sheet")
    def camera_sheet(_u: Dict = Depends(current_user)):
        """The sheet to print (A4, 100 %) and calibrate with: with the laser, the one for the red light
        (camera_sheet); at the desk (simulated laser), the testing one."""
        st = cam_station()
        if not st.desk:
            from .camera_sheet import sheet_html as printed_sheet

            return Response(printed_sheet((portal.field_width_mm, portal.field_height_mm)), media_type="text/html")
        from .camera_desk import sheet_html

        return Response(sheet_html((portal.field_width_mm, portal.field_height_mm)), media_type="text/html")

    @app.delete("/api/camera/calibration")
    def camera_forget(user: Dict = Depends(station_admin)):
        return cam_station().forget_calibration(user)

    @app.post("/api/camera/check-position")
    def camera_check_position(_u: Dict = Depends(station_operator)):
        """A camera fixed to the housing: has its picture moved since it was calibrated?"""
        return cam_station().check_position()

    @app.post("/api/camera/measure")
    def camera_measure(_u: Dict = Depends(station_operator)):
        """Where the part lies and how far the red-light frame is from its place on it. Moves nothing."""
        return cam_station().measure()

    @app.get("/api/camera/placement")
    def camera_placement(picture: bool = True, _u: Dict = Depends(current_user)):
        """The loaded job's layout drawn where it will be marked, in the camera's picture."""
        return cam_station().placement(picture)

    @app.post("/api/camera/recognise")
    def camera_recognise(_u: Dict = Depends(station_operator)):
        """Which taught part lies in the field, by its outline; no job needs to be loaded. Moves nothing."""
        return cam_station().recognise()

    @app.post("/api/camera/auto-align")
    def camera_auto_align(user: Dict = Depends(station_operator)):
        """Moves the layout onto the part (the alignment of the loaded job), checked with the red light."""
        return cam_station().auto_align(user)

    @app.post("/api/camera/teach")
    def camera_teach(body: Optional[Dict] = Body(None), user: Dict = Depends(station_operator)):
        """Keeps where the red-light frame sits on the part now as the template's target. Body
        {"shape": true}: with the part's outline (a part of any shape); false: a plate of the
        template's size; left out: as this template was taught before. {"handle": true}: against the
        part's handle (round plates with a handle, of any size)."""
        shape = (body or {}).get("shape")
        return cam_station().teach(user, None if shape is None else bool(shape), bool((body or {}).get("handle")))

    @app.post("/api/camera/teach-check")
    def camera_teach_check(user: Dict = Depends(station_operator)):
        """Aligns onto the taught part, put down differently, for the operator to say whether it is right."""
        return cam_station().check_teaching(user)

    @app.post("/api/camera/teach-check/answer")
    def camera_teach_answer(body: Dict = Body(...), user: Dict = Depends(station_operator)):
        """{"good": true | false}: whether the layout sat right where teach-check put it."""
        if not isinstance(body.get("good"), bool):
            raise PortalError(422, "good must be true or false")
        return cam_station().answer_check(body["good"], user)

    @app.delete("/api/camera/target")
    def camera_untarget(template: str, user: Dict = Depends(station_operator)):
        return cam_station().forget_target(template, user)

    @app.get("/api/camera/parts")
    def camera_parts(_u: Dict = Depends(current_user)):
        """Every taught part and the templates connected to it."""
        return camera.parts() if camera is not None else {"parts": [], "own": []}

    @app.get("/api/camera/detections")
    def camera_detections(part: str = "", template: str = "", failed: bool = False, before: Optional[int] = None,
                          limit: int = 30, _u: Dict = Depends(current_user)):
        """The library of detections: of a part, of a template, or all. FAILED: only those that did not end well."""
        return cam_station().detections(part or None, template or None, failed=failed, before=before,
                                        limit=max(1, min(limit, 200)))

    @app.get("/api/camera/detections/{number}.jpg")
    def camera_detection_picture(number: int, _u: Dict = Depends(current_user)):
        path = cam_station().library.picture_file(number)
        if path is None:
            raise PortalError(404, "camera: no such picture")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})

    @app.put("/api/camera/connection")
    def camera_connect(body: Dict = Body(...), user: Dict = Depends(role("admin"))):
        """{"template": name, "part": a taught part, or null for a plate of the template's size}."""
        name, part = body.get("template"), body.get("part")
        if not isinstance(name, str) or not name or not (part is None or isinstance(part, str) and part):
            raise PortalError(422, "template must be a template's name, part a taught part's or null")
        return cam_station().connect(name, part, user)

    @app.delete("/api/camera/part")
    def camera_part_forget(part: str, user: Dict = Depends(role("admin"))):
        return cam_station().forget_part(part, user)

    @app.get("/api/camera/teaching")
    def camera_teaching(template: Optional[str] = None, _u: Dict = Depends(current_user)):
        """What was taught for a template (default: the loaded job's)."""
        if camera is None:
            return {"template": None, "target": None, "empty": None, "plate": None}
        return camera.teaching(template)

    @app.post("/api/camera/empty")
    def camera_empty(user: Dict = Depends(station_operator)):
        """Takes the picture of the field without the part, for the loaded job's template."""
        return cam_station().take_empty(user)

    @app.get("/api/marks/{run_id}/photo.jpg")
    def mark_photo(run_id: str, _u: Dict = Depends(current_user)):
        """The photo taken after this marking."""
        return FileResponse(portal.photo_file(run_id), media_type="image/jpeg",
                            headers={"Cache-Control": "private, max-age=86400"})

    # The pictures of camera actions that failed (or of all, camera.keep_pictures), with their
    # numbers: for looking into a refusal later, from any PC.

    @app.get("/api/camera/pictures")
    def camera_pictures(_u: Dict = Depends(role("admin"))):
        st = cam_station()
        return {"keep": st.keep_pictures, "folder": st.picture_dir, "files": st.pictures()}

    @app.get("/api/camera/pictures/{name}")
    def camera_picture(name: str, _u: Dict = Depends(role("admin"))):
        path = cam_station().picture_file(name)
        return FileResponse(path, media_type="application/json" if name.endswith(".json") else "image/jpeg",
                            headers={"Cache-Control": "no-store"})

    @app.get("/api/camera/empty.jpg")
    def camera_empty_picture(template: str, _u: Dict = Depends(current_user)):
        return Response(cam_station().empty_jpeg(template), media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    # Focus: a function of its own. It reads the two red pointer dots and tells; it moves nothing.

    @app.get("/api/camera/focus")
    def camera_focus(_u: Dict = Depends(current_user)):
        """How many mm the surface is from focus right now (asked again and again while the column moves)."""
        return cam_station().focus()

    @app.post("/api/camera/focus/teach")
    def camera_focus_teach(body: Dict = Body(...), user: Dict = Depends(station_admin)):
        """{"step": "focus"} with the surface at focus, then {"step": "gauge", "gauge_mm": 5} with a gauge on it."""
        gauge = body.get("gauge_mm")
        try:
            gauge = None if gauge in (None, "") else float(gauge)
        except (TypeError, ValueError):
            raise HTTPException(400, "camera: gauge_mm must be a number")
        return cam_station().focus_teach(str(body.get("step") or ""), gauge, user)

    @app.delete("/api/camera/focus")
    def camera_focus_forget(user: Dict = Depends(station_admin)):
        return cam_station().forget_focus(user)

    @app.post("/api/camera/mock")
    def camera_mock(body: Dict = Body(...), _u: Dict = Depends(station_operator)):
        """The demo only: what the operator does by hand (part out, column up, gauge on)."""
        return cam_station().mock(str(body.get("action") or ""))

    # -------------------------------------------------------------- logs (admins, for debugging)

    from .logs import LogFiles

    def _settings_secrets() -> List[str]:
        """Passwords in the settings file that a log must never show (mail password, tokens)."""
        if not settings_path:
            return []
        try:
            from ..app_config import AppConfig
            from ..crashreport import report_secrets

            return report_secrets(AppConfig.load(settings_path).v["report"])
        except (OSError, ValueError, KeyError):
            return []

    logs = LogFiles(log_dir or os.path.join(os.path.dirname(os.path.abspath(portal.db.path)), "logs"),
                    extra=extra_logs, secrets=[getattr(portal.agent, "headers", {}).get("X-API-Key", "")]
                    + _settings_secrets())

    def _log_path_or_404(name: str) -> None:
        try:
            logs.path(name)
        except KeyError:
            raise HTTPException(404, "no log file %r" % name)

    @app.get("/api/logs")
    def log_list(_u: Dict = Depends(role("admin"))):
        """The program's log files: portal, agent, laser DLL calls (read only, from any PC)."""
        return {"dir": logs.log_dir, "files": logs.list()}

    @app.get("/api/logs/{name}")
    def log_tail(name: str, lines: int = 500, level: str = "", q: str = "", _u: Dict = Depends(role("admin"))):
        _log_path_or_404(name)
        if level not in ("", "warning", "error"):
            raise HTTPException(422, "level: warning or error")
        return logs.tail(name, lines, level, q)

    @app.get("/api/logs/{name}/download")
    def log_download(name: str, _u: Dict = Depends(role("admin"))):
        _log_path_or_404(name)
        return StreamingResponse(logs.stream(name), media_type="text/plain; charset=utf-8",
                                 headers={"Content-Disposition": "attachment; filename=%s" % name})

    # -------------------------------------------------------------- crash reports (copy, send by hand)

    def report_sender():
        from ..crashreport import Sender

        v = {}
        if settings_path:
            try:
                from ..app_config import AppConfig

                v = AppConfig.load(settings_path).v
            except (OSError, ValueError):
                v = {}
        return Sender(v.get("report") or {}, logs.log_dir, secrets=[(v.get("security") or {}).get("api_key", "")],
                      extra_logs=extra_logs, where=os.path.dirname(logs.log_dir))

    @app.get("/api/reports")
    def report_list(_u: Dict = Depends(role("admin"))):
        """Crash reports, waiting or sent, to copy and send by hand any way the admin likes."""
        s = report_sender()
        send = camera.to_send() if camera is not None else {"library": [], "pictures": []}
        files = [p for p in send["library"] + send["pictures"] if os.path.isfile(p)]
        return {"reports": s.list_reports(), "targets": s.targets(), "pictures_bytes": sum(os.path.getsize(p) for p in files)}

    @app.get("/api/reports/logs.zip")
    def report_logs_zip(pictures: bool = False, _u: Dict = Depends(role("admin"))):
        """The zip a report email carries: the newest part of every log file, secrets taken out. PICTURES:
        with the kept camera pictures, and what the camera was calibrated with and taught."""
        name, data = report_sender().zip_logs()
        if pictures:
            if camera is None:
                raise PortalError(404, "camera: no camera here")
            import tempfile
            import zipfile

            from starlette.background import BackgroundTask

            # On the disk, not in memory: the pictures are many megabytes, the process is a 32-bit one.
            fd, path = tempfile.mkstemp(suffix=".zip")
            try:
                with os.fdopen(fd, "w+b") as f:
                    f.write(data)
                    with zipfile.ZipFile(f, "a", zipfile.ZIP_DEFLATED) as z:
                        z.writestr("camera/camera-data.json", json.dumps(camera.kept_data()))
                        send = camera.to_send()
                        z.writestr("camera/detections.json", json.dumps(send["rows"], indent=1))
                        for p in send["library"]:
                            try:
                                z.write(p, "camera/library/" + os.path.basename(p), zipfile.ZIP_STORED)
                            except OSError:
                                continue
                        for p in send["pictures"]:
                            try:
                                z.write(p, "camera/" + os.path.basename(p),
                                        zipfile.ZIP_STORED if p.endswith(".jpg") else zipfile.ZIP_DEFLATED)
                            except OSError:   # an older one just made room for a new one
                                continue
            except Exception:
                os.remove(path)
                raise
            return FileResponse(path, media_type="application/zip", filename="camera-" + name,
                                background=BackgroundTask(os.remove, path))
        return Response(data, media_type="application/zip",
                        headers={"Content-Disposition": "attachment; filename=%s" % name})

    @app.get("/api/reports/text")
    def report_text(ids: str, _u: Dict = Depends(role("admin"))):
        """Subject and text of these reports (comma-separated ids) as one message, ready to copy."""
        try:
            subject, text = report_sender().report_text([i for i in ids.split(",") if i])
        except KeyError:
            raise HTTPException(404, "no such crash report")
        return {"subject": subject, "text": text}

    # -------------------------------------------------------------- settings (laser PC setup)

    def settings_cfg():
        from ..app_config import AppConfig

        if not settings_path:
            raise HTTPException(409, "no settings file: the demo has none (start with 'run')")
        try:
            return AppConfig.load(settings_path)
        except (OSError, ValueError) as e:
            raise HTTPException(500, "settings file cannot be read: %s" % e)

    @app.get("/api/settings")
    def settings_get(request: Request, _u: Dict = Depends(role("admin"))):
        from .. import station_setup

        if not settings_path:
            return {"available": False}
        return {"available": True, "path": settings_path, "sections": station_setup.view(settings_cfg()),
                "can_save": is_station(request), "can_restart": is_station(request) and bool(app.state.request_restart)}

    @app.post("/api/settings/report-test")
    def settings_report_test(user: Dict = Depends(role("admin"))):
        """A test crash report right now, to the saved recipients, with the logs attached."""
        from ..crashreport import Sender

        cfg = settings_cfg()
        sender = Sender(cfg.v["report"], logs.log_dir, secrets=[cfg.v["security"]["api_key"]],
                        extra_logs=extra_logs, where=cfg.data_dir)
        if not sender.configured():
            raise HTTPException(409, "no way of sending crash reports set up: fill in the report settings "
                                     "(email, webhook, ntfy, Telegram, GitHub or folder) and save")
        try:
            return sender.send_test(user["username"])
        except Exception as e:  # noqa: BLE001 - the mail server's answer is what the admin needs to see
            raise HTTPException(502, "test message not sent: %s" % (str(e) or e.__class__.__name__))

    @app.get("/api/settings/checks")
    def settings_checks(_u: Dict = Depends(role("admin"))):
        from .. import station_setup

        return {"checks": station_setup.checks(settings_cfg(), running=True)}

    @app.post("/api/settings/search")
    def settings_search(_u: Dict = Depends(role("admin"))):
        """Looks for MarkEzd.dll on this PC (a few seconds); changes nothing."""
        from .. import station_setup

        cfg = settings_cfg()
        candidates = station_setup.find_ezcad(cfg)
        return {"candidates": candidates, "suggestions": station_setup.suggestions(cfg, candidates)}

    @app.get("/api/settings/folders")
    def settings_folders(path: str = "", _u: Dict = Depends(station_admin)):
        """Subfolders of PATH on the laser PC, for the folder picker (only at the station)."""
        from .. import station_setup

        dll = settings_cfg().v["laser"]["dll_name"] if settings_path else "MarkEzd.dll"
        try:
            return station_setup.list_folders(path, dll)
        except FileNotFoundError as e:
            raise HTTPException(404, str(e))

    @app.put("/api/settings")
    def settings_save(body: Dict[str, Any], user: Dict = Depends(station_admin)):
        from .. import station_setup

        def flat(cfg):
            return {it["key"]: it["value"] for sec in station_setup.view(cfg) for it in sec["items"]}

        before = flat(settings_cfg())
        changes = body.get("changes") or {}
        if not isinstance(changes, dict):
            raise HTTPException(422, "changes: an object {key: value}")
        try:
            cfg = station_setup.save_settings(settings_path, changes)
        except ValueError as e:
            raise HTTPException(422, str(e))
        after = flat(cfg)
        with portal.db.connect() as conn:  # the file is written; its log rows follow at once
            for key in sorted(changes):
                if before.get(key) != after.get(key):
                    secret = _secret_setting(key, before.get(key), after.get(key))
                    log_change(conn, user["username"], "setting", key, "value",
                               None if secret else before.get(key), None if secret else after.get(key),
                               note="value not logged" if secret else None)
        return {"saved": sorted(changes), "restart_needed": bool(changes)}

    @app.post("/api/restart")
    def restart(_u: Dict = Depends(station_admin)):
        if not app.state.request_restart:
            raise HTTPException(409, "restart from here is not available (use the tray icon)")
        # A restart in the middle of a mark would leave the attempt without result.
        if ((portal.station().get("agent") or {}).get("state")) == S.MARKING:
            raise HTTPException(409, "the laser is marking: restart after the mark")
        threading.Timer(0.5, app.state.request_restart).start()  # answer first, then stop
        return {"restarting": True}

    # -------------------------------------------------------------- autostart

    def autostart_unavailable() -> Optional[str]:
        from .. import launcher

        if not settings_path:
            return "no settings file"
        if sys.platform != "win32" or not launcher.FROZEN:
            return "only in the installed program on Windows (sickshitserver.exe)"
        return None

    @app.get("/api/autostart")
    def autostart_get(request: Request, _u: Dict = Depends(role("admin"))):
        """Whether the program starts at logon of this Windows account, and how."""
        from .. import launcher

        why = autostart_unavailable()
        if why:
            return {"available": False, "unavailable": why}
        return {"available": True, "mode": launcher.autostart_mode(settings_path), "can_change": is_station(request),
                "running_defensive": bool(os.environ.get(launcher.DEFENSIVE_ENV)),
                "user": os.environ.get("USERNAME", "")}

    @app.put("/api/autostart")
    def autostart_set(body: Dict[str, Any], user: Dict = Depends(station_admin)):
        """off / normal / defensive: the Startup file only (nightly backup and firewall: 'install')."""
        from .. import launcher

        why = autostart_unavailable()
        if why:
            raise HTTPException(409, why)
        before = launcher.autostart_mode(settings_path)
        try:
            after = launcher.set_autostart(settings_path, str(body.get("mode") or ""))
        except ValueError as e:
            raise HTTPException(422, str(e))
        except OSError as e:
            raise HTTPException(500, "autostart file not written: %s" % e)
        if before != after:
            with portal.db.connect() as conn:
                log_change(conn, user["username"], "setting", "autostart", "value", before, after)
        return {"mode": after}

    # -------------------------------------------------------------- program update

    @app.get("/api/version")
    def version():
        """No sign-in: the update helper asks it to see that the new version runs."""
        return {"version": __version__}

    def updater():
        from .. import updater as up

        if app.state.updater is None:
            cfg = settings_cfg() if settings_path else None
            repo = cfg.v["update"]["repo"] if cfg else up.DEFAULT_REPO
            keep = int(cfg.v["update"]["keep_versions"]) if cfg else 3
            port = int(cfg.v["station"]["port"]) if cfg else 80
            scheme = "https" if cfg and cfg.v["station"]["ssl_certfile"] else "http"
            url = "%s://127.0.0.1%s" % (scheme, "" if port == (443 if scheme == "https" else 80) else ":%d" % port)

            def db_backup(label: str) -> str:
                folder = os.path.join(os.path.dirname(os.path.abspath(portal.db.path)), "backups")
                os.makedirs(folder, exist_ok=True)
                path = os.path.join(folder, "%s-%s.sqlite" % (label, time.strftime("%Y%m%d-%H%M%S")))
                portal.db.backup_to(path)
                return path

            app.state.updater = up.Updater(up.program_root(), repo, keep, settings_path, url, db_backup)
        return app.state.updater

    def laser_busy() -> Optional[str]:
        """Why the program must not end now, or None."""
        st = portal.station()
        agent = st.get("agent") or {}
        if agent.get("state") in (S.LOADED, S.PREVIEW, S.MARKING):
            return "the laser is busy (%s): finish or unload the job first" % agent["state"]
        return None

    @app.get("/api/update")
    def update_status(request: Request, refresh: bool = False, _u: Dict = Depends(role("admin"))):
        out = updater().status(refresh=refresh)
        out["can_install"] = is_station(request) and bool(app.state.request_stop) and not out["unavailable"]
        if not out["unavailable"] and not app.state.request_stop:
            out["unavailable"] = "only when started with 'run' (Autostart or menu 2)"
        out["busy"] = laser_busy() if out["can_install"] else None
        return out

    @app.post("/api/update")
    def update_install(body: Dict[str, Any], user: Dict = Depends(station_admin)):
        from ..updater import UpdateError

        if not app.state.request_stop:
            raise HTTPException(409, "only when started with 'run' (Autostart or menu 2)")
        version, source = str(body.get("version") or ""), body.get("source") or "github"
        if source not in ("github", "local"):
            raise HTTPException(422, "source: github or local")
        try:
            job = updater().begin(version, source, user["username"], laser_busy, app.state.request_stop)
        except UpdateError as e:
            raise HTTPException(409, str(e))
        with portal.db.connect() as conn:
            log_change(conn, user["username"], "setting", "program", "update" if source == "github" else "rollback",
                       __version__, version, note="from %s" % ("GitHub" if source == "github" else "versions\\"))
        return job

    # -------------------------------------------------------------- front-end

    # no-cache: the browser asks every time (ETag, usually "304 Not Modified"), so after an update
    # nobody keeps running yesterday's app.js.
    class _Revalidated(StaticFiles):
        async def get_response(self, path, scope):
            resp = await super().get_response(path, scope)
            resp.headers["Cache-Control"] = "no-cache"
            return resp

    app.mount("/static", _Revalidated(directory=STATIC_DIR), name="static")

    @app.get("/")
    def index():
        return FileResponse(os.path.join(STATIC_DIR, "index.html"), headers={"Cache-Control": "no-cache"})

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():  # browsers ask for it at the root, whatever the page links
        return FileResponse(os.path.join(STATIC_DIR, "favicon.ico"), media_type="image/x-icon")

    return app
