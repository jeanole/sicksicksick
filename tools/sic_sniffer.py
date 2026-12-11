"""sic-sniffer: log what SIC Laser PC does with the laser board and the XL-BOX.

Attaches to the running SIC Laser PC (Frida) and logs, with timestamps, its calls into the laser
DLLs (Lmc1.dll, MarkEzd.dll, LMCMIO.dll): outputs written, inputs read, mark start and end, and
any COM port it opens and the bytes sent there. Changes no file and nothing in SIC Laser PC's
folder; closing the sniffer detaches it again.

    sic-sniffer.exe                     find SIC Laser PC, log until Enter is pressed
    sic-sniffer.exe --pid 1234          attach to this process
    sic-sniffer.exe --seconds 120       stop by itself after 120 s
    sic-sniffer.exe --spawn             start SIC Laser PC itself and log from its very start
    sic-sniffer.exe --spawn "C:\\...\\SIC Laser PC.exe"   the same, with this program
    sic-sniffer.exe --hooks none        only connect and look (does connecting alone upset it?)
    sic-sniffer.exe --hooks ports       hook only the port reads and writes

--spawn also catches what SIC Laser PC does while it starts (board initialisation, an output it
switches on once and then holds), which attaching to the running program misses.

The log goes to sic-sniff-<date>-<time>.log next to the exe (or in the current folder).
Why: in "autonomous workstation" mode the XL-BOX closes the door on START only while
SIC Laser PC runs. This finds out which signals it gives the box, so the portal can do the same.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from typing import Dict, List, Optional, Tuple

# The laser DLLs whose exports are watched. Lmc1.dll is the board's own C++ library (CLmcDev),
# MarkEzd.dll the SDK on top of it, LMCMIO.dll the low-level I/O.
MODULES = ["Lmc1.dll", "MarkEzd.dll", "LMCMIO.dll"]
# Export names (the function name in a C++ export) worth watching.
PATTERN = (r"Port|Mark|Input|Output|Door|Start|Stop|Laser|Light|Wait|Initial|Close|IO|Signal|Ready|Busy|"
           r"Fly|Lock|Foot|Alarm|Shutter|Enable|Pause|Continue|Reset|Status|State")
PROGRAM_NAMES = ["SIC Laser PC.exe", "EzCad2.exe", "EzCad.exe"]
SNIFFER_VERSION = "0.8.14"  # the version of SickShitServer it comes with

AGENT_JS = r"""
'use strict';
let MODS = [], PAT = null, ALL = false, PORTS_ONLY = false;
const hooked = {};          // address -> true
const watchedMods = {};     // module name (lower) -> true
const last = {};            // function -> key of its last logged call
const repeats = {};         // function -> identical calls since then
const counts = {};          // function -> calls
const comHandles = {};      // handle (string) -> port name
const devicesSeen = {};
const t0 = Date.now();

function out(kind, text, extra) {
  const m = {kind: kind, text: text, t: Date.now(), tid: Process.getCurrentThreadId()};
  if (extra) for (const k in extra) m[k] = extra[k];
  send(m);
}

function shortName(n) {
  // ?WritePort@CLmcDev@@QAEHG@Z -> CLmcDev::WritePort ; plain C names stay as they are
  if (n[0] === '?' && n[1] !== '?') {
    const p = n.slice(1).split('@');
    return (p[1] ? p[1] + '::' : '') + p[0];
  }
  return n;
}

function hex(p) { try { return '0x' + p.toString(16); } catch (e) { return '?'; } }
function bits(v) { let s = (v & 0xffff).toString(2); while (s.length < 16) s = '0' + s; return s; }
function u16(p) { try { return p.readU16(); } catch (e) { return null; } }

