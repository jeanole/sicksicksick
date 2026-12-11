"""The program's own log files, read for the admin's Logs page (debugging the portal, the agent and the
connection to the laser). Read only; only files in the log folder (and the startup log) are served."""

from __future__ import annotations

import os
import re
from typing import Dict, Iterator, List, Optional

# Shown first, in this order; anything else ending in .log (and rotated copies .log.1 ...) after them.
KNOWN = ["portal.log", "agent.log", "portal-console.log", "agent-console.log", "dll_calls.log", "dll_trace.log",
         "startup-error.log", "portal-crash.log", "agent-crash.log"]
DESCRIPTION = {
    "portal.log": "portal",
    "agent.log": "agent",
    "portal-console.log": "portal_console",  # everything the console window showed (crashreport.py)
    "agent-console.log": "agent_console",
    "dll_calls.log": "dll_calls",
    "dll_trace.log": "dll_trace",
    "startup-error.log": "startup",
    "portal-crash.log": "crash",  # fatal error dumps
    "agent-crash.log": "crash",
}
NAME = re.compile(r"^[A-Za-z0-9_\-]+\.log(\.\d{1,3})?$")
# An entry starts with a timestamp; the lines after it (a traceback) belong to it.
ENTRY_START = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}")
LEVELS = {"warning": ("WARNING", "ERROR", "CRITICAL"), "error": ("ERROR", "CRITICAL")}
# Read at most this much from the end of a file: a page of the newest entries, never the whole file.
TAIL_BYTES = 4 * 1024 * 1024
MAX_LINES = 5000

# Safety net: the program logs no secrets, but a driver's error message might echo a connection string.
_SECRET = re.compile(r"(?i)\b(pwd|password|passwd|api[_-]?key|x-api-key)(\s*[=:]\s*)(\"[^\"]*\"|'[^']*'|[^;\s,]+)")


class LogFiles:
    def __init__(self, log_dir: str, extra: Optional[List[str]] = None, secrets: Optional[List[str]] = None):
        """EXTRA: single files outside the log folder (startup-error.log next to the program).
        SECRETS: literal values never shown (the agent's API key)."""
        self.log_dir = os.path.abspath(log_dir)
        self.extra = {os.path.basename(p): os.path.abspath(p) for p in (extra or [])}
        self.secrets = [s for s in (secrets or []) if s and len(s) >= 6]

    # -------------------------------------------------------------- files

    def _paths(self) -> Dict[str, str]:
        out = {}
        try:
            for n in os.listdir(self.log_dir):
                p = os.path.join(self.log_dir, n)
                if NAME.match(n) and os.path.isfile(p):
                    out[n] = p
        except OSError:
            pass
        for n, p in self.extra.items():
            if os.path.isfile(p):
                out.setdefault(n, p)
        return out

    def list(self) -> List[Dict]:
        def order(n: str):
            base, _, num = n.partition(".log")
            base += ".log"
            return (KNOWN.index(base) if base in KNOWN else len(KNOWN), base, int(num[1:] or 0))

        out = []
        paths = self._paths()
        for n in sorted(paths, key=order):
            p = paths[n]
            try:
                st = os.stat(p)
            except OSError:
                continue
            base = n.split(".log")[0] + ".log"
            out.append({"name": n, "size": st.st_size, "mtime": st.st_mtime, "kind": DESCRIPTION.get(base, "other"),
                        "rotated": n != base})
        return out

    def path(self, name: str) -> str:
        """The file's path; KeyError for anything not listed (no other file can be read)."""
        if not NAME.match(name or ""):
            raise KeyError(name)
        return self._paths()[name]

    # -------------------------------------------------------------- reading

    def redact(self, text: str) -> str:
        for s in self.secrets:
            text = text.replace(s, "***")
        return _SECRET.sub(lambda m: m.group(1) + m.group(2) + "***", text)

    def tail(self, name: str, lines: int = 500, level: str = "", q: str = "") -> Dict:
        """The newest entries (an entry: a line with a timestamp and the lines that belong to it),
        newest first. LEVEL: "", "warning" or "error". Q: text the entry contains (any case)."""
        path = self.path(name)
        lines = max(1, min(int(lines), MAX_LINES))
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            start = max(0, size - TAIL_BYTES)
            f.seek(start)
            raw = f.read()
        text = raw.decode("utf-8", errors="replace")
        rows = text.splitlines()
        if start > 0 and rows:
            rows = rows[1:]  # a cut-off first line
        entries: List[List[str]] = []
        for row in rows:
            if ENTRY_START.match(row) or not entries:
                entries.append([row])
            else:
                entries[-1].append(row)
        want = LEVELS.get((level or "").lower())
        needle = (q or "").strip().lower()
        out = []
        for e in reversed(entries):
            head = e[0]
            if want and not any(" %s " % lv in head for lv in want):
                continue
            joined = "\n".join(e)
            if needle and needle not in joined.lower():
                continue
            out.append(self.redact(joined))
            if len(out) >= lines:
                break
        return {"name": name, "size": size, "mtime": os.path.getmtime(path), "entries": out,
                "partial": start > 0, "more": len(out) >= lines}

    def stream(self, name: str) -> Iterator[bytes]:
        """The whole file, line by line, with secrets taken out (for the download)."""
        path = self.path(name)
        with open(path, "rb") as f:
            for raw in f:
                yield self.redact(raw.decode("utf-8", errors="replace")).encode("utf-8")
