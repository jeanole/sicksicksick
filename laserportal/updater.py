"""Update the program from its GitHub releases, and go back to an earlier version.

Only the Windows program (sickshitserver.exe) updates itself; run from source it only shows what
there is. Everything happens in the program folder, next to sickshitserver.exe:

    versions\\<version>\\      earlier versions, complete: what "back to ..." installs
    update\\download\\         the zip being fetched (.part until its SHA-256 is checked)
    update\\staging\\<version>\\  the unpacked new version
    update\\trash\\            the replaced program files, until the new version answers
    update\\plan.json          what the helper is to do
    update\\swap.json          the file moves of a swap under way (gone once it is settled)
    update\\recover.cmd        puts the files back after a swap that was cut off (see recover)
    update\\result.json        how the last update or rollback went (shown in Settings)
    update\\update.log         every step, for both processes

sickshitserver.json, data\\ (database, templates, logs) and everything else in the folder stay
where they are: only the program files (PROGRAM_ENTRIES and whatever else the new version brings)
are swapped.

The steps, started by an admin in Settings while the laser is idle:
 1. portal: download the zip of the release and its .sha256, check, unpack to update\\staging, run
    the new exe once with --version (does it start on this PC at all?);
 2. portal: copy the running version to versions\\<current> (unless it is there already), copy the
    database to data\\backups\\before-update-...;
 3. portal: write update\\plan.json, start the helper - the copy in versions\\<current>, so no file
    it runs from is replaced - with 'apply-update', and end (the agent ends with it);
 4. helper: wait until the portal has ended, move the program files to update\\trash, move the new
    ones in, start 'sickshitserver.exe run' and wait until the new portal answers with its version;
 5. helper: if it does not answer in time (or ends): stop it, put the old files back, start the
    old version again. Either way update\\result.json says what happened.

Going back is the same with versions\\<older> as the source instead of update\\staging. Nothing
in the database is undone: an older version opens a newer database (columns are only ever added),
and the copy from step 2 is there if a newer version's data must go.

A swap that is cut off (power loss, the helper ended, a file that stays locked) leaves the folder
half-swapped, possibly without a program that starts. update\\swap.json lists the moves, written
before the first one; recover() puts back whatever was moved. It runs from the Startup script at
logon (update\\recover.cmd, with the copy in versions\\<old>, which no swap touches) and at the
start of 'run'.
"""

import hashlib
import http.client
import json
import logging
import os
import re
import shutil
import ssl
import stat
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from typing import Callable, Dict, List, Optional, Tuple

from . import __version__

log = logging.getLogger("laserportal.update")

DEFAULT_REPO = "jeanole/sicksicksick"
ASSET = "SickShitServer-%s-win32.zip"
EXE = "sickshitserver.exe"
# The program as the release zip brings it. Swapped as a whole; anything else in the folder stays.
PROGRAM_ENTRIES = ("sickshitserver.exe", "_internal", "docs", "sic-sniffer", "LIESMICH.txt", "LICENSE.md")
# Never touched, whatever a zip contains.
KEEP = {"sickshitserver.json", "laserportal.json", "data", "demo-data", "versions", "update", "startup-error.log"}
COMPLETE = ".complete"  # in versions\<v>: the copy is whole (a copy cut off half-way has none)
HEALTH_TIMEOUT = 180.0  # s for the new version to answer (a slow PC loads the camera libraries)
WAIT_EXIT_TIMEOUT = 120.0
# A swap.json older than this belongs to no helper still at work, whatever its process id says now
# (the id may have gone to another program after a restart of the PC).
JOURNAL_FRESH = 900.0
HELPER_SETTLE = 3.0  # s the portal watches the helper it started before it ends itself


class UpdateError(Exception):
    pass


# ------------------------------------------------------------------------------- versions


def parse_version(text: str) -> Optional[Tuple[int, ...]]:
    """'v0.8.0' / '0.8.0' -> (0, 8, 0); anything else (pre-releases like 0.8.0-rc1) -> None."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+){1,3})", (text or "").strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else None


def newer(a: str, b: str) -> bool:
    """Is version A newer than B?"""
    pa, pb = parse_version(a), parse_version(b)
    return bool(pa and pb and pa > pb)


def program_root() -> Optional[str]:
    """The folder of sickshitserver.exe; None when run from source (no self-update then)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.environ.get("LASERPORTAL_UPDATE_ROOT") or None  # tests


