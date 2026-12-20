"""Run the laser driver in a child process (risk table, spec section 11: "DLL hangs or crashes").

The agent talks to `ProcessDriver`, which forwards each call to a child process that loads
the real driver (MarkEzd.dll or the mock). If a call does not return in time the child is
killed: the operating system then frees the USB board, the agent goes to Error, and
Reset + Connect start a fresh child without restarting the agent. A DLL crash (access
violation) kills only the child and is reported the same way.

Three pipes connect the processes:
- the command pipe carries every call, in order, from the agent's single worker thread;
- the stop pipe carries only stop_mark, served by a second thread in the child, so Stop
  reaches the DLL while lmc1_Mark blocks (spec section 5);
- the inputs pipe carries only read_inputs_live (stop button and door while a mark runs), served
  by a third thread: if the DLL holds that read back until the mark ends, Stop still gets through.

Not verified on hardware: whether the board stops firing at once when the process holding
it is killed mid-mark. The emergency stop remains the primary means (section 8).
"""

from __future__ import annotations

import multiprocessing
import os
import threading
import time
from typing import Dict, List, Optional, Tuple

from .. import crashreport
from .drivers.base import Driver, DriverError, Entity, Pen, TestText, TextObject

# Codes for faults of the driver process itself (the DLL's own codes are >= 0).
HUNG = -10
DIED = -11
NOT_RUNNING = -12
LOAD_FAILED = -13  # the driver could not be made in the child (wrong Python, DLL missing, bad setting)
BURN_TIMEOUT = 120.0  # longest test burn, as the controller's

def _report_dll(signature: str, title: str) -> None:
    """A crash report (sent by the portal), with the last DLL calls."""
    d = crashreport.log_dir()
    calls = crashreport.tail_lines(os.path.join(d, "dll_calls.log"), 40) if d else ""
    trace = crashreport.tail_lines(os.path.join(d, "dll_trace.log"), 20) if d else ""
    crashreport.report("crash", title, "Last DLL calls (dll_calls.log):\n%s\n\nLast calls started "
                       "(dll_trace.log):\n%s" % (calls or "-", trace or "-"), signature=signature)


def _caps(driver) -> Dict:
    return {"stop": getattr(driver, "stop_supported", True), "layout": getattr(driver, "layout_supported", False),
            "red_light_modes": tuple(getattr(driver, "red_light_modes", ("frame",))),
            "entity": getattr(driver, "entity_supported", False)}


def _is_seh_crash(e: BaseException) -> bool:
    """ctypes turns a crash inside the DLL (access violation, stack overflow, ...) into
    OSError("exception: ..."). The process survives, but the DLL's memory may be corrupt."""
    return isinstance(e, OSError) and str(e).startswith("exception:")


def _reply(driver, fn):
    try:
        out = fn()
    except DriverError as e:
        return ("err", e.call, e.code, str(e), _caps(driver))
    except OSError as e:
        if _is_seh_crash(e):
            return ("crash", str(e))
        return ("err", "driver", -1, repr(e), _caps(driver))
    except Exception as e:  # noqa: BLE001 - everything must reach the agent
        return ("err", "driver", -1, repr(e), _caps(driver))
    return ("ok", out, _caps(driver))


class _UnloadedDriver:
    """Stands in for a driver that could not be made: every call fails with why. The child keeps
    serving the pipes, so the agent shows that reason instead of "driver process ended"."""

    stop_supported = True
    layout_supported = False
    red_light_modes = ("frame",)
    entity_supported = False

    def __init__(self, why: str):
        self.why = why

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def fail(*_a, **_kw):
            raise DriverError(name, LOAD_FAILED, "the laser driver could not be loaded: %s" % self.why)
        return fail


