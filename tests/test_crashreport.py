"""Console copy, fatal error dumps and crash reports sent by email / webhook (laserportal/crashreport.py)."""

import asyncio
import json
import logging
import os
import subprocess
import sys
import textwrap
import time
import zipfile
import io

import pytest
from fastapi.testclient import TestClient

from laserportal import crashreport, station_setup
from laserportal.app_config import AppConfig
from laserportal.backend.app import create_app
from laserportal.crashreport import ConsoleFile, ReportHandler, Sender, TeeStream
from tests.test_backend import env, login  # noqa: F401 - the portal fixture

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = "the-agent-api-key-123"
SMTP_PW = "mail-secret-987"


@pytest.fixture
def spool(tmp_path, monkeypatch):
    """Crash reports set up in this process, writing to tmp_path (as install() does, without hooks)."""
    monkeypatch.setitem(crashreport._installed, "dir", str(tmp_path))
    monkeypatch.setitem(crashreport._installed, "name", "portal")
    monkeypatch.setattr(crashreport, "_recent", {})
    return tmp_path


def pending(d):
    p = os.path.join(str(d), "reports")
    if not os.path.isdir(p):
        return []
    out = []
    for n in sorted(os.listdir(p)):
        if n.endswith(".json") and n != "state.json":
            with open(os.path.join(p, n), encoding="utf-8") as f:
                out.append(json.load(f))
    return out


class Mailbox:
    def __init__(self, fail=None):
        self.sent = []
        self.fail = fail

    def __call__(self, subject, body, attachment=None):
        if self.fail:
            raise OSError(self.fail)
        self.sent.append((subject, body, attachment))


def sender(d, monkeypatch, errors=True, fail=None, **kw):
    settings = {"email_to": ["dev@example.com"], "smtp_host": "smtp.example.com", "smtp_password": SMTP_PW,
                "errors": errors}
    settings.update(kw)
    s = Sender(settings, str(d), secrets=[KEY])
    box = Mailbox(fail)
    monkeypatch.setattr(s, "send_email", box)
    return s, box


# ------------------------------------------------------------------------------- console copy

def test_console_copy_gets_times_keeps_tracebacks_together_and_drops_colours(tmp_path):
    f = ConsoleFile(str(tmp_path / "c.log"))
    f.write("2026-12-10 10:00:00,001 INFO laserportal started\n")
    f.write("\x1b[32mINFO\x1b[0m:     127.0.0.1:5000 - \"GET /api/status HTTP/1.1\" 200 OK\n")
    f.write("printed ")
    f.write("in two parts\n")
    f.write("Traceback (most recent call last):\n  File \"x.py\", line 1, in <module>\nValueError: boom\n")
    f.write("after\n")
    lines = (tmp_path / "c.log").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "2026-12-10 10:00:00,001 INFO laserportal started"  # already has a time
    assert lines[1].endswith('INFO:     127.0.0.1:5000 - "GET /api/status HTTP/1.1" 200 OK') and "\x1b" not in lines[1]
    assert crashreport._STAMP.match(lines[1]) and crashreport._STAMP.match(lines[2])
    assert lines[2].endswith("printed in two parts")
    assert crashreport._STAMP.match(lines[3]) and "Traceback" in lines[3]
    assert lines[4] == '  File "x.py", line 1, in <module>' and lines[5] == "ValueError: boom"  # stay with it
    assert crashreport._STAMP.match(lines[6]) and lines[6].endswith("after")


def test_console_copy_is_rotated(tmp_path):
    f = ConsoleFile(str(tmp_path / "c.log"), max_bytes=100, backups=2)
    for i in range(31):
        f.write("2026-12-10 10:00:00 line %d ..........\n" % i)
    names = sorted(os.listdir(str(tmp_path)))
    assert names == ["c.log", "c.log.1", "c.log.2"]


def test_tee_writes_to_the_console_and_the_file(tmp_path):
    console = io.StringIO()
    t = TeeStream(console, ConsoleFile(str(tmp_path / "c.log")))
    print("hello", file=t)
    t.flush()
    assert console.getvalue() == "hello\n"
    assert (tmp_path / "c.log").read_text().endswith("hello\n")
    assert t.getvalue() == "hello\n"  # anything else is the console's
    TeeStream(None, ConsoleFile(str(tmp_path / "d.log"))).write("no console (pythonw)\n")
    assert "no console" in (tmp_path / "d.log").read_text()


