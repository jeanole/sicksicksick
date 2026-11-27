"""The admin's Logs page: the program's log files, read only, newest first, secrets hidden."""

import os

from laserportal.backend.logs import TAIL_BYTES, LogFiles

from test_local_and_batches import env, login  # noqa: F401 - env is a fixture

PORTAL_LOG = """2026-11-27 10:00:00,001 INFO laserportal.portal started
2026-11-27 10:00:01,002 WARNING laserportal.portal agent slow
2026-11-27 10:00:02,003 ERROR laserportal.portal agent not reachable
Traceback (most recent call last):
  File "x.py", line 1, in <module>
ConnectionError: refused
2026-11-27 10:00:03,004 INFO laserportal.source cannot connect: DRIVER=x;UID=u;PWD=geheim123;
"""


def write_logs(env):
    d = os.path.join(os.path.dirname(env["db"].path), "logs")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "portal.log"), "w", encoding="utf-8", newline="\n") as f:
        f.write(PORTAL_LOG)
    with open(os.path.join(d, "agent.log"), "w", encoding="utf-8") as f:
        f.write("2026-11-27 10:00:00,000 INFO laserportal.agent state Offline -> Idle\n")
    with open(os.path.join(d, "portal.log.1"), "w", encoding="utf-8") as f:
        f.write("2026-11-26 09:00:00,000 INFO old\n")
    with open(os.path.join(d, "notes.txt"), "w", encoding="utf-8") as f:
        f.write("not a log")
    return d


def test_only_admins_see_the_logs(env):  # noqa: F811
    write_logs(env)
    c = env["c"]
    login(c, "op", "operator-pass")
    assert c.get("/api/logs").status_code == 403
    assert c.get("/api/logs/portal.log").status_code == 403
    login(c)
    files = c.get("/api/logs").json()["files"]
    assert [f["name"] for f in files] == ["portal.log", "portal.log.1", "agent.log"]
    assert files[0]["kind"] == "portal" and files[1]["rotated"] is True


def test_newest_first_tracebacks_stay_with_their_entry_and_filters(env):  # noqa: F811
    write_logs(env)
    c = login(env["c"])
    r = c.get("/api/logs/portal.log").json()
    assert [e.split(" ")[2] for e in r["entries"]] == ["INFO", "ERROR", "WARNING", "INFO"]
    assert r["entries"][1].endswith("ConnectionError: refused") and r["partial"] is False
    errors = c.get("/api/logs/portal.log", params={"level": "error"}).json()["entries"]
    assert len(errors) == 1 and "Traceback" in errors[0]
    assert len(c.get("/api/logs/portal.log", params={"level": "warning"}).json()["entries"]) == 2
    assert len(c.get("/api/logs/portal.log", params={"q": "REFUSED"}).json()["entries"]) == 1
    assert len(c.get("/api/logs/portal.log", params={"lines": 2}).json()["entries"]) == 2
    assert c.get("/api/logs/portal.log", params={"level": "x"}).status_code == 422


def test_passwords_are_hidden_on_screen_and_in_the_download(env):  # noqa: F811
    write_logs(env)
    c = login(env["c"])
    shown = c.get("/api/logs/portal.log").json()["entries"][0]
    assert "geheim123" not in shown and "PWD=***" in shown
    r = c.get("/api/logs/portal.log/download")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert "geheim123" not in r.text and "agent not reachable" in r.text


def test_no_other_file_can_be_read(env):  # noqa: F811
    write_logs(env)
    c = login(env["c"])
    for name in ("notes.txt", "..%2Fportal.sqlite", "portal.sqlite", "nope.log"):
        assert c.get("/api/logs/" + name).status_code == 404, name
        assert c.get("/api/logs/%s/download" % name).status_code == 404, name


def test_api_key_is_hidden_and_only_the_end_of_a_big_file_is_read(tmp_path):
    p = tmp_path / "agent.log"
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write("2026-11-27 09:00:00,000 INFO first line\n")
        f.write(("2026-11-27 09:00:01,000 INFO filler %s\n" % ("x" * 100)) * (TAIL_BYTES // 120))
        f.write("2026-11-27 09:00:02,000 ERROR key secret-api-key-123 refused\n")
    logs = LogFiles(str(tmp_path), secrets=["secret-api-key-123"])
    r = logs.tail("agent.log", lines=3)
    assert r["partial"] is True and "***" in r["entries"][0] and "secret-api-key-123" not in r["entries"][0]
    assert not any("first line" in e for e in logs.tail("agent.log", lines=5000)["entries"])


def test_no_log_folder_yet(tmp_path):
    assert LogFiles(str(tmp_path / "missing")).list() == []
