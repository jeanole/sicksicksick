"""Everything the console window shows, also in the log folder; and a message with the logs when
something crashes.

Files in the log folder (data\\logs), per process (NAME: portal or agent):

- NAME-console.log: a copy of what the process writes to its console window: the log lines, the
  request lines of the web server, print(), tracebacks Python prints itself. The Logs page shows
  it, so nothing seen in the window is missing there.
- NAME-crash.log: where Python writes the stacks of all threads when the process dies of a fatal
  error (an access violation in a DLL, ...): nothing else can write anything at that moment. Every
  start writes a "started" line; anything after the last one is the dump of a crash.
- reports\\: crash reports waiting to be sent, one JSON file each. Any process writes them; the
  portal sends them (settings "report": email and/or webhook) with the newest logs attached.

What counts as a crash report:
- crash: the agent ended unexpectedly, the laser DLL crashed or hung, a fatal error dump from the
  previous run, an exception nothing caught (main program or a thread);
- error: an error logged with a traceback (a request that failed with 500, a background loop):
  sent only with report.errors = true.

The same problem is written at most once per 10 minutes per process and sent at most once per
6 hours; at most one message per 10 minutes and 20 a day, several problems in one message.
"""

from __future__ import annotations

import asyncio
import copy
import datetime
import faulthandler
import hashlib
import base64
import io
import itertools
import json
import logging
import os
import re
import socket
import sys
import threading
import time
import traceback
import urllib.parse
import uuid
import zipfile
from typing import Dict, List, Optional, Tuple

from . import __version__

log = logging.getLogger("laserportal.report")

SPOOL = "reports"
SPOOL_MAX = 300  # pending reports kept while nothing can be sent (oldest go first)
DONE_KEEP = 100  # sent ones kept in reports\sent for looking up
REPEAT_WINDOW = 600.0  # the same problem is written again at most every 10 minutes (per process)
DEDUP_SECONDS = 6 * 3600.0  # ... and sent again at most every 6 hours
MIN_INTERVAL = 600.0  # at most one message per 10 minutes
MAX_PER_DAY = 20
FIRST_WAIT = 20.0  # after the start: reports of the start (agent, dumps) come together in one message
LOG_TAIL_BYTES = 2 * 1024 * 1024  # of every log file in the attachment
ZIP_RAW_MAX = 16 * 1024 * 1024  # all files together, before packing
DETAILS_MAX = 20000