def test_uvicorn_messages_go_through_the_program_log():
    c = crashreport.uvicorn_log_config()
    assert c["loggers"]["uvicorn"]["propagate"] is True and "handlers" not in c["loggers"]["uvicorn"]
    assert c["loggers"]["uvicorn.access"]["propagate"] is False  # request lines: console (and its copy) only


# ------------------------------------------------------------------------------- a real process

CHILD = textwrap.dedent("""
    import faulthandler, logging, os, sys, threading
    sys.path.insert(0, %(root)r)
    from laserportal import crashreport
    d = sys.argv[1]
    crashreport.capture_console(d, "portal")
    logging.basicConfig(level=logging.INFO, format="%%(asctime)s %%(levelname)s %%(name)s %%(message)s",
                        handlers=[logging.StreamHandler()])
    crashreport.install(d, "portal")
    print("printed to the console")
    logging.getLogger("laserportal.x").warning("a log line")
    def boom():
        raise ValueError("thread went wrong")
    t = threading.Thread(target=boom, name="worker"); t.start(); t.join()
    sys.stdout.flush(); sys.stderr.flush()
    if sys.argv[2] == "segfault":
        faulthandler._sigsegv()
""")


def run_child(d, how):
    script = os.path.join(str(d), "child.py")
    with open(script, "w") as f:
        f.write(CHILD % {"root": ROOT})
    return subprocess.run([sys.executable, script, str(d), how], capture_output=True, text=True, timeout=60)


def test_a_process_that_crashes_leaves_console_copy_dump_and_reports(tmp_path):
    p = run_child(tmp_path, "segfault")
    assert p.returncode != 0
    console = (tmp_path / "portal-console.log").read_text(encoding="utf-8")
    # Everything the window showed is in the copy: print, log lines, the thread's traceback.
    assert "printed to the console" in console and "a log line" in console
    assert "unhandled exception in thread worker" in console and "ValueError: thread went wrong" in console
    for line in p.stdout.splitlines() + p.stderr.splitlines():
        if line.strip() and "Fatal Python error" not in line and "Segmentation" not in line \
                and not line.startswith(("Thread", "Current thread", "  File", "Extension modules")):
            assert line in console
    # The thread's exception is a crash report.
    reps = pending(tmp_path)
    assert [r["kind"] for r in reps] == ["crash"]
    assert "thread worker" in reps[0]["title"] and "ValueError: thread went wrong" in reps[0]["details"]
    # The fatal error dump is after the "started" line ...
    dump = crashreport.last_dump(str(tmp_path / "portal-crash.log"))
    assert "Fatal Python error" in dump or "Segmentation fault" in dump
    # ... and the next start reports it, once.
    p2 = run_child(tmp_path, "clean")
    assert p2.returncode == 0, p2.stderr
    reps = pending(tmp_path)
    fatal = [r for r in reps if "fatal error" in r["title"]]
    assert len(fatal) == 1 and fatal[0]["process"] == "portal"
    assert "Segmentation fault" in fatal[0]["details"] or "Fatal Python error" in fatal[0]["details"]
    assert crashreport.last_dump(str(tmp_path / "portal-crash.log")) == ""
    run_child(tmp_path, "clean")
    assert len([r for r in pending(tmp_path) if "fatal error" in r["title"]]) == 1


# ------------------------------------------------------------------------------- reports

def test_report_is_a_no_op_when_not_set_up(tmp_path, monkeypatch):
    monkeypatch.setattr(crashreport, "_installed", {})
    assert crashreport.report("crash", "x") is None


def test_the_same_problem_is_written_once_per_window(spool, monkeypatch):
    assert crashreport.report("crash", "agent ended", "a", signature="s1")
    assert crashreport.report("crash", "agent ended", "b", signature="s1") is None
    assert crashreport.report("crash", "other", "c", signature="s2")
    now = time.time()
    monkeypatch.setattr(crashreport.time, "time", lambda: now + crashreport.REPEAT_WINDOW + 1)
    assert crashreport.report("crash", "agent ended", "d", signature="s1")
    reps = pending(spool)
    assert [r["details"].split("\n")[0] for r in reps] == ["a", "c", "d"]
    assert "1 more time" in reps[2]["details"]


