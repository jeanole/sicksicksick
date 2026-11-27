"""Agent core: state machine, the single DLL worker thread, mark attempts and events.

Spec section 5:
- All DLL calls go through one worker thread; the one exception is stop, which is
  called from a second thread while lmc1_Mark blocks.
- One active job at a time.
- Marking goes to Idle when it finishes or is stopped, and to Error on a fault. Reset
  from Error goes to Offline. Disconnect is accepted in every state except Marking.
- On a DLL error the agent goes to Error, keeps the code, and never retries on its own.
- Every attempt's result is reported to the back-end; the next job is accepted only
  after the back-end confirms the log entry (ack).
"""

from __future__ import annotations

import concurrent.futures
import contextlib
import functools
import logging
import math
import os
import queue
import re
import shutil
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Callable, Dict, List, Optional

from ..common import pens as pen_rules
from ..common import states as S
from ..common.preview import layout_svg, values_svg
from ..common.validation import FieldSpec, validate_fields
from .driver_host import DIED, HUNG
from .drivers.base import RED_LIGHT_MODES, TEST_TEXTS, Driver, DriverError

log = logging.getLogger("laserportal.agent")

NO_ALIGN = {"dx": 0.0, "dy": 0.0, "angle": 0.0, "cx": 0.0, "cy": 0.0}
ALIGN_LIMIT_MM = 50.0   # sanity limits for the alignment nudges
ALIGN_LIMIT_DEG = 45.0
PLACE_LIMIT_MM = 1000.0  # a plate's place in a run: far beyond any lens field, but finite

# Test burns (Station screen, admins): what may be fired without a template.
BURN_KINDS = ("line", "point", "crosses", "check_lines")
BURN_FIELD_FALLBACK_MM = 200.0  # half of it is the reach of a test burn when the board's field is unknown
BURN_POINT_MAX_MS = 1000.0
BURN_CROSS_MAX = 5              # crosses per row and column
BURN_TIMEOUT = 120.0            # longest test burn (the check pattern covers the whole field)
BOARD_POLL_SECONDS = 10.0       # how often the laser-ready flag is read while Idle or Loaded

# A DLL call that takes longer than this is treated as a hang (risk table, section 11).
DEFAULT_CALL_TIMEOUT = 30.0


def _serialised(fn):
    """Run a state-changing command under the controller's command lock (see Controller._op_lock)."""
    @functools.wraps(fn)
    def wrapper(self, *a, **kw):
        with self._op():
            return fn(self, *a, **kw)
    return wrapper


class AgentError(Exception):
    """A request that the agent refuses. status_code maps to HTTP."""

    def __init__(self, status_code: int, message: str, detail=None):
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.detail = detail


class Worker:
    """One thread that runs every DLL call, in order."""

    def __init__(self, name: str = "dll-worker"):
        self._queue: "queue.Queue" = queue.Queue()
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while True:
            fn, fut = self._queue.get()
            if fn is None:
                return
            if not fut.set_running_or_notify_cancel():
                continue
            try:
                fut.set_result(fn())
            except BaseException as e:  # noqa: B902 - hand everything to the caller
                fut.set_exception(e)

    def submit(self, fn: Callable) -> concurrent.futures.Future:
        fut: concurrent.futures.Future = concurrent.futures.Future()
        self._queue.put((fn, fut))
        return fut

    def run(self, fn: Callable, timeout: Optional[float] = DEFAULT_CALL_TIMEOUT):
        return self.submit(fn).result(timeout=timeout)

    def shutdown(self) -> None:
        self._queue.put((None, None))


@dataclass
class Attempt:
    attempt_id: str
    job_id: str
    template: str
    values: Dict[str, str]
    started_at: float
    finished_at: Optional[float] = None
    result: Optional[str] = None  # marked | failed | stopped
    error_call: Optional[str] = None
    error_code: Optional[int] = None
    error_message: Optional[str] = None
    acked: bool = False
    closed: bool = field(default=False, repr=False)  # its result is set (see Controller._close)
    # One entry per plate of the run: slot, key, values, result (marked | stopped | failed |
    # not_fired), error_code, error_message, started_at, finished_at.
    slots: List[Dict] = field(default_factory=list)
    align: Dict[str, float] = field(default_factory=dict)
    # Pen settings changed for this run: {"1": {"power": [template value, value used]}}.
    pens: Dict[str, Dict[str, list]] = field(default_factory=dict)
    # Pens switched off for this run (their objects were not marked).
    pens_off: List[int] = field(default_factory=list)
    # Only this named object was marked (lmc1_MarkEntity); None = the whole layout.
    entity: Optional[str] = None
    done: threading.Event = field(default_factory=threading.Event, repr=False)

    @property
    def duration_ms(self) -> Optional[int]:
        if self.finished_at is None:
            return None
        return int(round((self.finished_at - self.started_at) * 1000))

    def to_dict(self) -> Dict:
        d = {k: getattr(self, k) for k in (
            "attempt_id", "job_id", "template", "started_at", "finished_at", "result",
            "error_call", "error_code", "error_message", "acked")}
        d["values"] = dict(self.values)
        d["slots"] = [dict(x) for x in self.slots]
        d["align"] = dict(self.align)
        d["pens"] = {k: dict(v) for k, v in self.pens.items()}
        d["pens_off"] = list(self.pens_off)
        d["entity"] = self.entity
        d["duration_ms"] = self.duration_ms
        d["finished"] = self.done.is_set()
        return d


@dataclass
class LoadedJob:
    job_id: str
    template: str
    # Plates of this run: {"key", "values", "dx", "dy"}; one slot for a single job.
    slots: List[Dict]
    preview: Optional[bytes] = None
    preview_mime: Optional[str] = None
    # Alignment on top of each plate's place: shift dx/dy (mm), rotation angle (degrees) about
    # (cx, cy). Set at load (the template's saved value) and adjusted live with the red light.
    align: Dict[str, float] = field(default_factory=lambda: dict(NO_ALIGN))
    # Pen settings changed for this run (set_pens), as {"1": {"power": [template value, value]}},
    # and the file's own settings of every pen touched (all PEN_FIELDS), to put back or re-apply.
    pens: Dict[str, Dict[str, list]] = field(default_factory=dict)
    pen_base: Dict[int, Dict] = field(default_factory=dict)
    # Pens switched off for this run (set_pens_off), in memory like the changes above.
    pens_off: List[int] = field(default_factory=list)
    # Named objects of the file (red light or mark of one object), and the pens its objects use
    # (None = the driver cannot tell).
    objects: List[str] = field(default_factory=list)
    used_pens: Optional[List[int]] = None
    pen_objects: Dict[int, List[str]] = field(default_factory=dict)  # pen -> named objects using it

    def pen_params(self, no: int) -> Dict:
        """All settings to write for pen NO: the file's, with this run's changes."""
        return dict(self.pen_base[no], **{f: v[1] for f, v in self.pens.get(str(no), {}).items()})

    @property
    def values(self) -> Dict[str, str]:
        return self.slots[0]["values"]

    def texts_of(self, sl: Dict) -> Dict[str, str]:
        """The texts to set for one plate of a run: every object any plate fills, so a value
        of the plate before (an optional field this plate leaves out) is not marked again."""
        names = []
        for other in self.slots:
            names.extend(n for n in other["values"] if n not in names)
        return {n: sl["values"].get(n, "") for n in names}

    @property
    def multi(self) -> bool:
        return len(self.slots) > 1 or any(sl["dx"] or sl["dy"] for sl in self.slots)

    @property
    def aligned(self) -> bool:
        return any(self.align[k] for k in ("dx", "dy", "angle"))

    @property
    def transformed(self) -> bool:
        """The layout must be moved for red light and mark (several plates, or an alignment)."""
        return self.multi or self.aligned