def _dirs(root: str) -> Dict[str, str]:
    up = os.path.join(root, "update")
    return {"versions": os.path.join(root, "versions"), "update": up,
            "download": os.path.join(up, "download"), "staging": os.path.join(up, "staging"),
            "trash": os.path.join(up, "trash"), "plan": os.path.join(up, "plan.json"),
            "journal": os.path.join(up, "swap.json"), "recover": os.path.join(up, "recover.cmd"),
            "result": os.path.join(up, "result.json"), "log": os.path.join(up, "update.log")}


def local_versions(root: str) -> List[Dict]:
    """Earlier versions kept in versions\\, newest first."""
    d = _dirs(root)["versions"]
    out = []
    for name in os.listdir(d) if os.path.isdir(d) else []:
        p = os.path.join(d, name)
        if parse_version(name) and os.path.isfile(os.path.join(p, EXE)) and os.path.isfile(os.path.join(p, COMPLETE)):
            out.append({"version": name, "path": p, "kept_at": os.path.getmtime(os.path.join(p, COMPLETE))})
    return sorted(out, key=lambda v: parse_version(v["version"]), reverse=True)


def last_result(root: str) -> Optional[Dict]:
    try:
        with open(_dirs(root)["result"], encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write_json(path: str, data: Dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())  # on disk before anything relies on it (power cut during a swap)
    os.replace(tmp, path)


def _file_log(root: str) -> logging.Handler:
    path = _dirs(root)["log"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    h = logging.FileHandler(path, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(process)d %(levelname)s %(message)s"))
    return h


# ------------------------------------------------------------------------------- GitHub


def _get(url: str, timeout: float = 20.0, accept: str = "application/vnd.github+json"):
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "SickShitServer/%s" % __version__})
    return urllib.request.urlopen(req, timeout=timeout)  # the system's proxy settings apply


def _api_base() -> str:
    return os.environ.get("LASERPORTAL_UPDATE_API", "https://api.github.com")  # tests: a local server


def releases(repo: str, timeout: float = 20.0) -> List[Dict]:
    """Published releases of REPO with a Windows zip, newest first."""
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo or ""):
        raise UpdateError("update.repo must look like owner/name, not %r" % repo)
    url = "%s/repos/%s/releases?per_page=30" % (_api_base(), repo)
    try:
        with _get(url, timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise UpdateError("GitHub: no repository %s (or it is private)" % repo)
        if e.code == 403:
            raise UpdateError("GitHub refuses for now (too many requests from this network?): try again in an hour")
        raise UpdateError("GitHub answered %s" % e.code)
    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
        raise UpdateError("GitHub not reachable from this PC: %s" % getattr(e, "reason", e))
    except ValueError:
        raise UpdateError("GitHub's answer could not be read")
    out = []
    for rel in data if isinstance(data, list) else []:
        version = parse_version(rel.get("tag_name") or "")
        if rel.get("draft") or rel.get("prerelease") or not version:
            continue
        v = ".".join(str(x) for x in version)
        assets = {a.get("name"): a for a in rel.get("assets") or []}
        z, s = assets.get(ASSET % v), assets.get(ASSET % v + ".sha256")
        if not z or not s:
            continue  # published, but CI has not attached the zip yet
        out.append({"version": v, "name": rel.get("name") or rel.get("tag_name"), "published": rel.get("published_at"),
                    "notes": (rel.get("body") or "")[:4000], "url": rel.get("html_url"),
                    "zip_url": z.get("browser_download_url"), "sha_url": s.get("browser_download_url"),
                    "size": z.get("size") or 0})
    return sorted(out, key=lambda r: parse_version(r["version"]), reverse=True)


def download(rel: Dict, root: str, progress: Callable[[int, int], None] = lambda done, total: None) -> str:
    """The release's zip in update\\download, checked against its .sha256."""
    d = _dirs(root)["download"]
    os.makedirs(d, exist_ok=True)
    name = ASSET % rel["version"]
    try:
        with _get(rel["sha_url"], 30, "application/octet-stream") as r:
            line = r.read(4096).decode("utf-8", "replace").strip()
    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
        raise UpdateError("checksum file not downloaded: %s" % getattr(e, "reason", e))
    m = re.match(r"([0-9a-fA-F]{64})\b", line)
    if not m:
        raise UpdateError("checksum file of %s cannot be read" % rel["version"])
    want = m.group(1).lower()
    path = os.path.join(d, name)
    part = path + ".part"
    h = hashlib.sha256()
    try:
        with _get(rel["zip_url"], 60, "application/octet-stream") as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or rel.get("size") or 0)
            done = 0
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                progress(done, total)
    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
        _remove(part)
        raise UpdateError("download cut off: %s" % getattr(e, "reason", e))
    if h.hexdigest() != want:
        _remove(part)
        raise UpdateError("the download of %s is damaged (SHA-256 does not match): nothing was changed" % name)
    os.replace(part, path)
    return path


