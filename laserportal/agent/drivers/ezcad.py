"""Driver for BJJCZ boards through the EzCad2 SDK (MarkEzd.dll), via ctypes.

UNVERIFIED: the function names, signatures and error codes below are written from
memory of the EzCad2 SDK. Run `tools/smoke_test.py --check-header MarkEzd.h` in
milestone 1 (spec section 4) before trusting this module on the machine; it also says
whether calling_convention and string_encoding need changing.

Requirements:
- 32-bit Python (MarkEzd.dll is a 32-bit DLL).
- SIC Laser PC closed: the board has one owner at a time.
- `ezcad_dir` = the SIC Laser PC installation folder; the DLL reads its configuration
  and the lens correction file from there.
"""

from __future__ import annotations

import ctypes
import math
import os
import struct
import sys
import threading
import time
from typing import List, Optional, Tuple

from .base import PEN_FIELDS, Driver, DriverError, Entity, Pen, TestText, TextObject

# Return codes as remembered from MarkEzd.h. 0 = success.
ERROR_NAMES = {
    1: "EZCADRUN (EzCad / SIC Laser PC is running)",
    2: "NOFINDCFGFILE (configuration file not found)",
    3: "FAILEDOPEN (failed to open the board)",
    4: "NODEVICE (no board found)",
    5: "HARDVER (hardware version mismatch)",
    6: "DEVCFG (device configuration error)",
    7: "STOPSIGNAL (stop input active)",
    8: "USERSTOP (stopped by user)",
    9: "UNKNOW (unknown error)",
    10: "OUTTIME (timeout)",
    11: "NOINITIAL (not initialised)",
    12: "READFILE (cannot read file)",
    13: "OWENWNDNULL (owner window is NULL)",
    14: "NOFINDFONT (font not found)",
    15: "PENNO (invalid pen number)",
    16: "NOTTEXT (object is not text)",
    17: "SAVEFILE (cannot save file)",
    18: "NOFINDENT (object not found)",
    19: "STATUE (wrong state for this call)",
}
USERSTOP = 8
NAME_BUFFER = 256
# lmc1_GetTextByName writes the object's whole text with no length argument: room for the
# largest code a field may hold (a Data Matrix takes up to 1556 bytes) and long sample texts.
TEXT_BUFFER = 16384