class Controller:
    def __init__(
        self,
        driver: Driver,
        template_dir: str,
        door_input_bit: Optional[int] = None,
        door_open_level: int = 1,
        start_input_bit: Optional[int] = None,
        start_active_level: int = 1,
        door_close_output_bit: Optional[int] = None,
        door_close_pulse_ms: int = 500,
        board_owner_check: Optional[Callable[[], Optional[str]]] = None,
        call_timeout: float = DEFAULT_CALL_TIMEOUT,
        input_poll_seconds: float = 1.0,
        keep_attempts: int = 200,
        mark_timeout: Optional[float] = None,
        pen_adjust: bool = False,
        require_laser_ready: bool = False,
    ):
        self.driver = driver
        self.template_dir = os.path.abspath(template_dir)
        self.door_input_bit = door_input_bit
        self.door_open_level = door_open_level
        self.start_input_bit = start_input_bit
        self.start_active_level = start_active_level
        self.door_close_output_bit = door_close_output_bit
        self.door_close_pulse_ms = door_close_pulse_ms
        self.outputs: Optional[int] = None
        self.board_owner_check = board_owner_check
        self.call_timeout = call_timeout
        self.keep_attempts = keep_attempts
        # Seconds per plate after which a mark that has not returned is ended (fault). Only needed
        # without the driver process, which kills itself on a hung mark (ProcessDriver.mark_timeout).
        self.mark_timeout = mark_timeout
        # Pen settings may be changed for a run (lmc1_SetPenParam, in memory). Off until the smoke
        # test's pen step has passed on this laser (laser.pen_adjust in the settings).
        self.pen_adjust = pen_adjust
        # No mark while the DLL says the laser source is not ready (laser.require_laser_ready; off until
        # the smoke test's extras step showed the flag right).
        self.require_laser_ready = require_laser_ready
        # What the DLL says about board and laser (driver.board_info), read on connect and every
        # BOARD_POLL_SECONDS while Idle or Loaded; None while not connected.
        self.board: Optional[Dict] = None
        # Red light: mode (RED_LIGHT_MODES) and the one object shown, or None for the whole layout.
        # Kept from job to job (the operator's choice); the object is cleared when a job is loaded.
        self._preview_mode = "frame"
        self._preview_entity: Optional[str] = None

        self.worker = Worker()
        self._lock = threading.RLock()
        # Commands that change the board's state (connect, disconnect, reset, load, unload, mark,
        # red light, outputs) run one at a time: each checks the state, works, then sets the new
        # state, and two at once could both pass the check (e.g. two Marks firing the same plate).
        # Stop never takes it. Re-entrant: e.g. an output pulse ends and restarts the red light.
        self._op_lock = threading.RLock()
        self.state = S.OFFLINE
        self.job: Optional[LoadedJob] = None
        self.last_error: Optional[Dict] = None
        self.inputs: Optional[int] = None
        self.attempts: Dict[str, Attempt] = {}
        self._current_attempt: Optional[Attempt] = None
        self._stop_requested = False
        self._preview_stop = threading.Event()
        self._preview_future: Optional[concurrent.futures.Future] = None
        self._subscribers: List["queue.Queue"] = []

        self._poll_stop = threading.Event()
        # A start button needs fast polling so a short press is not missed.
        self._poll_seconds = min(input_poll_seconds, 0.2) if start_input_bit is not None else input_poll_seconds
        if self._poll_seconds > 0:
            threading.Thread(target=self._poll_inputs, name="input-poll", daemon=True).start()

    # -- events -------------------------------------------------------------------

    def subscribe(self) -> "queue.Queue":
        q: "queue.Queue" = queue.Queue(maxsize=100)
        with self._lock:
            self._subscribers.append(q)
        q.put({"type": "state", **self.status()})
        return q

    def unsubscribe(self, q: "queue.Queue") -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def _emit(self, event: Dict) -> None:
        with self._lock:
            subs = list(self._subscribers)
        for q in subs:
            try:
                q.put_nowait(event)
            except queue.Full:
                pass  # a stalled listener must never block the laser

    def _set_state(self, new_state: str) -> None:
        with self._lock:
            old, self.state = self.state, new_state
        if old != new_state:
            log.info("state %s -> %s", old, new_state)
        self._emit({"type": "state", **self.status()})

    # -- helpers ------------------------------------------------------------------

    @contextlib.contextmanager
    def _op(self):
        if not self._op_lock.acquire(timeout=self.call_timeout + 10):
            raise AgentError(409, "another laser command is still running")
        try:
            yield
        finally:
            self._op_lock.release()

    def _require(self, *allowed: str) -> None:
        if self.state not in allowed:
            raise AgentError(409, "not allowed in state %s (needs %s)" % (self.state, " or ".join(allowed)))

    def _dll(self, fn: Callable):
        """Run fn on the worker. A DriverError or a hang puts the agent in Error."""
        try:
            return self.worker.run(fn, timeout=self.call_timeout)
        except DriverError as e:
            self._fault(e.call, e.code, str(e))
            raise AgentError(502, "laser driver error", self.last_error)
        except concurrent.futures.TimeoutError:
            self._fault("worker", -1, "DLL call did not return within %.0f s" % self.call_timeout)
            raise AgentError(504, "laser driver not responding", self.last_error)

    def _fault(self, call: str, code: int, message: str) -> None:
        self.last_error = {"call": call, "code": code, "message": message, "at": time.time()}
        log.error("fault in %s: code %s, %s", call, code, message)
        with self._lock:
            self.job = None
            was_preview = self.state == S.PREVIEW
        # A running red light must end with the fault: its loop would hold the worker (and the
        # board) and every later call, Reset included, would time out behind it.
        self._preview_stop.set()
        if was_preview:
            try:
                self.driver.stop_mark()
            except Exception as e:  # noqa: BLE001 - best effort
                log.warning("stop of the red light after a fault failed: %s", e)
        self._set_state(S.ERROR)

    def start_pressed(self) -> Optional[bool]:
        if self.start_input_bit is None or self.inputs is None:
            return None
        return ((self.inputs >> self.start_input_bit) & 1) == self.start_active_level

    def door_open(self) -> Optional[bool]:
        if self.door_input_bit is None or self.inputs is None:
            return None
        return ((self.inputs >> self.door_input_bit) & 1) == self.door_open_level

    def _template_path(self, template: str) -> str:
        path = os.path.abspath(os.path.join(self.template_dir, template))
        if os.path.dirname(path) != self.template_dir or not os.path.isfile(path):
            raise AgentError(404, "template %r not found in the template folder" % template)
        return path

    def _poll_inputs(self) -> None:
        last_board = time.monotonic()
        while not self._poll_stop.wait(self._poll_seconds):
            if self.state not in (S.IDLE, S.LOADED):
                continue
            if time.monotonic() - last_board >= BOARD_POLL_SECONDS:
                last_board = time.monotonic()
                try:
                    info = self.worker.run(self.driver.board_info, timeout=self.call_timeout)
                    if info != self.board and self.state in (S.IDLE, S.LOADED):
                        self.board = info
                        self._emit({"type": "state", **self.status()})
                except Exception:  # noqa: BLE001 - polling is best effort
                    pass
            try:
                value = self.worker.run(self.driver.read_inputs, timeout=self.call_timeout)
            except Exception:  # noqa: BLE001 - polling is best effort
                continue
            try:
                if value != self.inputs:
                    self.inputs = value
                    self._emit({"type": "state", **self.status()})
            except Exception:  # noqa: BLE001 - the door and start button must keep updating
                log.exception("input poll")

    def _has_unacked(self) -> Optional[Attempt]:
        with self._lock:  # mark() adds attempts from another thread
            attempts = list(self.attempts.values())
        for a in attempts:
            if a.done.is_set() and not a.acked:
                return a
        return None

    # -- status -------------------------------------------------------------------

    def status(self) -> Dict:
        job = self.job
        unacked = self._has_unacked()
        cur = self._current_attempt
        return {
            "state": self.state,
            "driver": self.driver.name,
            "job": None if job is None else {
                "job_id": job.job_id, "template": job.template, "values": job.values,
                "slots": [{"key": sl["key"], "values": sl["values"], "dx": sl["dx"], "dy": sl["dy"]}
                          for sl in job.slots],
                "align": dict(job.align), "pens": {k: dict(v) for k, v in job.pens.items()},
                "pens_off": list(job.pens_off), "objects": list(job.objects),
                "used_pens": None if job.used_pens is None else list(job.used_pens),
                "pen_objects": {str(k): list(v) for k, v in job.pen_objects.items()}},
            "pen_adjust": self.pen_adjust,
            "layout_supported": getattr(self.driver, "layout_supported", False),
            "red_light_modes": list(getattr(self.driver, "red_light_modes", ("frame",))),
            "entity_supported": bool(getattr(self.driver, "entity_supported", False)),
            "preview": {"mode": self._preview_mode, "entity": self._preview_entity},
            "board": None if self.board is None else dict(self.board),
            "require_laser_ready": self.require_laser_ready,
            "burn_kinds": list(BURN_KINDS),
            "current_attempt": cur.attempt_id if cur is not None and not cur.done.is_set() else None,
            "unacked_attempt": unacked.attempt_id if unacked else None,
            "inputs": self.inputs,
            "door_open": self.door_open(),
            "door_input_bit": self.door_input_bit,
            "door_close_supported": self.door_close_output_bit is not None,
            "outputs": self.outputs,
            "start_pressed": self.start_pressed(),
            "stop_supported": getattr(self.driver, "stop_supported", True),
            "driver_process": ({"pid": getattr(self.driver, "pid", None), "starts": getattr(self.driver, "starts", 0)}
                               if hasattr(self.driver, "starts") else None),
            "last_error": self.last_error,
        }

    # -- board ownership ----------------------------------------------------------

    @_serialised
    def connect(self) -> Dict:
        with self._lock:
            self._require(S.OFFLINE)
            if self.board_owner_check is not None:
                owner = self.board_owner_check()
                if owner:
                    raise AgentError(409, "%s is running; close it before connecting the agent" % owner)
        self._dll(self.driver.initialise)
        self._set_state(S.IDLE)
        self.inputs = self._dll(self.driver.read_inputs)
        try:
            self.outputs = self.worker.run(self.driver.read_outputs, timeout=self.call_timeout)
        except Exception:  # noqa: BLE001 - optional (older DLLs)
            self.outputs = None
        # Through _dll: if reading it ends the driver process, that is a fault like any other.
        self.board = self._dll(self.driver.board_info)
        if self.board:
            log.info("board: %s", self.board)
        self._emit({"type": "state", **self.status()})
        return self.status()

    def refresh_board(self) -> Dict:
        """Read board and laser status now (Idle or Loaded)."""
        with self._op():
            with self._lock:
                self._require(S.IDLE, S.LOADED)
            self.board = self._dll(self.driver.board_info)
        self._emit({"type": "state", **self.status()})
        return self.status()

    @_serialised
    def fonts(self) -> List[Dict]:
        """Fonts SIC Laser PC's DLL knows (Idle or Loaded)."""
        with self._lock:
            self._require(S.IDLE, S.LOADED)

        def work():
            try:
                return self.driver.fonts()
            except DriverError as e:
                if e.code in (-2, -3):  # this DLL or driver cannot: no fault, the board is fine
                    return e
                raise

        out = self._dll(work)
        if isinstance(out, DriverError):
            raise AgentError(501, str(out))
        return out

    @_serialised
    def disconnect(self) -> Dict:
        with self._lock:
            if self.state == S.MARKING:
                raise AgentError(409, "cannot release the board while marking")
            if self.state == S.OFFLINE:
                return self.status()
        if self.state == S.PREVIEW:
            self._end_preview()
        elif self.state == S.ERROR:
            self._preview_stop.set()  # a red light still running after a fault
        try:
            self.worker.run(self.driver.close, timeout=self.call_timeout)
        except Exception as e:  # noqa: BLE001 - releasing must not fail halfway
            log.warning("close failed: %s", e)
        with self._lock:
            self.job = None
            self.inputs = None
            self.board = None
        self._set_state(S.OFFLINE)
        return self.status()

    @_serialised
    def reset(self) -> Dict:
        with self._lock:
            self._require(S.ERROR)
        self._preview_stop.set()  # a red light still running after a fault would hold the worker
        try:
            self.worker.run(self.driver.close, timeout=self.call_timeout)
        except Exception as e:  # noqa: BLE001
            log.warning("close during reset failed: %s", e)
        with self._lock:
            self.job = None
            self.inputs = None
            self.board = None
        self._set_state(S.OFFLINE)
        return self.status()

    # -- outputs: motorized door, finding an output on site -------------------------

    @_serialised
    def _pulse(self, bit: int, ms: int, what: str) -> Dict:
        """Switch output BIT on, and off again after MS (0 = leave it on). Other outputs keep their state."""
        if not 0 <= int(bit) <= 15:
            raise AgentError(422, "output bit must be 0..15")
        with self._lock:
            self._require(S.IDLE, S.LOADED, S.PREVIEW)
            resume_preview = self.state == S.PREVIEW
        if resume_preview:
            # The red-light loop holds the one worker thread until it is stopped: queued behind
            # it the pulse would time out and fault the agent. Pause it, pulse, then go on.
            self.preview_stop()
            if self.state != S.LOADED:
                raise AgentError(409, "state changed to %s" % self.state)
        try:
            self._pulse_now(bit, ms, what)
        finally:
            if resume_preview and self.state == S.LOADED:
                self.preview_start()
        return self.status()

    def _pulse_now(self, bit: int, ms: int, what: str) -> Dict:
        mask = 1 << int(bit)

        def work():
            try:
                before = self.driver.read_outputs()
                self.driver.write_outputs(before | mask)
                if ms > 0:
                    time.sleep(ms / 1000.0)
                    self.driver.write_outputs(self.driver.read_outputs() & ~mask)
                return self.driver.read_outputs()
            except DriverError as e:
                if e.code in (-2, -3):  # not supported: no fault, the board is fine
                    return e
                raise

        out = self._dll(work)
        if isinstance(out, DriverError):
            raise AgentError(501, str(out))
        log.info("%s: output %d on%s", what, bit, " for %d ms" % ms if ms > 0 else " (left on)")
        self.outputs = out
        self._emit({"type": "state", **self.status()})
        return self.status()

    def close_door(self) -> Dict:
        if self.door_close_output_bit is None:
            raise AgentError(409, "no door output set (laser.door_close_output_bit)")
        return self._pulse(self.door_close_output_bit, int(self.door_close_pulse_ms), "close door")

    def pulse_output(self, bit: int, ms: int = 500) -> Dict:
        """For finding which output does what, on site."""
        return self._pulse(bit, max(50, min(int(ms), 5000)), "output test")

    # -- templates ----------------------------------------------------------------

    def list_template_files(self) -> List[str]:
        if not os.path.isdir(self.template_dir):
            return []
        return sorted(f for f in os.listdir(self.template_dir) if f.lower().endswith(".ezd"))

    def _keep_loaded_job(self):
        """In Loaded, reading another .ezd replaces the job in the DLL: returns a function that puts
        the job's file and texts back (run in the same worker call), or None in Idle."""
        with self._lock:
            self._require(S.IDLE, S.LOADED)
            job = self.job if self.state == S.LOADED else None
        if job is None:
            return None
        path = self._template_path(job.template)

        def restore():
            self.driver.load_ezd(path)
            for name, value in job.slots[0]["values"].items():
                self.driver.set_text(name, value)
            for no in job.pen_base:  # loading the file again brought its own pen settings back
                if job.pens.get(str(no)):
                    self.driver.set_pen(no, job.pen_params(no))
            for no in job.pens_off:
                self.driver.set_pen_disabled(no, True)
        return restore

    def _read_loaded(self) -> Dict:
        """Text objects and every object's size and pen, of what is loaded (worker thread)."""
        objects = self.driver.text_objects()
        try:
            ents = [asdict(e) for e in self.driver.entities()]
        except DriverError as e:
            if e.code not in (-2, -3):
                raise
            ents = None  # this DLL cannot tell: no layout checks
        return {"objects": [asdict(o) for o in objects], "entities": ents, "pens": self._read_pens(ents)}

    def _read_pens(self, ents: Optional[List[Dict]]) -> Optional[List[Dict]]:
        """Settings of the pens the objects use (they are part of the .ezd). None = not known."""
        used = sorted({e["pen"] for e in ents or [] if e.get("pen") is not None})
        if not used:
            return None
        try:
            return [asdict(self.driver.pen(n)) for n in used]
        except DriverError as e:
            if e.code not in (-2, -3):
                raise
            return None  # this DLL or driver cannot read pens

    @_serialised
    def inspect_template(self, template: str, name_texts: bool = False) -> Dict:
        """Load an .ezd file and list its named text objects. In Idle, or Loaded (the job is put back).

        name_texts: give unnamed text objects names (T1, T2, ...) and save the file, so they can be
        filled. "renamed" lists the names given; "naming" says why none could be given, if so.
        Before the DLL first saves over a file, the file as it was is kept next to it as
        <file>.orig ("original"): the DLL's save may not keep everything SIC Laser PC wrote.
        """
        path = self._template_path(template)
        restore = self._keep_loaded_job()

        def work():
            try:
                self.driver.load_ezd(path)
                renamed, naming, original = [], None, None
                if name_texts:
                    try:
                        renamed = self.driver.name_unnamed_texts("T")
                        if renamed:
                            original = self._keep_original(path)
                            self.driver.save_ezd(path)
                    except DriverError as e:
                        # Naming and saving are file work: an error here says nothing about the board.
                        log.warning("naming unnamed text objects of %s failed: %s", template, e)
                        naming, renamed = str(e), []
                        self.driver.load_ezd(path)  # what the file holds, not half-named objects
                out = self._read_loaded()
                out.update(renamed=renamed, naming=naming, original=original)
                return out
            finally:
                if restore:
                    restore()

        out = self._dll(work)
        return {"template": template, **out}

    @staticmethod
    def _keep_original(path: str) -> str:
        """Copy PATH to PATH.orig unless there is one already (the first original is the one kept).
        Not an .ezd name, so it is never listed or loaded as a template."""
        orig = path + ".orig"
        if not os.path.exists(orig):
            shutil.copy2(path, orig)
        return os.path.basename(orig)

    @_serialised
    def import_file(self, base: str, source: str, out: str, name: str, x: float = 0.0, y: float = 0.0,
                    align: int = 8, ratio: float = 1.0, pen: int = 0, hatch: bool = False) -> Dict:
        """New .ezd OUT = template BASE plus the vector file SOURCE (DXF, ...) as one object NAME.

        All three files are in the template folder. Idle, or Loaded (the job is put back).
        """
        base_path = self._template_path(base)
        src_path = self._template_path(source)
        if not re.fullmatch(r"[A-Za-z0-9_\-]{1,80}\.ezd", out):
            raise AgentError(422, "file name: letters, digits, - and _ only, ending in .ezd")
        out_path = os.path.join(self.template_dir, out)
        if os.path.exists(out_path):
            raise AgentError(409, "%s already exists in the template folder" % out)
        if not re.fullmatch(r"[A-Za-z0-9_\-]{1,60}", name or ""):
            raise AgentError(422, "object name: letters, digits, - and _ only")
        if int(align) not in range(9):
            raise AgentError(422, "align must be 0..8")
        if not 0 < float(ratio) <= 1000:
            raise AgentError(422, "scale must be greater than 0")
        if not 0 <= int(pen) <= 255:
            raise AgentError(422, "pen must be 0..255")
        if not all(math.isfinite(float(v)) for v in (x, y, ratio)):  # NaN passes every "abs(x) > limit" test
            raise AgentError(422, "position and scale must be finite numbers")
        if abs(float(x)) > PLACE_LIMIT_MM or abs(float(y)) > PLACE_LIMIT_MM:
            raise AgentError(422, "position beyond %.0f mm" % PLACE_LIMIT_MM)
        restore = self._keep_loaded_job()

        def work():
            try:
                self.driver.load_ezd(base_path)
                if name in {e.name for e in self.driver.entities()}:
                    return AgentError(409, "the template already has an object named %s" % name)
                # entities() lends unnamed objects a name for a moment: if the DLL did not take the
                # empty name back, that name must not be saved into the new file. Load it fresh.
                self.driver.load_ezd(base_path)
                try:
                    self.driver.add_file(src_path, name, float(x), float(y), int(align), float(ratio), int(pen),
                                         bool(hatch))
                    self.driver.save_ezd(out_path)
                except DriverError as e:
                    if e.code in (-2, -3):  # not supported by this DLL/driver: no fault, the board is fine
                        return AgentError(501, str(e))
                    if e.code in (12, 15, 17):  # cannot read the file, bad pen, cannot save: not the board
                        return AgentError(422, str(e))
                    raise
                self.driver.load_ezd(out_path)
                return self._read_loaded()
            finally:
                if restore:
                    restore()

        def drop_out_file():
            # Not left behind half-made: the portal would get "already exists" for every retry.
            try:
                if os.path.exists(out_path):
                    os.remove(out_path)
            except OSError as e:  # e.g. the DLL still holds it after a hang
                log.warning("could not remove %s after a failed import: %s", out, e)

        try:
            res = self._dll(work)
        except AgentError:
            drop_out_file()
            raise
        if isinstance(res, AgentError):
            drop_out_file()
            raise res
        return {"template": out, **res}

    @_serialised
    def make_test_template(self, template: str) -> Dict:
        """Create a test .ezd in the template folder through the DLL, then list its objects (Idle or Loaded)."""
        if not re.fullmatch(r"[A-Za-z0-9_\-]{1,80}\.ezd", template):
            raise AgentError(422, "file name: letters, digits, - and _ only, ending in .ezd")
        path = os.path.join(self.template_dir, template)
        if os.path.exists(path):
            raise AgentError(409, "%s already exists in the template folder" % template)
        restore = self._keep_loaded_job()
        os.makedirs(self.template_dir, exist_ok=True)

        def work():
            try:
                try:
                    self.driver.make_test_file(path, list(TEST_TEXTS))
                except DriverError as e:
                    if e.code in (-2, -3):  # not supported by this DLL/driver: no fault, the board is fine
                        return e
                    raise
                self.driver.load_ezd(path)
                return self.driver.text_objects()
            finally:
                if restore:
                    restore()

        objects = self._dll(work)
        if isinstance(objects, DriverError):
            raise AgentError(501, str(objects))
        return {"template": template, "objects": [asdict(o) for o in objects]}

    # -- jobs ---------------------------------------------------------------------

    @_serialised
    def load_job(self, job_id: str, template: str, values: Optional[Dict[str, str]] = None,
                 fields: Optional[List[Dict]] = None, slots: Optional[List[Dict]] = None,
                 plate: Optional[Dict] = None, align: Optional[Dict] = None) -> Dict:
        """Load a template and fill it: one plate (values) or several in one run (slots).

        slots: [{"key": "<job id>", "values": {...}, "dx": mm, "dy": mm}, ...]; the layout is
        moved by (dx, dy) for each plate (lmc1_SetRotateMoveParam).
        """
        path = self._template_path(template)
        specs = [FieldSpec.from_dict(f) for f in (fields or [])]
        if slots is None:
            slots = [{"key": job_id, "values": values or {}, "dx": 0.0, "dy": 0.0}]
        slots = [{"key": str(sl.get("key", i)), "values": dict(sl.get("values") or {}),
                  "dx": float(sl.get("dx") or 0), "dy": float(sl.get("dy") or 0)} for i, sl in enumerate(slots)]
        if not slots:
            raise AgentError(422, "no plates to load")
        for sl in slots:
            if not all(math.isfinite(sl[k]) and abs(sl[k]) <= PLACE_LIMIT_MM for k in ("dx", "dy")):
                raise AgentError(422, "plate place beyond %.0f mm" % PLACE_LIMIT_MM)
            if any("\x00" in str(v) for v in sl["values"].values()):
                raise AgentError(422, "a value contains a NUL character")
        single = len(slots) == 1

        def errors_of(results):
            bad = {sl["key"]: r.errors for sl, r in zip(slots, results) if not r.ok}
            if not bad:
                return None
            return bad[slots[0]["key"]] if single else bad

        with self._lock:
            self._require(S.IDLE)
            unacked = self._has_unacked()
            if unacked is not None:
                raise AgentError(409, "result of attempt %s is not yet logged by the back-end" % unacked.attempt_id)
        bad = errors_of([validate_fields(sl["values"], specs) for sl in slots])
        if bad:
            raise AgentError(422, "field validation failed", bad)
        job = LoadedJob(job_id, template, slots, align=self._clean_align(align))

        def work():
            self.driver.load_ezd(path)
            if job.transformed and not getattr(self.driver, "layout_supported", False):
                return "no-layout"
            names = [o.name for o in self.driver.text_objects()]
            try:  # every named object (red light or mark of one), and the pens in use (pens off for a run)
                ents = self.driver.entities()
                job.objects = [e.name for e in ents if e.name]
                pens = [e.pen for e in ents if e.pen is not None]
                job.used_pens = sorted(set(pens)) if pens else None
                for e in ents:
                    if e.pen is not None and e.name:
                        job.pen_objects.setdefault(e.pen, []).append(e.name)
            except DriverError as e:
                if e.code not in (-2, -3):
                    raise
                job.objects, job.used_pens = list(names), None
            bad_ = errors_of([validate_fields(sl["values"], specs, known_objects=names) for sl in slots])
            if bad_:
                return {"errors": bad_}
            # Text the DLL cannot take (e.g. outside its ANSI code page) is refused here, as a
            # field error: set_text would fail with a driver error and fault the board.
            enc = {}
            for sl in slots:
                for name, value in sl["values"].items():
                    why = self.driver.check_text(str(value))
                    if why:
                        enc.setdefault(sl["key"], {}).setdefault(name, []).append(why)
            if enc:
                return {"errors": enc[slots[0]["key"]] if single else enc}
            for name, value in slots[0]["values"].items():
                self.driver.set_text(name, value)
            if not (job.align["cx"] or job.align["cy"]):
                # Rotate about the plate itself, not about the middle of the field.
                try:
                    centre = self.driver.layout_center()
                except DriverError:
                    centre = None
                if centre:
                    job.align["cx"], job.align["cy"] = centre
            return None if job.multi else self.driver.preview_image()

        out = self._dll(work)
        if out == "no-layout":
            raise AgentError(409, "this laser DLL cannot move the layout (no lmc1_SetRotateMoveParam): "
                                  "mark the plates one at a time, without alignment")
        if isinstance(out, dict):
            raise AgentError(422, "field validation failed", out["errors"])
        if job.multi:
            job.preview, job.preview_mime = layout_svg(slots, plate), "image/svg+xml"
        else:
            job.preview, job.preview_mime = out if out else (values_svg(slots[0]["values"]), "image/svg+xml")
        with self._lock:
            self.job = job
            self._preview_entity = None  # an object of the job before
        self._set_state(S.LOADED)
        return self.status()

    @staticmethod
    def _clean_align(align: Optional[Dict]) -> Dict[str, float]:
        a = dict(NO_ALIGN)
        for k, v in (align or {}).items():
            if k in a and v is not None:
                a[k] = float(v)
        if not all(math.isfinite(x) for x in a.values()):  # NaN passes every "abs(x) > limit" test
            raise AgentError(422, "alignment must be a finite number")
        if abs(a["dx"]) > ALIGN_LIMIT_MM or abs(a["dy"]) > ALIGN_LIMIT_MM or abs(a["angle"]) > ALIGN_LIMIT_DEG:
            raise AgentError(422, "alignment beyond %.0f mm / %.0f degrees" % (ALIGN_LIMIT_MM, ALIGN_LIMIT_DEG))
        return a

    def _place(self, job: "LoadedJob", sl: Dict) -> None:
        """Move the layout to this plate's place plus the alignment (one DLL transform)."""
        a = job.align
        self.driver.set_offset(sl["dx"] + a["dx"], sl["dy"] + a["dy"], a["angle"], a["cx"], a["cy"])

    def set_align(self, align: Dict) -> Dict:
        """Change the alignment of the loaded job; with the red light running the outline moves."""
        with self._lock:
            self._require(S.LOADED, S.PREVIEW)
            job = self.job
            new = self._clean_align(dict(job.align, **{k: v for k, v in align.items() if v is not None}))
            if any(new[k] for k in ("dx", "dy", "angle")) and not getattr(self.driver, "layout_supported", False):
                raise AgentError(409, "this laser DLL cannot move the layout (no lmc1_SetRotateMoveParam)")
            job.align.update(new)  # the red-light loop reads it on its next pass
        self._emit({"type": "state", **self.status()})
        return self.status()

    @_serialised
    def set_pens(self, pens: Dict) -> Dict:
        """Change pen settings of the loaded job for this run: PENS gives every change wanted, as
        {"1": {"power": 85}}; settings left out go back to the file's own. In memory only (the
        file is not saved), so the next load has the template's values again.

        Not with the red light on: the red-light loop holds the DLL. A pen switched off in the
        file is refused, because writing it would switch it on.
        """
        if not self.pen_adjust:
            raise AgentError(409, "pen adjustment is switched off on this laser (setting laser.pen_adjust, "
                                  "after the smoke test's pen step)")
        try:
            want = pen_rules.clean_request(pens)
        except ValueError as e:
            raise AgentError(422, str(e))
        with self._lock:
            self._require(S.LOADED)
            job = self.job
            if job is None:
                raise AgentError(409, "no job loaded")
        touched = sorted(set(want) | {int(k) for k in job.pens})

        def work():
            base = dict(job.pen_base)
            try:
                for no in touched:  # every check before the first write
                    if no not in base:
                        p = self.driver.pen(no)
                        if p.disabled and no not in job.pens_off:
                            return 409, "pen %d is switched off in the template: it cannot be adjusted" % no
                        base[no] = dict(p.params)
                changes = {}
                for no in touched:
                    ch = {f: [base[no][f], v] for f, v in want.get(no, {}).items() if v != base[no][f]}
                    self.driver.set_pen(no, dict(base[no], **{f: v[1] for f, v in ch.items()}))
                    if no in job.pens_off:  # writing a pen switches it on again (the DLL does)
                        self.driver.set_pen_disabled(no, True)
                    if ch:
                        changes[str(no)] = ch
            except DriverError as e:
                if e.code in (-2, -3):  # this DLL or driver cannot: no fault, the board is fine
                    return 501, str(e)
                raise
            job.pen_base, job.pens = base, changes
            return None

        refused = self._dll(work)
        if refused:
            raise AgentError(*refused)
        log.info("pens of job %s for this run: %s", job.job_id, job.pens or "as in the template")
        self._emit({"type": "state", **self.status()})
        return self.status()

    @_serialised
    def set_pens_off(self, pens: List[int]) -> Dict:
        """Switch these pens off for the loaded job's run, so their objects are not marked (e.g. a
        logo already on the part); every other pen as in the file. In memory only, like set_pens.

        Only pens the file's objects use and that are on in the file; never all of them.
        """
        if not self.pen_adjust:
            raise AgentError(409, "pen changes are switched off on this laser (setting laser.pen_adjust, "
                                  "after the smoke test's pen step)")
        try:
            want = sorted({int(p) for p in pens or []})
        except (TypeError, ValueError):
            raise AgentError(422, "pens must be a list of pen numbers")
        if any(not 0 <= p <= 255 for p in want):
            raise AgentError(422, "pen must be 0..255")
        with self._lock:
            self._require(S.LOADED)
            job = self.job
            if job is None:
                raise AgentError(409, "no job loaded")
        if want and job.used_pens is None:
            raise AgentError(501, "this laser DLL cannot tell which pens the objects use")
        unused = [p for p in want if p not in (job.used_pens or [])]
        if unused:
            raise AgentError(422, "pen %s is not used by this template" % ", ".join(map(str, unused)))
        if want and set(want) >= set(job.used_pens or []):
            raise AgentError(422, "that switches every pen off: nothing would be marked")

        def work():
            try:
                for no in want:  # every check before the first write
                    if no not in job.pens_off and self.driver.pen(no).disabled:
                        return 409, "pen %d is already switched off in the template" % no
                for no in want:
                    if no not in job.pens_off:
                        self.driver.set_pen_disabled(no, True)
                for no in job.pens_off:
                    if no not in want:
                        self.driver.set_pen_disabled(no, False)
            except DriverError as e:
                if e.code in (-2, -3):  # this DLL or driver cannot: no fault, the board is fine
                    return 501, str(e)
                raise
            job.pens_off = want
            return None

        refused = self._dll(work)
        if refused:
            raise AgentError(*refused)
        log.info("pens off for job %s: %s", job.job_id, want or "none")
        self._emit({"type": "state", **self.status()})
        return self.status()

    @_serialised
    def unload_job(self) -> Dict:
        with self._lock:
            self._require(S.LOADED, S.IDLE)
            self.job = None
        self._set_state(S.IDLE)
        return self.status()

    # -- red light ----------------------------------------------------------------

    def _check_red_light(self, mode: str, entity: Optional[str]) -> None:
        if mode not in RED_LIGHT_MODES:
            raise AgentError(422, "red-light mode must be %s" % " or ".join(RED_LIGHT_MODES))
        if mode not in getattr(self.driver, "red_light_modes", ("frame",)):
            raise AgentError(501, "this laser DLL has no red-light mode %r" % mode)
        if entity:
            if not getattr(self.driver, "entity_supported", False):
                raise AgentError(501, "this laser DLL cannot show a single object (no lmc1_RedLightMarkByEnt)")
            job = self.job
            if job is None or entity not in job.objects:
                raise AgentError(422, "the loaded template has no object named %r" % entity)

    @_serialised
    def preview_start(self, mode: Optional[str] = None, entity: Optional[str] = None) -> Dict:
        """Red light on, or (already on) switch what it shows. mode None keeps the current mode;
        entity "" shows the whole layout, None keeps what is shown."""
        mode = mode or self._preview_mode
        entity = self._preview_entity if entity is None else (entity or None)
        with self._lock:
            self._require(S.LOADED, S.PREVIEW)
            self._check_red_light(mode, entity)
            self._preview_mode, self._preview_entity = mode, entity  # the loop reads them every pass
            if self.state == S.PREVIEW:
                switched = True
            else:
                switched = False
                self._preview_stop.clear()
                self._set_state(S.PREVIEW)  # before the loop starts, so a fault is not overwritten
        if switched:
            self._emit({"type": "state", **self.status()})
            return self.status()

        job = self.job

        def loop():
            moved = False
            try:
                while not self._preview_stop.is_set():
                    # Re-read every pass: the alignment may be nudged while the red light runs.
                    for sl in (job.slots if job is not None and job.transformed else [None]):
                        if self._preview_stop.is_set():
                            break
                        if sl is not None:  # outline each plate's place in turn
                            if job.multi:
                                for name, value in job.texts_of(sl).items():
                                    self.driver.set_text(name, value)
                            self._place(job, sl)
                            moved = True
                        elif moved:  # alignment set back to zero during the preview
                            self.driver.set_offset(0, 0)
                            moved = False
                        self.driver.red_light_once(self._preview_mode, self._preview_entity)
                    try:
                        self.inputs = self.driver.read_inputs()
                    except DriverError:
                        pass
            finally:
                if moved:
                    try:
                        self.driver.set_offset(0, 0)
                    except DriverError:
                        pass

        fut = self.worker.submit(loop)
        self._preview_future = fut

        def done(f: concurrent.futures.Future):
            e = f.exception()
            if isinstance(e, DriverError):
                self._fault(e.call, e.code, str(e))
            elif e is not None:
                self._fault("red_light", -1, repr(e))

        fut.add_done_callback(done)
        return self.status()

    def _end_preview(self) -> None:
        self._preview_stop.set()
        try:
            self.driver.stop_mark()  # aborts the pass that is running
        except DriverError as e:
            # No lmc1_StopMark (2009 SDK) or no answer: the loop still ends after this pass,
            # and the red light must never be impossible to leave.
            log.warning("stop of the red-light pass failed: %s", e)
        fut = self._preview_future
        if fut is not None:
            try:
                fut.result(timeout=self.call_timeout)
            except concurrent.futures.TimeoutError:
                self._fault("red_light", -1, "red-light pass did not stop")
            except Exception:  # noqa: BLE001 - already handled by the done callback
                pass

    def preview_stop(self) -> Dict:
        with self._lock:
            self._require(S.PREVIEW)
        self._end_preview()
        with self._lock:
            # A pass that failed just now has faulted the agent (Error, no job): keep that.
            back = self.state == S.PREVIEW and self.job is not None
        if back:
            self._set_state(S.LOADED)
        return self.status()

    # -- marking ------------------------------------------------------------------

    def _check_laser_ready(self) -> None:
        if not self.require_laser_ready:
            return
        self.board = self._dll(self.driver.board_info)
        if (self.board or {}).get("laser_ready") is False:
            raise AgentError(409, "the laser source is not ready (lmc1_IsLaserReady)")

    @_serialised
    def mark(self, attempt_id: str, entity: Optional[str] = None) -> Dict:
        """Mark the loaded job; with ENTITY only that named object (lmc1_MarkEntity), and the job then
        stays loaded, since the rest of the layout is not marked yet."""
        entity = entity or None
        with self._lock:
            self._require(S.LOADED)
            if attempt_id in self.attempts:
                raise AgentError(409, "attempt id %s already used" % attempt_id)
            job = self.job
            if job is None:
                raise AgentError(409, "no job loaded")
            if entity:
                if not getattr(self.driver, "entity_supported", False):
                    raise AgentError(501, "this laser DLL cannot mark a single object (no lmc1_MarkEntity)")
                if len(job.slots) > 1:
                    raise AgentError(409, "a single object can only be marked when one plate is loaded")
                if entity not in job.objects:
                    raise AgentError(422, "the loaded template has no object named %r" % entity)
            # The job stays loaded after a single object: the result before must be logged first.
            unacked = self._has_unacked()
            if unacked is not None:
                raise AgentError(409, "result of attempt %s is not yet logged by the back-end" % unacked.attempt_id)
        if self.door_input_bit is not None:
            self.inputs = self._dll(self.driver.read_inputs)
            if self.door_open():
                # Convenience check on top of the hardware interlock (section 8).
                raise AgentError(409, "door is open")
        self._check_laser_ready()
        attempt = Attempt(attempt_id, job.job_id, job.template, dict(job.values), time.time())
        attempt.align = dict(job.align)
        attempt.pens = {k: dict(v) for k, v in job.pens.items()}
        attempt.pens_off = list(job.pens_off)
        attempt.entity = entity
        attempt.slots = [{"slot": i, "key": sl["key"], "values": dict(sl["values"]), "dx": sl["dx"], "dy": sl["dy"],
                          "result": None, "error_code": None, "error_message": None,
                          "started_at": None, "finished_at": None} for i, sl in enumerate(job.slots)]
        with self._lock:
            if self.state != S.LOADED or self.job is not job:
                raise AgentError(409, "state changed to %s" % self.state)
            self.attempts[attempt_id] = attempt
            self._current_attempt = attempt
            self._stop_requested = False
            self._trim_attempts()
            # Claimed under the same lock as the check: a second Mark can never also pass it.
            self.state = S.MARKING
        log.info("state %s -> %s", S.LOADED, S.MARKING)
        self._emit({"type": "state", **self.status()})

        def work():
            fault = None
            try:
                for rec, sl in zip(attempt.slots, job.slots):
                    if self._stop_requested or fault is not None:
                        rec["result"] = "not_fired"  # Stop or a fault ended the run before this plate
                        continue
                    rec["started_at"] = time.time()
                    try:
                        if job.multi:
                            for name, value in job.texts_of(sl).items():
                                self.driver.set_text(name, value)
                        if job.transformed:
                            self._place(job, sl)
                        if entity:
                            self.driver.mark_entity(entity)
                        else:
                            self.driver.mark()
                        rec["result"] = S.RESULT_STOPPED if self._stop_requested else S.RESULT_MARKED
                    except DriverError as e:
                        fault = (e.call, e.code, str(e))
                    except Exception as e:  # noqa: BLE001
                        fault = ("mark", -1, repr(e))
                    if fault is not None and rec["result"] is None:
                        rec["result"] = S.RESULT_FAILED
                        rec["error_code"], rec["error_message"] = fault[1], fault[2]
                    rec["finished_at"] = time.time()
                if job.transformed and fault is None:
                    try:
                        self.driver.set_offset(0, 0)
                    except DriverError as e:
                        fault = (e.call, e.code, str(e))
            finally:
                if not self._close(attempt):
                    return  # the watchdog has ended it already (the DLL returned much too late)
                results = [r["result"] for r in attempt.slots]
                if fault is not None:
                    attempt.result = S.RESULT_FAILED
                    attempt.error_call, attempt.error_code, attempt.error_message = fault
                elif all(r == S.RESULT_MARKED for r in results):
                    attempt.result = S.RESULT_MARKED
                else:
                    attempt.result = S.RESULT_STOPPED
                attempt.finished_at = time.time()
                try:
                    if fault is not None:
                        self._fault(*fault)
                    elif entity:  # the rest of the layout is not marked: the job stays loaded
                        self._set_state(S.LOADED if self.job is job else S.IDLE)
                    else:
                        with self._lock:
                            self.job = None
                        self._set_state(S.IDLE)
                finally:
                    # Always: the back-end waits for this result before the next job.
                    attempt.done.set()
                    self._emit({"type": "attempt", **attempt.to_dict()})

        self.worker.submit(work)
        if self.mark_timeout:
            threading.Thread(target=self._mark_watchdog, args=(attempt, self.mark_timeout * len(job.slots) + 5),
                             name="mark-watchdog", daemon=True).start()
        return {"attempt_id": attempt_id, **self.status()}

    def _close(self, attempt: Attempt) -> bool:
        """Claim the right to finish ATTEMPT (the mark itself or the watchdog, whichever is first)."""
        with self._lock:
            if attempt.closed:
                return False
            attempt.closed = True
            return True

    def _mark_watchdog(self, attempt: Attempt, limit: float) -> None:
        """Without the driver process (isolate_driver false) nothing else ends a mark that never
        returns: then the agent would show Marking for ever. Stop it, and fault after LIMIT s."""
        if attempt.done.wait(limit) or not self._close(attempt):
            return
        try:
            self.driver.stop_mark()
        except Exception as e:  # noqa: BLE001
            log.warning("stop after the mark time limit failed: %s", e)
        msg = "the mark did not end within %.0f s; restart the program" % limit
        for rec in attempt.slots:
            if rec["result"] is None:
                rec["result"] = S.RESULT_FAILED if rec["started_at"] else "not_fired"
                rec["error_code"], rec["error_message"] = -1, msg
        attempt.result = S.RESULT_FAILED
        attempt.error_call, attempt.error_code, attempt.error_message = "mark", -1, msg
        attempt.finished_at = time.time()
        try:
            self._fault("mark", -1, msg)
        finally:
            attempt.done.set()
            self._emit({"type": "attempt", **attempt.to_dict()})

    def stop(self) -> Dict:
        """Abort marking or red light at once. Always accepted."""
        state = self.state
        if state == S.MARKING:
            self._stop_requested = True
            attempt = self._current_attempt
            # Second thread, by design. Repeat while the attempt runs, so a stop sent in
            # the instant before lmc1_Mark starts is not lost.
            deadline = time.time() + 3.0
            while True:
                try:
                    self.driver.stop_mark()
                except DriverError as e:
                    if e.code in (HUNG, DIED):
                        # The driver process did not answer Stop and was killed: the laser is
                        # stopped with it, and the attempt ends as failed (driver died).
                        log.error("stop: %s", e)
                        break
                    self._stop_requested = False  # the mark runs on: it must not be logged as stopped
                    raise AgentError(501, "this laser DLL cannot stop a mark: use the emergency stop", str(e))
                if attempt is None or attempt.done.wait(0.1) or time.time() > deadline:
                    break
        elif state == S.PREVIEW:
            self.preview_stop()
        return self.status()

    # -- test burns (setting up the laser) ---------------------------------------------

    def _burn_call(self, kind: str, p: Dict) -> Callable:
        """The driver call for a test burn of KIND with parameters P, after checking them."""
        def num(key, default=None):
            v = p.get(key, default)
            try:
                v = float(v)
            except (TypeError, ValueError):
                raise AgentError(422, "%s must be a number" % key)
            if not math.isfinite(v):
                raise AgentError(422, "%s must be a finite number" % key)
            return v

        field = float((self.board or {}).get("field_mm") or BURN_FIELD_FALLBACK_MM)
        half = field / 2.0

        def inside(*coords):
            if any(abs(c) > half + 1e-9 for c in coords):
                raise AgentError(422, "outside the lens field (+-%.1f mm)" % half)

        def pen():
            no = num("pen", 0)
            if no != int(no) or not 0 <= no <= 255:
                raise AgentError(422, "pen must be 0..255")
            return int(no)

        if kind == "line":
            x1, y1, x2, y2 = num("x1"), num("y1"), num("x2"), num("y2")
            inside(x1, y1, x2, y2)
            if (x1, y1) == (x2, y2):
                raise AgentError(422, "the line has no length")
            no = pen()
            return lambda: self.driver.mark_line(x1, y1, x2, y2, no)
        if kind == "point":
            x, y, ms = num("x", 0), num("y", 0), num("ms", 20)
            inside(x, y)
            if not 0 < ms <= BURN_POINT_MAX_MS:
                raise AgentError(422, "point time must be more than 0 and at most %.0f ms" % BURN_POINT_MAX_MS)
            no = pen()
            return lambda: self.driver.mark_point(x, y, ms, no)
        if kind == "crosses":
            n, pitch, arm = num("n", 3), num("pitch", 20), num("half", 2)
            cx, cy = num("cx", 0), num("cy", 0)
            if n != int(n) or not 1 <= n <= BURN_CROSS_MAX:
                raise AgentError(422, "crosses per row must be 1..%d" % BURN_CROSS_MAX)
            if not 0.2 <= arm <= 20:
                raise AgentError(422, "arm length must be 0.2..20 mm")
            if pitch <= 0 and n > 1:
                raise AgentError(422, "the distance between crosses must be more than 0")
            offs = [(i - (int(n) - 1) / 2.0) * pitch for i in range(int(n))]
            pts = [(cx + dx, cy + dy) for dy in offs for dx in offs]
            inside(*[c + s for pt in pts for c in pt for s in (-arm, arm)])
            return lambda: self.driver.mark_crosses(pts, arm)
        if kind == "check_lines":
            return self.driver.mark_check_lines
        raise AgentError(422, "test burn must be %s" % ", ".join(BURN_KINDS))

    @_serialised
    def test_burn(self, kind: str, params: Optional[Dict] = None) -> Dict:
        """Fire a test pattern that needs no template: a line or point with a pen of what is loaded,
        crosses to measure the field, or the DLL's check pattern. Idle or Loaded (the job stays);
        Stop ends it like a mark. Not logged as a mark: no part is marked."""
        with self._lock:
            self._require(S.IDLE, S.LOADED)
            before = self.state
        fn = self._burn_call(kind, dict(params or {}))
        if self.door_input_bit is not None:
            self.inputs = self._dll(self.driver.read_inputs)
            if self.door_open():
                raise AgentError(409, "door is open")
        self._check_laser_ready()
        with self._lock:
            if self.state != before:
                raise AgentError(409, "state changed to %s" % self.state)
            self._current_attempt = None
            self._stop_requested = False
            self.state = S.MARKING
        log.info("state %s -> %s (test burn %s %s)", before, S.MARKING, kind, params or "")
        self._emit({"type": "state", **self.status()})

        def work():
            try:
                fn()
            except DriverError as e:
                if e.code in (-2, -3):  # this DLL or driver cannot: no fault, the board is fine
                    return e
                raise
            return None

        try:
            out = self.worker.run(work, timeout=max(self.call_timeout, BURN_TIMEOUT))
        except DriverError as e:
            self._fault(e.call, e.code, str(e))
            raise AgentError(502, "laser driver error", self.last_error)
        except concurrent.futures.TimeoutError:
            self._fault("test_burn", -1, "test burn did not end within %.0f s" % max(self.call_timeout, BURN_TIMEOUT))
            raise AgentError(504, "laser driver not responding", self.last_error)
        except Exception as e:  # noqa: BLE001
            self._fault("test_burn", -1, repr(e))
            raise AgentError(502, "laser driver error", self.last_error)
        stopped = self._stop_requested
        with self._lock:
            back = S.LOADED if before == S.LOADED and self.job is not None else S.IDLE
        self._set_state(back)
        if isinstance(out, DriverError):
            raise AgentError(501, str(out))
        return {"kind": kind, "result": S.RESULT_STOPPED if stopped else "done", **self.status()}

    def _trim_attempts(self) -> None:
        if len(self.attempts) <= self.keep_attempts:
            return
        for key in list(self.attempts)[: len(self.attempts) - self.keep_attempts]:
            a = self.attempts[key]
            if a.done.is_set() and a.acked:
                del self.attempts[key]

    def get_attempt(self, attempt_id: str, wait: float = 0.0) -> Dict:
        attempt = self.attempts.get(attempt_id)
        if attempt is None:
            raise AgentError(404, "unknown attempt %s" % attempt_id)
        if wait > 0:
            attempt.done.wait(min(wait, 60.0))
        return attempt.to_dict()

    def ack_attempt(self, attempt_id: str) -> Dict:
        attempt = self.attempts.get(attempt_id)
        if attempt is None:
            raise AgentError(404, "unknown attempt %s" % attempt_id)
        if not attempt.done.is_set():
            raise AgentError(409, "attempt %s is still running" % attempt_id)
        attempt.acked = True
        self._emit({"type": "state", **self.status()})
        return attempt.to_dict()

    def preview(self):
        job = self.job
        if job is None or job.preview is None:
            raise AgentError(404, "no preview")
        return job.preview, job.preview_mime

    def shutdown(self) -> None:
        self._poll_stop.set()
        try:
            if self.state == S.MARKING:
                self.stop()
            self.disconnect()
        except Exception as e:  # noqa: BLE001 - the worker must be ended whatever happened
            log.warning("shutdown: %s", e)
        self.worker.shutdown()