def unpack(zip_path: str, root: str, version: str) -> str:
    """The zip into update\\staging\\<version>; returns the folder holding sickshitserver.exe."""
    dest = os.path.join(_dirs(root)["staging"], version)
    _rmtree(dest)
    os.makedirs(dest)
    try:
        with zipfile.ZipFile(zip_path) as z:
            for info in z.infolist():
                target = os.path.realpath(os.path.join(dest, info.filename))
                if not target.startswith(os.path.realpath(dest) + os.sep):
                    raise UpdateError("the zip contains a path outside its folder: %s" % info.filename)
            z.extractall(dest)
    except zipfile.BadZipFile as e:
        raise UpdateError("the zip cannot be opened: %s" % e)
    for d, _dirs_, files in os.walk(dest):
        if EXE in files:
            return d
    raise UpdateError("the zip holds no %s" % EXE)


def check_program(folder: str, version: str) -> None:
    """Runs the new exe once with --version: it must start on this PC and be VERSION."""
    exe = os.path.join(folder, EXE)
    try:
        p = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=120, cwd=folder,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise UpdateError("the new program does not start on this PC: %s" % e)
    said = (p.stdout + p.stderr).strip()
    if version not in said.split():
        raise UpdateError("the new program says %r instead of version %s" % (said[-200:], version))


# --------------------------------------------------------------------------- file moves


def _remove(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def _rmtree(path: str) -> None:
    def writable(fn, p, _exc):  # a read-only file (copied with its attributes): once more, writable
        try:
            os.chmod(p, stat.S_IWRITE)
            fn(p)
        except OSError:
            pass

    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path, onerror=writable)
    elif os.path.lexists(path):
        _remove(path)


def _retry(fn, what: str, timeout: float = 60.0):
    """FN until it works: a file can stay locked for a moment after its program ended
    (the DLL's child process, an antivirus scan)."""
    end = time.time() + timeout
    while True:
        try:
            return fn()
        except OSError as e:
            if time.time() > end:
                raise UpdateError("%s: %s" % (what, e))
            time.sleep(1.0)


def program_names(root: str, source: str) -> Tuple[List[str], List[str]]:
    """(entries of the running version to move away, entries of SOURCE to move in)."""
    incoming = sorted(n for n in os.listdir(source) if n not in KEEP and n != COMPLETE)
    if EXE not in incoming:
        raise UpdateError("%s holds no %s" % (source, EXE))
    current = sorted(n for n in set(PROGRAM_ENTRIES) | set(incoming) if n not in KEEP
                     and os.path.lexists(os.path.join(root, n)))
    return current, incoming


def keep_current(root: str, version: str) -> str:
    """Copies the running version's program files to versions\\<version> (for going back).

    The running files can be read; only replacing them has to wait until the program has ended.
    """
    dest = os.path.join(_dirs(root)["versions"], version)
    if os.path.isfile(os.path.join(dest, COMPLETE)) and os.path.isfile(os.path.join(dest, EXE)):
        return dest
    _rmtree(dest)
    os.makedirs(dest)
    for n in PROGRAM_ENTRIES:
        src = os.path.join(root, n)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(dest, n))
        elif os.path.isfile(src):
            shutil.copy2(src, os.path.join(dest, n))
    if not os.path.isfile(os.path.join(dest, EXE)):
        _rmtree(dest)
        raise UpdateError("no %s in %s: is this the program folder?" % (EXE, root))
    with open(os.path.join(dest, COMPLETE), "w", encoding="utf-8") as f:
        f.write("%s kept %s\n" % (version, time.strftime("%Y-%m-%d %H:%M:%S")))
    return dest


def _trash_dirs(root: str) -> List[str]:
    """update\\trash and the stand-ins made when it could not be emptied (trash-<time>)."""
    up = _dirs(root)["update"]
    return [os.path.join(up, n) for n in (os.listdir(up) if os.path.isdir(up) else [])
            if n == "trash" or n.startswith("trash-")]


def _clear_trash(root: str) -> None:
    for p in _trash_dirs(root):
        _rmtree(p)


