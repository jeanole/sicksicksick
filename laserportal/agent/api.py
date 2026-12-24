"""Agent HTTP API (spec section 5). Only the portal back-end calls it, with an API key."""

from __future__ import annotations

import asyncio
import hmac
import json
import queue
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel

from .. import __version__
from .controller import AgentError, Controller


class FieldModel(BaseModel):
    name: str
    max_length: Optional[int] = None
    required: bool = True
    kind: str = "text"
    charset: Optional[str] = None


class SlotModel(BaseModel):
    key: str
    values: Dict[str, str]
    dx: float = 0.0
    dy: float = 0.0


class JobModel(BaseModel):
    job_id: str
    template: str
    values: Optional[Dict[str, str]] = None   # one plate
    slots: Optional[List[SlotModel]] = None   # several plates in one run
    fields: List[FieldModel]
    plate: Optional[Dict[str, float]] = None  # {"w": mm, "h": mm}, for the layout preview
    align: Optional[Dict[str, float]] = None  # {"dx", "dy", "angle", "cx", "cy"}: the template's saved alignment


class AlignModel(BaseModel):
    dx: Optional[float] = None
    dy: Optional[float] = None
    angle: Optional[float] = None
    cx: Optional[float] = None
    cy: Optional[float] = None


class MarkModel(BaseModel):
    attempt_id: str
    entity: Optional[str] = None  # only this named object; the job stays loaded
    stop_seq: Optional[int] = None  # /status "stop_seq" when this mark was asked for: a Stop since cancels it


class PensModel(BaseModel):
    """Pen settings changed for the loaded job's run: {"1": {"power": 85}}; the rest as in the file."""
    pens: Dict[str, Dict[str, float]] = {}


class PensOffModel(BaseModel):
    """Pens switched off for the loaded job's run; every other pen as in the file."""
    pens: List[int] = []


class IoSignalsModel(BaseModel):
    signals: Dict[str, Any] = {}  # laser.io_signals (common/io_signals.py)


class RedLightModel(BaseModel):
    mode: Optional[str] = None    # "frame" or "contour"; None keeps the current one
    entity: Optional[str] = None  # one named object; "" the whole layout; None keeps what is shown


class BoxModel(BaseModel):
    box: List[float]   # [x0, y0, x1, y1] field mm


class BurnModel(BaseModel):
    kind: str                     # line, point, crosses, check_lines, target (the camera's calibration crosses)
    params: Dict[str, float] = {}


class ImportModel(BaseModel):
    """A vector file (in the template folder) added to a template as one object, saved as OUT."""
    source: str
    out: str
    name: str
    x: float = 0.0
    y: float = 0.0
    align: int = 8
    ratio: float = 1.0
    pen: int = 0
    hatch: bool = False


class EditModel(BaseModel):
    """The template editor's changes (common/ezd_edit.py) to a template, saved as OUT."""
    out: str
    ops: List[Dict[str, Any]]


class LayModel(BaseModel):
    """The texts of a layout shipped with the program (drivers.base.LaidText)."""
    texts: List[Dict[str, Any]]