_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_STAMP = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}")
_STARTED = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} INFO \S+ started \(pid \d+")
_LOG_NAME = re.compile(r"^[A-Za-z0-9_\-]+\.log$")

# Windows exit codes worth a name in the report.
EXIT_CODES = {
    0xC0000005: "access violation",
    0xC00000FD: "stack overflow",
    0xC0000409: "stack buffer overrun",
    0xC0000374: "heap corruption",
    0xC000001D: "illegal instruction",
    0xC0000094: "integer division by zero",
    0xC0000135: "a DLL was not found",
    0xC0000142: "a DLL could not start",
    0xC0000017: "out of memory",
}
# Ends that are no crash: Ctrl+C or the console window closed (Windows), stopped by a signal (Linux).
QUIET_EXIT_CODES = {0, 0xC000013A, -2, -15, -9}

_installed: Dict = {}
_recent: Dict[str, List[float]] = {}  # signature -> [last written, times left out since]
_recent_lock = threading.Lock()
_counter = itertools.count()
_sender: Optional["Sender"] = None
_stopped_sender: Optional["Sender"] = None  # the last one stopped: see flush()


# --------------------------------------------------------------------------- console copy

class ConsoleFile:
    """A log file that takes raw console text; moved to .1 (up to .3) at MAX_BYTES.

    Lines without a time of their own (request lines, print) get one, so the Logs page can sort and
    filter them; the lines of a traceback stay with the line it started with."""

    def __init__(self, path: str, max_bytes: int = 5_000_000, backups: int = 3):
        self.path = path
        self.max_bytes = max_bytes
        self.backups = backups
        self.lock = threading.RLock()
        self.f = None
        self.line_start = True
        self.in_traceback = False

    def write(self, text: str) -> None:
        if not text:
            return
        try:
            with self.lock:
                if self.f is None:
                    self.f = open(self.path, "a", encoding="utf-8", errors="replace")
                self.f.write(self._stamped(_ANSI.sub("", text)))
                self.f.flush()
                if self.f.tell() > self.max_bytes:
                    self._rotate()
        except Exception:  # noqa: BLE001 - the console copy must never break the program
            pass

    def _stamped(self, text: str) -> str:
        out = []
        for piece in text.splitlines(True):
            if self.line_start and piece.strip():
                indented = piece[0] in " \t"
                if self.in_traceback and not indented:
                    self.in_traceback = False  # "ValueError: ...": the last line of a traceback
                elif not indented and not _STAMP.match(piece):
                    self.in_traceback = piece.startswith("Traceback (most recent call last)")
                    piece = time.strftime("%Y-%m-%d %H:%M:%S ") + piece
            out.append(piece)
            self.line_start = piece.endswith(("\n", "\r"))
        return "".join(out)

    def _rotate(self) -> None:
        try:
            self.f.close()
        except OSError:
            pass
        self.f = None
        try:
            for i in range(self.backups - 1, 0, -1):
                src = "%s.%d" % (self.path, i)
                if os.path.exists(src):
                    os.replace(src, "%s.%d" % (self.path, i + 1))
            os.replace(self.path, self.path + ".1")
        except OSError:  # open elsewhere (the Logs page reading it on Windows): next time
            pass


class TeeStream:
    """sys.stdout / sys.stderr: everything still goes to the console, and a copy to a file."""

    def __init__(self, stream, sink: ConsoleFile):
        self._stream = stream
        self._sink = sink

    def write(self, s):
        n = len(s) if isinstance(s, str) else 0
        if self._stream is not None:
            try:
                n = self._stream.write(s)
            except Exception:  # noqa: BLE001 - console closed or broken: the file still gets it
                pass
        if isinstance(s, str):
            self._sink.write(s)
        return n

    def flush(self):
        if self._stream is not None:
            try:
                self._stream.flush()
            except Exception:  # noqa: BLE001
                pass

    def isatty(self):
        try:
            return bool(self._stream is not None and self._stream.isatty())
        except Exception:  # noqa: BLE001
            return False

    def __getattr__(self, name):
        if self._stream is None:
            raise AttributeError(name)
        return getattr(self._stream, name)


def capture_console(log_dir: str, name: str) -> None:
    """Copy this process's console output to NAME-console.log. Call before logging.basicConfig, so
    that the log lines written to the console are in the copy as well."""
    if _installed.get("console"):
        return
    os.makedirs(log_dir, exist_ok=True)
    sink = ConsoleFile(os.path.join(log_dir, name + "-console.log"))
    sys.stdout = TeeStream(sys.stdout, sink)
    sys.stderr = TeeStream(sys.stderr, sink)
    _installed["console"] = sink


def uvicorn_log_config() -> Dict:
    """uvicorn's logging, but its own messages (start, "Exception in ASGI application") go through
    the program's log: into portal.log / agent.log and to the crash reports. The request lines stay
    on the console only (and in the console copy): the portal asks the agent every few seconds."""
    from uvicorn.config import LOGGING_CONFIG

    c = copy.deepcopy(LOGGING_CONFIG)
    c["loggers"]["uvicorn"] = {"level": "INFO", "propagate": True}
    return c


# --------------------------------------------------------------------------- catching crashes

def install(log_dir: str, name: str, check_previous: bool = True) -> None:
    """Crash reports for this process (after logging.basicConfig).

    CHECK_PREVIOUS: report a fatal error dump left by the previous run of NAME (not for the agent
    under 'run': the portal looks at it as soon as the agent ends)."""
    if _installed.get("dir"):
        return
    os.makedirs(os.path.join(log_dir, SPOOL), exist_ok=True)
    _installed.update(dir=log_dir, name=name)
    crash_path = os.path.join(log_dir, name + "-crash.log")
    if check_previous:
        dump = last_dump(crash_path)
        if dump:
            report("crash", "%s ended with a fatal error (found at the next start)" % name, dump,
                   signature="%s-fatal-dump" % name)
    _shorten(crash_path, 1_000_000)
    try:
        f = open(crash_path, "a", encoding="utf-8")
        f.write("%s INFO %s started (pid %d, version %s)\n"
                % (time.strftime("%Y-%m-%d %H:%M:%S"), name, os.getpid(), __version__))
        f.flush()
        faulthandler.enable(file=f, all_threads=True)
        _installed["crash_file"] = f  # stays open: faulthandler writes to it when the process dies
    except (OSError, RuntimeError, ValueError) as e:
        log.warning("no fatal error dump for %s: %s", name, e)
    sys.excepthook = _excepthook
    threading.excepthook = _thread_excepthook
    logging.captureWarnings(True)
    logging.getLogger().addHandler(ReportHandler())


def log_dir() -> str:
    """The log folder of this process's crash reports ("" when they are not set up)."""
    return _installed.get("dir") or ""


def _shorten(path: str, limit: int) -> None:
    """A crash file over LIMIT bytes becomes .1 (one older copy kept)."""
    try:
        if os.path.getsize(path) > limit:
            os.replace(path, path + ".1")
    except OSError:
        pass


def last_dump(path: str) -> str:
    """What was written to a crash file after its last "started" line: a fatal error dump, or ""."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - 1_000_000))
            text = f.read().decode("utf-8", errors="replace")
    except OSError:
        return ""
    lines = text.splitlines()
    starts = [i for i, ln in enumerate(lines) if _STARTED.match(ln)]
    after = lines[starts[-1] + 1:] if starts else lines
    return "\n".join(after).strip()[-DETAILS_MAX:]


def tail_lines(path: str, n: int = 150, max_bytes: int = 512 * 1024) -> str:
    """The last N lines of a text file ("" if there is none)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            text = f.read().decode("utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.splitlines()[-n:])


def describe_exit(code) -> str:
    """'3221225477 = 0xC0000005, access violation'."""
    if code is None:
        return "unknown"
    if -64 <= code < 0 and sys.platform != "win32":
        return "%d (signal %d)" % (code, -code)
    u = code & 0xFFFFFFFF
    if u >= 0x80000000:
        what = EXIT_CODES.get(u)
        return "%d = 0x%08X%s" % (code, u, ", " + what if what else "")
    return str(code)


def quiet_exit(code) -> bool:
    """An end that is no crash (closed, Ctrl+C, stopped)."""
    return code is None or code in QUIET_EXIT_CODES or (code & 0xFFFFFFFF) in QUIET_EXIT_CODES


def _excepthook(tp, value, tb):
    if issubclass(tp, KeyboardInterrupt):
        sys.__excepthook__(tp, value, tb)
        return
    if getattr(value, "_laserportal_reported", False):
        return  # report_exception logged it, traceback included
    logging.getLogger("laserportal").critical("unhandled exception, the program ends", exc_info=(tp, value, tb))


def _thread_excepthook(args):
    if args.exc_type is SystemExit:
        return
    name = args.thread.name if args.thread is not None else "?"
    logging.getLogger("laserportal").error("unhandled exception in thread %s; the thread has ended", name,
                                           exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
                                           extra={"crash": True})


class ReportHandler(logging.Handler):
    """Turns log records into crash reports: CRITICAL, records marked crash=True, and (as "error")
    every ERROR with a traceback."""

    def __init__(self):
        super().__init__(logging.ERROR)
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))

    def emit(self, record):
        if record.name.startswith("laserportal.report"):
            return  # sending failed: never a report about the reports
        crash = bool(getattr(record, "crash", False)) or record.levelno >= logging.CRITICAL
        if not crash and not record.exc_info:
            return
        if record.name == "uvicorn.error" and record.exc_info and isinstance(record.exc_info[1], asyncio.CancelledError):
            return  # the program closes and a page's live stream is cut off: nothing went wrong
        try:
            text = self.format(record)
            title = record.getMessage().splitlines()[0][:200] if record.getMessage() else record.name
            if record.exc_info and record.exc_info[1] is not None:
                title += ": %s" % _exc_line(record.exc_info[1])
            report("crash" if crash else "error", title, text, signature=_signature(record.name, record.exc_info,
                                                                                    record.getMessage()))
        except Exception:  # noqa: BLE001
            pass