def _empty_trash(root: str) -> str:
    """An empty folder for the files moved away. What an earlier update left in update\\trash and
    cannot be deleted (a file held open) must not stop this one: then a folder of its own."""
    _clear_trash(root)
    trash = _dirs(root)["trash"]
    if os.path.lexists(trash):
        trash = "%s-%d" % (trash, int(time.time()))
        log.warning("update\\trash cannot be emptied (a file in it is in use?): using %s", trash)
    os.makedirs(trash)
    return trash


def recover_script(exe: str, root: str) -> bytes:
    """update\\recover.cmd: EXE (the helper's own program, in versions\\) puts the files of ROOT back.
    In the console's code page, as cmd.exe reads a batch file; a % in a path doubled."""
    line = '@echo off\r\n"%s" apply-update --recover "%s"\r\n' % (exe.replace("%", "%%"), root.replace("%", "%%"))
    try:
        return line.encode("oem" if sys.platform == "win32" else "utf-8")
    except (UnicodeEncodeError, LookupError):
        return line.encode("utf-8", "replace")


def _write_journal(root: str, moves: List[Tuple[str, str]], helper_exe: Optional[str], info: Optional[Dict]) -> None:
    d = _dirs(root)
    if helper_exe:
        os.makedirs(d["update"], exist_ok=True)
        with open(d["recover"], "wb") as f:
            f.write(recover_script(helper_exe, root))
            f.flush()
            os.fsync(f.fileno())
    _write_json(d["journal"], dict(info or {}, pid=os.getpid(), at=time.time(), moves=[list(m) for m in moves]))


def journal(root: str) -> Optional[Dict]:
    """update\\swap.json: the moves of a swap that is not settled yet, or None."""
    try:
        with open(_dirs(root)["journal"], encoding="utf-8") as f:
            j = json.load(f)
        return j if isinstance(j, dict) and isinstance(j.get("moves"), list) else None
    except (OSError, ValueError):
        return None


def forget(root: str) -> None:
    """The swap is settled (the new version answers, or everything is back): nothing to recover."""
    d = _dirs(root)
    _remove(d["journal"])
    _remove(d["recover"])


def swap(root: str, source: str, helper_exe: Optional[str] = None, info: Optional[Dict] = None) -> List[Tuple[str, str]]:
    """Old program files to update\\trash, SOURCE's into ROOT. Returns the moves done (for undo);
    on an error everything done is undone before it is raised.

    All moves are written to update\\swap.json before the first one (with update\\recover.cmd, run
    by HELPER_EXE, by default this program when it is the exe): cut off at any point, recover()
    puts back what was moved. The caller forgets it (forget) once the swap is settled."""
    current, incoming = program_names(root, source)
    trash = _empty_trash(root)
    moves = [(os.path.join(root, n), os.path.join(trash, n)) for n in current] + \
            [(os.path.join(source, n), os.path.join(root, n)) for n in incoming]
    if helper_exe is None and getattr(sys, "frozen", False):
        helper_exe = sys.executable
    _write_journal(root, moves, helper_exe, info)
    done: List[Tuple[str, str]] = []
    try:
        for i, (a, b) in enumerate(moves):
            out = i < len(current)
            _retry(lambda: os.rename(a, b), "%s cannot be moved (still in use?)" % a if out
                   else "%s cannot be moved in" % b, timeout=60 if out else 20)
            done.append((a, b))
    except Exception:
        undo(done)
        forget(root)  # everything is back
        raise
    keep_sniffer_logs(os.path.join(trash, "sic-sniffer"), os.path.join(root, "sic-sniffer"))
    return done


def undo(done: List[Tuple[str, str]], timeout: float = 60.0) -> None:
    """Puts back the moves (a to b) in DONE, last first. A move that did not happen (a is still
    there, or b is not) is passed over, so the list of a swap that was cut off can be given too."""
    for a, b in reversed(done):
        if os.path.lexists(a) or not os.path.lexists(b):
            continue
        _retry(lambda: os.rename(b, a), "cannot put %s back to %s" % (b, a), timeout=timeout)


def _helper_at_work(j: Dict) -> bool:
    """Is the helper that wrote this swap.json still running? (Then the files are its business.)"""
    pid = int(j.get("pid") or 0)
    fresh = time.time() - float(j.get("at") or 0) < JOURNAL_FRESH
    return bool(pid and pid != os.getpid() and fresh and _alive(pid))