# function: (return type, [argument types]) in C terms. Must stay identical to C_SIGS in
# tools/smoke_test.py (tests/test_ezcad_sigs.py checks it); `smoke_test.py --check-header`
# compares this table with MarkEzd.h.
C_SIGS = {
    "lmc1_Initial": ("int", ["TCHAR*", "BOOL", "HWND"]),
    "lmc1_Close": ("int", []),
    "lmc1_LoadEzdFile": ("int", ["TCHAR*"]),
    "lmc1_ChangeTextByName": ("int", ["TCHAR*", "TCHAR*"]),
    "lmc1_GetTextByName": ("int", ["TCHAR*", "TCHAR*"]),
    "lmc1_GetEntityCount": ("int", []),
    "lmc1_GetEntityName": ("int", ["int", "TCHAR*"]),
    "lmc1_RedLightMark": ("int", []),
    "lmc1_Mark": ("int", ["BOOL"]),
    "lmc1_StopMark": ("int", []),
    "lmc1_ReadPort": ("int", ["WORD*"]),
    # Outputs, e.g. a motorized door (2018 manual p. 14).
    "lmc1_WritePort": ("int", ["WORD"]),
    "lmc1_GetOutPort": ("int", ["WORD*"]),
    # Moves the whole layout before marking (2018 manual p. 3): several plates in one run.
    "lmc1_SetRotateMoveParam": ("void", ["double", "double", "double", "double", "double"]),
    # Bounding box of a named object (2018 manual p. 8): the plate's centre for rotating.
    "lmc1_GetEntSize": ("int", ["TCHAR*", "double*", "double*", "double*", "double*", "double*"]),
    # Build a test .ezd without SIC Laser PC (2018 manual p. 4, 37, 38).
    "lmc1_ClearEntLib": ("int", []),
    "lmc1_AddTextToLib": ("int", ["TCHAR*", "TCHAR*", "double", "double", "double", "int", "double", "int", "BOOL"]),
    "lmc1_SaveEntLibToFile": ("int", ["TCHAR*"]),
    # Template upload: name unnamed text objects (2018 manual p. 11), the pen of an object (p. 24).
    "lmc1_SetEntityName": ("int", ["int", "TCHAR*"]),
    "lmc1_GetPenNumberFromEnt": ("int", ["TCHAR*"]),
    # DXF import into a template (2018 manual p. 33): file, object name, x, y, z, align 0-8, ratio, pen, hatch.
    "lmc1_AddFileToLib": ("int", ["TCHAR*", "TCHAR*", "double", "double", "double", "int", "double", "int",
                                  "BOOL"]),
    # Pens (2018 manual p. 19-24), as the laser's own DLL has them, not as the manuals print them
    # (docs/sdk-notes.md "Pen parameters"): the Q pulse width is a double, SetPenParam takes values,
    # GetPenDisableState writes through a BOOL*. Order of the settings: PEN_FIELDS in drivers/base.py.
    "lmc1_GetPenParam": ("int", ["int", "int*", "double*", "double*", "double*", "int*", "double*", "int*", "int*",
                                 "int*", "int*", "double*", "int*", "int*", "double*", "double*", "double*", "BOOL*",
                                 "int*", "double*"]),
    "lmc1_SetPenParam": ("int", ["int", "int", "double", "double", "double", "int", "double", "int", "int", "int",
                                 "int", "double", "int", "int", "double", "double", "double", "BOOL", "int",
                                 "double"]),
    "lmc1_GetPenDisableState": ("int", ["int", "BOOL*"]),
    "lmc1_GetPenName": ("int", ["int", "TCHAR*"]),
}
# Not in every SDK version (see tools/smoke_test.py).
OPTIONAL = {"lmc1_StopMark", "lmc1_GetTextByName", "lmc1_SetRotateMoveParam",
            "lmc1_GetEntSize"}  # all missing from the 2009 SDK
TEST_FILE_CALLS = ("lmc1_ClearEntLib", "lmc1_AddTextToLib", "lmc1_SaveEntLibToFile")
OPTIONAL |= set(TEST_FILE_CALLS) | {"lmc1_WritePort", "lmc1_GetOutPort"}  # only needed for test files
# Only for editing templates in the portal; the portal says so when one is missing.
OPTIONAL |= {"lmc1_SetEntityName", "lmc1_GetPenNumberFromEnt", "lmc1_AddFileToLib"}
# A template's pens: shown in the portal, and changed for one run at the station (lmc1_SetPenParam,
# in memory only; only with laser.pen_adjust, after the smoke test's round trip passed on the board).
PEN_CALLS = ("lmc1_GetPenParam", "lmc1_SetPenParam", "lmc1_GetPenDisableState", "lmc1_GetPenName")
OPTIONAL |= set(PEN_CALLS)
# lmc1_GetPenName copies the name from a 256-character field of the pen.
PEN_NAME_BUFFER = 256
# Temporary name of an unnamed object while its size is read; given back to "" right after.
PROBE_NAME = "__laserportal_probe_%d__"


