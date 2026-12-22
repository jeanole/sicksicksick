"""Program update from GitHub releases, and going back (laserportal/updater.py, Settings)."""

import hashlib
import http.server
import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from laserportal import __version__, updater
from laserportal.app_config import AppConfig
from laserportal.backend.app import create_app
from laserportal.common import states as S
from tests.test_backend import env, login  # noqa: F401 - the portal fixture

NEW = "9.9.0"


# ------------------------------------------------------------------ a fake GitHub


def program_zip(version, extra=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("SickShitServer/sickshitserver.exe", "exe %s" % version)
        z.writestr("SickShitServer/_internal/lib.dll", "lib %s" % version)
        z.writestr("SickShitServer/LIESMICH.txt", "liesmich %s" % version)
        z.writestr("SickShitServer/sic-sniffer/sic-sniffer.exe", "sniffer %s" % version)
        for name, data in (extra or {}).items():
            z.writestr(name, data)
    return buf.getvalue()


class GitHub:
    """Serves /repos/<repo>/releases and the release files, like api.github.com does."""

    def __init__(self):
        self.files = {}
        self.releases = []
        gh = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith("/repos/me/prog/releases"):
                    body = json.dumps(gh.releases).encode()
                elif self.path in gh.files:
                    body = gh.files[self.path]
                else:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def add(self, version, data=None, sha=None, **kw):
        data = data if data is not None else program_zip(version)
        name = "SickShitServer-%s-win32.zip" % version
        self.files["/dl/" + name] = data
        self.files["/dl/" + name + ".sha256"] = ("%s  %s\n" % (sha or hashlib.sha256(data).hexdigest(), name)).encode()
        rel = {"tag_name": "v" + version, "name": "SickShitServer " + version, "published_at": "2026-12-08T10:00:00Z",
               "body": "notes " + version, "html_url": "x", "draft": False, "prerelease": False,
               "assets": [{"name": name, "browser_download_url": self.url + "/dl/" + name, "size": len(data)},
                          {"name": name + ".sha256", "browser_download_url": self.url + "/dl/" + name + ".sha256"}]}
        rel.update(kw)
        self.releases.append(rel)
        return rel


@pytest.fixture
def github(monkeypatch):
    gh = GitHub()
    monkeypatch.setenv("LASERPORTAL_UPDATE_API", gh.url)
    yield gh
    gh.server.shutdown()


def make_root(tmp_path, version="1.0.0"):
    """A program folder as on the laser PC: the program, its settings and data."""
    root = tmp_path / "SickShitServer"
    (root / "_internal").mkdir(parents=True)
    (root / "sickshitserver.exe").write_text("exe %s" % version)
    (root / "_internal" / "lib.dll").write_text("lib %s" % version)
    (root / "docs").mkdir()
    (root / "docs" / "operator-guide.md").write_text("guide %s" % version)
    (root / "sic-sniffer").mkdir()
    (root / "sic-sniffer" / "sic-sniff-1.log").write_text("a log from site")
    (root / "sickshitserver.json").write_text("{}")
    (root / "data").mkdir()
    (root / "data" / "portal.sqlite").write_text("db")
    (root / "my-notes.txt").write_text("the user's own file")
    return str(root)


# ------------------------------------------------------------------ pieces


def test_versions():
    assert updater.parse_version("v0.8.0") == (0, 8, 0) and updater.parse_version("0.10.1") == (0, 10, 1)
    assert updater.parse_version("0.8.0-rc1") is None and updater.parse_version("latest") is None
    assert updater.newer("0.10.0", "0.9.9") and not updater.newer("0.7.9", "0.8.0") and not updater.newer("x", "0.1.0")


def test_releases_only_published_ones_with_the_windows_zip(github):
    github.add("0.8.0")
    github.add("0.9.0", draft=True)
    github.add("0.9.1-rc1")
    github.add("0.8.1", prerelease=True)
    rel = github.add("0.8.2")
    rel["assets"] = rel["assets"][:1]  # CI has not attached the .sha256 yet
    github.add("0.10.0")
    got = updater.releases("me/prog")
    assert [r["version"] for r in got] == ["0.10.0", "0.8.0"]  # newest first, by number
    assert got[0]["notes"] == "notes 0.10.0" and got[0]["zip_url"].endswith("SickShitServer-0.10.0-win32.zip")
    with pytest.raises(updater.UpdateError, match="no repository"):
        updater.releases("me/other")
    with pytest.raises(updater.UpdateError, match="owner/name"):
        updater.releases("not a repo")


def test_github_unreachable_is_said_plainly(monkeypatch):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # nothing listens there
    monkeypatch.setenv("LASERPORTAL_UPDATE_API", "http://127.0.0.1:%d" % port)
    with pytest.raises(updater.UpdateError, match="not reachable"):
        updater.releases("me/prog", timeout=2)


def test_download_checks_the_sha256(github, tmp_path):
    root = make_root(tmp_path)
    github.add("0.8.0")
    github.add("0.8.1", sha="0" * 64)
    rels = {r["version"]: r for r in updater.releases("me/prog")}
    seen = []
    z = updater.download(rels["0.8.0"], root, lambda done, total: seen.append((done, total)))
    assert os.path.isfile(z) and seen[-1][0] == seen[-1][1] > 0
    with pytest.raises(updater.UpdateError, match="damaged"):
        updater.download(rels["0.8.1"], root)
    assert not [n for n in os.listdir(os.path.dirname(z)) if "0.8.1" in n]  # nothing half-done left


def test_unpack_finds_the_program_and_refuses_paths_outside(tmp_path):
    root = make_root(tmp_path)
    z = tmp_path / "a.zip"
    z.write_bytes(program_zip(NEW))
    folder = updater.unpack(str(z), root, NEW)
    assert open(os.path.join(folder, "sickshitserver.exe")).read() == "exe " + NEW
    z.write_bytes(program_zip(NEW, {"../../evil.txt": "x"}))
    with pytest.raises(updater.UpdateError, match="outside"):
        updater.unpack(str(z), root, NEW)
    z.write_bytes(b"not a zip")
    with pytest.raises(updater.UpdateError, match="cannot be opened"):
        updater.unpack(str(z), root, NEW)


def test_swap_moves_only_program_files_and_undo_puts_them_back(tmp_path):
    root = make_root(tmp_path)
    z = tmp_path / "a.zip"
    z.write_bytes(program_zip(NEW))
    src = updater.unpack(str(z), root, NEW)
    done = updater.swap(root, src)
    read = lambda *p: open(os.path.join(root, *p)).read()  # noqa: E731
    assert read("sickshitserver.exe") == "exe " + NEW and read("_internal", "lib.dll") == "lib " + NEW
    assert read("sickshitserver.json") == "{}" and read("data", "portal.sqlite") == "db"
    assert read("my-notes.txt") == "the user's own file"
    assert not os.path.exists(os.path.join(root, "docs"))  # the new version has none: gone with the old one
    assert read("sic-sniffer", "sic-sniff-1.log") == "a log from site"  # the sniffer's logs go along
    updater.undo(done)
    assert read("sickshitserver.exe") == "exe 1.0.0" and read("docs", "operator-guide.md") == "guide 1.0.0"


def test_an_update_without_the_sniffer_takes_it_away_and_its_logs_stay_with_the_old_version(tmp_path):
    """The releases have none since 0.8.40."""
    root = make_root(tmp_path)
    kept = updater.keep_current(root, "1.0.0")
    src = tmp_path / "new"
    src.mkdir()
    (src / "sickshitserver.exe").write_text("exe " + NEW)
    done = updater.swap(root, str(src))
    assert not os.path.exists(os.path.join(root, "sic-sniffer"))
    assert open(os.path.join(kept, "sic-sniffer", "sic-sniff-1.log")).read() == "a log from site"
    updater.undo(done)
    assert os.path.exists(os.path.join(root, "sic-sniffer", "sic-sniff-1.log"))


def test_keep_current_and_prune(tmp_path):
    root = make_root(tmp_path)
    kept = updater.keep_current(root, "1.0.0")
    assert open(os.path.join(kept, "sickshitserver.exe")).read() == "exe 1.0.0"
    assert not os.path.exists(os.path.join(kept, "data")) and not os.path.exists(os.path.join(kept, "sickshitserver.json"))
    for v in ("0.7.0", "0.8.0", "0.9.0"):
        d = os.path.join(root, "versions", v)
        os.makedirs(d)
        open(os.path.join(d, "sickshitserver.exe"), "w").close()
        open(os.path.join(d, updater.COMPLETE), "w").close()
    os.makedirs(os.path.join(root, "versions", "0.6.0"))  # a copy cut off half-way
    assert [v["version"] for v in updater.local_versions(root)] == ["1.0.0", "0.9.0", "0.8.0", "0.7.0"]
    assert updater.prune(root, 2, ["0.7.0"]) == ["0.8.0"]
    assert sorted(os.listdir(os.path.join(root, "versions"))) == ["0.7.0", "0.9.0", "1.0.0"]


# ------------------------------------------------------------------ the helper, for real

SERVER = """
import http.server, json, os, sys
version = open(os.path.join(sys.argv[2], "sickshitserver.exe")).read().split()[1]
if version == "broken":
    sys.exit(3)
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"version": version}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a): pass
open(os.path.join(sys.argv[2], "started.txt"), "a").write(version + "\\n")
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
"""


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture
def helper_plan(tmp_path):
    """A plan as the portal writes it; 'starting the program' runs a tiny portal that says the
    version written in the sickshitserver.exe it finds in the folder."""
    root = make_root(tmp_path)
    script = tmp_path / "fake_portal.py"
    script.write_text(SERVER)
    port = free_port()
    procs = []

    def plan(new_version, health_timeout=20):
        z = tmp_path / "new.zip"
        z.write_bytes(program_zip(new_version))
        src = updater.unpack(str(z), root, new_version)
        updater.keep_current(root, "1.0.0")
        p = {"kind": "update", "from": "1.0.0", "to": new_version, "root": root, "source": src, "pid": 0,
             "url": "http://127.0.0.1:%d" % port, "by": "admin", "created_at": time.time(),
             "start": [sys.executable, str(script), str(port), root], "keep_versions": 3,
             "expect_version": True, "health_timeout": health_timeout}
        path = os.path.join(root, "update", "plan.json")
        with open(path, "w") as f:
            json.dump(p, f)
        return path

    def start(cmd, cwd):
        p = subprocess.Popen(cmd, cwd=cwd)
        procs.append(p)
        return p

    start.procs = procs
    yield root, plan, start
    for p in procs:
        if p.poll() is None:
            p.kill()


def test_helper_installs_and_the_new_version_answers(helper_plan):
    root, plan, start = helper_plan
    result = updater.apply(plan(NEW), start=start)
    assert result["ok"], result
    assert open(os.path.join(root, "sickshitserver.exe")).read() == "exe " + NEW
    assert open(os.path.join(root, "started.txt")).read().split() == [NEW]
    assert [v["version"] for v in updater.local_versions(root)] == ["1.0.0"]  # to go back to
    for gone in ("trash", "staging", "plan.json"):
        assert not os.path.exists(os.path.join(root, "update", gone))
    assert updater.last_result(root)["ok"] and updater.last_result(root)["to"] == NEW
    assert open(os.path.join(root, "data", "portal.sqlite")).read() == "db"


def test_helper_goes_back_when_the_new_version_does_not_start(helper_plan):
    root, plan, start = helper_plan
    result = updater.apply(plan("broken"), start=start)
    assert not result["ok"] and "1.0.0 runs again" in result["message"] and "ended at once" in result["message"]
    assert open(os.path.join(root, "sickshitserver.exe")).read() == "exe 1.0.0"
    assert open(os.path.join(root, "docs", "operator-guide.md")).read() == "guide 1.0.0"
    assert open(os.path.join(root, "started.txt")).read().split() == ["1.0.0"]  # the old one started again
    assert not updater.last_result(root)["ok"]


def test_helper_goes_back_when_another_version_answers(helper_plan):
    root, plan, start = helper_plan
    p = plan(NEW, health_timeout=8)
    with open(p) as f:
        data = json.load(f)
    data["to"] = "9.9.1"  # it will say 9.9.0
    with open(p, "w") as f:
        json.dump(data, f)
    result = updater.apply(p, start=start)
    assert not result["ok"] and "another version answers" in result["message"]
    assert open(os.path.join(root, "sickshitserver.exe")).read() == "exe 1.0.0"


def test_rollback_from_a_kept_version(helper_plan):
    root, plan, start = helper_plan
    assert updater.apply(plan(NEW), start=start)["ok"]
    for p in start.procs:  # end the "new version" like the portal would
        p.kill()
        p.wait()
    src = os.path.join(root, "versions", "1.0.0")
    updater.keep_current(root, NEW)
    with open(os.path.join(root, "update", "plan.json"), "w") as f:
        json.dump({"kind": "rollback", "from": NEW, "to": "1.0.0", "root": root, "source": src, "pid": 0,
                   "url": "http://127.0.0.1:1", "start": [sys.executable, "-c", "import time; time.sleep(30)"],
                   "keep_versions": 3, "expect_version": False, "health_timeout": 3}, f)
    # an old version without /api/version: any answer counts; here nothing answers -> back to NEW
    result = updater.apply(os.path.join(root, "update", "plan.json"), start=start)
    assert not result["ok"] and open(os.path.join(root, "sickshitserver.exe")).read() == "exe " + NEW
    assert os.path.isfile(os.path.join(src, "sickshitserver.exe"))  # still kept


# ------------------------------------------------------------------ the portal


@pytest.fixture
def settings_file(tmp_path):
    p = str(tmp_path / "sickshitserver.json")
    AppConfig.write_default(p)
    return p


def test_version_needs_no_sign_in(env):  # noqa: F811
    c = TestClient(create_app(env["portal"], env["auth"], ["testclient"]))
    assert c.get("/api/version").json() == {"version": __version__}


def test_settings_card_from_source_says_why_not(env, settings_file, github, monkeypatch):  # noqa: F811
    monkeypatch.delenv("LASERPORTAL_UPDATE_ROOT", raising=False)
    github.add("9.9.0")
    app = create_app(env["portal"], env["auth"], ["testclient"], settings_path=settings_file)
    c = login(TestClient(app), "admin", "admin-pass")
    AppConfig.load(settings_file)
    r = c.get("/api/update?refresh=1").json()
    assert r["current"] == __version__ and r["repo"] == "jeanole/sicksicksick"
    assert "only the Windows program" in r["unavailable"] and not r["can_install"]
    assert c.post("/api/update", json={"version": NEW}).status_code == 409
    op = login(TestClient(app), "op", "operator-pass")
    assert op.get("/api/update").status_code == 403


def test_install_from_the_settings_card(env, settings_file, github, tmp_path, monkeypatch):  # noqa: F811
    from laserportal.station_setup import save_settings

    root = make_root(tmp_path)
    monkeypatch.setenv("LASERPORTAL_UPDATE_ROOT", root)
    save_settings(settings_file, {"update.repo": "me/prog"})
    github.add(NEW)
    started, stopped = [], []
    monkeypatch.setattr(updater, "_start", lambda cmd, cwd: started.append(cmd))
    monkeypatch.setattr(updater, "check_program", lambda folder, version: None)  # no real exe here
    app = create_app(env["portal"], env["auth"], ["testclient"], settings_path=settings_file)
    app.state.request_stop = lambda: stopped.append(1)
    c = login(TestClient(app), "admin", "admin-pass")
    r = c.get("/api/update").json()
    assert r["unavailable"] is None and r["can_install"] and r["latest"] == NEW and r["releases"][0]["newer"]

    real = env["portal"].station
    monkeypatch.setattr(env["portal"], "station", lambda: {**real(), "agent": {"state": S.LOADED}})
    assert c.get("/api/update").json()["busy"].startswith("the laser is busy")
    r = c.post("/api/update", json={"version": NEW})
    assert r.status_code == 409 and "busy" in r.json()["detail"]
    monkeypatch.setattr(env["portal"], "station", real)

    # going back only to what is kept in versions\\ (and not to the running version)
    r = c.post("/api/update", json={"version": __version__, "source": "local"})
    assert r.status_code == 409 and "runs" in r.json()["detail"]
    r = c.post("/api/update", json={"version": "0.1.0", "source": "local"})
    assert r.status_code == 409 and "not kept" in r.json()["detail"]
    r = c.post("/api/update", json={"version": NEW})
    assert r.status_code == 200, r.text
    for _ in range(100):
        if stopped:
            break
        time.sleep(0.1)
    assert stopped == [1], c.get("/api/update").json()["job"]
    plan = json.load(open(os.path.join(root, "update", "plan.json")))
    assert plan["from"] == __version__ and plan["to"] == NEW and plan["kind"] == "update" and plan["expect_version"]
    assert plan["start"] == [os.path.join(root, "sickshitserver.exe"), "run", "--config", settings_file]
    kept = os.path.join(root, "versions", __version__)
    assert started == [[os.path.join(kept, "sickshitserver.exe"), "apply-update", "--plan",
                        os.path.join(root, "update", "plan.json")]]
    assert os.path.isfile(os.path.join(kept, updater.COMPLETE))
    assert os.path.isfile(plan["db_backup"]) and "before-update-" + NEW in plan["db_backup"]
    assert open(os.path.join(plan["source"], "sickshitserver.exe")).read() == "exe " + NEW
    assert c.post("/api/update", json={"version": NEW}).json()["detail"] == "an update is already being prepared"
    changes = c.get("/api/changes").json()
    assert any(ch["subject"] == "program" and ch["new_value"] == NEW for ch in changes)


def test_install_only_at_the_laser_pc(env, settings_file, github, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setenv("LASERPORTAL_UPDATE_ROOT", make_root(tmp_path))
    app = create_app(env["portal"], env["auth"], ["127.0.0.1"], settings_path=settings_file)
    app.state.request_stop = lambda: None
    c = login(TestClient(app), "admin", "admin-pass")
    assert not c.get("/api/update").json()["can_install"]
    assert c.post("/api/update", json={"version": NEW}).status_code == 403