def test_log_records_become_reports(spool):
    lg = logging.getLogger("laserportal.test_reports")
    lg.propagate = False
    lg.addHandler(ReportHandler())
    try:
        lg.error("plain error, no traceback")  # not a report
        lg.warning("a warning")
        try:
            1 / 0
        except ZeroDivisionError:
            lg.exception("recovery failed")
        lg.error("thread died", extra={"crash": True})
        lg.critical("the end")
        logging.getLogger("laserportal.report.x").addHandler(ReportHandler())
        try:
            raise OSError("smtp down")
        except OSError:
            logging.getLogger("laserportal.report.x").exception("not sent")  # never a report about reports
    finally:
        lg.handlers.clear()
        logging.getLogger("laserportal.report.x").handlers.clear()
    reps = pending(spool)
    assert [(r["kind"], r["title"]) for r in reps] == [
        ("error", "recovery failed: ZeroDivisionError: division by zero"), ("crash", "thread died"),
        ("crash", "the end")]
    assert "Traceback" in reps[0]["details"]


def test_a_live_stream_cut_off_when_closing_is_no_report(spool):
    handler = ReportHandler()
    for name, e in (("uvicorn.error", asyncio.CancelledError()), ("uvicorn.error", KeyError("x")),
                    ("laserportal.x", asyncio.CancelledError())):
        handler.emit(logging.LogRecord(name, logging.ERROR, __file__, 1, "Exception in ASGI application", (), (type(e), e, None)))
    assert [r["title"].split(": ", 1)[1][:8] for r in pending(spool)] == ["KeyError", "asyncio."]


def test_exit_codes_are_named():
    assert crashreport.describe_exit(3221225477) == "3221225477 = 0xC0000005, access violation"
    assert crashreport.describe_exit(-1073741819).endswith("0xC0000005, access violation")
    assert crashreport.describe_exit(1) == "1"
    assert crashreport.quiet_exit(0) and crashreport.quiet_exit(0xC000013A) and crashreport.quiet_exit(-1073741510)
    assert not crashreport.quiet_exit(1) and not crashreport.quiet_exit(3221225477)


def test_agent_end_report_has_the_dump_and_the_last_console_lines(spool, tmp_path):
    from laserportal import launcher

    data = tmp_path / "data"
    logs = data / "logs"
    logs.mkdir(parents=True)
    (logs / "agent-crash.log").write_text("2026-12-10 10:00:00 INFO agent started (pid 5, version x)\n"
                                          "Windows fatal exception: access violation\n\nThread 0x1 (most recent call first):\n")
    (logs / "agent-console.log").write_text("2026-12-10 10:00:01 INFO laserportal.agent state Idle\n")

    class Cfg:
        data_dir = str(data)

    launcher.report_agent_end(Cfg, 0xC000013A, 3)  # window closed: no crash
    assert pending(spool) == []
    launcher.report_agent_end(Cfg, 3221225477, 42)
    (r,) = pending(spool)
    assert r["process"] == "agent" and "access violation" in r["title"] and "after 42 s" in r["title"]
    assert "Windows fatal exception" in r["details"] and "state Idle" in r["details"]


def test_dll_hang_and_crash_in_the_driver_process_are_reported(spool):
    from laserportal.agent.driver_host import ProcessDriver
    from laserportal.agent.drivers.base import DriverError

    d = ProcessDriver("mock", {"mark_seconds": 0.1}, call_timeout=1.0)
    try:
        d.initialise()
        d.set_child_attr("hang_on", "load_ezd")
        with pytest.raises(DriverError):
            d.load_ezd("x.ezd")
        d.initialise()  # a new driver process
        d.set_child_attr("seh_on", "load_ezd")
        with pytest.raises(DriverError):
            d.load_ezd("x.ezd")
    finally:
        d.kill()
    reps = pending(spool)
    assert [r["title"].split(":")[0].split(" (")[0] for r in reps] == ["laser DLL hung in load_ezd",
                                                                       "laser DLL crashed in load_ezd"]
    assert all(r["kind"] == "crash" and "Last DLL calls" in r["details"] for r in reps)