class EzCadDriver(Driver):
    name = "ezcad"

    def __init__(self, ezcad_dir: str, dll_name: str = "MarkEzd.dll", owner_window: str = "desktop",
                 calling_convention: str = "cdecl", string_encoding: str = "unicode", trace_path: str = "",
                 **_ignored):
        if sys.platform != "win32":
            raise RuntimeError("the EzCad driver only runs on Windows")
        if struct.calcsize("P") != 4:
            raise RuntimeError("MarkEzd.dll is 32-bit: run the agent with 32-bit Python")
        if calling_convention not in ("stdcall", "cdecl"):
            raise ValueError("calling_convention must be stdcall or cdecl")
        if string_encoding not in ("unicode", "ansi"):
            raise ValueError("string_encoding must be unicode or ansi")
        # Every DLL call, written BEFORE it runs: after a hang the last line names the call.
        # Absolute now: _load() changes the working directory to the EzCad folder.
        self.trace_path = os.path.abspath(trace_path) if trace_path else ""
        self.ezcad_dir = os.path.abspath(ezcad_dir)
        self.dll_path = os.path.join(self.ezcad_dir, dll_name)
        self.owner_window = owner_window
        self.cdecl = calling_convention == "cdecl"
        self.ansi = string_encoding == "ansi"
        self._dll = None
        self._lock = threading.Lock()  # guards nothing but stop vs. close races
        self.stop_supported = True
        self.layout_supported = True

    # -- plumbing -----------------------------------------------------------------

    def _load(self):
        if self._dll is not None:
            return self._dll
        from ctypes import wintypes  # BOOL is 4 bytes, not ctypes.c_bool

        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(self.ezcad_dir)
        # The DLL resolves its own files relative to the working directory on some versions.
        os.chdir(self.ezcad_dir)
        dll = (ctypes.CDLL if self.cdecl else ctypes.WinDLL)(self.dll_path)
        types = {"int": ctypes.c_int, "void": None, "double": ctypes.c_double,
                 "double*": ctypes.POINTER(ctypes.c_double),
                 "int*": ctypes.POINTER(ctypes.c_int), "BOOL*": ctypes.POINTER(wintypes.BOOL),
                 "BOOL": wintypes.BOOL, "HWND": ctypes.c_void_p, "TCHAR*": ctypes.c_char_p if self.ansi else ctypes.c_wchar_p,
                 "WORD*": ctypes.POINTER(ctypes.c_ushort),
                 "WORD": ctypes.c_ushort}
        for fname, (ret, args) in C_SIGS.items():
            if fname in OPTIONAL and not hasattr(dll, fname):
                if fname == "lmc1_StopMark":
                    self.stop_supported = False
                if fname == "lmc1_SetRotateMoveParam":
                    self.layout_supported = False
                continue
            fn = getattr(dll, fname)
            fn.argtypes = [types[a] for a in args]
            fn.restype = types[ret]
        self._dll = dll
        return dll

    def _s(self, text: str):
        return text.encode("mbcs") if self.ansi else text

    def _buf(self, size: int = NAME_BUFFER):
        return ctypes.create_string_buffer(size) if self.ansi else ctypes.create_unicode_buffer(size)

    def check_text(self, value: str) -> Optional[str]:
        if "\x00" in value:
            return "contains a NUL character"
        if self.ansi:
            try:
                value.encode("mbcs")
            except UnicodeEncodeError as e:
                return "character %r cannot be marked by this DLL (ANSI code page)" % value[e.start:e.end]
        return None

    def _text(self, buf) -> str:
        return buf.value.decode("mbcs") if self.ansi else buf.value

    def _trace(self, text: str) -> None:
        if not self.trace_path:
            return
        try:
            if os.path.exists(self.trace_path) and os.path.getsize(self.trace_path) > 5_000_000:
                os.replace(self.trace_path, self.trace_path + ".1")
            with open(self.trace_path, "a", encoding="utf-8") as f:
                f.write("%s pid %d %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), os.getpid(), text))
        except OSError:
            pass

    def _raw(self, fname: str, *args):
        """Call one DLL function, traced before and after."""
        dll = self._load()
        shown = ", ".join(repr(a) if isinstance(a, (str, int, float, bool)) or a is None else type(a).__name__ for a in args)
        self._trace("-> %s(%s)" % (fname, shown))
        out = getattr(dll, fname)(*args)
        self._trace("<- %s = %r" % (fname, out))
        return out

    def _call(self, fname: str, *args) -> int:
        code = self._raw(fname, *args)
        if code != 0:
            raise DriverError(fname, code, ERROR_NAMES.get(code, ""))
        return code

    def _owner_hwnd(self):
        if self.owner_window == "desktop":
            return ctypes.windll.user32.GetDesktopWindow()
        return None

    # -- Driver -------------------------------------------------------------------

    def initialise(self) -> None:
        self._call("lmc1_Initial", self._s(self.ezcad_dir), False, self._owner_hwnd())

    def close(self) -> None:
        if self._dll is not None:
            with self._lock:
                self._raw("lmc1_Close")

    def load_ezd(self, path: str) -> None:
        self._call("lmc1_LoadEzdFile", self._s(os.path.abspath(path)))

    def text_objects(self) -> List[TextObject]:
        dll = self._load()
        count = self._raw("lmc1_GetEntityCount")
        objects = []
        for idx in range(max(count, 0)):
            name_buf = self._buf()
            if self._raw("lmc1_GetEntityName", idx, name_buf) != 0 or not self._text(name_buf):
                continue  # unnamed objects cannot be filled by name
            name = self._text(name_buf)
            if not hasattr(dll, "lmc1_GetTextByName"):  # 2009 SDK: cannot tell text objects apart
                objects.append(TextObject(name, None, None))
                continue
            text_buf = self._buf(TEXT_BUFFER)
            if self._raw("lmc1_GetTextByName", self._s(name), text_buf) != 0:
                continue  # named, but not a text object (NOTTEXT)
            # The SDK gives no reliable flag for variable text (serial/date); the
            # admin confirms it on upload. TODO: check MarkEzd.h for such a call.
            objects.append(TextObject(name, None, self._text(text_buf)))
        return objects

    def set_text(self, name: str, value: str) -> None:
        self._call("lmc1_ChangeTextByName", self._s(name), self._s(value))

    def make_test_file(self, path: str, objects: List[TestText]) -> None:
        """Write an .ezd with the given named text objects (replaces what is loaded).

        Font, height and pen 0 are those set in SIC Laser PC for new text. Align 8 = the
        text's centre sits on (x, y); no hatch.
        """
        dll = self._load()
        for fname in TEST_FILE_CALLS:
            if not hasattr(dll, fname):
                raise DriverError(fname, -2, "this MarkEzd.dll has no %s: make the test file in SIC Laser PC" % fname)
        self._call("lmc1_ClearEntLib")
        for o in objects:
            self._call("lmc1_AddTextToLib", self._s(o.text), self._s(o.name), float(o.x), float(o.y), 0.0,
                       8, 0.0, 0, False)
        self._call("lmc1_SaveEntLibToFile", self._s(os.path.abspath(path)))

    # -- editing the loaded file -----------------------------------------------------

    def _names(self) -> List[str]:
        out = []
        for idx in range(max(self._raw("lmc1_GetEntityCount"), 0)):
            buf = self._buf()
            out.append(self._text(buf) if self._raw("lmc1_GetEntityName", idx, buf) == 0 else "")
        return out

    def _is_text(self, name: str) -> Optional[bool]:
        if not hasattr(self._load(), "lmc1_GetTextByName"):
            return None
        return self._raw("lmc1_GetTextByName", self._s(name), self._buf(TEXT_BUFFER)) == 0

    def name_unnamed_texts(self, prefix: str = "T") -> List[str]:
        """An unnamed object can only be asked whether it is text once it has a name: each one gets
        the next free name; a non-text object gets its empty name back."""
        self._need("lmc1_SetEntityName")
        self._need("lmc1_GetTextByName")
        names = self._names()
        taken = set(names)
        given, n = [], 1
        for idx, name in enumerate(names):
            if name:
                continue
            while "%s%d" % (prefix, n) in taken:
                n += 1
            cand = "%s%d" % (prefix, n)
            self._call("lmc1_SetEntityName", idx, self._s(cand))
            if self._is_text(cand):
                given.append(cand)
                taken.add(cand)
                n += 1
            else:
                code = self._raw("lmc1_SetEntityName", idx, self._s(""))  # not text: leave it unnamed
                if code != 0:
                    # It would keep CAND, and the next text object would get CAND too: two objects
                    # of one name, saved into the template. Give up; the caller loads the file again.
                    raise DriverError("lmc1_SetEntityName", code,
                                      "%s; the empty name of a non-text object was not taken back, so "
                                      "unnamed text objects cannot be named on this DLL" % ERROR_NAMES.get(code, ""))
        return given

    def entities(self) -> List[Entity]:
        dll = self._load()
        has_size, has_pen = hasattr(dll, "lmc1_GetEntSize"), hasattr(dll, "lmc1_GetPenNumberFromEnt")
        can_name = hasattr(dll, "lmc1_SetEntityName")
        out = []
        for idx, name in enumerate(self._names()):
            probe = name
            if not name and can_name and (has_size or has_pen):
                # Size and pen are asked by name: lend the object a name for the questions.
                probe = PROBE_NAME % idx
                if self._raw("lmc1_SetEntityName", idx, self._s(probe)) != 0:
                    probe = ""
            ent = Entity(idx, name)
            if probe:
                ent.text = self._is_text(probe)
                if has_size:
                    v = [ctypes.c_double() for _ in range(5)]
                    if self._raw("lmc1_GetEntSize", self._s(probe), *[ctypes.byref(x) for x in v]) == 0:
                        ent.box = [x.value for x in v[:4]]
                if has_pen:
                    pen = self._raw("lmc1_GetPenNumberFromEnt", self._s(probe))
                    ent.pen = pen if 0 <= pen <= 255 else None
                if probe != name and self._raw("lmc1_SetEntityName", idx, self._s("")) != 0:
                    # The probe name stays on this object until the file is loaded again (callers
                    # that save load it first): lend no more names.
                    self._trace("!! %s kept its probe name: no more probing of unnamed objects" % probe)
                    can_name = False
            out.append(ent)
        return out

    def save_ezd(self, path: str) -> None:
        self._need("lmc1_SaveEntLibToFile")
        self._call("lmc1_SaveEntLibToFile", self._s(os.path.abspath(path)))

    def add_file(self, path: str, name: str, x: float, y: float, align: int, ratio: float, pen: int,
                 hatch: bool) -> None:
        self._need("lmc1_AddFileToLib")
        self._call("lmc1_AddFileToLib", self._s(os.path.abspath(path)), self._s(name), float(x), float(y), 0.0,
                   int(align), float(ratio), int(pen), bool(hatch))

    def pen(self, no: int) -> Pen:
        """lmc1_GetPenParam into one cell per setting, of exactly the C type the DLL writes."""
        from ctypes import wintypes

        self._need("lmc1_GetPenParam")
        if not 0 <= int(no) <= 255:
            raise DriverError("lmc1_GetPenParam", 15, ERROR_NAMES[15])
        kinds = {"int": ctypes.c_int, "double": ctypes.c_double, "BOOL": wintypes.BOOL}
        cells = [kinds[kind]() for _, kind in PEN_FIELDS]
        self._call("lmc1_GetPenParam", int(no), *[ctypes.byref(c) for c in cells])
        params = {}
        for (field, kind), c in zip(PEN_FIELDS, cells):
            params[field] = bool(c.value) if kind == "BOOL" else c.value
        out = Pen(int(no), params)
        dll = self._load()
        if hasattr(dll, "lmc1_GetPenName"):
            buf = self._buf(PEN_NAME_BUFFER)
            if self._raw("lmc1_GetPenName", int(no), buf) == 0:
                out.name = self._text(buf)
        if hasattr(dll, "lmc1_GetPenDisableState"):
            flag = wintypes.BOOL()
            if self._raw("lmc1_GetPenDisableState", int(no), ctypes.byref(flag)) == 0:
                out.disabled = bool(flag.value)
        return out

    def set_pen(self, no: int, params) -> None:
        """lmc1_SetPenParam with every setting as a value of its C type (PEN_FIELDS order)."""
        self._need("lmc1_SetPenParam")
        if not 0 <= int(no) <= 255:
            raise DriverError("lmc1_SetPenParam", 15, ERROR_NAMES[15])
        conv = {"int": int, "double": float, "BOOL": bool}
        self._call("lmc1_SetPenParam", int(no), *[conv[kind](params[field]) for field, kind in PEN_FIELDS])

    def preview_image(self, width: int = 600, height: int = 400) -> Optional[Tuple[bytes, str]]:
        # lmc1_GetPrevBitmap returns an MFC CBitmap* in the public header copy, which is
        # not safe to use from Python. The agent renders a preview of the values instead.
        return None

    def set_offset(self, dx: float, dy: float, angle_deg: float = 0.0, cx: float = 0.0, cy: float = 0.0) -> None:
        self._load()
        if not self.layout_supported:
            return Driver.set_offset(self, dx, dy, angle_deg, cx, cy)
        # Treated as an absolute transform parameter, applied at the next mark; the smoke
        # test's layout step confirms it is not cumulative on the real DLL. The manual gives
        # the angle in radians (p. 3): "rotated around the appointed center, and then move".
        self._raw("lmc1_SetRotateMoveParam", float(dx), float(dy), float(cx), float(cy),
                                          math.radians(float(angle_deg)))

    def layout_center(self):
        dll = self._load()
        if not hasattr(dll, "lmc1_GetEntSize"):
            return None
        box = None
        for o in self.text_objects():
            v = [ctypes.c_double() for _ in range(5)]
            if self._raw("lmc1_GetEntSize", self._s(o.name), *[ctypes.byref(x) for x in v]) != 0:
                continue
            b = [x.value for x in v[:4]]
            box = b if box is None else [min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3])]
        return ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0) if box else None

    def red_light_once(self) -> None:
        code = self._raw("lmc1_RedLightMark")  # traced: a hang names the call
        if code not in (0, USERSTOP):
            raise DriverError("lmc1_RedLightMark", code, ERROR_NAMES.get(code, ""))

    def mark(self) -> None:
        code = self._raw("lmc1_Mark", False)
        if code not in (0, USERSTOP):
            raise DriverError("lmc1_Mark", code, ERROR_NAMES.get(code, ""))

    def stop_mark(self) -> None:
        # Called from a second thread while lmc1_Mark blocks (spec section 5). The smoke
        # test in section 4 confirms the DLL allows this and measures how fast it stops.
        if self._dll is None:
            return
        if not self.stop_supported:
            # TODO: older SDKs stop through messages to the owner window of lmc1_Initial;
            # which message is unknown. Get a current SDK instead (README, milestone 1).
            raise DriverError("lmc1_StopMark", -2, "this MarkEzd.dll has no lmc1_StopMark")
        with self._lock:
            self._raw("lmc1_StopMark")

    def read_inputs(self) -> int:
        data = ctypes.c_ushort(0)
        self._call("lmc1_ReadPort", ctypes.byref(data))
        return data.value

    def _need(self, fname: str):
        dll = self._load()
        if not hasattr(dll, fname):
            raise DriverError(fname, -2, "this MarkEzd.dll has no %s" % fname)

    def read_outputs(self) -> int:
        self._need("lmc1_GetOutPort")
        data = ctypes.c_ushort(0)
        self._call("lmc1_GetOutPort", ctypes.byref(data))
        return data.value

    def write_outputs(self, value: int) -> None:
        self._need("lmc1_WritePort")
        self._call("lmc1_WritePort", int(value) & 0xFFFF)

