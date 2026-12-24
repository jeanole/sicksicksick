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
from typing import Callable, Dict, List, Optional, Tuple

from ..common import ezd_edit
from ..common import io_signals as io
from ..common import pens as pen_rules
from ..common import states as S
from ..common.preview import layout_svg, values_svg
from ..common.target import burn_target, reach
from ..common.validation import FieldSpec, validate_fields
from .driver_host import DIED, HUNG, LOAD_FAILED, NOT_RUNNING
from .drivers.base import RED_LIGHT_MODES, TEST_TEXTS, Driver, DriverError, LaidText

log = logging.getLogger("laserportal.agent")

NO_ALIGN = {"dx": 0.0, "dy": 0.0, "angle": 0.0, "cx": 0.0, "cy": 0.0}
ALIGN_LIMIT_MM = 100.0  # sanity limits for the alignment nudges (a layout may be drawn far from the file's middle)
ALIGN_LIMIT_DEG = 180.0  # any way round: a part with a handle may lie as it likes
PLACE_LIMIT_MM = 1000.0  # a plate's place in a run: far beyond any lens field, but finite

# Test burns (Station screen, admins): what may be fired without a template.
BURN_KINDS = ("line", "point", "crosses", "check_lines", "target")
BOX_TOL_MM = 0.05  # the red light's box must lie this close to where it was asked for
BURN_FIELD_FALLBACK_MM = 200.0  # half of it is the reach of a test burn when the board's field is unknown
BURN_POINT_MAX_MS = 1000.0
BURN_CROSS_MAX = 5              # crosses per row and column
BURN_TIMEOUT = 120.0            # longest test burn (the check pattern covers the whole field)
BOARD_POLL_SECONDS = 10.0       # how often the laser-ready flag is read while Idle or Loaded
FAST_POLL_SECONDS = 0.05        # input poll while buttons are being assigned at the station
STOP_CONFIRM_SECONDS = 0.005    # a mark's Stop button seen pressed once is read again after this, not a poll later
BUTTON_POLL_SECONDS = 0.05      # input poll with a start or stop button assigned: a 0.1 s tap is read twice
# A door the input watch saw shut this short a time before lmc1_Mark returned, and open right after,
# was opened after the mark (the machine opens it when a mark ends), not while the laser ran.
DOOR_AFTER_MARK_SECONDS = 0.5
START_DOOR_SECONDS = 3.0        # a Mark this soon after a START press waits for the button box to close the door
CYCLE_HOLD_SECONDS = 20.0       # "cycle in progress" held for the camera's crosses ends by itself after this long
DOOR_LEAVE_SECONDS = 1.5        # ... and this long for the door to leave its open end switch
WATCH_MAX_SECONDS = 600.0       # longest fast-poll window one request may ask for
# Error code of a mark the DLL ended normally but that was cut off: door open or laser source off.
INTERRUPTED = -20

# A DLL call that takes longer than this is treated as a hang (risk table, section 11).
DEFAULT_CALL_TIMEOUT = 30.0
# A template job (read, import, edit, load) is several DLL calls in a row: it may take this many
# call timeouts in all before it counts as a hang.
FILE_JOB_CALLS = 4
LAID_TOL_MM = 0.3        # a shipped layout's texts must be this near to their places in the saved file
# Stop that the DLL answers although the mark does not end (lmc1_Mark waiting inside the
# template's IO Input object): after this long the mark is given up and the driver process ended.
STOP_ESCALATE_SECONDS = 10.0