# ------------------------------------------------------------------------------- sending

def test_nothing_is_sent_without_a_recipient(spool):
    crashreport.report("crash", "x", signature="a")
    s = Sender({}, str(spool))
    assert not s.configured() and s.cycle(force=True) == "not configured"
    assert len(pending(spool)) == 1  # kept until there is one


def test_waiting_reports_go_out_in_one_message_with_the_logs(spool, monkeypatch):
    (spool / "portal.log").write_text("2026-12-10 10:00:00 INFO x api key %s password=%s\n" % (KEY, SMTP_PW))
    (spool / "agent-console.log").write_text("2026-12-10 10:00:00 INFO agent console\n")
    (spool / "notes.txt").write_text("not a log")
    crashreport.report("crash", "agent ended unexpectedly", "details 1 key=%s" % KEY, signature="a", process="agent")
    crashreport.report("error", "recovery failed", "details 2", signature="b")
    s, box = sender(spool, monkeypatch)
    assert s.cycle() == "sent"
    ((subject, body, (zname, zbytes)),) = box.sent
    assert "agent ended unexpectedly (+1 more)" in subject
    assert "== 1." in body and "== 2." in body and "details 2" in body and KEY not in body
    z = zipfile.ZipFile(io.BytesIO(zbytes))
    assert sorted(z.namelist()) == ["agent-console.log", "portal.log"] and zname.endswith(".zip")
    text = z.read("portal.log").decode()
    assert KEY not in text and SMTP_PW not in text and "***" in text
    assert pending(spool) == [] and len(os.listdir(str(spool / "reports" / "sent"))) == 2
    # The next one waits for the minimum interval.
    crashreport._recent.clear()
    crashreport.report("crash", "new one", signature="c")
    assert s.cycle() == "waiting"
    assert s.cycle(force=True) == "sent" and len(box.sent) == 2


def test_the_same_problem_is_sent_once_in_six_hours_and_counted(spool, monkeypatch):
    s, box = sender(spool, monkeypatch)
    t0 = time.time()
    crashreport.report("crash", "agent ended", signature="a")
    assert s.cycle(now=t0) == "sent"
    crashreport._recent.clear()
    crashreport.report("crash", "agent ended", signature="a")
    assert s.cycle(now=t0 + 3600) == "only repeats" and len(box.sent) == 1 and pending(spool) == []
    crashreport._recent.clear()
    crashreport.report("crash", "something else", signature="b")
    assert s.cycle(now=t0 + 3700) == "sent"
    assert "Happened again" in box.sent[1][1] and "1 x portal: agent ended" in box.sent[1][1]
    crashreport._recent.clear()
    crashreport.report("crash", "agent ended", signature="a")
    assert s.cycle(now=t0 + crashreport.DEDUP_SECONDS + 10) == "sent" and len(box.sent) == 3


def test_errors_can_be_left_out(spool, monkeypatch):
    crashreport.report("error", "a page failed", signature="a")
    s, box = sender(spool, monkeypatch, errors=False)
    assert s.cycle() == "only repeats" and box.sent == [] and pending(spool) == []


def test_a_failed_send_is_tried_again_later(spool, monkeypatch, caplog):
    crashreport.report("crash", "x", signature="a")
    s, box = sender(spool, monkeypatch, fail="connection refused")
    t0 = time.time()
    assert s.cycle(now=t0).startswith("failed: email: connection refused")
    assert len(pending(spool)) == 1
    assert s.cycle(now=t0 + 60) == "waiting"
    box.fail = None
    assert s.cycle(now=t0 + 301) == "sent"