// Decoders for the port calls: what the value is and where it is.
// in: value passed in arg 0 ; outp: value written through the pointer in arg 0 ; ret: return value
const DECODE = {
  'CLmcDev::WritePort': ['out', 'in'],
  'CLmcDev::ReadPort': ['in', 'outp'],
  'CLmcDev::GetLockInputPort': ['in-lock', 'outp'],
  'CLmcDev::GetCurOutPortData': ['out-cur', 'ret'],
  'lmc1_WritePort': ['out', 'in'],
  'lmc1_ReadPort': ['in', 'outp'],
  'lmc1_GetOutPort': ['out-cur', 'outp'],
};
const BLOCKING = /Mark|Wait|Start|Initial|Close|Run|Light/i;
const SETTER = /Write|Set|Out|Enable|Lock|Laser|Door/i;

function flushRepeats(name) {
  if (repeats[name]) {
    out('repeat', '   (' + name + ': ' + repeats[name] + ' more identical call(s))');
    repeats[name] = 0;
  }
}

function hookExport(modName, e) {
  if (e.type !== 'function' || hooked[e.address]) return;
  const name = shortName(e.name);
  if (e.name.indexOf('??') === 0) return;               // constructors, destructors, operators
  if (PORTS_ONLY && !DECODE[name]) return;
  if (!ALL && !PORTS_ONLY && !PAT.test(name)) return;
  hooked[e.address] = true;
  const dec = DECODE[name];
  const blocking = BLOCKING.test(name);
  const setter = SETTER.test(name);
  try {
    Interceptor.attach(e.address, {
      onEnter(args) {
        this.a = [args[0], args[1], args[2], args[3]];
        this.t = Date.now();
        if (blocking && !dec) {
          flushRepeats(name);
          out('enter', '-> ' + name + '(' + this.a.map(hex).join(', ') + ') ...');
        }
      },
      onLeave(ret) {
        counts[name] = (counts[name] || 0) + 1;
        const ms = Date.now() - this.t;
        let text, key, extra = null;
        if (dec) {
          let v = null;
          if (dec[1] === 'in') v = this.a[0].toInt32() & 0xffff;
          else if (dec[1] === 'outp') v = u16(this.a[0]);
          else v = ret.toInt32() & 0xffff;
          const r = dec[1] === 'ret' ? '' : ' -> ' + ret.toInt32();
          text = name + ': ' + dec[0] + ' ' + (v === null ? '?' : bits(v)) + r;
          key = text;
          extra = {port: dec[0], value: v};
        } else {
          const r = ret.toInt32();
          text = name + '(' + this.a.map(hex).join(', ') + ') -> ' + r + (ms >= 5 ? ' [' + ms + ' ms]' : '');
          key = name + (setter ? hex(this.a[0]) : '') + ' -> ' + r;
        }
        if (last[name] === key && !(blocking && !dec)) {
          repeats[name] = (repeats[name] || 0) + 1;
          return;
        }
        flushRepeats(name);
        last[name] = key;
        out(dec ? 'port' : 'call', text, extra);
      }
    });
  } catch (err) {
    out('warn', 'cannot watch ' + modName + '!' + e.name + ': ' + err);
  }
}

function watchModule(m) {
  const key = m.name.toLowerCase();
  if (watchedMods[key]) return;
  watchedMods[key] = true;
  let n = 0, total = 0;
  for (const e of m.enumerateExports()) {
    total++;
    const before = Object.keys(hooked).length;
    hookExport(m.name, e);
    if (Object.keys(hooked).length > before) n++;
  }
  out('info', 'watching ' + m.path + ': ' + n + ' of ' + total + ' exports');
}

function findModules() {
  for (const m of Process.enumerateModules()) {
    for (const want of MODS) {
      if (m.name.toLowerCase() === want.toLowerCase()) watchModule(m);
    }
  }
}

// -- COM ports and devices the program opens -----------------------------------------
function exp(mod, name) {
  try { return Process.getModuleByName(mod).getExportByName(name); } catch (e) { return null; }
}

