"""Test the built sickshitserver.exe on Windows against the stand-in MarkEzd.dll (CI only).

    python packaging/ci_exe_test.py dist/SickShitServer fake/cdecl

Runs the frozen program the way the laser PC will: init, check, run; then marks one order
through the portal's HTTP API and checks what reached the DLL; then kills the program and
checks that no laser process is left behind; then the unattended smoke test.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from http.cookiejar import CookieJar

DIST, DLL_DIR = (os.path.abspath(a) for a in sys.argv[1:3])
EXE = os.path.join(DIST, "sickshitserver.exe")
BASE = "http://127.0.0.1:8700"
MARKS = os.path.join(tempfile.gettempdir(), "lp_marks.log")


def step(msg):
    print("\n=== " + msg, flush=True)


def call(*args, check=True, env=None):
    r = subprocess.run([EXE] + list(args), cwd=DIST, capture_output=True, text=True, timeout=120, env=env)
    print(r.stdout[-3000:], r.stderr[-3000:])
    if check and r.returncode != 0:
        sys.exit("FAILED: sickshitserver.exe %s -> %s" % (" ".join(args), r.returncode))
    return r


class Api:
    def __init__(self):
        self.o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

    def req(self, method, path, body=None, files=None):
        headers, data = {}, None
        if files:
            boundary = "----lp"
            parts = []
            for k, v in (body or {}).items():
                parts.append('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (boundary, k, v))
            for k, (fname, content) in files.items():
                parts.append('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\n'
                             'Content-Type: application/octet-stream\r\n\r\n' % (boundary, k, fname))
            data = "".join(parts).encode() + list(files.values())[0][1] + ("\r\n--%s--\r\n" % boundary).encode()
            headers["Content-Type"] = "multipart/form-data; boundary=%s" % boundary
        elif body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        r = self.o.open(urllib.request.Request(BASE + path, data=data, headers=headers, method=method), timeout=30)
        return json.loads(r.read() or b"null")


def laser_processes():
    """Running sickshitserver.exe processes from the folder under test (an installed copy may run too)."""
    import ctypes
    from ctypes import wintypes as W

    psapi, k32 = ctypes.WinDLL("psapi"), ctypes.WinDLL("kernel32")
    k32.OpenProcess.restype = W.HANDLE
    k32.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    k32.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD)]
    k32.CloseHandle.argtypes = [W.HANDLE]
    pids, got = (W.DWORD * 4096)(), W.DWORD()
    psapi.EnumProcesses(ctypes.byref(pids), ctypes.sizeof(pids), ctypes.byref(got))
    mine = os.path.normcase(os.path.abspath(EXE))
    found = []
    for pid in pids[:got.value // ctypes.sizeof(W.DWORD)]:
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            continue
        buf, size = ctypes.create_unicode_buffer(1024), W.DWORD(1024)
        if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) and os.path.normcase(buf.value) == mine:
            found.append("pid %d %s" % (pid, buf.value))
        k32.CloseHandle(h)
    return found


def main():
    step("version, init, settings")
    call("--version")
    call("init", "--admin-user", "admin", "--admin-password", "admin-pass1")
    cfg_path = os.path.join(DIST, "sickshitserver.json")
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    cfg["laser"]["ezcad_dir"] = DLL_DIR
    cfg["station"]["open_browser"] = False
    cfg["station"]["port"] = 8700  # the default 80 may be taken on a build machine
    cfg["station"]["agent_port"] = 8721  # not 8701: an installed copy may be running on this PC
    cfg["station"]["listen"] = "127.0.0.1"  # no firewall prompt for the test exe
    json.dump(cfg, open(cfg_path, "w", encoding="utf-8"), indent=2)

    step("check")
    r = call("check")
    assert "DLL is 32-bit" in r.stdout and "Ready." in r.stdout, "check did not find the 32-bit DLL"

    step("run with the stand-in DLL")
    env = dict(os.environ, FAKE_MARK_LOG=MARKS, FAKE_MARK_MS="300")
    if os.path.exists(MARKS):
        os.remove(MARKS)
    proc = subprocess.Popen([EXE, "run"], cwd=DIST, env=env)
    api = Api()
    st = None
    for _ in range(60):
        if proc.poll() is not None:
            sys.exit("FAILED: sickshitserver.exe run ended with code %s (see its output above)" % proc.returncode)
        try:
            api.req("POST", "/api/login", {"username": "admin", "password": "admin-pass1"})
            st = api.req("GET", "/api/station")
            if st["agent"] and st["agent"]["state"] == "Idle":
                break
        except Exception:  # noqa: BLE001 - still starting
            pass
        time.sleep(1)
    assert st and st["agent"], "portal or agent did not come up within 60 s"
    print(json.dumps(st["agent"], indent=1))
    assert st["agent"]["driver"] == "ezcad" and st["agent"]["state"] == "Idle", "agent did not connect"
    assert st["agent"]["driver_process"]["pid"], "DLL not in a child process"
    for f in ("/static/app.js", "/static/style.css", "/static/fonts/barlow-semi-condensed-latin-600-normal.woff2"):
        with api.o.open(BASE + f, timeout=30) as r:  # the front-end and its bundled font are in the exe
            assert r.status == 200 and len(r.read()) > 1000, "missing from the build: " + f

    step("template with a {tag} placeholder, order, mark")
    ezd = "TAG={tag}\nDN=DN{dn}\nLOGO\n".encode("utf-8")  # the stand-in's .ezd format
    t = api.req("POST", "/api/templates", {"name": "ci_plate"}, files={"file": ("ci_plate.ezd", ezd)})
    mapping = {f["object_name"]: f["source_column"] for f in t["fields"]}
    print(mapping)
    assert mapping == {"DN": "=DN{dn}", "TAG": "tag"}, "placeholders not taken over"
    api.req("PUT", "/api/templates/%d/fields" % t["id"],
            [{"object_name": "TAG", "variable": False}, {"object_name": "DN", "variable": False}])
    api.req("POST", "/api/templates/%d/activate" % t["id"])
    api.req("POST", "/api/source/orders", {"order_no": "CI-1", "part_type": "TAG", "positions": [
        {"position": "10", "values": {"tag": "FT-Ü01", "dn": "50"}}]})
    job = api.req("POST", "/api/jobs/from-source", {"ref": "CI-1/10", "template_id": t["id"]})
    api.req("POST", "/api/jobs/%d/load" % job["id"])
    api.req("POST", "/api/jobs/%d/mark" % job["id"], {})
    for _ in range(40):
        if api.req("GET", "/api/jobs/%d" % job["id"])["status"] == "Marked":
            break
        time.sleep(0.5)
    marks = open(MARKS, encoding="utf-8").read().splitlines()
    print(marks)
    assert marks == ["fly=0|TAG=FT-Ü01|DN=DN50"], "wrong text reached the DLL"

    step("kill the program: no laser process may stay behind")
    print(laser_processes())
    subprocess.run(["taskkill", "/F", "/PID", str(proc.pid)], capture_output=True)  # no cleanup in the parent
    for _ in range(20):
        if not laser_processes():
            break
        time.sleep(1)
    left = laser_processes()
    print("left:", left)
    assert not left, "agent or DLL process left behind"

    step("smoke test, unattended, from the exe")
    r = call("smoke-test", "--owner-window", "none", "--unattended", env=dict(os.environ, FAKE_INPUTS="5"))
    assert "unattended initialisation worked" in r.stdout

    print("\nALL EXE CHECKS PASSED")


if __name__ == "__main__":
    main()