def test_email_message_through_smtp(spool, monkeypatch):
    seen = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            seen["host"] = (host, port)

        def starttls(self, context=None):
            seen["tls"] = True

        def login(self, user, pw):
            seen["login"] = (user, pw)

        def send_message(self, msg):
            seen["msg"] = msg

        def quit(self):
            pass

    import smtplib

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    s = Sender({"email_to": "a@example.com; b@example.com", "smtp_host": "mail.example.com", "smtp_user": "u@example.com",
                "smtp_password": SMTP_PW}, str(spool))
    s.deliver("subject", "body", ("logs.zip", b"PK"))
    assert seen["host"] == ("mail.example.com", 587) and seen["tls"] and seen["login"] == ("u@example.com", SMTP_PW)
    msg = seen["msg"]
    assert msg["To"] == "a@example.com, b@example.com" and msg["From"] == "u@example.com"
    assert [p.get_filename() for p in msg.iter_attachments()] == ["logs.zip"]


def test_webhook_posts_json(spool, monkeypatch):
    import urllib.request

    got = {}

    class Resp:
        status = 200

        def read(self):
            return b"ok"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        got["url"], got["data"] = req.full_url, json.loads(req.data.decode())
        return Resp()

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    s = Sender({"webhook_url": "https://hooks.example.com/abc/secret"}, str(spool))
    assert s.configured() and s.targets() == "webhook https://hooks.example.com/…"
    s.deliver("subj", "body")
    assert got["url"].endswith("/secret") and got["data"]["text"].startswith("subj\n\nbody")


# ------------------------------------------------------------------------------- settings

@pytest.fixture
def settings_file(tmp_path):
    p = str(tmp_path / "sickshitserver.json")
    AppConfig.write_default(p)
    return p


def test_report_settings_password_masked_and_kept(settings_file):
    station_setup.save_settings(settings_file, {"report.smtp_password": SMTP_PW, "report.email_to": "a@x.de, b@x.de"})
    cfg = AppConfig.load(settings_file)
    assert cfg.v["report"]["email_to"] == ["a@x.de", "b@x.de"]
    items = {it["key"]: it for s in station_setup.view(cfg) for it in s["items"]}
    assert items["report.smtp_password"]["value"] == "••••" and items["report.smtp_password"]["secret"]
    assert items["report.smtp_security"]["choices"] == ["starttls", "ssl", "none"]
    station_setup.save_settings(settings_file, {"report.smtp_password": "••••", "report.smtp_port": 465})
    assert AppConfig.load(settings_file).v["report"]["smtp_password"] == SMTP_PW
    with pytest.raises(ValueError):
        station_setup.save_settings(settings_file, {"report.smtp_security": "tls"})
    with pytest.raises(ValueError):
        station_setup.save_settings(settings_file, {"report.smtp_port": 70000})


def test_checks_say_where_reports_go(settings_file):
    text = [c["text"] for c in station_setup.checks(AppConfig.load(settings_file), running=True)]
    assert any(t.startswith("crash reports: no way of sending set up") for t in text)
    station_setup.save_settings(settings_file, {"report.email_to": "dev@example.com", "report.smtp_host": "smtp.x"})
    text = [c["text"] for c in station_setup.checks(AppConfig.load(settings_file), running=True)]
    assert "crash reports go to dev@example.com" in text


def test_test_message_from_the_settings_screen(env, settings_file, monkeypatch):  # noqa: F811
    c = TestClient(create_app(env["portal"], env["auth"], ["testclient"], settings_path=settings_file))
    login(c, "admin", "admin-pass")
    r = c.post("/api/settings/report-test")
    assert r.status_code == 409 and "no way of sending" in r.json()["detail"]
    station_setup.save_settings(settings_file, {"report.email_to": "dev@example.com", "report.smtp_host": "smtp.x",
                                                "report.smtp_password": SMTP_PW})
    sent = []
    monkeypatch.setattr(Sender, "send_email", lambda self, s, b, a=None: sent.append((s, b, a)))
    r = c.post("/api/settings/report-test")
    assert r.status_code == 200 and r.json() == {"sent_to": "dev@example.com", "failed": []}
    assert "test message from admin" in sent[0][0] and sent[0][2][0].endswith(".zip")

    def refuse(self, s, b, a=None):
        raise OSError("535 authentication failed")

    monkeypatch.setattr(Sender, "send_email", refuse)
    r = c.post("/api/settings/report-test")
    assert r.status_code == 502 and "535 authentication failed" in r.json()["detail"]
    op = TestClient(create_app(env["portal"], env["auth"], ["testclient"], settings_path=settings_file))
    login(op, "op", "operator-pass")
    assert op.post("/api/settings/report-test").status_code == 403