def recover(root: str, timeout: float = 60.0) -> Optional[Dict]:
    """After a swap that was cut off: put the moved files back, so the version from before starts
    again. None when there is nothing to do (no swap.json, or its helper is still at work); else
    the result, also written to update\\result.json. If a file cannot be moved yet, swap.json
    stays and the next start tries again."""
    j = journal(root)
    if j is None or _helper_at_work(j):
        return None
    d = _dirs(root)
    handler = _file_log(root)
    log.addHandler(handler)
    result = {"kind": j.get("kind") or "update", "from": j.get("from"), "to": j.get("to"), "ok": False,
              "started_at": j.get("at"), "finished_at": time.time()}
    try:
        log.warning("the swap to %s was cut off: putting the files of %s back", j.get("to"), j.get("from"))
        try:
            undo([(str(a), str(b)) for a, b in j["moves"]], timeout=timeout)
        except (UpdateError, OSError, ValueError, TypeError) as e:
            log.error("files not put back: %s", e)
            result["message"] = "the update to %s was cut off, and the files of %s are not back yet: %s" % (
                j.get("to"), j.get("from"), e)
            _write_json(d["result"], result)
            return result
        forget(root)
        _remove(d["plan"])
        _clear_trash(root)
        result["message"] = "the update to %s was cut off (power loss, or the helper was ended); the files of %s " \
                            "were put back" % (j.get("to"), j.get("from"))
        log.warning(result["message"])
        _write_json(d["result"], result)
        return result
    finally:
        log.removeHandler(handler)
        handler.close()


def at_start(root: Optional[str]) -> Optional[Dict]:
    """At the start of 'run' in the program folder: settle a swap its helper did not finish. Never
    raises. This program runs, so its own files are whole (the exe is moved last, out and in):
    as the new version, the swap is complete and only the helper's tidying up is left; as the old
    one, at most the first small files were moved away, and they are put back."""
    try:
        j = journal(root) if root else None
        if j is None or _helper_at_work(j):
            return None  # the usual case: the helper started this program and waits for its answer
        d = _dirs(root)
        if j.get("to") == __version__:
            forget(root)
            _remove(d["plan"])
            _clear_trash(root)
            result = {"kind": j.get("kind") or "update", "from": j.get("from"), "to": j.get("to"), "ok": True,
                      "started_at": j.get("at"), "finished_at": time.time(),
                      "message": "%s runs (the update helper ended before it could confirm it)" % __version__}
            _write_json(d["result"], result)
            log.warning("update: %s", result["message"])
            return result
        if j.get("from") == __version__:
            return recover(root, timeout=5.0)
        log.warning("update: update\\swap.json is from a swap %s -> %s, this is %s: left as it is",
                    j.get("from"), j.get("to"), __version__)
    except Exception as e:  # noqa: BLE001 - the program must start whatever the update folder holds
        log.warning("update: unfinished swap not settled: %s", e)
    return None


def keep_sniffer_logs(old: str, new: str) -> None:
    """The sniffer writes its logs into its own folder: they go along with the program."""
    if not (os.path.isdir(old) and os.path.isdir(new)):
        return
    for n in os.listdir(old):
        if n.lower().endswith((".log", "-exceptions.txt")) and not os.path.exists(os.path.join(new, n)):
            try:
                shutil.copy2(os.path.join(old, n), os.path.join(new, n))
            except OSError:
                pass


def prune(root: str, keep: int, protect: List[str]) -> List[str]:
    """Keeps the KEEP newest earlier versions (and those in PROTECT); returns what was removed."""
    removed = []
    versions = local_versions(root)
    d = _dirs(root)["versions"]
    for v in versions[max(keep, 0):]:
        if v["version"] not in protect:
            _rmtree(v["path"])
            removed.append(v["version"])
    for name in os.listdir(d) if os.path.isdir(d) else []:  # copies cut off half-way
        p = os.path.join(d, name)
        if name not in protect and os.path.isdir(p) and not os.path.isfile(os.path.join(p, COMPLETE)):
            _rmtree(p)
    return removed


# ----------------------------------------------------------------------- the helper


def _alive(pid: int) -> bool:
    from .launcher import _process_alive

    return _process_alive(pid)


def wait_exit(pid: int, timeout: float = WAIT_EXIT_TIMEOUT) -> bool:
    end = time.time() + timeout
    while pid and _alive(pid):
        if time.time() > end:
            return False
        time.sleep(0.3)
    return True