function watchFiles() {
  const isCom = /^(\\\\[.?]\\)?COM\d+$/i;
  const onOpen = function (wide) {
    return {
      onEnter(args) { try { this.path = wide ? args[0].readUtf16String() : args[0].readAnsiString(); } catch (e) { this.path = null; } },
      onLeave(ret) {
        const p = this.path;
        if (!p) return;
        if (isCom.test(p)) {
          comHandles[ret.toString()] = p;
          out('com', 'COM port opened: ' + p + ' -> handle ' + ret);
          try { watchComIo(); } catch (e) { out('warn', 'COM port traffic not watched: ' + e); }
        } else if ((p.indexOf('\\\\.\\') === 0 || p.indexOf('\\\\?\\') === 0) && !devicesSeen[p]) {
          devicesSeen[p] = true;
          out('device', 'device opened: ' + p);
        }
      }
    };
  };
  for (const [name, wide] of [['CreateFileW', true], ['CreateFileA', false]]) {
    const a = exp('kernel32.dll', name);
    if (a) Interceptor.attach(a, onOpen(wide));
  }
}

// WriteFile, ReadFile and CloseHandle are called all the time by every thread of the program (the
// board's USB traffic too): hooked only once it has opened a COM port, not from the start. A port
// opened before the sniffer attached cannot be seen anyway (its handle is unknown).
let comIoWatched = false;
function watchComIo() {
  if (comIoWatched) return;
  comIoWatched = true;
  const dump = function (p, n) {
    try {
      const b = new Uint8Array(p.readByteArray(Math.min(n, 256)));
      const h = Array.prototype.map.call(b, x => ('0' + x.toString(16)).slice(-2)).join(' ');
      const a = Array.prototype.map.call(b, x => (x >= 32 && x < 127) ? String.fromCharCode(x) : '.').join('');
      return h + '  |' + a + '|';
    } catch (e) { return '?'; }
  };
  const w = exp('kernel32.dll', 'WriteFile');
  if (w) Interceptor.attach(w, {
    onEnter(args) {
      const port = comHandles[args[0].toString()];
      if (port) out('com', port + ' write ' + args[2].toInt32() + ' bytes: ' + dump(args[1], args[2].toInt32()));
    }
  });
  const r = exp('kernel32.dll', 'ReadFile');
  if (r) Interceptor.attach(r, {
    onEnter(args) { this.port = comHandles[args[0].toString()]; this.buf = args[1]; this.n = args[3]; },
    onLeave(ret) {
      if (!this.port) return;
      let n = null;
      try { if (!this.n.isNull()) n = this.n.readU32(); } catch (e) {}
      if (n) out('com', this.port + ' read ' + n + ' bytes: ' + dump(this.buf, n));
    }
  });
  const c = exp('kernel32.dll', 'CloseHandle');
  if (c) Interceptor.attach(c, {
    onEnter(args) {
      const k = args[0].toString();
      if (comHandles[k]) { out('com', 'COM port closed: ' + comHandles[k]); delete comHandles[k]; }
    }
  });
}

// -- exceptions in the program, written straight to a file: if it dies, this is what killed it --
let excPath = null, excFile = null, excCount = 0;
function onException(d) {
  if (excCount >= 200) return false;
  excCount++;
  let where = '' + d.address;
  try {
    const m = Process.findModuleByAddress(d.address);
    if (m) where = m.name + '+0x' + d.address.sub(m.base).toString(16) + ' (' + d.address + ')';
  } catch (e) {}
  let line = 'exception in the program: ' + d.type + ' at ' + where;
  if (d.memory) line += ', ' + d.memory.operation + ' of ' + d.memory.address;
  line += ', thread ' + Process.getCurrentThreadId();
  try {
    if (!excFile && excPath) excFile = new File(excPath, 'a');   // only once there is something to write
    if (excFile) { excFile.write(new Date().toISOString() + ' ' + line + '\n'); excFile.flush(); }
  } catch (e) {}
  out('exception', line + ' (the program may handle it)');
  return false;   // never swallow it: the program's own handling goes on as without the sniffer
}