def test_logs_page_lists_console_copies_and_hides_the_mail_password(env, settings_file):  # noqa: F811
    station_setup.save_settings(settings_file, {"report.smtp_password": SMTP_PW})
    d = os.path.join(os.path.dirname(env["db"].path), "logs")
    os.makedirs(d, exist_ok=True)
    for n in ("portal.log", "portal-console.log", "agent-console.log", "agent-crash.log"):
        with open(os.path.join(d, n), "w") as f:
            f.write("2026-12-10 10:00:00 INFO line with %s\n" % SMTP_PW)
    c = TestClient(create_app(env["portal"], env["auth"], ["testclient"], settings_path=settings_file, log_dir=d))
    login(c, "admin", "admin-pass")
    files = c.get("/api/logs").json()["files"]
    assert [(f["name"], f["kind"]) for f in files] == [
        ("portal.log", "portal"), ("portal-console.log", "portal_console"), ("agent-console.log", "agent_console"),
        ("agent-crash.log", "crash")]
    assert SMTP_PW not in c.get("/api/logs/portal-console.log").text


# ------------------------------------------------------------------------------- more ways of sending

class Web:
    """Stands in for urllib.request.urlopen: records every request, answers by URL."""

    def __init__(self, monkeypatch, answers=None):
        import urllib.request

        self.calls = []
        self.answers = answers or {}
        monkeypatch.setattr(urllib.request, "urlopen", self)

    def __call__(self, req, timeout=None):
        import urllib.error

        body = req.data
        self.calls.append({"url": req.full_url, "method": req.get_method(), "headers": dict(req.header_items()),
                           "data": body})
        for part, (code, answer) in self.answers.items():
            if part in req.full_url:
                if code >= 400:
                    raise urllib.error.HTTPError(req.full_url, code, "err", {}, io.BytesIO(answer.encode()))
                return Resp(answer)
        return Resp("{}")

    def json(self, i):
        return json.loads(self.calls[i]["data"].decode())


class Resp:
    def __init__(self, text):
        self.text = text
        self.status = 200

    def read(self):
        return self.text.encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


ZIP = ("logs-x.zip", b"PK-zip-bytes")


def test_ntfy_push_with_the_zip_and_without_it_when_too_big(spool, monkeypatch):
    import urllib.parse

    web = Web(monkeypatch)
    s = Sender({"ntfy_url": "https://ntfy.sh/laser-x7f3k2/", "ntfy_token": "tk_secret"}, str(spool))
    assert s.channels() == ["ntfy"] and s.targets() == "ntfy https://ntfy.sh/…"
    assert s.deliver("Crash on PC", "the details", ZIP) == []
    c = web.calls[0]
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(c["url"]).query)
    assert c["method"] == "PUT" and c["url"].startswith("https://ntfy.sh/laser-x7f3k2?") and c["data"] == ZIP[1]
    assert q["title"] == ["Crash on PC"] and q["message"] == ["the details"] and q["filename"] == ["logs-x.zip"]
    assert c["headers"]["Authorization"] == "Bearer tk_secret"
    web.answers = {"filename=": (413, '{"error": "attachment too large"}')}
    web.calls.clear()
    s.deliver("Crash on PC", "the details", ZIP)
    assert [c["method"] for c in web.calls] == ["PUT", "POST"] and web.calls[1]["data"] == b"the details"


def test_telegram_message_then_the_zip(spool, monkeypatch):
    web = Web(monkeypatch)
    s = Sender({"telegram_bot_token": "123:ABC", "telegram_chat_id": "4711"}, str(spool))
    s.deliver("Crash", "details", ZIP)
    assert [c["url"] for c in web.calls] == ["https://api.telegram.org/bot123:ABC/sendMessage",
                                             "https://api.telegram.org/bot123:ABC/sendDocument"]
    assert web.json(0) == {"chat_id": "4711", "text": "Crash\n\ndetails", "disable_web_page_preview": True}
    doc = web.calls[1]["data"]
    assert b'name="document"; filename="logs-x.zip"' in doc and ZIP[1] in doc and b'name="chat_id"' in doc
    # The service's answer is what the admin sees; the token is never in it.
    web.answers = {"sendMessage": (400, '{"ok": false, "description": "Bad Request: chat not found 123:ABC"}')}
    with pytest.raises(RuntimeError) as e:
        s.deliver("Crash", "details", ZIP)
    assert "telegram: HTTP 400 Bad Request: chat not found" in str(e.value) and "123:ABC" not in str(e.value)