def child_main(cmd_conn, stop_conn, driver_name: str, kwargs: Dict, live_conn=None) -> None:
    """Entry point of the child process."""
    from .drivers import make_driver

    try:
        driver = make_driver(driver_name, **kwargs)
    except Exception as e:  # noqa: BLE001 - e.g. "run the agent with 32-bit Python": must reach connect()
        driver = _UnloadedDriver(str(e) or e.__class__.__name__)

    def stop_loop():
        while True:
            try:
                msg = stop_conn.recv()
            except (EOFError, OSError):
                # The agent is gone (ended, killed by End/Restart, crashed). Nobody else can stop
                # a mark or red light that is running now, and this process would keep holding
                # the board: stop the laser, then end.
                try:
                    driver.stop_mark()
                except BaseException:  # noqa: B902 - nothing may keep this process alive
                    pass
                time.sleep(0.5)
                os._exit(0)
            if msg == "stop":
                reply = _reply(driver, driver.stop_mark)
                if reply[0] == "crash":
                    reply = ("err", "stop_mark", DIED, reply[1], _caps(driver))
                stop_conn.send(reply)

    threading.Thread(target=stop_loop, name="stop", daemon=True).start()

    def live_loop():
        while True:
            try:
                seq = live_conn.recv()
                reply = _reply(driver, driver.read_inputs_live)
                # A crash is told as an error here; the next call on the command pipe ends the process.
                live_conn.send((seq, reply if reply[0] != "crash" else ("err", "read_inputs_live", -1, reply[1])))
            except (EOFError, OSError):
                return

    if live_conn is not None:
        threading.Thread(target=live_loop, name="inputs", daemon=True).start()

    while True:
        try:
            msg = cmd_conn.recv()
        except (EOFError, OSError):
            return
        kind = msg[0]
        if kind == "exit":
            return
        if kind == "call":
            _, name, args = msg
            cmd_conn.send(_reply(driver, lambda: getattr(driver, name)(*args)))
        elif kind == "setattr":  # test hook: drive the mock driver from tests
            _, name, value = msg
            setattr(driver, name, value)
            cmd_conn.send(("ok", None, _caps(driver)))