rpc.exports = {
  // Step 1: only look. Nothing in the program is changed yet.
  hello(path) {
    excPath = path;
    try { Process.setExceptionHandler(onException); } catch (e) { out('warn', 'exceptions not watched: ' + e); }
    const main = Process.enumerateModules()[0];
    const own = Process.enumerateModules().filter(m => !/\\windows\\/i.test(m.path));
    return {path: main.path, pid: Process.id, arch: Process.arch, threads: Process.enumerateThreads().length,
            modules: own.map(m => m.name)};
  },
  // Step 2: hook the laser DLLs' exports (level 'ports': only the port reads and writes).
  hook(mods, pattern, all, portsOnly) {
    MODS = mods; PAT = new RegExp(pattern, 'i'); ALL = all; PORTS_ONLY = portsOnly;
    findModules();
    const missing = MODS.filter(x => !watchedMods[x.toLowerCase()]);
    if (missing.length) out('info', 'not loaded (yet): ' + missing.join(', ') + ' - watching for them');
    if (typeof Process.attachModuleObserver === 'function') {
      // Hook a laser DLL the moment it is loaded, before the program can call it (--spawn).
      Process.attachModuleObserver({
        onAdded(m) {
          for (const want of MODS) {
            if (m.name.toLowerCase() === want.toLowerCase()) watchModule(m);
          }
        }
      });
    } else {
      setInterval(findModules, 1000);
    }
    return Object.keys(hooked).length;
  },
  // Step 3: COM ports the program opens from now on.
  com() {
    if (Process.platform === 'windows') watchFiles();
    return true;
  },
  flush() {
    for (const k in repeats) flushRepeats(k);
    return counts;
  }
};
"""


def log_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.getcwd()


# Where SIC Laser PC is usually installed (keep in step with COMMON_EZCAD_DIRS in laserportal/app_config.py).
COMMON_DIRS = [
    r"C:\Program Files (x86)\SIC Laser PC", r"C:\Program Files\SIC Laser PC", r"C:\SIC Laser PC",
    r"C:\Program Files (x86)\SIC Marking", r"C:\Program Files\SIC Marking", r"C:\SIC",
    r"C:\Program Files (x86)\EzCad2", r"C:\EzCad2", r"C:\Program Files (x86)\EZCAD2", r"D:\SIC Laser PC",
]


def settings_ezcad_dir(settings_path: str) -> str:
    """laser.ezcad_dir from SickShitServer's sickshitserver.json, or '' (no file, not set, unreadable)."""
    try:
        with open(settings_path, encoding="utf-8-sig") as f:
            return str((json.load(f).get("laser") or {}).get("ezcad_dir") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def find_program(names: List[str], dirs: List[str]) -> str:
    """The first of NAMES found in DIRS, or ''."""
    for d in dirs:
        for n in names:
            p = os.path.join(d, n)
            if d and os.path.isfile(p):
                return p
    return ""


def default_program(names: List[str]) -> str:
    """SIC Laser PC's .exe for --spawn without a path: in the folder SickShitServer's settings name
    (the sniffer sits in SickShitServer\\sic-sniffer), else in the usual places."""
    settings = os.path.join(os.path.dirname(log_dir()), "sickshitserver.json")
    return find_program(names, [settings_ezcad_dir(settings)] + COMMON_DIRS)


def windows_processes(modules: List[str]) -> Tuple[Dict[int, str], Dict[int, str]]:
    """Windows: ({pid: program} of every process, {pid: program} of those that have one of MODULES
    loaded), read with the Toolhelp API.

    The process list has every process, also one running as administrator while the sniffer does
    not (Frida's own list leaves those out: it must open the process to name it). Their modules
    cannot be read from here, nor those of 64-bit processes; neither is needed to see that SIC Laser
    PC runs. Not 'tasklist /m': the sniffer is 32-bit, and on 64-bit Windows the 32-bit tasklist
    hangs on /m while the 64-bit one does not list the 32-bit DLLs of a 32-bit program."""
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]

    class MODULEENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("th32ModuleID", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD), ("GlblcntUsage", wintypes.DWORD),
                    ("ProccntUsage", wintypes.DWORD), ("modBaseAddr", ctypes.c_void_p),
                    ("modBaseSize", wintypes.DWORD), ("hModule", ctypes.c_void_p),
                    ("szModule", ctypes.c_wchar * 256), ("szExePath", ctypes.c_wchar * 260)]

    snapshot = k32.CreateToolhelp32Snapshot
    snapshot.restype, snapshot.argtypes = ctypes.c_void_p, [wintypes.DWORD, wintypes.DWORD]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    for fn, entry in (("Process32FirstW", PROCESSENTRY32W), ("Process32NextW", PROCESSENTRY32W),
                      ("Module32FirstW", MODULEENTRY32W), ("Module32NextW", MODULEENTRY32W)):
        getattr(k32, fn).argtypes = [ctypes.c_void_p, ctypes.POINTER(entry)]
        getattr(k32, fn).restype = wintypes.BOOL
    invalid = ctypes.c_void_p(-1).value
    wanted = {m.lower() for m in modules}

    procs: Dict[int, str] = {}
    h = snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if h in (None, invalid):
        return {}, {}
    try:
        pe = PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(pe)
        ok = k32.Process32FirstW(h, ctypes.byref(pe))
        while ok:
            procs[pe.th32ProcessID] = pe.szExeFile
            ok = k32.Process32NextW(h, ctypes.byref(pe))
    finally:
        k32.CloseHandle(h)

    found: Dict[int, str] = {}
    for pid, exe in procs.items():
        if pid == 0 or not wanted:
            continue
        for _ in range(2):  # ERROR_BAD_LENGTH (24): the process was loading a module, try again
            hm = snapshot(0x8 | 0x10, pid)  # TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32
            if hm not in (None, invalid) or ctypes.get_last_error() != 24:
                break
        if hm in (None, invalid):
            continue  # a 64-bit, protected or administrator's process
        try:
            me32 = MODULEENTRY32W()
            me32.dwSize = ctypes.sizeof(me32)
            ok = k32.Module32FirstW(hm, ctypes.byref(me32))
            while ok:
                if me32.szModule.lower() in wanted:
                    found[pid] = exe
                    break
                ok = k32.Module32NextW(hm, ctypes.byref(me32))
        finally:
            k32.CloseHandle(hm)
    return procs, found