def _exc_line(e: BaseException) -> str:
    s = "".join(traceback.format_exception_only(type(e), e)).strip().splitlines()
    return (s[-1] if s else type(e).__name__)[:200]


def _signature(where: str, exc_info, message: str = "") -> str:
    """The same problem gets the same signature: where it was logged, the exception's type and the
    innermost line of the program's own code (or the message, without numbers, if there is none)."""
    parts = [where]
    if exc_info and exc_info[0] is not None:
        parts.append(exc_info[0].__name__)
        frames = traceback.extract_tb(exc_info[2]) if exc_info[2] is not None else []
        own = [f for f in frames if "laserportal" in f.filename] or frames
        if own:
            parts.append("%s:%s" % (os.path.basename(own[-1].filename), own[-1].lineno))
    else:
        parts.append(re.sub(r"\d+", "#", message)[:120])
    return hashlib.sha1("|".join(parts).encode("utf-8", "replace")).hexdigest()[:16]


def report(kind: str, title: str, details: str = "", signature: Optional[str] = None,
           process: Optional[str] = None, log_dir: Optional[str] = None) -> Optional[str]:
    """Queue a crash report for sending (KIND: "crash" or "error"). Never raises; nothing happens
    when crash reports are not set up in this process (tests, tools)."""
    d = log_dir or _installed.get("dir")
    if not d:
        return None
    try:
        sig = signature or _signature(title, None, title)
        now = time.time()
        with _recent_lock:
            last = _recent.get(sig)
            if last is not None and now - last[0] < REPEAT_WINDOW:
                last[1] += 1
                return None
            repeated = last[1] if last is not None else 0
            _recent[sig] = [now, 0]
        if repeated:
            details = (details or "") + "\n\n(The same problem %d more time(s) before this, not written separately.)" % repeated
        spool = os.path.join(d, SPOOL)
        os.makedirs(spool, exist_ok=True)
        # Full (nothing can be sent, or no way of sending is set up): the oldest go, so what happens
        # now is still written down. Sorted by name = by time.
        waiting = sorted(n for n in os.listdir(spool) if n.endswith(".json") and n != "state.json")
        for n in waiting[:max(0, len(waiting) - SPOOL_MAX + 1)]:
            try:
                os.remove(os.path.join(spool, n))
            except OSError:
                pass
        rec = {"time": now, "kind": kind, "title": (title or "")[:300], "details": (details or "")[-DETAILS_MAX:],
               "process": process or _installed.get("name") or "?", "pid": os.getpid(), "version": __version__,
               "host": socket.gethostname(), "signature": sig}
        # Sorted by name = in the order they happened.
        path = os.path.join(spool, "%s.%06d-%d-%04d-%s.json" % (
            time.strftime("%Y%m%d-%H%M%S", time.localtime(now)), int(now % 1 * 1e6), os.getpid(),
            next(_counter) % 10000, uuid.uuid4().hex[:4]))
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False, indent=1)
        os.replace(path + ".tmp", path)
        return path
    except Exception:  # noqa: BLE001 - reporting must never break what it reports on
        return None