def answers(url: str, version: Optional[str], timeout: float = 3.0) -> Optional[bool]:
    """None: nothing answers yet. True: the portal answers (as VERSION, if given). False: another version.

    VERSION None is for versions before 0.8.0, which have no /api/version: any answer counts."""
    ctx = ssl._create_unverified_context()  # its own address; the certificate is for the LAN name
    # Never through the system's proxy: Windows sends 127.0.0.1 to a proxy set by hand unless it is
    # listed as an exception, and the proxy's answer (403, 407) would read as "another version".
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=ctx))
    try:
        with opener.open(url.rstrip("/") + "/api/version", timeout=timeout) as r:
            body = r.read()
    except urllib.error.HTTPError as e:
        return True if version is None else (None if e.code >= 500 else False)
    except (urllib.error.URLError, OSError, http.client.HTTPException):
        return None
    if version is None:
        return True
    try:
        return json.loads(body.decode("utf-8")).get("version") == version
    except (ValueError, AttributeError):
        return False


def wait_healthy(url: str, version: Optional[str], proc, timeout: float = HEALTH_TIMEOUT) -> Tuple[bool, str]:
    """Waits until the portal at URL answers as VERSION. VERSION None (an old version without
    /api/version): any answer from the portal counts."""
    end = time.time() + timeout
    while time.time() < end:
        if proc is not None and proc.poll() is not None:
            return False, "the new version ended at once (code %s): see startup-error.log" % proc.returncode
        ok = answers(url, version)
        if ok:
            return True, "answers"
        if ok is False:
            return False, "another version answers at %s" % url
        time.sleep(1.0)
    return False, "no answer at %s within %.0f s" % (url, timeout)


def _stop(proc) -> None:
    if proc is None or proc.poll() is not None:
        return
    if sys.platform == "win32":  # with its agent and the DLL's process
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        proc.terminate()
    try:
        proc.wait(30)
    except subprocess.TimeoutExpired:
        proc.kill()


def _kill(pid: int) -> None:
    """End the process PID with its children (the agent, the DLL's process); never raises."""
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            import signal

            os.kill(pid, signal.SIGKILL)
    except (OSError, ValueError) as e:
        log.warning("process %s not ended: %s", pid, e)


def _start(cmd: List[str], root: str):
    from .launcher import RESTARTED_ENV

    env = dict(os.environ, **{RESTARTED_ENV: "1"})  # no second browser tab
    for k in ("LASERPORTAL_PARENT_PID", "LASERPORTAL_WAIT_PID"):
        env.pop(k, None)
    return subprocess.Popen(cmd, env=env, cwd=root)


def _start_old(plan: Dict, start: Callable) -> bool:
    """The version that ran before, again; True once it answers (it is this helper's own version)."""
    try:
        proc = start(plan["start"], plan["root"])
    except Exception as e:  # noqa: BLE001
        log.error("%s cannot be started again: %s", plan["from"], e)
        return False
    ok, why = wait_healthy(plan["url"], plan["from"], proc, plan.get("health_timeout", HEALTH_TIMEOUT))
    log.log(logging.INFO if ok else logging.ERROR, "%s again: %s", plan["from"], why)
    return ok