def processes_with_modules(modules: List[str]) -> Dict[int, str]:
    """Windows: {pid: program} of the processes that have one of MODULES loaded."""
    return windows_processes(modules)[1]


def match_candidates(procs: Dict[int, str], with_modules: Dict[int, str], names: List[str],
                     me: int) -> List[Tuple[int, str]]:
    """The processes that have a laser DLL loaded or carry one of NAMES, without this one."""
    wanted = {n.lower() for n in names}
    found = dict(with_modules)
    found.update({p: n for p, n in procs.items() if n.lower() in wanted})
    found.pop(me, None)
    return sorted(found.items())


def find_candidates(names: List[str]) -> List[Tuple[int, str]]:
    """Processes that have one of the laser DLLs loaded or carry one of NAMES. On Windows from the
    Toolhelp lists, which also show a SIC Laser PC started as administrator; elsewhere from Frida's."""
    me = os.getpid()
    if sys.platform == "win32":
        procs, with_modules = windows_processes(MODULES)
        if procs:
            return match_candidates(procs, with_modules, names, me)
    import frida

    procs = {p.pid: p.name for p in frida.get_local_device().enumerate_processes()}
    return match_candidates(procs, {}, names, me)


class Sniffer:
    def __init__(self, path: str, echo: bool = True):
        self.path = path
        self.f = open(path, "w", encoding="utf-8")
        self.echo = echo
        self.lock = threading.Lock()
        self.outputs: List[int] = []
        self.inputs: List[int] = []
        self.detached = threading.Event()
        self.detach_reason = ""

    def line(self, text: str, t: Optional[float] = None, tid: Optional[int] = None) -> None:
        t = time.time() if t is None else t
        stamp = time.strftime("%H:%M:%S", time.localtime(t)) + ".%03d" % int((t % 1) * 1000)
        s = "%s %s%s" % (stamp, "[%5d] " % tid if tid is not None else "", text)
        with self.lock:
            if not self.f.closed:  # Frida may still deliver a message after the log is closed
                self.f.write(s + "\n")
                self.f.flush()
            if self.echo:
                try:
                    print(s, flush=True)
                except UnicodeEncodeError:
                    print(s.encode("ascii", "replace").decode(), flush=True)

    def step(self, text: str) -> None:
        """A line that is on the disk before the next step starts: if the sniffer is killed during
        that step (an antivirus, a crash), the log still ends with what it was doing."""
        self.line(text)
        with self.lock:
            try:
                os.fsync(self.f.fileno())
            except (OSError, ValueError):
                pass

    def on_message(self, msg, data) -> None:
        if msg.get("type") == "error":
            self.line("AGENT ERROR: %s" % (msg.get("stack") or msg.get("description")))
            return
        p = msg.get("payload") or {}
        if p.get("kind") == "port" and p.get("value") is not None:
            (self.outputs if p.get("port", "").startswith("out") else self.inputs).append(p["value"])
        self.line(p.get("text", repr(p)), p.get("t", time.time() * 1000) / 1000.0, p.get("tid"))

    def on_detached(self, reason, *rest) -> None:
        self.detach_reason = str(reason)
        self.detached.set()

    def summary(self, counts: Optional[Dict[str, int]]) -> None:
        self.line("=== summary")
        if counts:
            for name, n in sorted(counts.items(), key=lambda kv: -kv[1]):
                self.line("calls %6d  %s" % (n, name))
        for label, vals in (("outputs", self.outputs), ("inputs", self.inputs)):
            if not vals:
                self.line("%s: none seen" % label)
                continue
            distinct = []
            for v in vals:
                if v not in distinct:
                    distinct.append(v)
            changed = 0
            for a, b in zip(vals, vals[1:]):
                changed |= a ^ b
            ever = 0
            for v in vals:
                ever |= v
            self.line("%s: %d distinct value(s): %s" % (label, len(distinct),
                                                        ", ".join(format(v, "016b") for v in distinct[:20])))
            self.line("%s: bits ever 1: %s; bits that changed: %s" % (
                label, ", ".join(str(i) for i in range(16) if ever >> i & 1) or "none",
                ", ".join(str(i) for i in range(16) if changed >> i & 1) or "none"))

    def close(self) -> None:
        self.f.close()


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Log SIC Laser PC's calls to the laser board (outputs, inputs, mark).")
    ap.add_argument("--pid", type=int, help="process id to attach to (default: find SIC Laser PC)")
    ap.add_argument("--name", action="append", help="program name to look for (default: %s)" % ", ".join(PROGRAM_NAMES))
    ap.add_argument("--module", action="append", help="DLL to watch (default: %s)" % ", ".join(MODULES))
    ap.add_argument("--all", action="store_true", help="watch every export of those DLLs, not only the I/O and mark calls")
    ap.add_argument("--hooks", choices=["none", "ports", "normal"], default="normal",
                    help="what to change in SIC Laser PC: none = only connect and look (a test whether "
                         "connecting alone upsets it), ports = only the port reads and writes, "
                         "normal = also the mark and other I/O calls and COM ports (default)")
    ap.add_argument("--seconds", type=float, help="stop after this many seconds instead of on Enter")
    ap.add_argument("--out", help="log file (default: sic-sniff-<date>-<time>.log next to the program)")
    ap.add_argument("--no-pause", action="store_true", help="do not wait for Enter before closing the window")
    ap.add_argument("--spawn", nargs="*", metavar="PROGRAM", help="start SIC Laser PC itself and log from its "
                    "very start; without a path it is looked for (put this option last: what follows is the "
                    "program and its arguments)")
    a = ap.parse_args(argv)
    if a.spawn is not None and a.pid is not None:
        ap.error("--pid and --spawn: only one of them")
    pause = not a.no_pause and a.seconds is None and getattr(sys, "frozen", False)
    try:
        return run(a)
    except KeyboardInterrupt:
        return 1
    finally:
        if pause:
            try:
                input("\nPress Enter to close this window.")
            except (EOFError, KeyboardInterrupt):
                pass