def report_exception(what: str, e: BaseException) -> None:
    """An exception that ends the program: logged (and so reported) once, then sent if a sender runs."""
    if not _installed.get("dir"):
        return
    logging.getLogger("laserportal").critical("%s: the program ends with an error", what,
                                              exc_info=(type(e), e, e.__traceback__))
    try:
        e._laserportal_reported = True  # the excepthook does not log it a second time
    except Exception:  # noqa: BLE001
        pass
    flush()


def flush(timeout: float = 20.0) -> None:
    """Send what is waiting now, if this process sends reports (the program is about to end)."""
    # Also the sender that was just stopped: an error that ends the portal passes run_portal's
    # clean-up (which stops it) before it is reported, and the next start may fail the same way.
    s = _sender or _stopped_sender
    if s is None:
        return
    t = threading.Thread(target=lambda: s.cycle(force=True), name="report-flush", daemon=True)
    t.start()
    t.join(timeout)


# --------------------------------------------------------------------------- sending

def _as_list(v) -> List[str]:
    if isinstance(v, str):
        v = v.replace(";", ",").split(",")
    return [str(x).strip() for x in (v or []) if str(x).strip()]


CHANNELS = ("email", "webhook", "ntfy", "telegram", "github", "folder")
SECRET_SETTINGS = ("smtp_password", "email_api_key", "ntfy_token", "telegram_bot_token", "github_token")


def report_secrets(settings: Dict) -> List[str]:
    """Values of the "report" settings that no log or report may show. Webhook and ntfy URLs hold
    their secret in the address itself."""
    s = settings or {}
    return [str(s.get(k)) for k in SECRET_SETTINGS + ("webhook_url", "ntfy_url") if s.get(k)]


def _cut(text: str, n: int) -> str:
    return text if len(text) <= n else text[:n - 2] + " …"


class HTTPFailure(RuntimeError):
    def __init__(self, code: int, text: str):
        super().__init__("HTTP %d %s" % (code, text))
        self.code = code


def _http(url: str, data=None, headers: Optional[Dict] = None, method: str = "POST", timeout: float = 60) -> bytes:
    """One request (through the proxy Windows has set, if any); a dict is sent as JSON. Fails with
    the service's own answer, which says what is wrong ("chat not found", "Bad credentials")."""
    import urllib.error
    import urllib.request

    headers = dict(headers or {})
    if isinstance(data, dict):
        data = json.dumps(data).encode("utf-8")
        headers.setdefault("Content-Type", "application/json")
    headers.setdefault("User-Agent", "sickshitserver/%s" % __version__)
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        said = ""
        try:
            said = e.read().decode("utf-8", "replace")
            j = json.loads(said)
            if isinstance(j, dict):
                said = j.get("description") or j.get("message") or j.get("error") or said
        except Exception:  # noqa: BLE001
            said = said or str(e.reason or "")
        raise HTTPFailure(e.code, _cut(re.sub(r"\s+", " ", str(said)), 300))