def apply(plan_path: str, start: Callable = _start) -> Dict:
    """The helper (step 4/5 above), run from versions\\<old>\\sickshitserver.exe apply-update."""
    with open(plan_path, encoding="utf-8") as f:
        plan = json.load(f)
    root = plan["root"]
    handler = _file_log(root)
    logging.getLogger().addHandler(handler)
    logging.getLogger().setLevel(logging.INFO)
    d = _dirs(root)
    result = {"kind": plan["kind"], "from": plan["from"], "to": plan["to"], "ok": False,
              "started_at": plan.get("created_at"), "by": plan.get("by")}
    try:
        log.info("%s %s -> %s: waiting for the portal (pid %s) to end", plan["kind"], plan["from"], plan["to"],
                 plan["pid"])
        if not wait_exit(plan["pid"], WAIT_EXIT_TIMEOUT):
            # It was asked to end for this update and hangs in its shutdown: nothing would start it
            # again, and its files cannot be replaced while it lives. End it (with its agent).
            log.warning("the portal did not end within %.0f s: ending it", WAIT_EXIT_TIMEOUT)
            _kill(plan["pid"])
            if not wait_exit(plan["pid"], 30.0):
                raise UpdateError("the portal did not end within %.0f s and cannot be ended: nothing was changed"
                                  % WAIT_EXIT_TIMEOUT)
        try:
            done = swap(root, plan["source"], info={"kind": plan["kind"], "from": plan["from"], "to": plan["to"]})
        except Exception as e:  # noqa: BLE001 - whatever stopped it (a locked file, a full disk, ...)
            # swap has put back what it had moved, unless swap.json is still there.
            whole = journal(root) is None and os.path.isfile(os.path.join(root, EXE))
            log.error("files not swapped: %s%s", e, "; starting %s again" % plan["from"] if whole else "")
            back = whole and _start_old(plan, start)
            raise UpdateError("the files were not swapped (%s); %s" % (e, "%s runs again" % plan["from"] if back
                              else "%s does not answer: start it by hand" % plan["from"] if whole
                              else "the files of %s are put back at the next start" % plan["from"]))
        log.info("files of %s in place; starting it", plan["to"])
        proc = None
        try:
            proc = start(plan["start"], root)
            ok, why = wait_healthy(plan["url"], plan["to"] if plan.get("expect_version") else None, proc,
                                   plan.get("health_timeout", HEALTH_TIMEOUT))
        except Exception as e:  # noqa: BLE001 - e.g. the new exe blocked by the antivirus: go back
            ok, why = False, "%s: %s" % (type(e).__name__, e)
        if ok:
            log.info("%s answers: done", plan["to"])
            forget(root)  # first: from here on the old files in the trash are no longer whole
            _clear_trash(root)
            _rmtree(d["staging"])
            _rmtree(d["download"])
            src = plan["source"]
            if src.startswith(d["versions"]):
                _rmtree(src)  # it is the running version now
            removed = prune(root, plan.get("keep_versions", 3), [plan["from"]])
            if removed:
                log.info("earlier versions removed (update.keep_versions): %s", ", ".join(removed))
            result.update(ok=True, message="%s runs" % plan["to"])
        else:
            log.error("%s: %s; going back to %s", plan["to"], why, plan["from"])
            _stop(proc)
            try:
                undo(done)
            except UpdateError as e:  # swap.json stays: the next start puts the rest back (recover)
                raise UpdateError("%s did not start (%s), and the files of %s are not all back: %s. They are "
                                  "put back at the next start of the PC or the program"
                                  % (plan["to"], why, plan["from"], e))
            forget(root)
            _clear_trash(root)
            _rmtree(d["staging"])
            back = _start_old(plan, start)
            result.update(message="%s did not start (%s); %s runs again" % (plan["to"], why, plan["from"]) if back
                          else "%s did not start (%s); %s is back but does not answer either: start it by hand"
                          % (plan["to"], why, plan["from"]))
    except Exception as e:  # noqa: BLE001 - written down for Settings, whatever it is
        log.exception("update failed")
        result.update(ok=False, message=str(e))
    finally:
        result["finished_at"] = time.time()
        _write_json(d["result"], result)
        _remove(plan_path)
        logging.getLogger().removeHandler(handler)
        handler.close()
    return result


# ------------------------------------------------------------------- in the portal