class ProcessDriver(Driver):
    def __init__(self, driver_name: str, driver_kwargs: Optional[Dict] = None, call_timeout: float = 30.0,
                 mark_timeout: float = 600.0, stop_timeout: float = 3.0):
        self.name = driver_name
        self.driver_name = driver_name
        self.driver_kwargs = dict(driver_kwargs or {})
        self.call_timeout = call_timeout
        self.mark_timeout = mark_timeout
        self.stop_timeout = stop_timeout
        self.stop_supported = True
        self.layout_supported = False  # known after the first call into the child
        self.red_light_modes = ("frame",)
        self.entity_supported = False
        self.starts = 0  # child processes started so far; more than 1 means a restart
        self._ctx = multiprocessing.get_context("spawn")  # same behaviour on Windows and in tests
        self._proc = None
        self._cmd = None
        self._stop = None
        self._stop_lock = threading.Lock()
        self._life_lock = threading.Lock()
        self._live = None
        self._live_lock = threading.Lock()
        # One request at a time on the command pipe: two threads sending and receiving at once would
        # mix up the replies. Every driver call is meant to come from the controller's worker anyway.
        self._cmd_lock = threading.Lock()
        self._live_seq = 0
        self.live_timeout = 1.0

    # -- process management --------------------------------------------------------

    @property
    def pid(self) -> Optional[int]:
        return self._proc.pid if self._proc is not None else None

    def alive(self) -> bool:
        return self._proc is not None and self._proc.is_alive()

    def _start(self) -> None:
        cmd_parent, cmd_child = self._ctx.Pipe()
        stop_parent, stop_child = self._ctx.Pipe()
        live_parent, live_child = self._ctx.Pipe()
        proc = self._ctx.Process(target=child_main, name="laser-driver",
                                 args=(cmd_child, stop_child, self.driver_name, self.driver_kwargs, live_child),
                                 daemon=True)
        proc.start()
        cmd_child.close()
        stop_child.close()
        live_child.close()
        self._proc, self._cmd, self._stop, self._live = proc, cmd_parent, stop_parent, live_parent
        self.starts += 1

    def kill(self) -> None:
        """End the child at once. The OS releases the board it held."""
        with self._life_lock:
            proc = self._proc
            self._proc = None
            for conn in (self._cmd, self._stop, self._live):
                try:
                    if conn is not None:
                        conn.close()
                except OSError:
                    pass
            self._cmd = self._stop = self._live = None
        if proc is not None and proc.is_alive():
            proc.kill()
            proc.join(5)

    def _request(self, msg, timeout: float, call: str):
        with self._cmd_lock:
            return self._request_locked(msg, timeout, call)

    def _request_locked(self, msg, timeout: float, call: str):
        conn, proc = self._cmd, self._proc
        if conn is None or proc is None or not proc.is_alive():
            raise DriverError(call, NOT_RUNNING, "driver process not running; reset and connect")
        try:
            conn.send(msg)
            if not conn.poll(timeout):
                self.kill()
                _report_dll("dll-hung-%s" % call, "laser DLL hung in %s: no answer within %.0f s; driver process killed"
                            % (call, timeout))
                raise DriverError(call, HUNG, "no answer within %.0f s; driver process killed" % timeout)
            reply = conn.recv()
        except (EOFError, OSError, BrokenPipeError):
            code = proc.exitcode
            self.kill()
            _report_dll("dll-ended-%s" % call, "laser driver process ended during %s (exit code %s)"
                        % (call, crashreport.describe_exit(code)))
            raise DriverError(call, DIED, "driver process ended (exit code %s)" % code)
        if reply[0] == "crash":
            # Never call into a DLL that just crashed: end the process that holds it.
            self.kill()
            _report_dll("dll-crash-%s" % call, "laser DLL crashed in %s (%s); driver process killed" % (call, reply[1]))
            raise DriverError(call, DIED, "DLL crashed (%s); driver process killed" % reply[1])
        self.stop_supported = reply[-1]["stop"]
        self.layout_supported = reply[-1]["layout"]
        self.red_light_modes = tuple(reply[-1].get("red_light_modes") or ("frame",))
        self.entity_supported = bool(reply[-1].get("entity"))
        if reply[0] == "err":
            _, ecall, code, message, _s = reply
            raise DriverError(ecall, code, message.split(": ", 1)[-1] if ": " in message else message)
        return reply[1]

    def _call(self, name: str, *args, timeout: Optional[float] = None):
        return self._request(("call", name, args), timeout or self.call_timeout, name)

    def set_child_attr(self, name: str, value) -> None:
        """Test hook: set an attribute on the driver inside the child."""
        self._request(("setattr", name, value), self.call_timeout, "setattr")

    # -- Driver ---------------------------------------------------------------------

    def initialise(self) -> None:
        with self._life_lock:
            if not self.alive():
                self._start()
        self._call("initialise")

    def close(self) -> None:
        if not self.alive():
            self.kill()
            return
        try:
            self._call("close")
            self._cmd.send(("exit",))
            self._proc.join(5)
        except (DriverError, OSError, AttributeError):
            pass
        self.kill()

    def load_ezd(self, path: str) -> None:
        self._call("load_ezd", path)

    def new_file(self) -> None:
        self._call("new_file")

    def make_test_file(self, path: str, objects: List[TestText]) -> None:
        self._call("make_test_file", path, objects)

    def text_objects(self) -> List[TextObject]:
        return self._call("text_objects")

    def name_unnamed_texts(self, prefix: str = "T") -> List[str]:
        return self._call("name_unnamed_texts", prefix)

    def entities(self) -> List[Entity]:
        return self._call("entities")

    def curves(self):
        return self._call("curves")

    def save_ezd(self, path: str) -> None:
        self._call("save_ezd", path)

    def add_file(self, path: str, name: str, x: float, y: float, align: int, ratio: float, pen: int,
                 hatch: bool) -> None:
        self._call("add_file", path, name, float(x), float(y), int(align), float(ratio), int(pen), bool(hatch))

    def move_entity(self, name: str, dx: float, dy: float) -> None:
        self._call("move_entity", name, float(dx), float(dy))

    def rotate_entity(self, name: str, cx: float, cy: float, angle_deg: float) -> None:
        self._call("rotate_entity", name, float(cx), float(cy), float(angle_deg))

    def scale_entity(self, name: str, cx: float, cy: float, sx: float, sy: float) -> None:
        self._call("scale_entity", name, float(cx), float(cy), float(sx), float(sy))

    def entity_box(self, name: str):
        return self._call("entity_box", name)

    def delete_entity(self, name: str) -> None:
        self._call("delete_entity", name)

    def rename_entity(self, name: str, new: str) -> None:
        self._call("rename_entity", name, new)

    def name_entity(self, index: int, new: str) -> None:
        self._call("name_entity", int(index), new)

    def set_entity_pen(self, name: str, pen: int) -> None:
        self._call("set_entity_pen", name, int(pen))

    def add_text(self, name: str, text: str, x: float, y: float, align: int = 8, pen: int = 0) -> None:
        self._call("add_text", name, text, float(x), float(y), int(align), int(pen))

    def pen(self, no: int) -> Pen:
        return self._call("pen", int(no))

    def set_pen(self, no: int, params) -> None:
        self._call("set_pen", int(no), dict(params))

    def set_text(self, name: str, value: str) -> None:
        self._call("set_text", name, value)

    def check_text(self, value: str) -> Optional[str]:
        return self._call("check_text", value)

    def preview_image(self, width: int = 600, height: int = 400) -> Optional[Tuple[bytes, str]]:
        return self._call("preview_image", width, height)

    def layout_center(self):
        c = self._call("layout_center")
        return tuple(c) if c else None

    def set_offset(self, dx: float, dy: float, angle_deg: float = 0.0, cx: float = 0.0, cy: float = 0.0) -> None:
        self._call("set_offset", float(dx), float(dy), float(angle_deg), float(cx), float(cy))

    def red_light_once(self, mode: str = "frame", entity: Optional[str] = None) -> None:
        self._call("red_light_once", mode, entity)

    def mark(self) -> Optional[bool]:
        return self._call("mark", timeout=self.mark_timeout)

    def mark_entity(self, name: str) -> Optional[bool]:
        return self._call("mark_entity", name, timeout=self.mark_timeout)

    def board_info(self) -> Dict:
        return self._call("board_info")

    def fonts(self) -> List[Dict]:
        return self._call("fonts")

    def set_pen_disabled(self, no: int, disabled: bool) -> None:
        self._call("set_pen_disabled", int(no), bool(disabled))

    def mark_line(self, x1: float, y1: float, x2: float, y2: float, pen: int) -> None:
        self._call("mark_line", float(x1), float(y1), float(x2), float(y2), int(pen), timeout=self._burn_timeout)

    def mark_point(self, x: float, y: float, ms: float, pen: int) -> None:
        self._call("mark_point", float(x), float(y), float(ms), int(pen), timeout=self._burn_timeout)

    def mark_crosses(self, points, half: float) -> None:
        self._call("mark_crosses", [(float(x), float(y)) for x, y in points], float(half), timeout=self._burn_timeout)

    def mark_check_lines(self) -> None:
        self._call("mark_check_lines", timeout=self._burn_timeout)

    @property
    def _burn_timeout(self) -> float:
        # A test burn is short; a DLL dialog (e.g. its "FindParam Error" box) must not hold it for long.
        return min(self.mark_timeout, BURN_TIMEOUT)

    def stop_mark(self) -> None:
        with self._stop_lock:
            conn = self._stop
            if conn is None or not self.alive():
                return  # nothing is running in a dead child
            try:
                conn.send("stop")
                if not conn.poll(self.stop_timeout):
                    # The DLL does not even answer Stop: end the process holding the board.
                    self.kill()
                    raise DriverError("stop_mark", HUNG, "stop not answered; driver process killed")
                reply = conn.recv()
            except (EOFError, OSError, BrokenPipeError):
                return  # the child died: it is not marking any more
            if reply[0] == "err" and reply[2] == DIED:
                # lmc1_StopMark crashed: the mark may still run in that DLL. The controller takes
                # DIED as "process killed, laser stopped with it", so make that true.
                self.kill()
                raise DriverError("stop_mark", DIED, "%s; driver process killed" % reply[3])
        if reply[0] == "err":
            _, ecall, code, message, _s = reply
            raise DriverError(ecall, code, message)

    def read_inputs(self) -> int:
        return self._call("read_inputs")

    def read_inputs_live(self) -> int:
        """Over the inputs pipe, from a second thread while a mark runs. No answer in time is no
        reason to end the process (the mark is fine): the caller just stops watching."""
        with self._live_lock:
            conn = self._live
            if conn is None or not self.alive():
                raise DriverError("read_inputs_live", NOT_RUNNING, "driver process not running")
            try:
                self._live_seq += 1
                seq = self._live_seq
                conn.send(seq)
                deadline = time.monotonic() + self.live_timeout
                while True:
                    if not conn.poll(max(0.0, deadline - time.monotonic())):
                        raise DriverError("read_inputs_live", -3, "no answer within %.0f s while marking"
                                          % self.live_timeout)
                    got, reply = conn.recv()
                    if got == seq:  # an answer that came too late for an earlier call is dropped
                        break
            except (EOFError, OSError, BrokenPipeError, ValueError):
                raise DriverError("read_inputs_live", DIED, "driver process ended")
        if reply[0] == "err":
            raise DriverError(reply[1], reply[2], reply[3])
        return reply[1]

    def read_outputs(self) -> int:
        return self._call("read_outputs")

    def write_outputs(self, value: int) -> None:
        self._call("write_outputs", value)