def test_discord_webhook_gets_the_zip_other_webhooks_json(spool, monkeypatch):
    web = Web(monkeypatch)
    Sender({"webhook_url": "https://discord.com/api/webhooks/1/tok"}, str(spool)).deliver("Crash", "details", ZIP)
    d = web.calls[0]["data"]
    assert b'name="payload_json"' in d and b'"content": "Crash\\n\\ndetails"' in d and b'filename="logs-x.zip"' in d
    Sender({"webhook_url": "https://x.webhook.office.com/abc"}, str(spool)).deliver("Crash", "details", ZIP)
    assert web.json(1)["text"] == "Crash\n\ndetails"


def test_github_issue_only_in_a_private_repository(spool, monkeypatch):
    (spool / "portal.log").write_text("2026-12-10 10:00:00 INFO portal line, token ghp_secret\n")
    web = Web(monkeypatch, {"/issues": (201, "{}"), "repos/me/logs": (200, '{"private": false}')})
    s = Sender({"github_repo": "me/logs", "github_token": "ghp_secret"}, str(spool))
    with pytest.raises(RuntimeError) as e:
        s.deliver("Crash", "details", ZIP)
    assert "me/logs is public" in str(e.value) and len(web.calls) == 1  # no issue made
    web.answers["repos/me/logs"] = (200, '{"private": true}')
    s.deliver("Crash", "details", ZIP)
    issue = web.json(-1)
    assert web.calls[-1]["url"] == "https://api.github.com/repos/me/logs/issues"
    assert issue["title"] == "Crash" and "details" in issue["body"] and "portal line" in issue["body"]
    assert "ghp_secret" not in issue["body"] and web.calls[-1]["headers"]["Authorization"] == "Bearer ghp_secret"


def test_folder_gets_the_report_and_the_zip(spool, tmp_path):
    share = tmp_path / "share"
    s = Sender({"folder": str(share)}, str(spool))
    with pytest.raises(RuntimeError) as e:
        s.deliver("Crash", "details", ZIP)
    assert "not found" in str(e.value)
    share.mkdir()
    s.deliver("Crash", "details", ZIP)
    names = sorted(os.listdir(str(share)))
    assert len(names) == 2 and names[0].endswith(".txt") and names[1].endswith(".zip")
    assert (share / names[0]).read_text().startswith("Crash\n\ndetails")


def test_email_through_resend_or_brevo(spool, monkeypatch):
    import base64

    web = Web(monkeypatch)
    base = {"email_to": ["dev@example.com"], "email_api_key": "re_key", "email_from": "laser@firma.de"}
    Sender(dict(base, email_service="resend"), str(spool)).deliver("Crash", "details", ZIP)
    m = web.json(0)
    assert web.calls[0]["url"] == "https://api.resend.com/emails" and web.calls[0]["headers"]["Authorization"] == "Bearer re_key"
    assert m["to"] == ["dev@example.com"] and m["from"] == "laser@firma.de" and m["text"] == "details"
    assert base64.b64decode(m["attachments"][0]["content"]) == ZIP[1]
    Sender(dict(base, email_service="brevo"), str(spool)).deliver("Crash", "details", ZIP)
    m = web.json(1)
    assert web.calls[1]["headers"]["Api-key"] == "re_key" and m["to"] == [{"email": "dev@example.com"}]
    assert m["attachment"][0]["name"] == "logs-x.zip"
    no_from = Sender(dict(base, email_service="brevo", email_from=""), str(spool))
    assert no_from.channels() == ["email"]
    with pytest.raises(RuntimeError) as e:
        no_from.deliver("Crash", "details", ZIP)
    assert "email_from is needed" in str(e.value)