def box_dxf(box: List[float]) -> str:
    """A DXF (R12) with one closed rectangle [x0, y0, x1, y1] mm, for the red light of a box."""
    x0, y0, x1, y1 = box
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    out = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "4", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
        out += ["0", "LINE", "8", "0", "10", "%.4f" % ax, "20", "%.4f" % ay, "30", "0.0",
                "11", "%.4f" % bx, "21", "%.4f" % by, "31", "0.0"]
    out += ["0", "ENDSEC", "0", "EOF"]
    return "\n".join(out) + "\n"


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
    # Text objects filled for this run -> their real size with the first plate's values, in mm of the
    # file ([x0, y0, x1, y1]): the file's own texts are longer or shorter than what is marked.
    boxes: Dict[str, List[float]] = field(default_factory=dict)
    loaded_at: float = field(default_factory=time.time)
    used_pens: Optional[List[int]] = None
    pen_objects: Dict[int, List[str]] = field(default_factory=dict)  # pen -> named objects using it
    # Fields of fixed width: name -> width mm; their box as loaded (with the file's text), and the
    # squeeze applied to each now (factor, x it was scaled about, y), to undo before the next text.
    fit: Dict[str, float] = field(default_factory=dict)
    designed: Dict[str, List[float]] = field(default_factory=dict)
    squeezed: Dict[str, tuple] = field(default_factory=dict)
    # Whether the DLL keeps an object's scale when its text changes (found out at the first squeeze).
    scale_kept: Optional[bool] = None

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
        io_signals: Optional[Dict] = None,
        inputs_while_marking: bool = False,
        door_opens_after_mark: bool = False,
        start_ack_after_fault: bool = True,
        cycle_output_bit: Optional[int] = None,
        cycle_output_level: int = 1,
        mark_input_condition: Optional[str] = None,
        mark_input_wait: float = 5.0,
        test_mode: bool = False,
    ):
        self.driver = driver
        # The DLL runs in the SDK's test mode without a board (laser.test_mode): templates can be
        # checked, but marks and test burns are refused, so no part is ever logged as marked.
        self.test_mode = bool(test_mode)
        self.template_dir = os.path.abspath(template_dir)
        self.door_input_bit = door_input_bit
        self.door_open_level = door_open_level
        self.start_input_bit = start_input_bit
        self.start_active_level = start_active_level
        self.door_close_output_bit = door_close_output_bit
        self.door_close_pulse_ms = door_close_pulse_ms
        self.outputs: Optional[int] = None
        self.board_owner_check = board_owner_check
        self.defensive = False  # set by the agent's start ('run --defensive')
        self._connected_once = False
        # The other program found holding the board at the last connect attempt (None: none found
        # or not checked): the screens say then that SIC Laser PC has the laser, not "a fault".
        self.board_owner: Optional[Dict] = None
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
        # The red light's pass being drawn now and the last whole one ({"pass", "align", "mode",
        # "entity"}; None before the first since the red light went on): the camera takes its
        # pictures once a pass at the alignment it set has begun, rather than after a fixed time.
        self._preview_drawing: Optional[Dict] = None
        # The red light of a box of the field (preview_box), not of a job: [x0, y0, x1, y1] mm, None otherwise.
        self._preview_box: Optional[List[float]] = None
        self._box_restore: Optional[Callable] = None   # puts the loaded job back into the DLL afterwards
        self._preview_shown: Optional[Dict] = None
        self._preview_pass_s: Optional[float] = None   # how long the last whole pass took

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
        self._inputs: Optional[int] = None
        # Named inputs (laser.io_signals, common/io_signals.py). Assigned at the station; replace the
        # older single settings door_input_bit / start_input_bit where they name the same thing.
        self.io_signals: Dict[str, Dict] = io.normalize(io_signals)
        self._door_between_since: Optional[float] = None  # both door end switches released since
        self._fast_until = 0.0  # monotonic time until which inputs are polled fast (assigning)
        self._pressed_reads: Dict[str, int] = {}  # consecutive reads with start / stop pressed
        # Buttons seen released since connecting: only then does a press count, so a button held
        # (or a wrong level assigned) when the agent connects fires nothing.
        self._released_seen: set = set()
        self._button_seq = 0
        # Read the inputs from a second thread while a mark or test burn runs (driver.read_inputs_live):
        # the Stop button then stops the laser and a door seen open ends the mark as failed. Off until
        # tried on the machine (laser.inputs_while_marking).
        self.inputs_while_marking = inputs_while_marking
        # The machine opens the door by itself when a mark ends (an output object at the end of the
        # .ezd, or the door controller): a door open right after lmc1_Mark returns is then no sign
        # that the laser was cut off (laser.door_opens_after_mark). The watch during the mark
        # (inputs_while_marking) still counts a door opened while it ran.
        self.door_opens_after_mark = bool(door_opens_after_mark)
        self._live_closed_at: Optional[float] = None  # monotonic time the watch last saw the door shut
        self._live_door_open = False  # the door was seen open while the current mark ran
        # The button box flashes its mode lamp on a fault and START then acknowledges it (manual
        # p. 15). After a fault the agent saw, the next START press is therefore taken as that
        # acknowledgement and marks nothing (laser.start_ack_after_fault).
        self.start_ack_after_fault = start_ack_after_fault
        self._ack_pending: Optional[str] = None   # why the next START press is an acknowledgement
        self._ack_since: Optional[float] = None
        self._fault_signs: set = set()            # fault warnings (door stuck, safety) showing now
        self._last_start_press: Optional[float] = None  # monotonic time of the last START press
        # Output that tells the button box "cycle in progress" (manual p. 42, J14 pins 18/19): on
        # while a mark runs, off at its end, so that the box can re-open the door in auto mode.
        # None = not wired (laser.cycle_output_bit).
        self.cycle_output_bit = cycle_output_bit
        self.cycle_output_level = cycle_output_level
        self._cycle_hold: Optional[threading.Timer] = None   # runs while cycle_hold keeps that output on
        self._door_not_reopened = False  # auto door still closed long after a mark
        # The inputs the template waits for before it marks (laser.mark_input_condition): SIC Laser PC's
        # .ezd files hold an "IO Input" object, and lmc1_Mark runs it too, so with the inputs not
        # matching it the DLL waits inside lmc1_Mark and does not return (seen on site, 8 Dec 2026).
        # (mask, value) or None; a mark waits up to mark_input_wait seconds for it, then is refused.
        self.mark_input_condition = io.parse_condition(mark_input_condition)
        self.mark_input_wait = mark_input_wait
        self._cycle_unsupported_logged = False
        self.attempts: Dict[str, Attempt] = {}
        self._current_attempt: Optional[Attempt] = None
        # Set while a test burn runs (it has no attempt): Stop repeats until it is set, as for a mark.
        self._burn_done: Optional[threading.Event] = None
        self._stop_requested = False
        # Counts every Stop (portal or button), in any state. A Mark notes it when it is asked for
        # and is cancelled if it has changed before the laser fires: while the Mark waits for the
        # door or the inputs the state is still Loaded, and Stop would otherwise find nothing to stop.
        self._stop_seq = 0
        # Stop was pressed during this run: no further plate starts, even when the DLL cannot stop the
        # plate that runs (then _stop_requested is taken back, because that plate is marked to its end).
        self._no_more_plates = False
        self._stop_escalating = False  # a thread is giving up a mark that Stop did not end
        self._mark_seq: Optional[int] = None  # the count a Mark in preparation started with
        self._preview_stop = threading.Event()
        self._preview_fault_lock = threading.Lock()  # see _preview_ended
        self._preview_future: Optional[concurrent.futures.Future] = None
        self._subscribers: List["queue.Queue"] = []

        self._poll_stop = threading.Event()
        self._base_poll_seconds = input_poll_seconds
        self._log_input_setup()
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

    def _dll(self, fn: Callable, calls: int = 1, any_oserror: bool = False):
        """Run fn on the worker. A DriverError or a hang puts the agent in Error.

        CALLS: fn is a job of several DLL calls (reading or writing a template): it gets that many
        call timeouts. Each single call is still held to one call timeout by the driver process;
        a healthy but slow read of a large template must not fault the laser.

        Without the driver process (isolate_driver false) a crash inside the DLL comes as
        OSError("exception: access violation ..."): a fault too, the DLL cannot be trusted after
        it. ANY_OSERROR: every OSError of fn is the DLL's (lmc1_Initial: the DLL cannot be loaded);
        otherwise an OSError of fn's own file work is not taken for a laser fault."""
        timeout = self.call_timeout * max(1, int(calls)) if self.call_timeout else self.call_timeout
        try:
            return self.worker.run(fn, timeout=timeout)
        except DriverError as e:
            self._fault(e.call, e.code, str(e))
            raise AgentError(502, "laser driver error", self.last_error)
        except concurrent.futures.TimeoutError:
            self._fault("worker", -1, "DLL call did not return within %.0f s" % timeout)
            raise AgentError(504, "laser driver not responding", self.last_error)
        except OSError as e:
            if not (any_oserror or str(e).startswith("exception:")):
                raise
            self._fault("dll", -1, "the laser DLL failed: %s" % e)
            raise AgentError(502, "laser driver error", self.last_error)

    def _fault(self, call: str, code: int, message: str) -> None:
        self.last_error = {"call": call, "code": code, "message": message, "at": time.time()}
        self._end_cycle_hold("fault")
        log.error("fault in %s: code %s, %s", call, code, message)
        with self._lock:
            self.job = None
            was_preview = self.state == S.PREVIEW
            self._preview_box = self._box_restore = None
        # A running red light must end with the fault: its loop would hold the worker (and the
        # board) and every later call, Reset included, would time out behind it.
        self._preview_stop.set()
        if was_preview:
            try:
                self.driver.stop_mark()
            except Exception as e:  # noqa: BLE001 - best effort
                log.warning("stop of the red light after a fault failed: %s", e)
        self._set_state(S.ERROR)

    # -- inputs: named signals, door, start and stop buttons -------------------------

    @property
    def _poll_seconds(self) -> float:
        """Seconds between input polls: fast while assigning, quicker with a start/stop button (a
        short press must not fall between two polls), else the configured interval (0 = no polling)."""
        base = self._base_poll_seconds
        if base <= 0:
            return 0.0
        if time.monotonic() < self._fast_until:
            return min(base, FAST_POLL_SECONDS)
        if self._sig("start") is not None or self._sig("stop") is not None or self.start_input_bit is not None:
            return min(base, BUTTON_POLL_SECONDS)
        return base

    @property
    def inputs(self) -> Optional[int]:
        return self._inputs

    @inputs.setter
    def inputs(self, value: Optional[int]) -> None:
        """Every read of the input port lands here: keeps the door timing and reacts to the Stop
        button (a press ends the red light; during a mark the port is not read, see stop_button)."""
        old, self._inputs = self._inputs, value
        self._track_door(value)
        if value is None:  # disconnected: the next reading starts afresh
            self._pressed_reads.clear()
            self._released_seen.clear()
            self._fault_signs.clear()
            return
        state = self.state
        self._track_fault_signs()
        if self._door_not_reopened and self.door_state() != "closed":
            self._door_not_reopened = False
            log.info("door left its closed position: the warning 'not re-opened after the mark' is over")
        pressed = []
        # Start and Stop count after two equal reads in a row (debounce: one glitch must not fire
        # a mark or end the red light). 0 = released, 1 = seen once, 2+ = pressed.
        for role in ("start", "stop"):
            act = io.active(self._sig(role), value)
            n = self._pressed_reads.get(role, 0)
            self._pressed_reads[role] = min(n + 1, 3) if act else 0
            if not act:
                self._released_seen.add(role)
            elif n == 1:
                if role in self._released_seen:
                    pressed.append(role)
                else:
                    log.info("%s button: active since connecting, not counted as a press (held, or the "
                             "wrong level assigned?)", role)
        # The older single start input (laser.start_input_bit): a press is its change to active.
        if self._sig("start") is None and self.start_input_bit is not None and old is not None:
            bit, level = self.start_input_bit, self.start_active_level
            if ((old >> bit) & 1) != level and ((value >> bit) & 1) == level:
                pressed.append("start")
        if value != old:
            self._log_input_change(old, value, state)
        if value != old or pressed:
            self._emit({"type": "state", **self.status()})
        if "stop" in pressed:
            self._button("stop", state)
            self._stop_button(state)
        if "start" in pressed:
            self._last_start_press = time.monotonic()
            if "stop" in pressed:
                log.info("start button: ignored, the stop button was pressed in the same reading")
            elif self._ack_pending is not None:
                # The box takes this press as the acknowledgement of its fault: it must not mark.
                reason, since = self._ack_pending, self._ack_since
                self._ack_pending = self._ack_since = None
                log.info("start button: taken as the acknowledgement of a fault on the button box, NOT as a start "
                         "(fault seen %.1f s ago: %s; state %s). The next press starts a mark. "
                         "(laser.start_ack_after_fault false = every press is a start.)",
                         time.monotonic() - since if since is not None else -1.0, reason, state)
                self._button("start", state, ack=reason)
            elif state in (S.IDLE, S.LOADED, S.PREVIEW):
                self._button("start", state)
            else:  # while the laser fires a press starts nothing and is not passed on
                log.info("start button: ignored in state %s (only acted on in Idle, Loaded or Preview)", state)

    # -- what the agent makes of the inputs, in the log --------------------------------

    def _log_input_setup(self) -> None:
        """Which input is which, once at the start and after every new assignment: every later log
        line is to be read against it."""
        parts = ["%s = input %s, active when %d" % (role, "not on the board" if s.get("bit") is None else s["bit"],
                                                    s["level"]) for role, s in self.io_signals.items()]
        if self.door_input_bit is not None:
            parts.append("door (single input) = input %d, open when %d" % (self.door_input_bit, self.door_open_level))
        if self.start_input_bit is not None:
            parts.append("start (single input) = input %d, pressed when %d%s"
                         % (self.start_input_bit, self.start_active_level,
                            " - not used, a start signal is assigned" if self._sig("start") is not None else ""))
        poll = self._poll_seconds
        log.info("inputs: %s; sampled every %s while Idle or Loaded and after each red-light pass; while "
                 "marking: %s; laser source checked after a mark: %s", "; ".join(parts) or "none assigned",
                 "%.0f ms" % (poll * 1000) if poll > 0 else "never (polling off)",
                 "every %.0f ms from a second thread" % (BUTTON_POLL_SECONDS * 1000) if self.inputs_while_marking
                 else "not read (laser.inputs_while_marking off)",
                 "yes" if self.require_laser_ready else "no (laser.require_laser_ready off)")
        log.info("button box: START after a fault is %s; cycle-in-progress output: %s",
                 "taken as the acknowledgement and marks nothing (laser.start_ack_after_fault)"
                 if self.start_ack_after_fault else "a start like any other (laser.start_ack_after_fault off)",
                 "none (laser.cycle_output_bit not set): the agent tells the box nothing about a running mark"
                 if self.cycle_output_bit is None else "output %d, %d while a mark runs"
                 % (self.cycle_output_bit, self.cycle_output_level))
        log.info("start condition before a mark (laser.mark_input_condition): %s",
                 "none: lmc1_Mark is called whatever the inputs (a template that waits for inputs then hangs)"
                 if self.mark_input_condition is None else "%s (input 15 ... input 0), waited for up to %.1f s, "
                 "else the mark is refused" % (self._condition_text(), self.mark_input_wait))

    def _describe_inputs(self) -> str:
        """The last reading as the agent understands it: 'door closed, start released, ...'."""
        if self._inputs is None:
            return "not read yet"
        words = {"button": ("pressed", "released"), "switch": ("on", "off"), "end_switch": ("reached", "not reached")}
        parts = ["door %s" % (self.door_state() or "not seen")]
        for s in self.signals():
            if s["active"] is not None:
                parts.append("%s %s" % (s["role"], words[s["kind"]][0 if s["active"] else 1]))
        if self._sig("start") is None and self.start_input_bit is not None:
            parts.append("start (single input) %s" % ("pressed" if self.start_pressed() else "released"))
        return ", ".join(parts)

    def _log_input_change(self, old: Optional[int], value: int, state: str) -> None:
        roles = {s["bit"]: role for role, s in self.io_signals.items() if s.get("bit") is not None}
        for bit, what in ((self.door_input_bit, "door"), (self.start_input_bit, "start")):
            if bit is not None:
                roles.setdefault(bit, what + ", single input")
        if old is None:
            changed = "first reading"
        else:
            changed = ", ".join("input %d %d->%d%s" % (b, (old >> b) & 1, (value >> b) & 1,
                                                       " (%s)" % roles[b] if b in roles else " (not assigned)")
                                for b in range(16) if ((old ^ value) >> b) & 1)
        log.info("inputs %s -> %s (input 15 left, input 0 right): %s; read as: %s (state %s, read by %s)",
                 "none" if old is None else format(old, "016b"), format(value, "016b"), changed,
                 self._describe_inputs(), state, threading.current_thread().name)

    def _has_start_button(self) -> bool:
        return self._sig("start") is not None or self.start_input_bit is not None

    def _need_ack(self, reason: str) -> None:
        """A fault the button box also shows (flashing mode lamp): the next START press acknowledges
        it on the box, so the agent must not take that press as a start."""
        if not self.start_ack_after_fault:
            log.info("fault (%s): the next START press still counts as a start (laser.start_ack_after_fault off)",
                     reason)
            return
        if not self._has_start_button():
            return
        if self._ack_pending is None:
            self._ack_since = time.monotonic()
            log.info("fault (%s): the next START press is taken as its acknowledgement on the button box and "
                     "marks nothing; the press after that starts a mark", reason)
        else:
            log.info("fault (%s): a START press was already awaited as acknowledgement (%s)", reason,
                     self._ack_pending)
        self._ack_pending = reason

    def _track_fault_signs(self) -> None:
        """Door stuck, door end switches both active, safety circuit open: when one of them appears,
        the button box is in a fault of its own and wants START as acknowledgement."""
        now = set()
        door = self.door_state()
        if door in ("stuck", "fault"):
            now.add("door " + ("stuck between open and closed" if door == "stuck" else "end switches both active"))
        safety = self._sig("safety")
        if safety is not None and safety.get("normal_active") is not None:
            act = io.active(safety, self._inputs)
            if act is not None and act != safety["normal_active"]:
                now.add("emergency stop pressed or safety circuit open")
        new, gone = now - self._fault_signs, self._fault_signs - now
        self._fault_signs = now
        for sign in sorted(gone):
            log.info("fault sign over: %s", sign)
        for sign in sorted(new):
            self._need_ack(sign)

    def _button(self, button: str, state: str, ack: Optional[str] = None) -> None:
        with self._lock:
            self._button_seq += 1
            seq = self._button_seq
            job = self.job
            listeners = len(self._subscribers)
        log.info("%s button press #%d (state %s, job %s, door %s); told to %d listener(s)%s",
                 button, seq, state, job.job_id if job is not None else "none", self.door_state() or "not seen",
                 listeners,
                 "" if button != "start" else ": acknowledgement of a fault, the station screen marks nothing"
                 if ack else ": the station screen marks the job it has open, or says why not")
        # The portal marks the loaded job on "start": the mark needs the signed-in operator and,
        # for a re-mark, a reason, which only the station screen has.
        ev = {"type": "button", "button": button, "seq": seq, "state": state, "at": time.time()}
        if ack:
            ev["ack"] = ack
        self._emit(ev)

    def _watch_inputs(self, done: threading.Event) -> None:
        """While a mark or test burn runs (until DONE): read the inputs from this second thread, so
        the Stop button works and a door opened meanwhile is noticed. Only with
        laser.inputs_while_marking: reading the board while lmc1_Mark runs must be tried on the machine."""
        reads, slowest, t_start = 0, 0.0, time.monotonic()
        log.info("watching the inputs while the laser runs (every %.0f ms): %s",
                 BUTTON_POLL_SECONDS * 1000, self._describe_inputs())
        try:
            # Stop counts after two reads: the second comes at once, so a short tap is not lost when the
            # PC is busy and the next poll late.
            while not done.wait(STOP_CONFIRM_SECONDS if self._pressed_reads.get("stop") == 1 else BUTTON_POLL_SECONDS):
                t0 = time.monotonic()
                try:
                    value = self.driver.read_inputs_live()
                except Exception as e:  # noqa: BLE001 - never a fault: the mark itself is fine
                    log.warning("inputs cannot be read while marking (%s, after %.0f ms): stop button and "
                                "door are not watched for the rest of this mark", e, (time.monotonic() - t0) * 1000)
                    return
                reads += 1
                slowest = max(slowest, time.monotonic() - t0)
                if done.is_set():
                    return
                self.inputs = value
                if self.door_open() is False:
                    self._live_closed_at = time.monotonic()
                if self.door_open() is True and not self._live_door_open:
                    self._live_door_open = True
                    log.warning("door seen %s while marking (inputs %s): stopping the laser; the mark will "
                                "not count", self.door_state(), format(value, "016b"))
                if self._live_door_open:
                    # On every reading until the laser has ended, not once: the DLL forgets a stop sent
                    # in the moment before its mark starts, and the mark would run on with the door open.
                    try:
                        self.driver.stop_mark()
                    except Exception as e:  # noqa: BLE001
                        log.warning("stop after the door opened failed: %s", e)
        finally:
            # Few readings for the time, or a slow one: the DLL holds the read back during a mark.
            log.info("input watch ended: %d readings in %.1f s, slowest %.0f ms", reads,
                     time.monotonic() - t_start, slowest * 1000)

    def _interrupted(self) -> Optional[str]:
        """Why the mark that just returned cannot count as marked, or None. On the worker thread.
        The DLL ends a mark normally even when the safety circuit cut the laser (door, emergency
        stop: XL-Box manual, Use 2.1.2 and 2.1.3), so the door and the laser source are read again."""
        why = None
        ready = "not checked"
        ended = time.monotonic()
        if self._live_door_open:
            why = "the door was opened while marking: the laser was cut off"
        if why is None and (self.door_seen() or self._sig("door_open") is not None):
            self.inputs = self.driver.read_inputs()
            if self.door_open():
                closed_at = self._live_closed_at
                if self.door_opens_after_mark:
                    log.info("door open after the mark: the machine opens it when a mark ends "
                             "(laser.door_opens_after_mark), so it counts as marked")
                elif closed_at is not None and ended - closed_at <= DOOR_AFTER_MARK_SECONDS:
                    # The watch saw the door shut until the very end: it opened after the mark.
                    log.info("door open after the mark, but seen shut %.0f ms before the end: opened after "
                             "the mark, counts as marked", (ended - closed_at) * 1000)
                else:
                    why = "%s at the end of the mark: the laser was cut off" % self._door_refusal()
        if why is None and self.require_laser_ready:
            self.board = self.driver.board_info()
            ready = (self.board or {}).get("laser_ready")
            if ready is False:
                why = ("the laser source was not ready at the end of the mark (emergency stop, "
                       "key switch): the laser was cut off")
        log.info("check after the mark: inputs %s (%s), door seen open during the mark: %s, laser ready: %s -> %s",
                 "none" if self._inputs is None else format(self._inputs, "016b"), self._describe_inputs(),
                 "yes" if self._live_door_open else "no" if self.inputs_while_marking else "not watched",
                 ready, "counts as marked" if why is None else "does NOT count: " + why)
        return why

    def _sig(self, role: str) -> Optional[Dict]:
        """The assigned signal ROLE, or None (not assigned, or not on the board)."""
        sig = self.io_signals.get(role)
        return sig if sig is not None and sig.get("bit") is not None else None

    def _track_door(self, inputs: Optional[int]) -> None:
        closed, opened = io.active(self._sig("door_closed"), inputs), io.active(self._sig("door_open"), inputs)
        between = closed is False and opened is False  # both end switches assigned and released
        if not between:
            self._door_between_since = None
        elif self._door_between_since is None:
            self._door_between_since = time.monotonic()

    def door_state(self) -> Optional[str]:
        """closed, open, moving (between the end switches), stuck (between them for longer than
        io.DOOR_STUCK_SECONDS), fault (both end switches active), or None when it cannot be seen.

        "closed" only from a switch actuated by the closed door (door_closed end switch, or the older
        single door input); never from "not open"."""
        inputs = self._inputs
        dc, do = self._sig("door_closed"), self._sig("door_open")
        if inputs is None:
            return None
        if dc is not None:
            closed, opened = io.active(dc, inputs), io.active(do, inputs)
            if closed and opened:
                return "fault"
            if closed:
                return "closed"
            if opened or do is None:
                return "open"
            since = self._door_between_since
            limit = io.door_stuck_seconds(dc)
            return "stuck" if since is not None and time.monotonic() - since > limit else "moving"
        if do is not None:
            return "open" if io.active(do, inputs) else None  # not open, but not seen closed either
        if self.door_input_bit is not None:
            return "open" if ((inputs >> self.door_input_bit) & 1) == self.door_open_level else "closed"
        return None

    def door_seen(self) -> bool:
        """Whether a signal is set up that can show the door closed."""
        return self._sig("door_closed") is not None or self.door_input_bit is not None

    def door_open(self) -> Optional[bool]:
        """False when the door is seen closed, True when it is seen not closed, None when unknown."""
        st = self.door_state()
        if st is None:
            return None
        return st != "closed"

    def start_pressed(self) -> Optional[bool]:
        sig = self._sig("start")
        if sig is not None:
            if self._inputs is None:
                return None
            return self._pressed_reads.get("start", 0) >= 2
        if self.start_input_bit is None or self._inputs is None:
            return None
        return ((self._inputs >> self.start_input_bit) & 1) == self.start_active_level

    def _stop_button(self, state: str) -> None:
        """The Stop button on the machine was pressed: end the red light or the mark like STOP in the
        portal. Runs on its own thread: this is called from the poll, the mark watch or from inside
        the red-light loop itself. (During a mark the port is only read with inputs_while_marking.)"""
        if state not in (S.PREVIEW, S.MARKING):
            with self._lock:
                self._stop_seq += 1  # cancels a Mark still waiting for the door or the inputs
                preparing = self._mark_seq is not None
                state = self.state  # the mark may have begun since the press was read
            if state != S.MARKING:
                log.info("stop button: %s", "the mark in preparation is cancelled before it fires" if preparing
                         else "nothing to stop in state %s" % state)
                return
        log.info("stop button: stopping the %s", "mark" if state == S.MARKING else "red light")

        def run():
            try:
                self.stop()
            except Exception as e:  # noqa: BLE001 - best effort; the button works in hardware too
                log.warning("stop button: %s", e)

        threading.Thread(target=run, name="stop-button", daemon=True).start()

    def signals(self) -> List[Dict]:
        """The assigned signals with their state now, for the station screen."""
        out = []
        for role, sig in self.io_signals.items():
            act = io.active(sig, self._inputs)
            warn = None
            if act is not None and sig.get("normal_active") is not None and act != sig["normal_active"]:
                warn = "not_normal"
            out.append({"role": role, "name": sig.get("name"), "bit": sig.get("bit"), "level": sig["level"],
                        "kind": sig["kind"], "normal_active": sig.get("normal_active"),
                        "travel_s": sig.get("travel_s"), "active": act, "warn": warn})
        return out

    def warnings(self) -> List[str]:
        """What the machine's signals say needs attention now (codes the screen translates)."""
        out = []
        door = self.door_state()
        if door in ("stuck", "fault"):
            out.append("door_" + door)
        for s in self.signals():
            if s["warn"] == "not_normal":
                out.append("%s_not_normal" % s["role"])
        if self._door_not_reopened:
            out.append("door_not_reopened")
        return out

    def watch_inputs(self, seconds: float = 120.0) -> Dict:
        """Poll the inputs fast for SECONDS (0 ends it), while buttons are being assigned."""
        seconds = max(0.0, min(float(seconds), WATCH_MAX_SECONDS))
        self._fast_until = time.monotonic() + seconds if seconds else 0.0
        return {"fast_seconds": seconds, "poll_seconds": self._poll_seconds}

    def set_io_signals(self, signals: Optional[Dict]) -> Dict:
        """Take a new assignment at once (it is also saved in the settings by the portal)."""
        try:
            new = io.normalize(signals)
        except ValueError as e:
            raise AgentError(422, str(e))
        with self._lock:
            # Not under a running mark: a door or stop input assigned now would count as opened or
            # pressed in the middle of it, and a good mark would be logged as failed.
            if self.state == S.MARKING:
                raise AgentError(409, "buttons and switches cannot be changed while marking: after the mark")
            self.io_signals = new
            self._track_door(self._inputs)
            # A newly assigned button counts once it was seen released: now, if the last reading
            # shows it so, else at the first reading that does.
            self._pressed_reads.clear()
            self._released_seen = {r for r in ("start", "stop") if io.active(self._sig(r), self._inputs) is False}
        log.info("io signals: %s", {k: v.get("bit") for k, v in new.items()})
        self._log_input_setup()
        self._emit({"type": "state", **self.status()})
        return self.status()

    def _template_path(self, template: str) -> str:
        path = os.path.abspath(os.path.join(self.template_dir, template))
        if os.path.dirname(path) != self.template_dir or not os.path.isfile(path):
            raise AgentError(404, "template %r not found in the template folder" % template)
        return path

    def _close_door_and_wait(self) -> None:
        """Mark with the door open and a door output set up: close it, then wait until the door is
        seen closed (at most the door's stuck time). The caller checks the door again afterwards."""
        self._pulse_now(self.door_close_output_bit, int(self.door_close_pulse_ms), "close door before marking")
        limit = time.monotonic() + io.door_stuck_seconds(self._sig("door_closed"))
        while time.monotonic() < limit:
            self._not_stopped()
            self.inputs = self._dll(self.driver.read_inputs)
            if self.door_open() is False:
                log.info("door closed before marking")
                return
            time.sleep(FAST_POLL_SECONDS)
        log.warning("door not closed within %.1f s after the close output", io.door_stuck_seconds(self._sig("door_closed")))

    def _wait_for_box_door(self, attempt_id: str) -> None:
        """In auto mode the button box closes the door itself on START, and the same press reaches
        the agent at once: the door is then still open or on its way. Wait for it instead of
        refusing: while it is moving (until closed, or stuck), and, right after a START press, a
        short while for it to leave the open position. The caller checks the door again."""
        auto = io.active(self._sig("auto_door"), self._inputs)  # None: no such switch assigned
        pressed = self._last_start_press
        recent = pressed is not None and time.monotonic() - pressed <= START_DOOR_SECONDS
        st = self.door_state()
        if st == "open" and (not recent or auto is False):
            log.info("mark %s: door open and not waited for (%s)", attempt_id,
                     "door switch in manual mode: START does not close it" if auto is False and recent
                     else "no START press in the last %.0f s that could have made the button box close it"
                     % START_DOOR_SECONDS)
            return
        if st not in ("open", "moving"):
            return
        started = time.monotonic()
        # A single door input shows no "moving": then the whole travel is waited for here.
        two_switches = self._sig("door_closed") is not None and self._sig("door_open") is not None
        stuck = io.door_stuck_seconds(self._sig("door_closed"))
        leave_by = started + (DOOR_LEAVE_SECONDS if two_switches else stuck)
        log.info("mark %s: door %s%s; waiting for the button box to close it (auto door switch: %s)", attempt_id,
                 st, ", START pressed %.1f s ago" % (started - pressed) if recent else "",
                 "not assigned" if auto is None else "auto" if auto else "manual")
        while True:
            self._not_stopped()
            self.inputs = self._dll(self.driver.read_inputs)
            st = self.door_state()
            if st == "closed":
                log.info("mark %s: door closed after %.1f s", attempt_id, time.monotonic() - started)
                return
            if st == "open" and time.monotonic() > leave_by:
                log.warning("mark %s: door still open %.1f s after waiting began: the button box did not close it "
                            "(manual mode, a fault it wants acknowledged, or no START reached it?)",
                            attempt_id, time.monotonic() - started)
                return
            if st not in ("open", "moving"):  # stuck or fault
                log.warning("mark %s: door %s after %.1f s", attempt_id, st, time.monotonic() - started)
                return
            if time.monotonic() - started > stuck + DOOR_LEAVE_SECONDS + 1.0:
                log.warning("mark %s: door not closed after %.1f s", attempt_id, time.monotonic() - started)
                return
            time.sleep(FAST_POLL_SECONDS)

    def _condition_refusal(self, inputs: Optional[int]) -> Optional[str]:
        """Why INPUTS do not allow a mark under laser.mark_input_condition, or None."""
        miss = io.condition_misses(self.mark_input_condition, inputs)
        if not miss["off"] and not miss["on"]:
            return None
        roles = {sig["bit"]: role for role, sig in self.io_signals.items() if sig.get("bit") is not None}

        def bits(lst):
            return ", ".join("%d (%s)" % (b, roles[b]) if b in roles else str(b) for b in lst)

        parts = (["must be off: %s" % bits(miss["off"])] if miss["off"] else []) + \
                (["must be on: %s" % bits(miss["on"])] if miss["on"] else [])
        return "inputs not ready to mark (laser.mark_input_condition): %s" % "; ".join(parts)

    def _wait_for_input_condition(self, attempt_id: str) -> None:
        """Before a mark: wait up to mark_input_wait seconds for the inputs to match the template's
        start condition (the start pulse to end, the door to finish closing), else refuse. Without
        this, lmc1_Mark would wait inside the .ezd's IO Input object and not return."""
        if self.mark_input_condition is None:
            return
        started = time.monotonic()
        while True:
            self.inputs = self._dll(self.driver.read_inputs)
            why = self._condition_refusal(self._inputs)
            waited = time.monotonic() - started
            if why is None:
                self._not_stopped()  # the inputs match: only a Stop still keeps the mark from firing
                if waited >= FAST_POLL_SECONDS:
                    log.info("mark %s: inputs match the start condition after %.1f s: %s", attempt_id, waited,
                             format(self._inputs, "016b"))
                return
            if waited >= self.mark_input_wait:
                break
            with self._lock:
                stopped = self._mark_seq is not None and self._stop_seq != self._mark_seq
            if stopped:
                # Stop came while the inputs do not match (a stop input held active is itself such
                # an input): no more waiting, and the refusal that names the inputs says more
                # than "stopped".
                break
            time.sleep(FAST_POLL_SECONDS)
        log.info("mark %s refused after waiting %.1f s: %s (inputs %s, condition %s: %s)", attempt_id, waited, why,
                 "none" if self._inputs is None else format(self._inputs, "016b"), self._condition_text(),
                 self._describe_inputs())
        raise AgentError(409, why)

    def _condition_text(self) -> str:
        """laser.mark_input_condition as 16 characters, input 15 first (as the inputs are logged)."""
        if self.mark_input_condition is None:
            return "none"
        mask, value = self.mark_input_condition
        return "".join("x" if not mask >> b & 1 else str(value >> b & 1) for b in range(15, -1, -1))

    def _cycle_output(self, on: bool, what: str) -> None:
        """Runs on the DLL thread, before the first plate and after the last. Logs the outputs as
        the board has them (to see what the DLL itself switches around a mark) and sets the
        cycle-in-progress output when one is set up. Never fails the mark."""
        bit = self.cycle_output_bit
        # Any exception, not only DriverError: without the driver process an access violation in
        # the DLL comes as OSError, and from the mark's finally it would skip ending the attempt.
        try:
            before = self.driver.read_outputs()
        except Exception as e:  # noqa: BLE001
            if not self._cycle_unsupported_logged or bit is not None:
                log.info("outputs %s: cannot be read (%s)%s", what, e,
                         "; cycle output %d NOT switched" % bit if bit is not None else "")
                self._cycle_unsupported_logged = True
            return
        if bit is None:
            log.info("outputs %s: %s (no cycle output set up, nothing switched)", what, format(before, "016b"))
            self.outputs = before
            return
        mask = 1 << int(bit)
        high = bool(self.cycle_output_level) == on
        want = before | mask if high else before & ~mask
        try:
            self.driver.write_outputs(want)
            after = self.driver.read_outputs()
        except Exception as e:  # noqa: BLE001
            log.warning("cycle in progress %s: output %d could not be switched %s (%s); outputs were %s",
                        what, bit, "on" if high else "off", e, format(before, "016b"))
            return
        self.outputs = after
        log.info("cycle in progress = %s %s: output %d -> %d; outputs %s -> %s%s", "yes" if on else "no", what, bit,
                 1 if high else 0, format(before, "016b"), format(after, "016b"),
                 "" if after == want else " (the board did NOT take it: wanted %s)" % format(want, "016b"))

    def _watch_door_reopen(self, attempt_id: str) -> None:
        """After a mark in auto mode the button box re-opens the door (manual p. 15). If it stays
        closed, the box most likely did not see the cycle end: say so, in the log and on the screen."""
        if not self.door_seen() or io.active(self._sig("auto_door"), self._inputs) is not True:
            return
        limit = io.door_stuck_seconds(self._sig("door_closed"))

        def run():
            end = time.monotonic() + limit
            while time.monotonic() < end:
                if self._poll_stop.wait(0.2):
                    return
                if self.state in (S.MARKING, S.OFFLINE, S.ERROR) or self.door_state() != "closed":
                    if self.door_state() not in ("closed", None):
                        log.info("after mark %s the door left closed: the button box re-opened it", attempt_id)
                    return
            if self.door_state() == "closed" and io.active(self._sig("auto_door"), self._inputs) is True:
                self._door_not_reopened = True
                log.warning("after mark %s the door is still closed after %.1f s although the door switch is on "
                            "auto: the button box did not re-open it. %s", attempt_id, limit,
                            "It may not have seen the cycle end: check the wiring and level of cycle output %d."
                            % self.cycle_output_bit if self.cycle_output_bit is not None else
                            "It may wait for the 'cycle in progress' signal (J14 pins 18/19), which the agent "
                            "does not give: laser.cycle_output_bit is not set.")
                self._emit({"type": "state", **self.status()})

        threading.Thread(target=run, name="door-reopen", daemon=True).start()

    def _door_refusal(self) -> str:
        st = self.door_state()
        return {"stuck": "door is stuck between open and closed", "fault": "door end switches both active",
                "moving": "door is moving"}.get(st, "door is open")

    def _poll_failed(self, e: Exception) -> None:
        """A poll call failed. Polling is best effort, except when the driver process is gone: then
        the agent must say so (Error, so Reconnect is offered) instead of asking a dead process
        every second while it still shows Idle."""
        if isinstance(e, DriverError) and e.code in (NOT_RUNNING, DIED, HUNG):
            with self._lock:
                still = self.state in (S.IDLE, S.LOADED)
            if still:
                self._fault(e.call, e.code, str(e))
                self._emit({"type": "state", **self.status()})

    def _poll_inputs(self) -> None:
        last_board = time.monotonic()
        last_door = None
        while not self._poll_stop.wait(self._poll_seconds or 1.0):
            if self.state not in (S.IDLE, S.LOADED):
                continue
            door = self.door_state()
            if door != last_door:  # moving -> stuck happens with no input change: tell the screens
                if last_door is not None:
                    self._emit({"type": "state", **self.status()})
                last_door = door
            if time.monotonic() - last_board >= BOARD_POLL_SECONDS:
                last_board = time.monotonic()
                try:
                    info = self.worker.run(self.driver.board_info, timeout=self.call_timeout)
                    if info != self.board and self.state in (S.IDLE, S.LOADED):
                        self.board = info
                        self._emit({"type": "state", **self.status()})
                except Exception as e:  # noqa: BLE001 - polling is best effort
                    self._poll_failed(e)
                    continue
            try:
                value = self.worker.run(self.driver.read_inputs, timeout=self.call_timeout)
            except Exception as e:  # noqa: BLE001 - polling is best effort
                self._poll_failed(e)
                continue
            try:
                # Every reading, changed or not: Start and Stop count after two equal reads. The
                # setter tells the screens when something changed.
                self.inputs = value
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
                "boxes": {k: list(v) for k, v in job.boxes.items()}, "loaded_at": job.loaded_at,
                "used_pens": None if job.used_pens is None else list(job.used_pens),
                "pen_objects": {str(k): list(v) for k, v in job.pen_objects.items()}},
            "pen_adjust": self.pen_adjust,
            "board_owner": None if self.board_owner is None else dict(self.board_owner),
            "layout_supported": getattr(self.driver, "layout_supported", False),
            "red_light_modes": list(getattr(self.driver, "red_light_modes", ("frame",))),
            "entity_supported": bool(getattr(self.driver, "entity_supported", False)),
            "preview": {"mode": self._preview_mode, "entity": self._preview_entity, "pass_s": self._preview_pass_s,
                        "box": list(self._preview_box) if self._preview_box and self.state == S.PREVIEW else None,
                        "drawing": dict(self._preview_drawing) if self._preview_drawing and self.state == S.PREVIEW else None,
                        "shown": dict(self._preview_shown) if self._preview_shown and self.state == S.PREVIEW else None},
            "board": None if self.board is None else dict(self.board),
            "require_laser_ready": self.require_laser_ready,
            "test_mode": self.test_mode,
            "stop_seq": self._stop_seq,   # counts every Stop: one that came between two requests is seen
            # 'run --defensive' and not connected since: the board was left to SIC Laser PC on purpose.
            "defensive": bool(self.defensive) and not self._connected_once,
            "burn_kinds": list(BURN_KINDS),
            "current_attempt": cur.attempt_id if cur is not None and not cur.done.is_set() else None,
            "unacked_attempt": unacked.attempt_id if unacked else None,
            "inputs": self.inputs,
            "door_open": self.door_open(),
            "door_state": self.door_state(),
            "door_seen": self.door_seen(),
            "door_input_bit": self.door_input_bit,
            "signals": self.signals(),
            "signal_warnings": self.warnings(),
            "inputs_while_marking": self.inputs_while_marking,
            "door_opens_after_mark": self.door_opens_after_mark,
            "start_ack_pending": self._ack_pending,
            "cycle_output_bit": self.cycle_output_bit,
            "mark_input_condition": None if self.mark_input_condition is None else self._condition_text(),
            "inputs_fast": time.monotonic() < self._fast_until,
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
        # Outside _lock: tasklist can take seconds, and status, Stop and the event stream need the
        # lock meanwhile. The command lock (_serialised) keeps a second connect out.
        if self.board_owner_check is not None:
            try:
                owner = self.board_owner_check()
            except Exception as e:  # noqa: BLE001
                # Not knowing is refused, not taken as "not running": two programs driving the board
                # at once is what the check is there to prevent. A retry usually gets an answer.
                log.warning("connect: cannot tell whether SIC Laser PC is running: %s", e)
                raise AgentError(503, "cannot tell whether SIC Laser PC is running (%s); try again" % e)
            self.board_owner = {"name": owner, "at": time.time()} if owner else None
            if owner:
                self._emit({"type": "state", **self.status()})
                raise AgentError(409, "%s is running; close it before connecting the agent" % owner)
        # Without the driver process a DLL that cannot be loaded comes as a bare OSError: a fault
        # (Error, Reset, Connect), not an exception that ends the agent at start-up.
        self._dll(self.driver.initialise, any_oserror=True)
        self._connected_once = True
        self._set_state(S.IDLE)
        self.inputs = self._dll(self.driver.read_inputs)
        try:
            self.outputs = self.worker.run(self.driver.read_outputs, timeout=self.call_timeout)
        except Exception:  # noqa: BLE001 - optional (older DLLs)
            self.outputs = None
        if self.cycle_output_bit is not None and self.outputs is not None:
            # A mark that ended with the driver process killed (hang, crash) could not switch
            # "cycle in progress" off: the board keeps the output, and the button box would go
            # on waiting. No cycle runs at connect, so it is switched off here.
            try:
                self.worker.run(lambda: self._cycle_output(False, "at connect"), timeout=self.call_timeout)
            except Exception as e:  # noqa: BLE001 - never a reason not to connect
                log.warning("cycle output %d could not be switched off at connect: %s", self.cycle_output_bit, e)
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
            self._preview_box = self._box_restore = None
        elif self.state == S.ERROR:
            self._preview_stop.set()  # a red light still running after a fault
        self._end_cycle_hold("the board is released")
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
            in_box = self.state == S.PREVIEW and self._preview_box is not None   # ended, not resumed
            resume_preview = self.state == S.PREVIEW and not in_box
            stops = self._stop_seq
        if resume_preview or in_box:
            # The red-light loop holds the one worker thread until it is stopped: queued behind
            # it the pulse would time out and fault the agent. Pause it, pulse, then go on.
            self.preview_stop()
            if self.state not in ((S.LOADED,) if resume_preview else (S.IDLE, S.LOADED)):
                raise AgentError(409, "state changed to %s" % self.state)
        try:
            self._pulse_now(bit, ms, what)
        finally:
            # Not after a Stop (portal or button) during the pulse: the red light was paused, so
            # that Stop found nothing to stop, and it must not come back on by itself.
            if resume_preview and self.state == S.LOADED and self._stop_seq == stops:
                self.preview_start()
        return self.status()

    def _pulse_now(self, bit: int, ms: int, what: str) -> Dict:
        mask = 1 << int(bit)

        def work():
            try:
                before = self.driver.read_outputs()
                try:
                    self.driver.write_outputs(before | mask)
                    if ms > 0:
                        time.sleep(ms / 1000.0)
                finally:
                    if ms > 0:   # off again whatever happened: a relay left on keeps pushing the door
                        try:
                            now = self.driver.read_outputs()
                        except DriverError:
                            now = before
                        self.driver.write_outputs(now & ~mask)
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

    @_serialised
    def outputs_off(self) -> Dict:
        """Switch every output of the board off at once (lmc1_WritePort(0)), e.g. when a relay keeps
        clicking. Stops a running red light first and does not start it again."""
        with self._lock:
            self._require(S.IDLE, S.LOADED, S.PREVIEW)
            in_preview = self.state == S.PREVIEW
        if in_preview:
            self.preview_stop()
            if self.state not in (S.IDLE, S.LOADED):
                raise AgentError(409, "state changed to %s" % self.state)

        def work():
            try:
                before = self.driver.read_outputs()
            except DriverError as e:
                if e.code not in (-2, -3):
                    raise
                before = None  # older DLL: cannot read them, switch them off all the same
            try:
                self.driver.write_outputs(0)
                after = self.driver.read_outputs()
            except DriverError as e:
                if e.code in (-2, -3):  # not supported: no fault, the board is fine
                    return e
                raise
            return before, after

        out = self._dll(work)
        if isinstance(out, DriverError):
            raise AgentError(501, str(out))
        before, after = out
        log.info("all outputs off: %s -> %s", "?" if before is None else format(before, "016b"), format(after, "016b"))
        self.outputs = after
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
            self._note_designed(job)
            self._set_texts(job, job.slots[0]["values"])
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

    def _read_curves(self, template: str) -> Optional[List]:
        """The loaded file's objects as drawn lines, for the portal's preview; None if not to be had.
        Only a picture: any DLL error here leaves the preview with its boxes, the file is fine."""
        try:
            return [[pen, pts] for pen, pts in self.driver.curves()]
        except DriverError as e:
            if e.code in (DIED, HUNG, NOT_RUNNING, LOAD_FAILED):
                raise
            if e.code not in (-2, -3):
                log.warning("drawn lines of %s not read: %s", template, e)
            return None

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
                try:
                    return file_work()
                except DriverError as e:
                    err = self._file_error(e, template)
                    if err is None:
                        raise
                    log.warning("reading %s failed: %s", template, e)
                    return err
            finally:
                if restore:
                    restore()  # a failure here is a fault: the job in the DLL is not the one loaded

        def file_work():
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
            out.update(renamed=renamed, naming=naming, original=original, curves=self._read_curves(template))
            return out

        out = self._dll(work, calls=FILE_JOB_CALLS)
        if isinstance(out, AgentError):
            raise out
        return {"template": template, **out}

    @staticmethod
    def _file_error(e: DriverError, what: str) -> Optional[AgentError]:
        """A DLL error while reading or writing a template file (inspect, editor, DXF import).

        Loading, reading and saving an .ezd is file work: the board is not touched, so a file the
        DLL cannot read (damaged, made by a newer EzCad) is that file's error, not a laser fault.
        The loaded job and the laser's state stay as they are. None: the driver process itself
        died or could not be loaded; that is a fault like any other."""
        if e.code in (DIED, HUNG, NOT_RUNNING, LOAD_FAILED):
            return None
        if e.code in (-2, -3):  # not supported by this DLL/driver
            return AgentError(501, str(e))
        return AgentError(422, "%s: the laser DLL cannot process this file (%s)" % (what, e))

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
            except DriverError as e:  # e.g. the base .ezd or the DXF cannot be read: that file's error
                err = self._file_error(e, base)
                if err is None:
                    raise
                log.warning("DXF import into %s failed: %s", base, e)
                return err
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
            res = self._dll(work, calls=FILE_JOB_CALLS)
        except AgentError:
            drop_out_file()
            raise
        if isinstance(res, AgentError):
            drop_out_file()
            raise res
        return {"template": out, **res}

    def _snapshot(self) -> Dict:
        """Objects, texts, fonts and pens of what is loaded, for comparing two files (worker thread)."""
        try:
            ents = [asdict(e) for e in self.driver.entities()]
        except DriverError as e:
            if e.code not in (-2, -3):
                raise
            ents = None
        objs = self.driver.text_objects()
        pens = {}
        for p in self._read_pens(ents) or []:
            pens[p["no"]] = dict(p["params"], name=p.get("name"), disabled=p.get("disabled"), color=p.get("color"))
        return {"entities": ents, "texts": {o.name: o.text for o in objs},
                "fonts": {o.name: o.font for o in objs if o.font}, "pens": pens}

    def _apply_edit(self, o: Dict) -> None:
        """One normalised editor op on what is loaded (worker thread)."""
        d, k = self.driver, o["op"]
        if k == "name":
            d.name_entity(o["index"], o["to"])
        elif k == "rename":
            d.rename_entity(o["name"], o["to"])
        elif k == "text":
            d.set_text(o["name"], o["text"])
        elif k == "move":
            d.move_entity(o["name"], o["dx"], o["dy"])
        elif k == "pen":
            d.set_entity_pen(o["name"], o["pen"])
        elif k == "delete":
            d.delete_entity(o["name"])
        elif k == "pen_set":
            p = d.pen(o["pen"])
            d.set_pen(o["pen"], dict(p.params, **o["values"]))
            if p.disabled:  # writing a pen switches it on (the DLL does): it stays as the file had it
                d.set_pen_disabled(o["pen"], True)
        elif k in ("rotate", "scale"):
            box = d.entity_box(o["name"])
            if box is None:
                raise AgentError(422, "%s: the size of %s cannot be read, so its centre is not known" % (k, o["name"]))
            cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            if k == "rotate":
                d.rotate_entity(o["name"], cx, cy, o["angle"])
            else:
                d.scale_entity(o["name"], cx, cy, o["sx"], o["sy"])
        elif k == "add_text":
            d.add_text(o["name"], o["text"], o["x"], o["y"], 8, o["pen"])
            if o.get("height"):
                box = d.entity_box(o["name"])
                if box and box[3] - box[1] > 1e-6:
                    f = o["height"] / (box[3] - box[1])
                    d.scale_entity(o["name"], (box[0] + box[2]) / 2, (box[1] + box[3]) / 2, f, f)

    @_serialised
    def edit_template(self, base: str, out: str, ops: List[Dict]) -> Dict:
        """New .ezd OUT = template BASE with the editor's changes OPS (common/ezd_edit.py).

        The saved file is loaded again and compared with BASE: every object, text, font and pen that
        was not changed must be as it was. If not, OUT is removed and the differences are the error's
        detail. Idle, or Loaded (the job is put back). Both files are in the template folder.
        """
        base_path = self._template_path(base)
        if not re.fullmatch(r"[A-Za-z0-9_\-]{1,80}\.ezd", out):
            raise AgentError(422, "file name: letters, digits, - and _ only, ending in .ezd")
        out_path = os.path.join(self.template_dir, out)
        if os.path.exists(out_path):
            raise AgentError(409, "%s already exists in the template folder" % out)
        try:
            ops = ezd_edit.normalise(ops)
        except ezd_edit.EditError as e:
            raise AgentError(422, str(e))
        if any(o["op"] == "pen_set" for o in ops) and not self.pen_adjust:
            raise AgentError(409, "pen settings are written with the same DLL call as the station's pen "
                                  "adjustment: only with laser.pen_adjust on (after the smoke test's pen step)")
        restore = self._keep_loaded_job()  # refuses before anything else outside Idle / Loaded

        def work():
            # check_text goes to the driver process: only ever on the worker, like every driver call.
            for o in ops:
                why = self.driver.check_text(o["text"]) if "text" in o else None
                if why:
                    return AgentError(422, "%s %s: %s" % (o["op"], o.get("name", ""), why))
            try:
                self.driver.load_ezd(base_path)
                before = self._snapshot()
                if before["entities"] is None:
                    return AgentError(501, "this DLL cannot read the objects' sizes and pens, so an edited "
                                           "file could not be checked: edit it in SIC Laser PC")
                try:
                    expected = ezd_edit.expect(before["entities"], before["texts"], ops)
                    pen_sets = ezd_edit.pen_changes(expected, ops)
                except ezd_edit.EditError as e:
                    return AgentError(422, str(e))
                # entities() lends unnamed objects a name for a moment: start again from the file.
                self.driver.load_ezd(base_path)
                try:
                    for o in ops:
                        self._apply_edit(o)
                    self.driver.save_ezd(out_path)
                except DriverError as e:
                    if e.code in (-2, -3):  # not supported by this DLL/driver: no fault, the board is fine
                        return AgentError(501, str(e))
                    if e.code in (15, 17, 18):  # bad pen, cannot save, object not found: not the board
                        return AgentError(422, str(e))
                    raise
                self.driver.load_ezd(out_path)
                after = self._snapshot()
                diffs = ezd_edit.differences(expected, after["entities"] or [], before["texts"], after["texts"],
                                             before["fonts"], after["fonts"], before["pens"], after["pens"],
                                             pen_sets)
                if diffs:
                    log.warning("edited %s -> %s not kept as asked: %s", base, out, "; ".join(diffs))
                    return AgentError(422, "the DLL saved the edited file with other changes too: it is not used",
                                      {"differences": diffs})
                self.driver.load_ezd(out_path)  # after entities(): no names lent
                res = self._read_loaded()
                res["ops"] = ops
                return res
            except DriverError as e:  # e.g. the base .ezd cannot be read: that file's error, not a fault
                err = self._file_error(e, base)
                if err is None:
                    raise
                log.warning("editing %s failed: %s", base, e)
                return err
            finally:
                if restore:
                    restore()

        def drop_out_file():
            try:
                if os.path.exists(out_path):
                    os.remove(out_path)
            except OSError as e:
                log.warning("could not remove %s after a failed edit: %s", out, e)

        try:
            res = self._dll(work, calls=FILE_JOB_CALLS)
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

        objects = self._dll(work, calls=FILE_JOB_CALLS)
        if isinstance(objects, DriverError):
            raise AgentError(501, str(objects))
        return {"template": template, "objects": [asdict(o) for o in objects]}

    @_serialised
    def lay_template(self, template: str, texts: List[Dict]) -> Dict:
        """Write a layout shipped with the program as a new .ezd in the template folder (Idle or Loaded).

        The DLL draws the texts in the font SIC Laser PC is set to; each is scaled to the size it has
        on the part. What the saved file holds is then checked, not trusted: every text must have its
        size and place with its sample, and must start at the same point with a shorter text. If not,
        the file is removed and the differences are the error's detail."""
        if not re.fullmatch(r"[A-Za-z0-9_\-]{1,80}\.ezd", template):
            raise AgentError(422, "file name: letters, digits, - and _ only, ending in .ezd")
        try:
            laid = [LaidText(**o) for o in texts]
        except TypeError as e:
            raise AgentError(422, "texts: %s" % e)
        if not laid or any(not (o.length > 0 and o.height > 0) or round(o.angle / 90.0, 6) % 1 for o in laid):
            raise AgentError(422, "texts: each needs a size, and an angle in quarter turns")
        path = os.path.join(self.template_dir, template)
        if os.path.exists(path):
            raise AgentError(409, "%s already exists in the template folder" % template)
        restore = self._keep_loaded_job()
        os.makedirs(self.template_dir, exist_ok=True)

        def starts(o: LaidText, b: List[float]) -> Tuple[float, float, float]:
            """Where a text starts (x, y) and its size across, from its box."""
            n = round(o.angle / 90.0) % 4
            return ((b[0], (b[1] + b[3]) / 2, b[3] - b[1]), ((b[0] + b[2]) / 2, b[1], b[2] - b[0]),
                    (b[2], (b[1] + b[3]) / 2, b[3] - b[1]), ((b[0] + b[2]) / 2, b[3], b[2] - b[0]))[n]

        def work():
            d = self.driver
            try:
                d.new_file()
                for no in sorted({o.pen for o in laid}):   # as the job before left it, it may be switched off
                    try:
                        d.set_pen_disabled(no, False)
                    except DriverError as e:
                        if e.code not in (-2, -3):
                            raise
                for o in laid:
                    d.add_text(o.name, o.sample, o.x, o.y, 7, o.pen)  # 7: (x, y) is the middle of its left edge
                    b = d.entity_box(o.name)
                    if not b or b[2] - b[0] < 1e-6 or b[3] - b[1] < 1e-6:
                        raise DriverError("entity_box", -2, "this DLL does not tell the size of a text")
                    d.scale_entity(o.name, o.x, o.y, o.length / (b[2] - b[0]), o.height / (b[3] - b[1]))
                    b = d.entity_box(o.name)
                    d.move_entity(o.name, o.x - b[0], o.y - (b[1] + b[3]) / 2)
                    if o.angle:
                        d.rotate_entity(o.name, o.x, o.y, o.angle)
                    d.set_text(o.name, o.text)
                d.save_ezd(path)
                d.load_ezd(path)
                wrong = []
                for o in laid:
                    d.set_text(o.name, o.sample)
                    b = d.entity_box(o.name)
                    if not b:
                        wrong.append("%s: its size is not told" % o.name)
                        continue
                    x, y, across = starts(o, b)
                    along = (b[3] - b[1]) if round(o.angle / 90.0) % 2 else (b[2] - b[0])
                    off = max(abs(x - o.x), abs(y - o.y), abs(across - o.height), abs(along - o.length))
                    if len(o.sample) > 3:
                        d.set_text(o.name, o.sample[:len(o.sample) // 2])
                        n = round(o.angle / 90.0) % 2   # only along the text: its height depends on the letters
                        half = d.entity_box(o.name)
                        off = max(off, abs(starts(o, half)[n] - (o.y if n else o.x))) if half else 1e3
                    if off > LAID_TOL_MM:
                        wrong.append("%s: %.2f mm off" % (o.name, off))
                if wrong:
                    return AgentError(422, "the DLL did not draw the layout as laid out: it is not used", {"differences": wrong})
                d.load_ezd(path)
                res = self._read_loaded()
                d.load_ezd(path)  # after entities(): no names lent
                res["curves"] = self._read_curves(template)
                return res
            except DriverError as e:
                if e.code in (-2, -3):  # not supported by this DLL/driver: no fault, the board is fine
                    return AgentError(501, str(e))
                if e.code in (15, 17, 18):
                    return AgentError(422, str(e))
                raise
            finally:
                if restore:
                    restore()

        def drop():
            try:
                if os.path.exists(path):
                    os.remove(path)
            except OSError as e:
                log.warning("could not remove %s: %s", template, e)

        try:
            res = self._dll(work, calls=FILE_JOB_CALLS)
        except Exception:
            drop()
            raise
        if isinstance(res, AgentError):
            drop()
            raise res
        return {"template": template, **res}

    # -- jobs ---------------------------------------------------------------------

    def _note_designed(self, job: "LoadedJob") -> None:
        """After loading the file (worker thread): the box of each fixed-width field as designed."""
        job.squeezed = {}
        job.designed = {}
        job.scale_kept = None
        for name in job.fit:
            try:
                box = self.driver.entity_box(name)
            except DriverError:
                box = None
            if box:
                job.designed[name] = box

    def _set_texts(self, job: "LoadedJob", values: Dict[str, str]) -> None:
        """Set the texts (worker thread). A field of fixed width whose text comes out wider is
        squeezed to its width (narrower letters, height kept), about the side it is aligned to
        (left or right edge as designed, else its middle). The DLL keeps an object's scale when its
        text changes, so the squeeze of the text before is undone first."""
        for name, value in values.items():
            width = job.fit.get(name)
            if not width:
                self.driver.set_text(name, value)
                continue
            before = job.squeezed.pop(name, None)
            if before and job.scale_kept is not False:
                f, ax, cy = before
                self.driver.scale_entity(name, ax, cy, 1.0 / f, 1.0)
            self.driver.set_text(name, value)
            try:
                b = self.driver.entity_box(name)
            except DriverError as e:
                log.warning("%s: size unknown (%s), not fitted to %.2f mm", name, e, width)
                continue
            if not b or b[2] - b[0] <= width + 0.005:
                continue
            d, tol = job.designed.get(name), 0.05
            if d and abs(b[0] - d[0]) < tol:
                ax = b[0]
            elif d and abs(b[2] - d[2]) < tol:
                ax = b[2]
            else:
                ax = (b[0] + b[2]) / 2
            f, cy = width / (b[2] - b[0]), (b[1] + b[3]) / 2
            try:
                self.driver.scale_entity(name, ax, cy, f, 1.0)
            except DriverError as e:
                if e.code not in (-2, -3):
                    raise
                log.warning("%s: %.2f mm wide, cannot be squeezed to %.2f mm with this DLL", name, b[2] - b[0], width)
                continue
            job.squeezed[name] = (f, ax, cy)
            if job.scale_kept is None:
                # Once: the same text again shows whether the squeeze stays with a new text (then it
                # is undone before the next one) or the DLL starts the text afresh (then squeeze again).
                self.driver.set_text(name, value)
                b2 = self.driver.entity_box(name)
                job.scale_kept = bool(b2) and abs((b2[2] - b2[0]) - width) < 0.05
                if not job.scale_kept:
                    self.driver.scale_entity(name, ax, cy, f, 1.0)
                log.info("the DLL %s an object's scale when its text changes", "keeps" if job.scale_kept else "resets")
            log.info("%s squeezed to %.2f mm (x%.3f)", name, width, f)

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
        job.fit = {s.name: s.fit_mm for s in specs if s.fit_mm}

        def work():
            try:
                self.driver.load_ezd(path)
            except DriverError as e:
                # Reading the file is file work (as in inspect_template): a damaged .ezd, or one
                # from a newer EzCad, is that file's error. The board is fine and nothing is loaded.
                err = self._file_error(e, template)
                if err is None:
                    raise
                log.warning("loading %s for job %s failed: %s", template, job_id, e)
                return err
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
            self._note_designed(job)
            self._set_texts(job, slots[0]["values"])
            for name in slots[0]["values"]:
                try:
                    box = self.driver.entity_box(name)
                except DriverError as e:
                    if e.code in (DIED, HUNG, NOT_RUNNING, LOAD_FAILED):
                        raise
                    box = None
                if box:
                    job.boxes[name] = [round(float(v), 4) for v in box]
            if not (job.align["cx"] or job.align["cy"]):
                # Rotate about the plate itself, not about the middle of the field.
                try:
                    centre = self.driver.layout_center()
                except DriverError:
                    centre = None
                if centre:
                    job.align["cx"], job.align["cy"] = centre
            return None if job.multi else self.driver.preview_image()

        out = self._dll(work, calls=FILE_JOB_CALLS)
        if isinstance(out, AgentError):
            raise out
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
        if abs(a["cx"]) > PLACE_LIMIT_MM or abs(a["cy"]) > PLACE_LIMIT_MM:  # far off, one degree moves the layout metres
            raise AgentError(422, "the turning point of the alignment is beyond %.0f mm" % PLACE_LIMIT_MM)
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
            if job is None:   # the red light of a box, no job loaded
                raise AgentError(409, "no job loaded")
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
        if self._preview_box is not None and self.state == S.PREVIEW:
            self.preview_stop()   # the red light of a box: the job's own comes instead
        with self._lock:
            self._require(S.LOADED, S.PREVIEW)
            self._check_red_light(mode, entity)
            self._preview_mode, self._preview_entity = mode, entity  # the loop reads them every pass
            if self.state == S.PREVIEW:
                switched = True
            else:
                switched = False
                self._preview_stop.clear()
                self._preview_drawing = self._preview_shown = None
                self._set_state(S.PREVIEW)  # before the loop starts, so a fault is not overwritten
        if switched:
            self._emit({"type": "state", **self.status()})
            return self.status()

        job = self.job

        def loop():
            moved = False
            try:
                passes = 0
                while not self._preview_stop.is_set():
                    # Re-read every pass: the alignment may be nudged while the red light runs.
                    # What this pass shows, taken before it starts (set_align may change it meanwhile:
                    # then this pass is reported with the old alignment, never the other way round).
                    shows = {"align": dict(job.align) if job is not None else None,
                             "mode": self._preview_mode, "entity": self._preview_entity, "pass": passes + 1}
                    self._preview_drawing = shows
                    whole, t0 = True, time.monotonic()
                    for sl in (job.slots if job is not None and job.transformed else [None]):
                        if self._preview_stop.is_set():
                            whole = False
                            break
                        if sl is not None:  # outline each plate's place in turn
                            if job.multi:
                                self._set_texts(job, job.texts_of(sl))
                            self._place(job, sl)
                            moved = True
                        elif moved:  # alignment set back to zero during the preview
                            self.driver.set_offset(0, 0)
                            moved = False
                        self.driver.red_light_once(self._preview_mode, self._preview_entity)
                        # After every pass: the door shown stays true, and the start and stop buttons
                        # work while the red light is on.
                        try:
                            self.inputs = self.driver.read_inputs()
                        except DriverError:
                            pass
                    if whole and not self._preview_stop.is_set():   # a pass cut short by the stop is no whole one
                        passes += 1
                        self._preview_pass_s = round(time.monotonic() - t0, 3)
                        self._preview_shown = shows
            finally:
                if moved:
                    try:
                        self.driver.set_offset(0, 0)
                    except DriverError:
                        pass

        fut = self.worker.submit(loop)
        self._preview_future = fut

        fut.add_done_callback(self._preview_ended)
        return self.status()

    def _preview_ended(self, f: concurrent.futures.Future) -> None:
        """The red-light loop ended: a failed pass is a fault. Called as the future's callback and
        by _end_preview itself (a waiter is woken before the callbacks run, and would otherwise set
        Loaded over the Error that is about to come); only the first call counts, and the second
        returns only once the first has set the fault (else it would still see Preview)."""
        if f.cancelled():
            return
        e = f.exception()
        if e is None:
            return
        with self._preview_fault_lock:  # its own lock: _fault takes _lock itself and stops the driver
            if getattr(f, "_fault_done", False):
                return
            f._fault_done = True
            if isinstance(e, DriverError):
                self._fault(e.call, e.code, str(e))
            else:
                self._fault("red_light", -1, repr(e))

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
            except Exception:  # noqa: BLE001 - a failed pass: the fault is set just below
                pass
            if fut.done():
                self._preview_ended(fut)  # before the caller looks at the state

    def preview_stop(self) -> Dict:
        with self._lock:
            self._require(S.PREVIEW)
            box, restore = self._preview_box, self._box_restore
        self._end_preview()
        if box is not None:
            return self._box_ended(restore)
        with self._lock:
            # A pass that failed just now has faulted the agent (Error, no job): keep that. Checked
            # and set under one lock, so a fault or a disconnect in between is not overwritten.
            back = self.state == S.PREVIEW and self.job is not None
            if back:
                old, self.state = self.state, S.LOADED
        if back:
            log.info("state %s -> %s", old, S.LOADED)
            self._emit({"type": "state", **self.status()})
        return self.status()

    # -- the red light of a box of the field (camera calibration) ----------------------

    BOX_NAME = "camera_box"

    def preview_box(self, box: List[float]) -> Dict:
        """Red light on a box of the field, [x0, y0, x1, y1] mm, with or without a job loaded: where the
        camera's calibration target will be burnt, or the frame its calibration sheet is laid under.
        Runs until preview_stop (or Stop); the loaded job is put back into the DLL then. Already
        showing a box: shows this one instead."""
        try:
            x0, y0, x1, y1 = (float(v) for v in box)
        except (TypeError, ValueError):
            raise AgentError(422, "box must be [x0, y0, x1, y1] in mm")
        if not all(math.isfinite(v) for v in (x0, y0, x1, y1)) or not (x1 - x0 >= 1.0 and y1 - y0 >= 1.0):
            raise AgentError(422, "box must be [x0, y0, x1, y1] in mm, at least 1 mm each way")
        half = float((self.board or {}).get("field_mm") or BURN_FIELD_FALLBACK_MM) / 2.0
        if any(abs(c) > half + 1e-9 for c in (x0, y0, x1, y1)):
            raise AgentError(422, "outside the lens field (+-%.1f mm)" % half)
        new = [x0, y0, x1, y1]
        if self.test_mode:
            raise AgentError(409, self.TEST_MODE_REFUSAL)
        with self._lock:
            if self.state == S.PREVIEW and self._preview_box is not None:
                self._preview_box = new   # the loop builds it on its next pass
                switched = True
            else:
                switched = False
        if switched:
            self._emit({"type": "state", **self.status()})
            return self.status()
        if self.state == S.PREVIEW:
            self.preview_stop()   # the job's red light
        restore = self._keep_loaded_job()   # Idle or Loaded, else refused
        with self._lock:
            self._require(S.IDLE, S.LOADED)
            self._preview_stop.clear()
            self._preview_drawing = self._preview_shown = None
            self._preview_box, self._box_restore = new, restore
            self._set_state(S.PREVIEW)
        tmp = os.path.join(self.template_dir, "_camera_box.dxf")

        def build(b: List[float]) -> None:
            d = self.driver
            d.set_offset(0.0, 0.0)
            d.new_file()
            os.makedirs(self.template_dir, exist_ok=True)
            with open(tmp, "w", encoding="ascii") as f:
                f.write(box_dxf(b))
            d.add_file(tmp, self.BOX_NAME, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, 8, 1.0, 0, False)
            got = d.entity_box(self.BOX_NAME)
            if got and max(abs(g - w) for g, w in zip(got, b)) > BOX_TOL_MM:   # the DLL placed it otherwise
                if got[2] - got[0] > 1e-6 and got[3] - got[1] > 1e-6:
                    d.scale_entity(self.BOX_NAME, got[0], got[1], (b[2] - b[0]) / (got[2] - got[0]),
                                   (b[3] - b[1]) / (got[3] - got[1]))
                got = d.entity_box(self.BOX_NAME) or got
                d.move_entity(self.BOX_NAME, b[0] - got[0], b[1] - got[1])
                got = d.entity_box(self.BOX_NAME)
                if got and max(abs(g - w) for g, w in zip(got, b)) > BOX_TOL_MM:
                    raise DriverError("add_file", -2, "the DLL does not put the box where it belongs (%s)" % got)

        def loop():
            built, passes = None, 0
            try:
                while not self._preview_stop.is_set():
                    b = list(self._preview_box or new)
                    if b != built:
                        build(b)
                        built = b
                    shows = {"box": b, "mode": "frame", "entity": None, "align": None, "pass": passes + 1}
                    self._preview_drawing = shows
                    self.driver.red_light_once("frame", None)
                    try:
                        self.inputs = self.driver.read_inputs()
                    except DriverError:
                        pass
                    if not self._preview_stop.is_set():
                        passes += 1
                        self._preview_shown = shows
            finally:
                with contextlib.suppress(OSError):
                    os.remove(tmp)

        log.info("red light on the box %s mm", ", ".join("%.2f" % v for v in new))
        self._emit({"type": "state", **self.status()})
        fut = self.worker.submit(loop)
        self._preview_future = fut
        fut.add_done_callback(self._preview_ended)
        return self.status()

    def _box_ended(self, restore: Optional[Callable]) -> Dict:
        """After the red light of a box: the loaded job back into the DLL, the state as before."""
        with self._lock:
            self._preview_box = self._box_restore = None
            if self.state != S.PREVIEW:   # a failed pass has faulted the agent: keep that
                return self.status()
        if restore is not None:
            try:
                self._dll(restore, calls=8)
            except AgentError:
                return self.status()   # faulted (Error, no job)
        with self._lock:
            if self.state == S.PREVIEW:
                old, self.state = self.state, (S.LOADED if self.job is not None else S.IDLE)
                log.info("state %s -> %s (red light of the box off)", old, self.state)
        self._emit({"type": "state", **self.status()})
        return self.status()

    # -- marking ------------------------------------------------------------------

    TEST_MODE_REFUSAL = "test mode (laser.test_mode): the laser DLL runs without a board, nothing is marked"

    def _check_laser_ready(self) -> None:
        if not self.require_laser_ready:
            return
        self.board = self._dll(self.driver.board_info)
        if (self.board or {}).get("laser_ready") is False:
            raise AgentError(409, "the laser source is not ready (lmc1_IsLaserReady)")

    STOPPED_BEFORE_MARK = "stopped before the mark started: nothing was marked"

    def _not_stopped(self) -> None:
        """Refuse the Mark in preparation if Stop was pressed since it was asked for."""
        with self._lock:
            if self._mark_seq is not None and self._stop_seq != self._mark_seq:
                raise AgentError(409, self.STOPPED_BEFORE_MARK)

    def mark(self, attempt_id: str, entity: Optional[str] = None, stop_seq: Optional[int] = None) -> Dict:
        """Mark the loaded job; with ENTITY only that named object (lmc1_MarkEntity), and the job then
        stays loaded, since the rest of the layout is not marked yet.

        A Stop that comes after this request and before the laser fires (while it waits for the
        command lock, the door or the inputs) cancels it: nothing is marked. STOP_SEQ: status()'s count
        of Stops when the portal began to prepare this mark; a Stop since then cancels it too."""
        seq = self._stop_seq  # read before waiting for the command lock
        if stop_seq is not None and stop_seq != seq:
            raise AgentError(409, self.STOPPED_BEFORE_MARK)
        with self._op():
            self._mark_seq = seq
            try:
                return self._mark(attempt_id, entity)
            finally:
                self._mark_seq = None

    def _mark(self, attempt_id: str, entity: Optional[str]) -> Dict:
        entity = entity or None
        if self.test_mode:
            raise AgentError(409, self.TEST_MODE_REFUSAL)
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
        if self.door_seen() or self._sig("door_open") is not None:
            self.inputs = self._dll(self.driver.read_inputs)
            if self.door_open() and self.door_seen() and self.door_close_output_bit is not None:
                self._close_door_and_wait()  # as SIC Laser PC does on Start: close, then mark
            elif self.door_open():
                self._wait_for_box_door(attempt_id)
            if self.door_open():
                # Convenience check on top of the hardware interlock (section 8).
                log.info("mark %s refused: %s (inputs %s: %s)", attempt_id, self._door_refusal(),
                         format(self._inputs, "016b"), self._describe_inputs())
                raise AgentError(409, self._door_refusal())
        self._wait_for_input_condition(attempt_id)
        self._check_laser_ready()
        if self.door_seen() or self._sig("door_open") is not None:
            # Waiting and asking took time (seconds, with a start condition): the door may be open again.
            self.inputs = self._dll(self.driver.read_inputs)
            if self.door_open():
                log.info("mark %s refused: %s just before the start (inputs %s: %s)", attempt_id, self._door_refusal(),
                         format(self._inputs, "016b"), self._describe_inputs())
                raise AgentError(409, self._door_refusal())
        log.info("mark %s of job %s (%d plate(s)%s) starts: inputs %s (%s)", attempt_id, job.job_id, len(job.slots),
                 ", only object %s" % entity if entity else "",
                 "none" if self._inputs is None else format(self._inputs, "016b"), self._describe_inputs())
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
            # Under the lock Stop counts under: a Stop is either seen here, or finds Marking.
            self._not_stopped()
            self.attempts[attempt_id] = attempt
            self._current_attempt = attempt
            self._stop_requested = False
            self._no_more_plates = False
            self._live_door_open = False
            self._live_closed_at = None
            self._door_not_reopened = False
            if self._ack_pending is not None:
                log.info("mark %s: a START press was still awaited as acknowledgement (%s); dropped, a mark "
                         "was started", attempt_id, self._ack_pending)
                self._ack_pending = self._ack_since = None
            self._trim_attempts()
            # Claimed under the same lock as the check: a second Mark can never also pass it.
            self.state = S.MARKING
        log.info("state %s -> %s", S.LOADED, S.MARKING)
        self._emit({"type": "state", **self.status()})

        def work():
            fault = None
            cut = None  # why a mark the DLL ended normally does not count (_interrupted)
            halted = False  # the DLL reported a stop the agent did not ask for
            try:
                self._cycle_output(True, "before mark %s" % attempt_id)
                for rec, sl in zip(attempt.slots, job.slots):
                    if self._stop_requested or self._no_more_plates or halted or fault is not None or cut is not None:
                        rec["result"] = "not_fired"  # Stop or a fault ended the run before this plate
                        continue
                    rec["started_at"] = time.time()
                    try:
                        if rec is not attempt.slots[0] and (self.door_seen() or self._sig("door_open") is not None):
                            # The door was closed for the first plate. A machine that opens it when a mark
                            # ends (door_opens_after_mark) has it open now: never fire the next plate then.
                            self.inputs = self.driver.read_inputs()
                            if self.door_open():
                                cut = "before plate %s: %s" % (sl["key"], self._door_refusal())
                        if cut is None and self._live_door_open:
                            cut = "the door was opened before plate %s started" % sl["key"]
                        if cut is not None:
                            log.warning("mark %s: %s", attempt_id, cut)
                            rec["result"], rec["finished_at"] = "not_fired", time.time()
                            continue
                        if self.mark_input_condition is not None and rec is not attempt.slots[0]:
                            # The .ezd waits for its condition again before every plate: a door opened
                            # between plates would leave lmc1_Mark waiting until the mark timeout.
                            self.inputs = self.driver.read_inputs()
                            why = self._condition_refusal(self._inputs)
                            if why is not None:
                                cut = "before plate %s: %s" % (sl["key"], why)
                                log.warning("mark %s: %s", attempt_id, cut)
                                rec["result"] = "not_fired"
                                rec["finished_at"] = time.time()
                                continue
                        if job.multi:
                            self._set_texts(job, job.texts_of(sl))
                        if job.transformed:
                            self._place(job, sl)
                        if self._live_door_open:   # seen by the input watch while the plate was set up
                            cut = "the door was opened before plate %s started" % sl["key"]
                            log.warning("mark %s: %s", attempt_id, cut)
                            rec["result"], rec["finished_at"] = "not_fired", time.time()
                            continue
                        # True: the DLL says the mark was stopped (USERSTOP), whoever stopped it.
                        if entity:
                            dll_stopped = bool(self.driver.mark_entity(entity))
                        else:
                            dll_stopped = bool(self.driver.mark())
                        if self._stop_requested:
                            rec["result"] = S.RESULT_STOPPED
                        else:
                            cut = self._interrupted()
                            if cut is None and dll_stopped:
                                # Not stopped by the agent: the board's own stop input (the Stop
                                # button wired to it) ended the mark. The plate is not complete.
                                halted = True
                                log.warning("mark of %s was stopped at the board (the DLL returned USERSTOP), not "
                                            "by the agent: it does not count as marked", sl["key"])
                                rec["result"] = S.RESULT_STOPPED
                            elif cut is None:
                                rec["result"] = S.RESULT_MARKED
                            else:
                                log.warning("mark of %s does not count: %s", sl["key"], cut)
                                rec["result"] = S.RESULT_FAILED
                                rec["error_code"], rec["error_message"] = INTERRUPTED, cut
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
            except Exception as e:  # noqa: BLE001
                # Whatever escapes the plate loop is a fault of the board, never a Stop: without it
                # the plates left unmarked would make the attempt look stopped.
                if fault is None:
                    fault = ((e.call, e.code, str(e)) if isinstance(e, DriverError) else ("mark", -1, repr(e)))
                log.error("mark %s: %s", attempt_id, fault[2])
                for rec in attempt.slots:
                    if rec["result"] is None:
                        rec["result"] = S.RESULT_FAILED if rec["started_at"] else "not_fired"
            finally:
                self._cycle_output(False, "after mark %s" % attempt_id)
                if not self._close(attempt):
                    return  # the watchdog has ended it already (the DLL returned much too late)
                results = [r["result"] for r in attempt.slots]
                if fault is not None:
                    attempt.result = S.RESULT_FAILED
                    attempt.error_call, attempt.error_code, attempt.error_message = fault
                elif cut is not None:  # no fault of the board: the agent stays ready
                    attempt.result = S.RESULT_FAILED
                    attempt.error_call, attempt.error_code, attempt.error_message = "mark", INTERRUPTED, cut
                elif all(r == S.RESULT_MARKED for r in results):
                    attempt.result = S.RESULT_MARKED
                else:
                    attempt.result = S.RESULT_STOPPED
                attempt.finished_at = time.time()
                log.info("mark %s ended: %s; plates: %s%s", attempt.attempt_id, attempt.result,
                         ", ".join("%s %s" % (r["key"], r["result"]) for r in attempt.slots),
                         "; %s" % attempt.error_message if attempt.error_message else "")
                if fault is not None:
                    self._need_ack("mark %s failed: %s" % (attempt.attempt_id, fault[2]))
                elif cut is not None:
                    self._need_ack("mark %s cut off: %s" % (attempt.attempt_id, cut))
                elif attempt.result == S.RESULT_MARKED:
                    self._watch_door_reopen(attempt.attempt_id)
                elif io.active(self._sig("auto_door"), self._inputs) is False:
                    log.info("mark %s stopped with the door switch on manual: no fault of the button box "
                             "expected, the next START press is a start", attempt.attempt_id)
                else:  # manual p. 15: Stop during the automatic cycle is a fault the box wants acknowledged
                    self._need_ack("mark %s stopped during the cycle" % attempt.attempt_id)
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
        if self.inputs_while_marking:
            threading.Thread(target=self._watch_inputs, args=(attempt.done,), name="mark-inputs", daemon=True).start()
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
        self._give_up_mark(attempt, "the mark did not end within %.0f s; restart the program" % limit)

    def _give_up_mark(self, attempt: Attempt, msg: str) -> None:
        """End ATTEMPT (already claimed with _close) as failed and fault the agent: the DLL call
        of the mark has not returned and nothing here can make it."""
        for rec in attempt.slots:
            if rec["result"] is None:
                rec["result"] = S.RESULT_FAILED if rec["started_at"] else "not_fired"
                rec["error_code"], rec["error_message"] = -1, msg
        attempt.result = S.RESULT_FAILED
        attempt.error_call, attempt.error_code, attempt.error_message = "mark", -1, msg
        attempt.finished_at = time.time()
        if self.cycle_output_bit is not None:
            log.warning("cycle output %d is left as it is: the DLL does not answer", self.cycle_output_bit)
        self._need_ack(msg)
        try:
            self._fault("mark", -1, msg)
        finally:
            attempt.done.set()
            self._emit({"type": "attempt", **attempt.to_dict()})

    def _stop_escalation(self, attempt: Optional[Attempt], done: threading.Event, waited: float) -> None:
        """Stop was answered by the DLL but the mark (or test burn) has not ended, e.g. lmc1_Mark
        waiting inside the template's IO Input object. Keep sending Stop; after
        STOP_ESCALATE_SECONDS in all, give the mark up: the driver process is ended (the laser stops
        with it, the attempt ends as failed, the agent goes to Error), so the operator is not left
        in Marking until the mark timeout, and the laser cannot fire later when the inputs match."""
        try:
            deadline = time.monotonic() + max(0.0, STOP_ESCALATE_SECONDS - waited)
            while time.monotonic() < deadline:
                if done.wait(0.25):
                    return
                try:
                    self.driver.stop_mark()
                except DriverError as e:
                    if e.code in (HUNG, DIED):
                        log.error("stop: %s", e)
                        return  # the process was killed: the mark ends as failed by itself
                except Exception as e:  # noqa: BLE001
                    log.warning("stop: %s", e)
            if done.is_set():
                return
            msg = "the mark did not end within %.0f s after Stop" % STOP_ESCALATE_SECONDS
            kill = getattr(self.driver, "kill", None)
            if callable(kill):
                log.error("%s: ending the driver process, the laser stops with it", msg)
                kill()  # the mark's call then fails (driver died): failed attempt, Error, Reset + Connect
            elif attempt is not None and self._close(attempt):
                log.error("%s and there is no driver process to end: the DLL may still run it", msg)
                self._give_up_mark(attempt, msg + "; use the emergency stop and restart the program")
            else:
                log.error("%s and there is no driver process to end: use the emergency stop", msg)
        finally:
            with self._lock:
                self._stop_escalating = False

    @_serialised
    def cycle_hold(self, on: bool) -> Dict:
        """ON: "cycle in progress" to the button box from now on, before anything is fired: after START
        the box re-opens the door at once when it does not hear of a running cycle, and the camera needs
        a picture with the door shut before its crosses are burnt, and one after. Only with the door seen
        closed; ends with ON False, a Stop, or by itself. Tells whether it is held (not without a cycle
        output)."""
        if not on:
            self._end_cycle_hold("camera: done")
            return {"held": False}
        with self._lock:
            self._require(S.IDLE, S.LOADED)
        if self.test_mode or self.cycle_output_bit is None:
            return {"held": False}
        self.inputs = self._dll(self.driver.read_inputs)
        if self.door_open() is not False:
            raise AgentError(409, self._door_refusal())
        timer = threading.Timer(CYCLE_HOLD_SECONDS, self._end_cycle_hold,
                                ("the camera did not end it within %.0f s" % CYCLE_HOLD_SECONDS,))
        timer.daemon = True
        with self._lock:
            old, self._cycle_hold = self._cycle_hold, timer
        if old is not None:
            old.cancel()
        timer.start()
        self.worker.run(lambda: self._cycle_output(True, "for the camera's crosses"), timeout=self.call_timeout)
        return {"held": self._cycle_hold is timer}

    def _end_cycle_hold(self, why: str) -> None:
        """Not waited for: Stop calls this too. In the DLL thread's order, so a burn still running ends
        first, and a mark started afterwards switches the output on again after this."""
        with self._lock:
            timer, self._cycle_hold = self._cycle_hold, None
        if timer is None:
            return
        timer.cancel()
        self.worker.submit(lambda: self._cycle_output(False, why))

    def stop(self) -> Dict:
        """Abort marking or red light at once. Always accepted. A Mark still in preparation (state
        Loaded: waiting for the door or the inputs) is cancelled before it fires."""
        self._end_cycle_hold("Stop")
        with self._lock:
            self._stop_seq += 1
            state = self.state
            preparing = self._mark_seq is not None
        if preparing and state == S.LOADED:
            log.info("stop: the mark in preparation is cancelled before it fires")
        if state == S.MARKING:
            self._stop_requested = self._no_more_plates = True
            attempt = self._current_attempt
            # A test burn has no attempt: wait on its own event instead.
            done = attempt.done if attempt is not None else self._burn_done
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
                if done is None or done.wait(0.1) or time.time() > deadline:
                    break
            if done is not None and not done.is_set():
                # Stop is answered, the mark runs on: do not hold this request, escalate behind it.
                with self._lock:
                    start = not self._stop_escalating
                    self._stop_escalating = True
                if start:
                    log.warning("stop: answered by the DLL, but the mark has not ended after 3 s; Stop is "
                                "repeated, and the mark given up after %.0f s", STOP_ESCALATE_SECONDS)
                    threading.Thread(target=self._stop_escalation, args=(attempt, done, 3.0),
                                     name="stop-escalation", daemon=True).start()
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
        if kind == "target":
            # The camera's calibration target (common/target.py): its crosses for a part of width x height.
            try:
                t = burn_target(num("width"), num("height"))
            except ValueError as e:
                raise AgentError(422, str(e))
            inside(reach(t))
            pts = [tuple(p) for p in t["points"]]
            return lambda: self.driver.mark_crosses(pts, t["arm"])
        if kind == "check_lines":
            return self.driver.mark_check_lines
        raise AgentError(422, "test burn must be %s" % ", ".join(BURN_KINDS))

    def test_burn(self, kind: str, params: Optional[Dict] = None) -> Dict:
        """Fire a test pattern that needs no template: a line or point with a pen of what is loaded,
        crosses to measure the field, or the DLL's check pattern. Idle or Loaded (the job stays);
        Stop ends it like a mark, also while it is still being prepared. Not logged as a mark: no part
        is marked."""
        seq = self._stop_seq  # as in mark()
        with self._op():
            self._mark_seq = seq
            try:
                return self._test_burn(kind, params)
            finally:
                self._mark_seq = None

    def _test_burn(self, kind: str, params: Optional[Dict]) -> Dict:
        if self.test_mode:
            raise AgentError(409, self.TEST_MODE_REFUSAL)
        with self._lock:
            self._require(S.IDLE, S.LOADED)
            before = self.state
        fn = self._burn_call(kind, dict(params or {}))
        # A test burn has no template and no operator steps: it fires only with the door seen
        # closed. Without a door input the agent cannot see it, so it refuses.
        if not self.door_seen():
            raise AgentError(409, "no door input set (assign the door at the station): a test burn needs "
                                  "the door seen closed")
        self.inputs = self._dll(self.driver.read_inputs)
        if self.door_open() is not False:
            raise AgentError(409, self._door_refusal())
        self._check_laser_ready()
        with self._lock:
            if self.state != before:
                raise AgentError(409, "state changed to %s" % self.state)
            self._not_stopped()
            self._current_attempt = None
            self._stop_requested = False
            self._live_door_open = False
            self._live_closed_at = None
            burn_done = self._burn_done = threading.Event()
            self.state = S.MARKING
        log.info("state %s -> %s (test burn %s %s)", before, S.MARKING, kind, params or "")
        self._emit({"type": "state", **self.status()})
        if self.inputs_while_marking:
            threading.Thread(target=self._watch_inputs, args=(burn_done,), name="burn-inputs", daemon=True).start()
        not_fired = object()

        def work():
            # A Stop that came after the state went Marking but before the DLL started: the DLL
            # forgets a stop sent before the burn, so do not fire at all.
            if self._stop_requested or self._live_door_open:
                return not_fired
            try:
                self._cycle_output(True, "before test burn %s" % kind)   # the button box: as for a mark
                fn()
            except DriverError as e:
                if e.code in (-2, -3):  # this DLL or driver cannot: no fault, the board is fine
                    return e
                raise
            finally:
                if self._cycle_hold is None:   # else the camera still needs the door shut: cycle_hold ends it
                    self._cycle_output(False, "after test burn %s" % kind)
            return None

        try:
            try:
                out = self.worker.run(work, timeout=max(self.call_timeout, BURN_TIMEOUT))
            finally:
                burn_done.set()
                with self._lock:
                    if self._burn_done is burn_done:
                        self._burn_done = None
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
        door = self._live_door_open
        with self._lock:
            back = S.LOADED if before == S.LOADED and self.job is not None else S.IDLE
        self._set_state(back)
        if isinstance(out, DriverError):
            raise AgentError(501, str(out))
        if out is not_fired and not (door and not stopped):
            log.info("test burn %s stopped before it fired", kind)
            return {"kind": kind, "result": S.RESULT_STOPPED, "fired": False, **self.status()}
        if door and not stopped:
            # The door watch cut the laser: the pattern is not complete, so it is not "done".
            msg = "the door was opened during the test burn: the laser was cut off"
            log.warning("test burn %s interrupted: %s", kind, msg)
            return {"kind": kind, "result": "interrupted", "message": msg, **self.status()}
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