def windows_info() -> str:
    """Windows version, 64-bit or not, and whether the sniffer runs as administrator."""
    import platform

    text = platform.platform()
    if sys.platform == "win32":
        import ctypes

        text += ", 64-bit Windows" if os.environ.get("PROCESSOR_ARCHITEW6432") or \
            ctypes.sizeof(ctypes.c_void_p) == 8 else ", 32-bit Windows"
        try:
            text += ", as administrator" if ctypes.windll.shell32.IsUserAnAdmin() else ", not as administrator"
        except Exception:  # noqa: BLE001
            pass
    return text


def run(a) -> int:
    # The log is opened before anything else and every step is on the disk before it is taken: if the
    # sniffer window vanishes, the log says how far it got.
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = a.out or os.path.join(log_dir(), "sic-sniff-%s.log" % stamp)
    exc_path = os.path.splitext(path)[0] + "-exceptions.txt"
    s = Sniffer(path)
    try:
        return sniff(a, s, path, exc_path)
    except Exception as e:  # noqa: BLE001
        s.step("sniffer failed: %r" % e)
        raise
    finally:
        s.close()
        print("\nSend this file: %s" % path)
        if os.path.exists(exc_path):
            print("and this one: %s" % exc_path)


def sniff(a, s: "Sniffer", path: str, exc_path: str) -> int:
    s.step("sic-sniffer %s, python %s, %s" % (SNIFFER_VERSION, sys.version.split()[0], windows_info()))
    s.step("log: %s" % path)
    try:
        import frida
    except ImportError:
        s.step("Frida is not installed: pip install frida")
        return 2
    s.step("frida %s loaded" % frida.__version__)
    names = a.name or PROGRAM_NAMES
    pid = a.pid
    spawn_argv: Optional[List[str]] = None
    if a.spawn is not None:
        spawn_argv = list(a.spawn) or [default_program(names)]
        if not spawn_argv[0]:
            s.step("SIC Laser PC not found (looked for %s in laser.ezcad_dir and the usual folders)."
                   % ", ".join(names))
            s.step('Give its path: sic-sniffer.exe --spawn "C:\\...\\SIC Laser PC.exe"')
            return 2
        # A second SIC Laser PC started next to a running one takes the laser board from it.
        running = find_candidates(names)
        if running:
            s.step("Already running: %s." % ", ".join("%s (pid %d)" % (n, p) for p, n in running))
            s.step("--spawn starts SIC Laser PC itself, and a second one would take the laser board from it.")
            s.step("Close it (and SickShitServer) first, or double-click sic-sniffer.exe to attach to it.")
            return 2
    elif pid is None:
        s.step("Looking for SIC Laser PC (a program with %s loaded) ..." % " or ".join(MODULES[:2]))
        waited = False
        while True:
            cands = find_candidates(names)
            if len(cands) == 1:
                pid = cands[0][0]
                s.step("Found %s (pid %d)." % (cands[0][1], pid))
                break
            if len(cands) > 1:
                s.step("Several candidates:")
                for p, n in cands:
                    s.step("  pid %6d  %s" % (p, n))
                s.step("Start again with --pid <number>.")
                return 2
            if a.seconds is not None and waited:
                s.step("SIC Laser PC is not running.")
                return 2
            if not waited:
                s.step("SIC Laser PC is not running yet: start it (and close SickShitServer first). Waiting ...")
                waited = True
            time.sleep(2)

    if spawn_argv is not None:
        try:
            # Suspended until frida.resume below: the hooks are in place before its first instruction.
            s.step("starting %s, suspended ..." % spawn_argv[0])
            pid = frida.spawn(spawn_argv[0], argv=spawn_argv,
                              cwd=os.path.dirname(os.path.abspath(spawn_argv[0])))
        except Exception as e:  # noqa: BLE001
            s.step("cannot start %s: %s" % (spawn_argv[0], e))
            s.step("Try: right-click sic-sniffer.exe > Run as administrator.")
            return 3
        s.step("started %s (pid %d), suspended until the hooks are in place" % (spawn_argv[0], pid))
    session = None
    api = None
    try:
        s.step("step 1/4: connecting to pid %d (Frida loads its agent DLL into the program; an antivirus "
               "may stop this) ..." % pid)
        session = frida.attach(pid)
        session.on("detached", s.on_detached)
        s.step("step 1/4: connected")
        s.step("step 2/4: loading the script and looking (nothing in the program changed yet) ...")
        script = session.create_script(AGENT_JS)
        script.on("message", s.on_message)
        script.load()
        api = script.exports_sync
        info = api.hello(exc_path)
        s.step("step 2/4: in %s (pid %s, %s, %s threads)" % (info["path"], info["pid"], info["arch"],
                                                              info["threads"]))
        s.step("program modules: %s" % ", ".join(info["modules"]))
        if a.hooks == "none":
            s.step("--hooks none: nothing hooked, only connected. Does SIC Laser PC still run?")
        else:
            s.step("step 3/4: hooking the laser DLLs' %s ..." % ("port calls" if a.hooks == "ports" else "calls"))
            n = api.hook(a.module or MODULES, PATTERN, bool(a.all), a.hooks == "ports")
            s.step("step 3/4: %d function(s) hooked" % n)
        if a.hooks == "normal":
            s.step("step 4/4: watching COM ports opened from now on ...")
            api.com()
            s.step("step 4/4: done")
    except Exception as e:  # noqa: BLE001
        s.step("cannot attach to pid %d: %s" % (pid, e))
        if session is not None:
            try:
                session.detach()  # take out any hook already in place
            except Exception:  # noqa: BLE001
                pass
        if spawn_argv is not None:
            try:
                frida.kill(pid)  # never leave it suspended
            except Exception:  # noqa: BLE001
                pass
        s.step("Try: right-click sic-sniffer.exe > Run as administrator.")
        return 3
    if spawn_argv is not None:
        frida.resume(pid)
        s.step("SIC Laser PC is starting. Wait until it is ready and has loaded a file.")
    if a.seconds is not None:
        s.line("Stopping by itself after %.0f s." % a.seconds)
        s.detached.wait(a.seconds)
    else:
        s.line("Now do one full cycle: selector on Automatik, START on the box, door closes, mark, door opens.")
        s.line(">>> Press Enter here when done. <<<")
        done = threading.Event()

        def wait_enter():
            try:
                input()
            except (EOFError, KeyboardInterrupt):
                pass
            done.set()

        threading.Thread(target=wait_enter, daemon=True).start()
        while not done.is_set() and not s.detached.is_set():
            done.wait(0.2)
    counts = None
    if s.detached.is_set():
        s.step("SIC Laser PC ended or the sniffer was detached (%s)." % s.detach_reason)
        if os.path.exists(exc_path):
            s.step("Exceptions SIC Laser PC had while the sniffer was in it: %s" % exc_path)
    else:
        try:
            counts = api.flush()
        except Exception as e:  # noqa: BLE001
            s.line("could not read the call counts: %s" % e)
        try:
            session.detach()
        except Exception:  # noqa: BLE001
            pass
        if spawn_argv is not None:
            s.line("Sniffer detached; SIC Laser PC keeps running.")
    s.summary(counts)
    s.step("Log written: %s" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