def test_every_way_is_tried_and_failures_are_named(spool, monkeypatch, tmp_path):
    web = Web(monkeypatch, {"api.telegram.org": (401, '{"description": "Unauthorized"}')})
    (tmp_path / "share").mkdir()
    s = Sender({"telegram_bot_token": "1:x", "telegram_chat_id": "5", "folder": str(tmp_path / "share"),
                "ntfy_url": "https://ntfy.sh/t"}, str(spool))
    r = s.send_test("admin")
    assert r == {"sent_to": "ntfy https://ntfy.sh/…, folder %s" % (tmp_path / "share"),
                 "failed": ["telegram: HTTP 401 Unauthorized"]}
    assert len(web.calls) == 2  # ntfy and the failed telegram


def test_report_settings_new_secrets_and_checks(settings_file):
    station_setup.save_settings(settings_file, {"report.telegram_bot_token": "123:ABC", "report.github_token": "ghp_x",
                                                "report.email_service": "resend", "report.email_api_key": "re_x"})
    items = {it["key"]: it for s in station_setup.view(AppConfig.load(settings_file)) for it in s["items"]}
    for k in ("report.telegram_bot_token", "report.github_token", "report.email_api_key", "report.ntfy_token"):
        assert items[k]["secret"]
    assert items["report.telegram_bot_token"]["value"] == "••••" and items["report.ntfy_token"]["value"] == ""
    for bad in ({"report.email_service": "gmail"}, {"report.github_repo": "just-a-name"},
                {"report.ntfy_url": "ntfy.sh/topic"}):
        with pytest.raises(ValueError):
            station_setup.save_settings(settings_file, bad)


def test_reports_to_copy_and_the_logs_zip(env, settings_file, spool, monkeypatch):  # noqa: F811
    station_setup.save_settings(settings_file, {"report.telegram_bot_token": "123:SECRET", "report.telegram_chat_id": "5"})
    d = str(spool)
    (spool / "portal.log").write_text("2026-12-10 10:00:00 INFO portal token 123:SECRET\n")
    c = TestClient(create_app(env["portal"], env["auth"], [], settings_path=settings_file, log_dir=d))
    login(c, "admin", "admin-pass")
    assert c.get("/api/reports").json()["reports"] == []
    crashreport.report("crash", "agent ended unexpectedly", "agent details", signature="a", process="agent")
    crashreport.report("error", "a page failed", "page details 123:SECRET", signature="b")
    s, _box = sender(spool, monkeypatch)
    s._move_done([pending_paths(spool)[0]])  # the first one counts as sent
    r = c.get("/api/reports").json()
    assert [(x["title"], x["state"]) for x in r["reports"]] == [("a page failed", "waiting"),
                                                                 ("agent ended unexpectedly", "sent")]
    assert r["targets"] == "Telegram chat 5"
    ids = [x["id"] for x in r["reports"]]
    m = c.get("/api/reports/text", params={"ids": ",".join(ids)}).json()
    assert m["subject"].endswith("agent ended unexpectedly (+1 more)")  # oldest first, as they happened
    assert "agent details" in m["text"] and "page details ***" in m["text"] and "123:SECRET" not in m["text"]
    assert "Protokolle als ZIP" in m["text"]
    for bad in ("../../etc/passwd", "state.json", "nope.json", ""):
        assert c.get("/api/reports/text", params={"ids": bad}).status_code == 404
    z = c.get("/api/reports/logs.zip")
    assert z.status_code == 200 and z.headers["content-type"] == "application/zip"
    zf = zipfile.ZipFile(io.BytesIO(z.content))
    assert "123:SECRET" not in zf.read("portal.log").decode()
    op = TestClient(create_app(env["portal"], env["auth"], [], settings_path=settings_file, log_dir=d))
    login(op, "op", "operator-pass")
    assert op.get("/api/reports").status_code == 403 and op.get("/api/reports/logs.zip").status_code == 403


def pending_paths(d):
    p = os.path.join(str(d), "reports")
    return [os.path.join(p, n) for n in sorted(os.listdir(p)) if n.endswith(".json") and n != "state.json"]