def create_app(controller: Controller, api_key: str) -> FastAPI:
    app = FastAPI(title="Laser agent", version=__version__)
    app.state.controller = controller

    def require_key(x_api_key: str = Header("")) -> None:
        if not api_key or not hmac.compare_digest(x_api_key, api_key):
            raise HTTPException(401, "invalid API key")

    @app.exception_handler(AgentError)
    def agent_error(_request: Request, exc: AgentError):
        return JSONResponse(status_code=exc.status_code, content={"error": exc.message, "detail": exc.detail})

    c = controller
    auth = [Depends(require_key)]

    @app.get("/status", dependencies=auth)
    def status():
        return {"version": __version__, **c.status()}

    @app.post("/connect", dependencies=auth)
    def connect():
        return c.connect()

    @app.post("/disconnect", dependencies=auth)
    def disconnect():
        return c.disconnect()

    @app.post("/reset", dependencies=auth)
    def reset():
        return c.reset()

    @app.post("/inputs/watch", dependencies=auth)
    def watch_inputs(seconds: float = 120.0):
        return c.watch_inputs(seconds)

    @app.put("/io-signals", dependencies=auth)
    def set_io_signals(body: IoSignalsModel):
        return c.set_io_signals(body.signals)

    @app.post("/door/close", dependencies=auth)
    def close_door():
        return c.close_door()

    @app.post("/board/refresh", dependencies=auth)
    def refresh_board():
        return c.refresh_board()

    @app.get("/fonts", dependencies=auth)
    def fonts():
        return {"fonts": c.fonts()}

    @app.post("/test-burn", dependencies=auth)
    def test_burn(body: BurnModel):
        return c.test_burn(body.kind, body.params)

    @app.post("/cycle-hold", dependencies=auth)
    def cycle_hold(on: bool):
        return c.cycle_hold(on)

    @app.post("/outputs/off", dependencies=auth)
    def outputs_off():
        return c.outputs_off()

    @app.post("/outputs/{bit}/pulse", dependencies=auth)
    def pulse_output(bit: int, ms: int = 500):
        return c.pulse_output(bit, ms)

    @app.get("/templates", dependencies=auth)
    def templates(objects: bool = False):
        files = c.list_template_files()
        if not objects:
            return {"templates": [{"template": f} for f in files]}
        return {"templates": [c.inspect_template(f) for f in files]}

    @app.get("/templates/{template}", dependencies=auth)
    def template(template: str):
        return c.inspect_template(template)

    @app.post("/templates/{template}/inspect", dependencies=auth)
    def inspect_and_name(template: str, name_texts: bool = False):
        """Like GET, and with name_texts unnamed text objects get names and the file is saved."""
        return c.inspect_template(template, name_texts=name_texts)

    @app.post("/templates/{template}/import", dependencies=auth)
    def import_file(template: str, body: ImportModel):
        return c.import_file(template, body.source, body.out, body.name, body.x, body.y, body.align, body.ratio,
                             body.pen, body.hatch)

    @app.post("/templates/{template}/edit", dependencies=auth)
    def edit_template(template: str, body: EditModel):
        return c.edit_template(template, body.out, body.ops)

    @app.post("/templates/{template}/test", dependencies=auth)
    def make_test_template(template: str):
        """Create a test .ezd of that name with named text objects (through the DLL)."""
        return c.make_test_template(template)

    @app.post("/templates/{template}/lay", dependencies=auth)
    def lay_template(template: str, body: LayModel):
        """Write a layout shipped with the program as a new .ezd (through the DLL)."""
        return c.lay_template(template, body.texts)

    @app.post("/job", dependencies=auth)
    def load_job(job: JobModel):
        dump = (lambda m: m.model_dump() if hasattr(m, "model_dump") else m.dict())
        fields = [dump(f) for f in job.fields]
        slots = [dump(sl) for sl in job.slots] if job.slots else None
        return c.load_job(job.job_id, job.template, job.values, fields, slots=slots, plate=job.plate,
                          align=job.align)

    @app.post("/job/pens", dependencies=auth)
    def job_pens(body: PensModel):
        return c.set_pens(body.pens)

    @app.post("/job/pens-off", dependencies=auth)
    def job_pens_off(body: PensOffModel):
        return c.set_pens_off(body.pens)

    @app.post("/job/align", dependencies=auth)
    def job_align(body: AlignModel):
        dump = (lambda m: m.model_dump() if hasattr(m, "model_dump") else m.dict())
        return c.set_align(dump(body))

    @app.delete("/job", dependencies=auth)
    def unload_job():
        return c.unload_job()

    @app.get("/job/preview", dependencies=auth)
    def job_preview():
        data, mime = c.preview()
        return Response(content=data, media_type=mime)

    @app.post("/preview/start", dependencies=auth)
    def preview_start(body: Optional[RedLightModel] = None):
        """Red light on; while on, the same call switches mode or object."""
        return c.preview_start(body.mode if body else None, body.entity if body else None)

    @app.post("/preview/box", dependencies=auth)
    def preview_box(body: BoxModel):
        """Red light on a box of the field, with or without a job (the camera's calibration); off with
        /preview/stop, which puts the loaded job back."""
        return c.preview_box(body.box)

    @app.post("/preview/stop", dependencies=auth)
    def preview_stop():
        return c.preview_stop()

    @app.post("/mark", dependencies=auth)
    def mark(body: MarkModel):
        return c.mark(body.attempt_id, body.entity, body.stop_seq)

    @app.post("/stop", dependencies=auth)
    def stop():
        return c.stop()

    @app.get("/attempts/{attempt_id}", dependencies=auth)
    def attempt(attempt_id: str, wait: float = 0.0):
        return c.get_attempt(attempt_id, wait)

    @app.post("/attempts/{attempt_id}/ack", dependencies=auth)
    def ack(attempt_id: str):
        return c.ack_attempt(attempt_id)

    @app.get("/events", dependencies=auth)
    def events():
        q = c.subscribe()

        # Async, polling the queue: a blocking q.get() would hold one of the server's worker threads
        # per open stream (one per browser tab), and with enough tabs /stop itself would wait.
        async def stream():
            try:
                idle = 0.0
                while True:
                    try:
                        event = q.get_nowait()
                    except queue.Empty:
                        await asyncio.sleep(0.05)
                        idle += 0.05
                        if idle >= 15:
                            idle = 0.0
                            yield ": keep-alive\n\n"
                        continue
                    idle = 0.0
                    yield "data: %s\n\n" % json.dumps(event)
            finally:
                c.unsubscribe(q)

        return StreamingResponse(stream(), media_type="text/event-stream")

    return app