class Updater:
    """Settings' "Program update": state of a running preparation, shared by the requests."""

    def __init__(self, root: Optional[str], repo: str, keep_versions: int, config_path: Optional[str],
                 url: str, db_backup: Callable[[str], str]):
        self.root = root
        self.repo = repo or DEFAULT_REPO
        self.keep_versions = keep_versions
        self.config_path = config_path
        self.url = url
        self.db_backup = db_backup  # label -> path of the copy
        self.lock = threading.Lock()
        self.job: Dict = {"running": False}
        self.cache: Dict = {}

    # what there is
    def unavailable(self) -> Optional[str]:
        if not self.root:
            return "only the Windows program (sickshitserver.exe) updates itself"
        if not self.config_path:
            return "not in the demo: start the program with 'run'"
        return None

    def status(self, refresh: bool = False) -> Dict:
        out = {"current": __version__, "repo": self.repo, "unavailable": self.unavailable(),
               "local": [], "releases": [], "error": None, "job": dict(self.job),
               "last": last_result(self.root) if self.root else None}
        if self.root:
            out["local"] = [{"version": v["version"], "kept_at": v["kept_at"]} for v in local_versions(self.root)]
        if refresh or "releases" not in self.cache:  # GitHub only when asked (and once at the start)
            try:
                self.cache = {"releases": releases(self.repo), "at": time.time(), "error": None}
            except UpdateError as e:
                self.cache = {"releases": [], "at": time.time(), "error": str(e)}
        out["releases"] = [dict(r, newer=newer(r["version"], __version__)) for r in self.cache["releases"]]
        out["error"] = self.cache.get("error")
        out["latest"] = next((r["version"] for r in out["releases"]), None)
        return out

    # doing it
    def begin(self, version: str, source: str, user: str, can_stop: Callable[[], Optional[str]],
              stop_portal: Callable[[], None]) -> Dict:
        """Starts preparing VERSION from SOURCE ('github' or 'local') in the background."""
        why = self.unavailable()
        if why:
            raise UpdateError(why)
        if version == __version__:
            raise UpdateError("%s is the version that runs" % version)
        with self.lock:
            if self.job.get("running"):
                raise UpdateError("an update is already being prepared")
            why = can_stop()
            if why:
                raise UpdateError(why)
            if source == "local":
                if version not in [v["version"] for v in local_versions(self.root)]:
                    raise UpdateError("%s is not kept in versions\\" % version)
                rel = None
            else:
                rel = next((r for r in self.cache.get("releases") or [] if r["version"] == version), None)
                if not rel:
                    raise UpdateError("%s is not among the releases on GitHub (check again)" % version)
            self.job = {"running": True, "version": version, "source": source, "step": "start", "done": 0,
                        "total": 0, "error": None, "by": user, "started_at": time.time()}
        threading.Thread(target=self._prepare, args=(version, rel, user, can_stop, stop_portal),
                         name="update", daemon=True).start()
        return dict(self.job)

    def _step(self, step: str, **kw) -> None:
        self.job.update(step=step, **kw)
        log.info("update: %s", step)

    def _prepare(self, version: str, rel: Optional[Dict], user: str, can_stop, stop_portal) -> None:
        handler = _file_log(self.root)
        log.addHandler(handler)
        try:
            d = _dirs(self.root)
            if rel:
                self._step("download")
                z = download(rel, self.root, lambda done, total: self.job.update(done=done, total=total))
                self._step("unpack")
                source = unpack(z, self.root, version)
                self._step("check")
                check_program(source, version)
                kind = "update" if newer(version, __version__) else "rollback"
            else:
                source = os.path.join(d["versions"], version)
                kind = "rollback" if newer(__version__, version) else "update"
            self._step("keep")  # the running version, for going back (and the helper runs from there)
            kept = keep_current(self.root, __version__)
            # The helper runs from this copy, and the portal ends itself for it: the copy must start
            # on this PC now (an older copy may have lost files to the antivirus since it was made).
            try:
                check_program(kept, __version__)
            except UpdateError:
                log.warning("update: the copy in %s does not start; copying the running version again", kept)
                _rmtree(kept)
                kept = keep_current(self.root, __version__)
                try:
                    check_program(kept, __version__)
                except UpdateError as e:
                    raise UpdateError("the copy of the running version in %s does not start, so nothing could "
                                      "undo the update: nothing was changed (%s)" % (kept, e))
            self._step("backup")
            backup = self.db_backup("before-%s-%s" % (kind, version))
            why = can_stop()
            if why:
                raise UpdateError(why)
            plan = {"kind": kind, "from": __version__, "to": version, "root": self.root, "source": source,
                    "pid": os.getpid(), "url": self.url, "by": user, "created_at": time.time(),
                    "start": [os.path.join(self.root, EXE), "run", "--config", self.config_path]
                    + (["--defensive"] if os.environ.get("LASERPORTAL_DEFENSIVE") else []),  # stays defensive
                    "keep_versions": self.keep_versions, "db_backup": backup,
                    # versions before 0.8.0 have no /api/version: any answer from them counts
                    "expect_version": bool(parse_version(version) >= (0, 8, 0))}
            _write_json(d["plan"], plan)
            self._step("restart")
            log.info("update: helper %s starts; the portal ends now", kept)
            helper = _start([os.path.join(kept, EXE), "apply-update", "--plan", d["plan"]], self.root)
            # It waits for this process to end; if it is gone already, nobody would start the
            # program again after the portal has ended itself.
            time.sleep(HELPER_SETTLE)
            if helper is not None and helper.poll() is not None:
                _remove(d["plan"])
                raise UpdateError("the update helper ended at once (code %s): nothing was changed" % helper.returncode)
            stop_portal()
        except Exception as e:  # noqa: BLE001 - shown in Settings
            log.exception("update not prepared")
            self.job.update(running=False, error=str(e) if isinstance(e, UpdateError) else "%s: %s" % (
                type(e).__name__, e))
        finally:
            log.removeHandler(handler)
            handler.close()