def _multipart(fields: Dict[str, str], files: List[Tuple[str, str, bytes]]) -> Tuple[bytes, str]:
    boundary = "----sickshitserver" + uuid.uuid4().hex
    out = io.BytesIO()
    for k, v in fields.items():
        out.write(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n' % (boundary, k)).encode("utf-8"))
        out.write(str(v).encode("utf-8") + b"\r\n")
    for field, name, content in files:
        out.write(('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\n'
                   'Content-Type: application/zip\r\n\r\n' % (boundary, field, name)).encode("utf-8"))
        out.write(content + b"\r\n")
    out.write(("--%s--\r\n" % boundary).encode("utf-8"))
    return out.getvalue(), "multipart/form-data; boundary=" + boundary


class Sender:
    """Sends the waiting reports every way set up (settings "report"); runs in the portal."""

    def __init__(self, settings: Dict, log_dir: str, secrets: Optional[List[str]] = None,
                 extra_logs: Optional[List[str]] = None, where: str = ""):
        s = dict(settings or {})
        g = lambda k, d="": (str(s.get(k) or d)).strip()  # noqa: E731
        self.email_to = _as_list(s.get("email_to"))
        self.email_service = g("email_service", "smtp").lower()
        self.email_from = g("email_from")
        self.email_api_key = g("email_api_key")
        self.smtp_host = g("smtp_host")
        self.smtp_port = int(s.get("smtp_port") or 587)
        self.smtp_security = g("smtp_security", "starttls").lower()
        self.smtp_user = g("smtp_user")
        self.smtp_password = s.get("smtp_password") or ""
        self.webhook_url = g("webhook_url")
        self.ntfy_url = g("ntfy_url").rstrip("/")
        self.ntfy_token = g("ntfy_token")
        self.telegram_bot_token = g("telegram_bot_token")
        self.telegram_chat_id = g("telegram_chat_id")
        self.github_repo = g("github_repo").strip("/")
        self.github_token = g("github_token")
        self.folder = g("folder")
        self.errors = bool(s.get("errors", True))
        self.log_dir = log_dir
        self.spool = os.path.join(log_dir, SPOOL)
        self.done = os.path.join(self.spool, "sent")
        self.secrets = [x for x in (secrets or []) + report_secrets(s) if x]
        self.extra_logs = [p for p in (extra_logs or []) if p]
        self.where = where
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

    # -- set up? ------------------------------------------------------------------------

    def email_ready(self) -> bool:
        if not self.email_to:
            return False
        return bool(self.smtp_host) if self.email_service == "smtp" else bool(self.email_api_key)

    def channels(self) -> List[str]:
        """The ways that are set up, in the order they are tried."""
        ready = {"email": self.email_ready(), "webhook": bool(self.webhook_url), "ntfy": bool(self.ntfy_url),
                 "telegram": bool(self.telegram_bot_token and self.telegram_chat_id),
                 "github": bool(self.github_repo and self.github_token), "folder": bool(self.folder)}
        return [c for c in CHANNELS if ready[c]]

    def configured(self) -> bool:
        return bool(self.channels())

    def _target(self, channel: str) -> str:
        host = lambda u: re.sub(r"^(https?://[^/]+).*$", r"\1/…", u)  # noqa: E731 - the rest is a secret
        return {"email": lambda: ", ".join(self.email_to) + ("" if self.email_service == "smtp"
                                                             else " (via %s)" % self.email_service),
                "webhook": lambda: "webhook " + host(self.webhook_url),
                "ntfy": lambda: "ntfy " + host(self.ntfy_url),
                "telegram": lambda: "Telegram chat %s" % self.telegram_chat_id,
                "github": lambda: "GitHub issues of %s" % self.github_repo,
                "folder": lambda: "folder %s" % self.folder}[channel]()

    def targets(self) -> str:
        return ", ".join(self._target(c) for c in self.channels())

    # -- the loop -------------------------------------------------------------------------

    def start(self) -> "Sender":
        global _sender
        _sender = self
        self._thread = threading.Thread(target=self._loop, name="crash-reports", daemon=True)
        self._thread.start()
        if not self.configured():
            log.info("crash reports: no way of sending set up (settings \"report\"); kept in %s", self.spool)
        return self

    def stop(self) -> None:
        global _sender, _stopped_sender
        self._stop.set()
        if _sender is self:
            _sender = None
            _stopped_sender = self  # flush() can still send through it

    def _loop(self) -> None:
        if self._stop.wait(FIRST_WAIT):
            return
        while True:
            try:
                self.cycle()
            except Exception as e:  # noqa: BLE001
                log.warning("crash reports: %s", e)
            if self._stop.wait(30):
                return

    # -- state ----------------------------------------------------------------------------

    def _state_path(self) -> str:
        return os.path.join(self.spool, "state.json")

    def _load_state(self) -> Dict:
        try:
            with open(self._state_path(), encoding="utf-8") as f:
                st = json.load(f)
            return st if isinstance(st, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_state(self, st: Dict) -> None:
        try:
            with open(self._state_path() + ".tmp", "w", encoding="utf-8") as f:
                json.dump(st, f, indent=1)
            os.replace(self._state_path() + ".tmp", self._state_path())
        except OSError:
            pass

    def pending(self) -> List[Tuple[str, Dict]]:
        out = []
        try:
            names = sorted(n for n in os.listdir(self.spool) if n.endswith(".json") and n != "state.json")
        except OSError:
            return out
        for n in names:
            p = os.path.join(self.spool, n)
            try:
                with open(p, encoding="utf-8") as f:
                    rec = json.load(f)
                if isinstance(rec, dict):
                    out.append((p, rec))
                    continue
            except (OSError, ValueError):
                pass
            self._move_done([p])  # unreadable: out of the way
        return out

    def _move_done(self, paths: List[str]) -> None:
        os.makedirs(self.done, exist_ok=True)
        for p in paths:
            try:
                os.replace(p, os.path.join(self.done, os.path.basename(p)))
            except OSError:
                try:
                    os.remove(p)
                except OSError:
                    pass
        try:
            old = sorted(os.listdir(self.done))
            for n in old[:-DONE_KEEP]:
                os.remove(os.path.join(self.done, n))
        except OSError:
            pass

    def cycle(self, force: bool = False, now: Optional[float] = None) -> Optional[str]:
        """Send what is waiting, if allowed now. Returns what happened (for tests and the log)."""
        with self._lock:
            return self._cycle(force, time.time() if now is None else now)

    def _cycle(self, force: bool, now: float) -> Optional[str]:
        pending = self.pending()
        if not pending:
            return None
        if not self.configured():
            if len(pending) > SPOOL_MAX:
                self._move_done([p for p, _r in pending[:len(pending) - SPOOL_MAX]])
            return "not configured"
        st = self._load_state()
        today = datetime.date.fromtimestamp(now).isoformat()
        if st.get("day") != today:
            st["day"], st["count"] = today, 0
        if not force and (now < float(st.get("next", 0)) or int(st.get("count", 0)) >= MAX_PER_DAY):
            return "waiting"
        sent = {k: v for k, v in (st.get("sent") or {}).items() if now - float(v) < DEDUP_SECONDS}
        repeats = dict(st.get("repeats") or {})
        skipped = [p for p, r in pending if r.get("kind") == "error" and not self.errors]
        use = [(p, r) for p, r in pending if p not in skipped]
        fresh: List[List] = []  # [record, how many, paths]
        by_sig: Dict[str, List] = {}
        again = []
        for p, r in use:
            sig = str(r.get("signature") or "")
            if sig in by_sig:
                by_sig[sig][1] += 1
                by_sig[sig][2].append(p)
            elif sig and sig in sent:
                again.append(p)
                rep = repeats.setdefault(sig, {"n": 0, "title": r.get("title", ""), "process": r.get("process", "")})
                rep["n"] += 1
            else:
                item = [r, 1, [p]]
                by_sig[sig] = item
                fresh.append(item)
        if not fresh:
            self._move_done(skipped + again)
            st["sent"], st["repeats"] = sent, repeats
            self._save_state(st)
            return "only repeats"
        subject, body = self.compose(fresh, repeats)
        try:
            self.deliver(subject, body, self.zip_logs())
        except Exception as e:  # noqa: BLE001
            fails = int(st.get("fails", 0)) + 1
            st["fails"], st["next"] = fails, now + min(300.0 * 2 ** (fails - 1), 3600.0)
            self._save_state(st)
            log.warning("crash report not sent to %s (next try in %.0f min): %s", self.targets(),
                        (st["next"] - now) / 60, e)
            return "failed: %s" % e
        for r, _n, _ps in fresh:
            sent[str(r.get("signature") or "")] = now
        st.update(sent=sent, repeats={}, fails=0, next=now + MIN_INTERVAL, count=int(st.get("count", 0)) + 1,
                  last=now)
        self._save_state(st)
        self._move_done(skipped + again + [p for _r, _n, ps in fresh for p in ps])
        log.info("crash report sent to %s: %s", self.targets(), subject)
        return "sent"

    # -- the message ----------------------------------------------------------------------

    def compose(self, items: List[List], repeats: Optional[Dict] = None, copy: bool = False) -> Tuple[str, str]:
        """(subject, text). COPY: for the person to send it themselves (the zip is not attached)."""
        first = items[0][0]
        host = first.get("host") or socket.gethostname()
        version = first.get("version") or __version__
        subject = "SickShitServer %s on %s: %s" % (version, host, first.get("title", "problem"))
        if len(items) > 1:
            subject += " (+%d more)" % (len(items) - 1)
        lines = ["SickShitServer %s on %s%s" % (version, host, " (%s)" % self.where if self.where else ""), ""]
        for i, (r, n, _ps) in enumerate(items, 1):
            when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(float(r.get("time", 0))))
            lines.append("== %d. %s  %s  %s%s" % (i, when, r.get("process", "?"), r.get("kind", "crash"),
                                                 "  (%d times)" % n if n > 1 else ""))
            lines.append(r.get("title", ""))
            if r.get("details"):
                lines += ["", self.redact(r["details"]).rstrip()]
            lines.append("")
        rep = [v for v in (repeats or {}).values() if v.get("n")]
        if rep:
            lines.append("Happened again, already sent in the last %d hours:" % (DEDUP_SECONDS // 3600))
            lines += ["  %d x %s: %s" % (v["n"], v.get("process", "?"), v.get("title", "")) for v in rep]
            lines.append("")
        if copy:
            lines.append("Logs: portal, Protokolle -> Absturzberichte -> \"Protokolle als ZIP\" (the newest part of "
                         "every log file in %s, passwords and the API key taken out)." % self.log_dir)
        else:
            lines.append("Attached: the newest part (up to %d MB) of every log file in %s; passwords and the "
                         "API key are taken out." % (LOG_TAIL_BYTES // (1024 * 1024), self.log_dir))
        return subject[:250], "\n".join(lines)

    # -- for the Logs page: reports to copy and send by hand --------------------------------

    _ID = re.compile(r"^[0-9A-Za-z.\-]+\.json$")

    def list_reports(self, limit: int = 100) -> List[Dict]:
        """Waiting and sent reports, newest first: {id, time, kind, process, title, state}."""
        out = []
        for state, d in (("waiting", self.spool), ("sent", self.done)):
            try:
                names = [n for n in os.listdir(d) if self._ID.match(n) and n != "state.json"]
            except OSError:
                continue
            for n in names:
                try:
                    with open(os.path.join(d, n), encoding="utf-8") as f:
                        r = json.load(f)
                except (OSError, ValueError):
                    continue
                if isinstance(r, dict):
                    out.append({"id": n, "time": r.get("time"), "kind": r.get("kind"), "process": r.get("process"),
                                "title": self.redact(str(r.get("title") or "")), "state": state})
        out.sort(key=lambda r: r["id"], reverse=True)  # names start with the time
        return out[:limit]

    def report_text(self, ids: List[str]) -> Tuple[str, str]:
        """(subject, text) of these reports, as one message, ready to copy. KeyError for an unknown id."""
        items = []
        for i in ids:
            if not self._ID.match(i or "") or i == "state.json":
                raise KeyError(i)
            for d in (self.spool, self.done):
                p = os.path.join(d, i)
                if os.path.isfile(p):
                    with open(p, encoding="utf-8") as f:
                        items.append((i, [json.load(f), 1, []]))
                    break
            else:
                raise KeyError(i)
        if not items:
            raise KeyError("")
        # Oldest first. Two reports can share a time (Windows' clock ticks every ~15 ms); the name,
        # which carries a counter per process, then keeps the order they were made in.
        items.sort(key=lambda x: (float(x[1][0].get("time") or 0), x[0]))
        subject, body = self.compose([it for _i, it in items], copy=True)
        return self.redact(subject), body

    def redact(self, text: str) -> str:
        from .backend.logs import LogFiles

        return LogFiles(self.log_dir, secrets=self.secrets).redact(text)

    def zip_logs(self) -> Tuple[str, bytes]:
        """(file name, zip): the end of every current log file, secrets taken out."""
        from .backend.logs import LogFiles

        lf = LogFiles(self.log_dir, extra=self.extra_logs, secrets=self.secrets)
        files = []
        try:
            files = [os.path.join(self.log_dir, n) for n in sorted(os.listdir(self.log_dir)) if _LOG_NAME.match(n)]
        except OSError:
            pass
        files += [p for p in self.extra_logs if os.path.isfile(p)]
        buf = io.BytesIO()
        total = 0
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for p in files:
                try:
                    with open(p, "rb") as f:
                        f.seek(0, os.SEEK_END)
                        size = f.tell()
                        f.seek(max(0, size - LOG_TAIL_BYTES))
                        raw = f.read()
                except OSError:
                    continue
                if total + len(raw) > ZIP_RAW_MAX:
                    break
                total += len(raw)
                z.writestr(os.path.basename(p), lf.redact(raw.decode("utf-8", errors="replace")))
        name = "logs-%s-%s.zip" % (re.sub(r"[^A-Za-z0-9_-]", "_", socket.gethostname()), time.strftime("%Y%m%d-%H%M%S"))
        return name, buf.getvalue()

    # -- delivery ------------------------------------------------------------------------

    def deliver(self, subject: str, body: str, attachment: Optional[Tuple[str, bytes]] = None) -> List[str]:
        """Every way that is set up; raises only when all of them failed. Returns those that failed,
        with why ("telegram: HTTP 400 chat not found")."""
        errors, done = [], 0
        for c in self.channels():
            try:
                getattr(self, "send_" + c)(subject, body, attachment)
                done += 1
            except Exception as e:  # noqa: BLE001
                errors.append("%s: %s" % (c, self.redact(str(e) or e.__class__.__name__)))
        if not done:
            raise RuntimeError("; ".join(errors) or "no way of sending set up")
        if errors:
            log.warning("crash report: %s", "; ".join(errors))
        return errors

    # Email: through a mail server (SMTP), or through the web API of Resend or Brevo (port 443: also
    # where the company network lets no mail out on 25/465/587, through a proxy if Windows has one).

    def send_email(self, subject: str, body: str, attachment: Optional[Tuple[str, bytes]] = None) -> None:
        if self.email_service == "smtp":
            return self._send_smtp(subject, body, attachment)
        if not self.email_from:
            raise ValueError("report.email_from is needed for %s (an address of a domain verified there)"
                             % self.email_service)
        att = [] if not attachment else [(attachment[0], base64.b64encode(attachment[1]).decode("ascii"))]
        if self.email_service == "resend":
            _http("https://api.resend.com/emails", {
                "from": self.email_from, "to": self.email_to, "subject": subject, "text": body,
                "attachments": [{"filename": n, "content": c} for n, c in att]},
                headers={"Authorization": "Bearer " + self.email_api_key})
        elif self.email_service == "brevo":
            msg = {"sender": {"email": self.email_from, "name": "SickShitServer"},
                   "to": [{"email": a} for a in self.email_to], "subject": subject, "textContent": body}
            if att:
                msg["attachment"] = [{"name": n, "content": c} for n, c in att]
            _http("https://api.brevo.com/v3/smtp/email", msg, headers={"api-key": self.email_api_key})
        else:
            raise ValueError("report.email_service must be smtp, resend or brevo")

    def _send_smtp(self, subject: str, body: str, attachment: Optional[Tuple[str, bytes]] = None) -> None:
        import smtplib
        import ssl
        from email.message import EmailMessage
        from email.utils import formatdate, make_msgid

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.email_from or self.smtp_user or "sickshitserver@%s" % socket.gethostname()
        msg["To"] = ", ".join(self.email_to)
        msg["Date"] = formatdate(localtime=True)
        msg["Message-ID"] = make_msgid("sickshitserver")
        msg.set_content(body)
        if attachment:
            msg.add_attachment(attachment[1], maintype="application", subtype="zip", filename=attachment[0])
        ctx = ssl.create_default_context()
        if self.smtp_security == "ssl":
            smtp = smtplib.SMTP_SSL(self.smtp_host, self.smtp_port, timeout=30, context=ctx)
        else:
            smtp = smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=30)
        try:
            if self.smtp_security == "starttls":
                smtp.starttls(context=ctx)
            if self.smtp_user:
                smtp.login(self.smtp_user, self.smtp_password)
            smtp.send_message(msg)
        finally:
            try:
                smtp.quit()
            except Exception:  # noqa: BLE001
                pass

    def send_webhook(self, subject: str, body: str, attachment: Optional[Tuple[str, bytes]] = None) -> None:
        """Discord: the message and the zip. Anything else: a JSON POST with "text" (Teams, Slack,
        Mattermost, Rocket.Chat incoming webhooks read that), no attachment."""
        text = subject + "\n\n" + body
        if re.match(r"^https://(\w+\.)?discord(app)?\.com/api/webhooks/", self.webhook_url):
            fields = {"payload_json": json.dumps({"content": _cut(text, 1900), "allowed_mentions": {"parse": []}})}
            data, ctype = _multipart(fields, [("files[0]", attachment[0], attachment[1])] if attachment else [])
            _http(self.webhook_url, data, headers={"Content-Type": ctype})
            return
        _http(self.webhook_url, {"title": subject, "text": _cut(text, 15000), "host": socket.gethostname(),
                                 "version": __version__})

    def send_ntfy(self, subject: str, body: str, attachment: Optional[Tuple[str, bytes]] = None) -> None:
        """A push message to the phone (ntfy app; the topic is the last part of the URL), zip attached."""
        params = {"title": _cut(subject, 250), "priority": "high", "tags": "rotating_light"}
        headers = {"Authorization": "Bearer " + self.ntfy_token} if self.ntfy_token else {}
        if attachment:
            url = self.ntfy_url + "?" + urllib.parse.urlencode(dict(params, message=_cut(body, 1800),
                                                                    filename=attachment[0]))
            try:
                _http(url, attachment[1], headers=dict(headers, **{"Content-Type": "application/zip"}), method="PUT")
                return
            except HTTPFailure as e:
                if e.code not in (400, 413):  # attachment too big or not allowed on this server: without it
                    raise
        _http(self.ntfy_url + "?" + urllib.parse.urlencode(params), _cut(body, 3800).encode("utf-8"),
              headers=dict(headers, **{"Content-Type": "text/plain; charset=utf-8"}))

    def send_telegram(self, subject: str, body: str, attachment: Optional[Tuple[str, bytes]] = None) -> None:
        """The text from a Telegram bot to a chat (a person or a group), then the zip as a document."""
        base = "https://api.telegram.org/bot%s/" % self.telegram_bot_token
        _http(base + "sendMessage", {"chat_id": self.telegram_chat_id, "text": _cut(subject + "\n\n" + body, 4000),
                                     "disable_web_page_preview": True})
        if attachment:
            data, ctype = _multipart({"chat_id": self.telegram_chat_id, "caption": _cut(subject, 1000)},
                                     [("document", attachment[0], attachment[1])])
            _http(base + "sendDocument", data, headers={"Content-Type": ctype}, timeout=120)

    def send_github(self, subject: str, body: str, attachment: Optional[Tuple[str, bytes]] = None) -> None:
        """An issue in a PRIVATE repository, with the report and the end of portal.log / agent.log
        (an issue has no attachments). A public repository is refused: anyone could read the logs."""
        api = "https://api.github.com/repos/%s" % self.github_repo
        headers = {"Authorization": "Bearer " + self.github_token, "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28"}
        repo = json.loads(_http(api, headers=headers, method="GET").decode("utf-8") or "{}")
        if not repo.get("private"):
            raise ValueError("%s is public: crash reports with logs would be readable by anyone; "
                             "use a private repository" % self.github_repo)
        fence = "`" * 3
        parts = ["%stext\n%s\n%s" % (fence, _cut(body, 30000).replace(fence, "'" * 3), fence)]
        for name in ("portal.log", "agent.log"):
            tail = self.redact(tail_lines(os.path.join(self.log_dir, name), 150))
            if tail:
                parts.append("<details><summary>%s (last 150 lines)</summary>\n\n%stext\n%s\n%s\n</details>"
                             % (name, fence, _cut(tail, 12000).replace(fence, "'" * 3), fence))
        _http(api + "/issues", {"title": subject, "body": "\n\n".join(parts)}, headers=headers)

    def send_folder(self, subject: str, body: str, attachment: Optional[Tuple[str, bytes]] = None) -> None:
        """Report and zip into a folder, e.g. a network share (no internet needed)."""
        if not os.path.isdir(self.folder):
            raise OSError("folder %s not found (network share not reachable?)" % self.folder)
        base = "crash-%s-%s" % (re.sub(r"[^A-Za-z0-9_-]", "_", socket.gethostname()), time.strftime("%Y%m%d-%H%M%S"))
        with open(os.path.join(self.folder, base + ".txt"), "w", encoding="utf-8") as f:
            f.write(subject + "\n\n" + body + "\n")
        if attachment:
            with open(os.path.join(self.folder, base + ".zip"), "wb") as f:
                f.write(attachment[1])

    def send_test(self, by: str = "") -> Dict:
        """A test message right now (Settings screen), with the logs attached, every way set up.
        {"sent_to": ..., "failed": [why, ...]}; raises when nothing got through."""
        if not self.configured():
            raise ValueError("no way of sending set up")
        rec = {"time": time.time(), "kind": "test", "process": "portal", "host": socket.gethostname(),
               "version": __version__,
               "title": "test message%s: crash reports reach you" % (" from %s" % by if by else ""),
               "details": "Nothing crashed. This is how a crash report arrives: what happened, and the newest "
                          "logs attached."}
        subject, body = self.compose([[rec, 1, []]])
        failed = self.deliver(subject, body, self.zip_logs())
        return {"sent_to": ", ".join(self._target(c) for c in self.channels()
                                     if not any(f.startswith(c + ":") for f in failed)), "failed": failed}
