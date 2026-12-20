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
import hashlib
import math
import os
import struct
import sys
import threading
import time
from typing import List, Optional, Tuple

from .base import (FONT_KINDS, PEN_EXTRA_FIELDS, PEN_FIELDS, RED_LIGHT_MODES, TEXT_FONT_FIELDS, Driver,
                   DriverError, Entity, Pen, TestText, TextObject)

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
    # More pen settings: colour (COLORREF through an int*), wobble and SPI wave (2018 manual p. 20,
    # order and widths checked in the DLL), switching a pen off for one run (p. 24).
    "lmc1_GetPenColor": ("int", ["int", "int*"]),
    "lmc1_GetPenParam2": ("int", ["int", "int*", "double*", "double*", "double*", "int*", "double*", "int*", "int*",
                                  "int*", "int*", "double*", "int*", "int*", "double*", "int*", "BOOL*", "double*",
                                  "double*"]),
    "lmc1_SetPenDisableState": ("int", ["int", "BOOL"]),
    # Red light: the shapes themselves, or one named object (BOOL: its shape, else its box) (p. 6).
    "lmc1_RedLightMarkContour": ("int", []),
    "lmc1_RedLightMarkByEnt": ("int", ["TCHAR*", "BOOL"]),
    # Mark one named object of the loaded file (p. 4).
    "lmc1_MarkEntity": ("int", ["TCHAR*"]),
    # Serial/date objects and barcodes (not in the manuals; read from the DLL): IsVarText writes the
    # text object's variable flag through the int*; EntityIsBarcode returns 1 or 0, not an error code.
    "lmc1_IsVarText": ("int", ["TCHAR*", "int*"]),
    "lmc1_EntityIsBarcode": ("int", ["TCHAR*"]),
    # Font settings of a text object (p. 19): name, font, height, width, angle, char space, line
    # space, space width, equal width.
    "lmc1_GetTextEntParam2": ("int", ["TCHAR*", "TCHAR*", "double*", "double*", "double*", "double*", "double*",
                                      "double*", "BOOL*"]),
    # Fonts the DLL knows (p. 15-16); the index is passed by value (the manual prints int&).
    "lmc1_GetFontRecordCount": ("int", ["int*"]),
    "lmc1_GetFontRecord": ("int", ["int", "TCHAR*", "DWORD*"]),
    # Board and laser (not in the manuals; read from the DLL): each writes its answer through the
    # pointer and returns an error code; IsDemoState returns 1 (no licence) or 0.
    "lmc1_IsLaserReady": ("int", ["int*"]),
    "lmc1_GetBoardType": ("int", ["int*"]),
    "lmc1_GetCardSN": ("int", ["int*"]),
    "lmc1_IsDemoState": ("int", []),
    # Test burns (p. 5; MarkCrossLines and MarkStdCheckLines read from the DLL): a line or point
    # with a pen; crosses of half-length dHalf at n points (double[n][2]); the DLL's check pattern.
    "lmc1_MarkLine": ("int", ["double", "double", "double", "double", "int"]),
    "lmc1_MarkPoint": ("int", ["double", "double", "double", "int"]),
    "lmc1_MarkCrossLines": ("int", ["int", "double*", "double"]),
    "lmc1_MarkStdCheckLines": ("int", []),
    # The template editor (2018 manual p. 9-12, 24): move by (dx, dy); scale and rotate about a centre
    # (RotateEnt's angle is in degrees: the DLL multiplies it by pi/180); delete; rename; pen of an
    # object and all inside it.
    "lmc1_MoveEnt": ("int", ["TCHAR*", "double", "double"]),
    "lmc1_ScaleEnt": ("int", ["TCHAR*", "double", "double", "double", "double"]),
    "lmc1_RotateEnt": ("int", ["TCHAR*", "double", "double", "double"]),
    "lmc1_DeleteEnt": ("int", ["TCHAR*"]),
    "lmc1_ChangeEntName": ("int", ["TCHAR*", "TCHAR*"]),
    "lmc1_SetEntAllChildPen": ("int", ["TCHAR*", "int"]),
    # Every object as lines (preview). Not in the manuals; from the laser's DLL (0x1000aebb):
    # returns an array of *count pointers to {int pen; int flag; int n; double* x; double* y},
    # freed with lmc1_DestroyAllCurve(array, count) (0x1000af69). Both cdecl like the rest.
    "lmc1_GetAllCurveFromLib": ("void*", ["int*"]),
    "lmc1_DestroyAllCurve": ("void", ["void*", "int"]),
}
# Not in every SDK version (see tools/smoke_test.py).
OPTIONAL = {"lmc1_StopMark", "lmc1_GetTextByName", "lmc1_SetRotateMoveParam",
            "lmc1_GetEntSize"}  # all missing from the 2009 SDK
TEST_FILE_CALLS = ("lmc1_ClearEntLib", "lmc1_AddTextToLib", "lmc1_SaveEntLibToFile")
OPTIONAL |= set(TEST_FILE_CALLS) | {"lmc1_WritePort", "lmc1_GetOutPort"}  # only needed for test files
# Only for editing templates in the portal; the portal says so when one is missing.
OPTIONAL |= {"lmc1_SetEntityName", "lmc1_GetPenNumberFromEnt", "lmc1_AddFileToLib"}
OPTIONAL |= {"lmc1_GetAllCurveFromLib", "lmc1_DestroyAllCurve"}  # preview lines only
# More points than this and the preview keeps its boxes (a big hatch would make a huge page).
CURVE_POINTS_MAX = 400000
# A template's pens: shown in the portal, and changed for one run at the station (lmc1_SetPenParam,
# in memory only; only with laser.pen_adjust, after the smoke test's round trip passed on the board).
PEN_CALLS = ("lmc1_GetPenParam", "lmc1_SetPenParam", "lmc1_GetPenDisableState", "lmc1_GetPenName")
OPTIONAL |= set(PEN_CALLS)
# Added with the Station screen's red-light modes, single objects, board status, text settings,
# pen extras and test burns. All optional: the agent works without each one.
EXTRA_CALLS = ("lmc1_GetPenColor", "lmc1_GetPenParam2", "lmc1_SetPenDisableState", "lmc1_RedLightMarkContour",
               "lmc1_RedLightMarkByEnt", "lmc1_MarkEntity", "lmc1_IsVarText", "lmc1_EntityIsBarcode",
               "lmc1_GetTextEntParam2", "lmc1_GetFontRecordCount", "lmc1_GetFontRecord", "lmc1_IsLaserReady",
               "lmc1_GetBoardType", "lmc1_GetCardSN", "lmc1_IsDemoState", "lmc1_MarkLine", "lmc1_MarkPoint",
               "lmc1_MarkCrossLines", "lmc1_MarkStdCheckLines")
OPTIONAL |= set(EXTRA_CALLS)
# The template editor; each one optional (the editor says which change this DLL cannot make).
EDITOR_CALLS = ("lmc1_MoveEnt", "lmc1_ScaleEnt", "lmc1_RotateEnt", "lmc1_DeleteEnt", "lmc1_ChangeEntName",
                "lmc1_SetEntAllChildPen")
OPTIONAL |= set(EDITOR_CALLS)
# lmc1_GetPenName copies the name from a 256-character field of the pen.
PEN_NAME_BUFFER = 256
# lmc1_GetTextEntParam2 copies the font name with wcscpy (no length): far more room than any name.
FONT_NAME_BUFFER = 1024

# The lens field size is not offered by any exported function. In the laser's own MarkEzd.dll
# (vendor/ezcad/, this hash) lmc1_MarkStdCheckLines reads it as a double at offset 0x298 of the
# board object, whose pointer the DLL keeps at RVA 0x71A0C, and marks to +-half of it. Read only
# from that exact build: another one may keep other things there.
FIELD_SIZE_DLL_SHA256 = "5b00ac61b2ea44f7db7e55b791b3e6450a9e1c9c29ea07ab2e908a91933e7bc3"
FIELD_SIZE_DEV_PTR_RVA = 0x71A0C
FIELD_SIZE_OFFSET = 0x298
# Temporary name of an unnamed object while its size is read; given back to "" right after.
PROBE_NAME = "__laserportal_probe_%d__"
# Temporary name of an object while it is moved for the red light's shapes (see _move_objects):
# an unnamed one, or the second of two objects of one name, cannot be moved by name otherwise.
MOVE_NAME = "__laserportal_move_%d__"
# lmc1_RotateEnt does nothing below this angle in degrees (the laser's DLL compares |angle| with it).
ROTATE_MIN_DEG = 0.001


class _Curve(ctypes.Structure):
    """One entry of lmc1_GetAllCurveFromLib (20 bytes, built at MarkEzd.dll 0x10009c5b)."""
    _fields_ = [("pen", ctypes.c_int), ("flag", ctypes.c_int), ("n", ctypes.c_int),
                ("x", ctypes.POINTER(ctypes.c_double)), ("y", ctypes.POINTER(ctypes.c_double))]


class EzCadDriver(Driver):
    name = "ezcad"

    def __init__(self, ezcad_dir: str, dll_name: str = "MarkEzd.dll", owner_window: str = "desktop",
                 calling_convention: str = "cdecl", string_encoding: str = "unicode", trace_path: str = "",
                 test_mode: bool = False, **_ignored):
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
        # The SDK's test mode (lmc1_Initial bTestMode): no board needed, for checking templates on an
        # office PC. Nothing may be marked then: every call that fires the laser is refused here.
        self.test_mode = bool(test_mode)
        self.cdecl = calling_convention == "cdecl"
        self.ansi = string_encoding == "ansi"
        self._dll = None
        self._last_port = None  # last inputs traced (see _read_port)
        self._lock = threading.Lock()  # guards nothing but stop vs. close races
        self.stop_supported = True
        self.layout_supported = True
        self.red_light_modes = RED_LIGHT_MODES
        self.entity_supported = True
        self._dll_sha256 = ""

    # The alignment last given to set_offset (dx, dy, angle in degrees, cx, cy), and the objects
    # moved by it for the red light's shapes: None, or (offset, [(index, name used, own name)]).
    # Class defaults: the tests make the driver without __init__.
    _offset = (0.0, 0.0, 0.0, 0.0, 0.0)
    _moved = None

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
                 "BOOL": wintypes.BOOL, "HWND": ctypes.c_void_p, "void*": ctypes.c_void_p, "TCHAR*": ctypes.c_char_p if self.ansi else ctypes.c_wchar_p,
                 "WORD*": ctypes.POINTER(ctypes.c_ushort),
                 "WORD": ctypes.c_ushort, "DWORD*": ctypes.POINTER(wintypes.DWORD)}
        for fname, (ret, args) in C_SIGS.items():
            if fname in OPTIONAL and not hasattr(dll, fname):
                if fname == "lmc1_StopMark":
                    self.stop_supported = False
                if fname == "lmc1_SetRotateMoveParam":
                    self.layout_supported = False
                if fname == "lmc1_RedLightMarkContour":
                    self.red_light_modes = ("frame",)
                if fname in ("lmc1_RedLightMarkByEnt", "lmc1_MarkEntity"):
                    self.entity_supported = False
                continue
            fn = getattr(dll, fname)
            fn.argtypes = [types[a] for a in args]
            fn.restype = types[ret]
        try:
            with open(self.dll_path, "rb") as f:
                self._dll_sha256 = hashlib.sha256(f.read()).hexdigest()
        except OSError:
            self._dll_sha256 = ""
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
        self._call("lmc1_Initial", self._s(self.ezcad_dir), self.test_mode, self._owner_hwnd())

    def _no_burn(self, fname: str) -> None:
        """In test mode nothing is marked: refused before the DLL is asked."""
        if getattr(self, "test_mode", False):
            raise DriverError(fname, -2, "test mode (laser.test_mode): nothing is marked")

    def close(self) -> None:
        if self._dll is not None:
            with self._lock:
                self._raw("lmc1_Close")
        self._moved = None

    def load_ezd(self, path: str) -> None:
        self._moved = None  # a new document: whatever was moved is gone with the old one
        self._call("lmc1_LoadEzdFile", self._s(os.path.abspath(path)))

    def text_objects(self) -> List[TextObject]:
        self._put_back()  # the objects as the file has them
        dll = self._load()
        count = self._raw("lmc1_GetEntityCount")
        objects, seen = [], set()
        for idx in range(max(count, 0)):
            name_buf = self._buf()
            if self._raw("lmc1_GetEntityName", idx, name_buf) != 0 or not self._text(name_buf):
                continue  # unnamed objects cannot be filled by name
            name = self._text(name_buf)
            # Several objects of one name are one field: lmc1_ChangeTextByName fills every object of
            # the name (it walks the whole list, MarkEzd.dll at 0x10018bad), and the text read here
            # by name is the first one's.
            if name in seen:
                continue
            seen.add(name)
            if not hasattr(dll, "lmc1_GetTextByName"):  # 2009 SDK: cannot tell text objects apart
                objects.append(TextObject(name, None, None))
                continue
            text_buf = self._buf(TEXT_BUFFER)
            if self._raw("lmc1_GetTextByName", self._s(name), text_buf) != 0:
                continue  # named, but not a text object (NOTTEXT)
            objects.append(TextObject(name, self._variable(name), self._text(text_buf), self._barcode(name),
                                      self._font(name)))
        return objects

    def _variable(self, name: str) -> Optional[bool]:
        """Serial number, date or time filled by the DLL itself (lmc1_IsVarText). None = cannot tell,
        and then the admin confirms it on the Templates screen."""
        if not hasattr(self._load(), "lmc1_IsVarText"):
            return None
        flag = ctypes.c_int(0)
        if self._raw("lmc1_IsVarText", self._s(name), ctypes.byref(flag)) != 0:
            return None
        return bool(flag.value)

    def _barcode(self, name: str) -> Optional[bool]:
        if not hasattr(self._load(), "lmc1_EntityIsBarcode"):
            return None
        return bool(self._raw("lmc1_EntityIsBarcode", self._s(name)))

    def _font(self, name: str) -> Optional[dict]:
        from ctypes import wintypes

        if not hasattr(self._load(), "lmc1_GetTextEntParam2"):
            return None
        font = self._buf(FONT_NAME_BUFFER)
        nums = [ctypes.c_double() for _ in range(6)]
        equal = wintypes.BOOL()
        if self._raw("lmc1_GetTextEntParam2", self._s(name), font, *[ctypes.byref(x) for x in nums],
                     ctypes.byref(equal)) != 0:
            return None
        return dict(zip(TEXT_FONT_FIELDS, [self._text(font)] + [x.value for x in nums] + [bool(equal.value)]))

    def set_text(self, name: str, value: str) -> None:
        self._put_back()  # the objects as the file has them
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
        self._moved = None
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
        self._put_back()  # the objects as the file has them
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
        self._put_back()  # the objects as the file has them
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
        self._put_back()  # the objects as the file has them
        self._need("lmc1_SaveEntLibToFile")
        self._call("lmc1_SaveEntLibToFile", self._s(os.path.abspath(path)))

    def add_file(self, path: str, name: str, x: float, y: float, align: int, ratio: float, pen: int,
                 hatch: bool) -> None:
        self._put_back()  # the objects as the file has them
        self._need("lmc1_AddFileToLib")
        self._call("lmc1_AddFileToLib", self._s(os.path.abspath(path)), self._s(name), float(x), float(y), 0.0,
                   int(align), float(ratio), int(pen), bool(hatch))

    def move_entity(self, name: str, dx: float, dy: float) -> None:
        self._put_back()  # the objects as the file has them
        self._need("lmc1_MoveEnt")
        self._call("lmc1_MoveEnt", self._s(name), float(dx), float(dy))

    def rotate_entity(self, name: str, cx: float, cy: float, angle_deg: float) -> None:
        self._put_back()  # the objects as the file has them
        self._need("lmc1_RotateEnt")  # degrees (the DLL converts with pi/180)
        self._call("lmc1_RotateEnt", self._s(name), float(cx), float(cy), float(angle_deg))

    def scale_entity(self, name: str, cx: float, cy: float, sx: float, sy: float) -> None:
        self._put_back()  # the objects as the file has them
        self._need("lmc1_ScaleEnt")
        self._call("lmc1_ScaleEnt", self._s(name), float(cx), float(cy), float(sx), float(sy))

    def entity_box(self, name: str) -> Optional[List[float]]:
        self._put_back()  # the objects as the file has them
        if not hasattr(self._load(), "lmc1_GetEntSize"):
            return None
        v = [ctypes.c_double() for _ in range(5)]
        if self._raw("lmc1_GetEntSize", self._s(name), *[ctypes.byref(x) for x in v]) != 0:
            return None
        return [x.value for x in v[:4]]

    def new_file(self) -> None:
        self._need("lmc1_ClearEntLib")
        self._moved = None
        self._call("lmc1_ClearEntLib")

    def delete_entity(self, name: str) -> None:
        self._put_back()  # the objects as the file has them
        self._need("lmc1_DeleteEnt")
        self._call("lmc1_DeleteEnt", self._s(name))

    def rename_entity(self, name: str, new: str) -> None:
        self._put_back()  # the objects as the file has them
        self._need("lmc1_ChangeEntName")
        self._call("lmc1_ChangeEntName", self._s(name), self._s(new))

    def name_entity(self, index: int, new: str) -> None:
        self._put_back()  # the objects as the file has them
        self._need("lmc1_SetEntityName")
        self._call("lmc1_SetEntityName", int(index), self._s(new))

    def set_entity_pen(self, name: str, pen: int) -> None:
        self._put_back()  # the objects as the file has them
        self._need("lmc1_SetEntAllChildPen")
        self._call("lmc1_SetEntAllChildPen", self._s(name), int(pen))

    def add_text(self, name: str, text: str, x: float, y: float, align: int = 8, pen: int = 0) -> None:
        self._put_back()  # the objects as the file has them
        self._need("lmc1_AddTextToLib")
        # Upright (angle 0): a turned text is turned afterwards with rotate_entity, whose unit is known.
        self._call("lmc1_AddTextToLib", self._s(text), self._s(name), float(x), float(y), 0.0, int(align),
                   0.0, int(pen), False)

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
        if hasattr(dll, "lmc1_GetPenColor"):
            clr = ctypes.c_int(0)
            if self._raw("lmc1_GetPenColor", int(no), ctypes.byref(clr)) == 0:
                v = clr.value & 0xFFFFFF  # COLORREF: 0x00bbggrr
                out.color = "#%02x%02x%02x" % (v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF)
        if hasattr(dll, "lmc1_GetPenParam2"):
            # Its first 14 settings repeat lmc1_GetPenParam's; only the last four are new.
            layout = ["int", "double", "double", "double", "int", "double", "int", "int", "int", "int", "double",
                      "int", "int", "double"] + [kind for _, kind in PEN_EXTRA_FIELDS]
            cells2 = [kinds[k]() for k in layout]
            # Argument order of the DLL: ..., point time, SPI wave, wobble on, diameter, distance.
            order = cells2[:14] + [cells2[17], cells2[14], cells2[15], cells2[16]]
            if self._raw("lmc1_GetPenParam2", int(no), *[ctypes.byref(c) for c in order]) == 0:
                out.extra = {f: (bool(c.value) if kind == "BOOL" else c.value)
                             for (f, kind), c in zip(PEN_EXTRA_FIELDS, cells2[14:])}
        return out

    def set_pen_disabled(self, no: int, disabled: bool) -> None:
        self._need("lmc1_SetPenDisableState")
        if not 0 <= int(no) <= 255:
            raise DriverError("lmc1_SetPenDisableState", 15, ERROR_NAMES[15])
        self._call("lmc1_SetPenDisableState", int(no), bool(disabled))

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
        self._offset = (float(dx), float(dy), float(angle_deg), float(cx), float(cy))
        self._set_matrix(self._offset)

    def _set_matrix(self, offset) -> None:
        dx, dy, angle, cx, cy = offset
        self._raw("lmc1_SetRotateMoveParam", dx, dy, cx, cy, math.radians(angle))

    # The laser's DLL leaves lmc1_SetRotateMoveParam out of the red light's shapes: lmc1_RedLightMark
    # and lmc1_RedLightMarkByEnt(name, FALSE) run the box's corners through its matrix, and lmc1_Mark
    # hands it to CLmcDev::MarkEntArray, but lmc1_RedLightMarkContour and lmc1_RedLightMarkByEnt(name,
    # TRUE) call MarkEntArray with no matrix (vendor/ezcad/MarkEzd.dll at 0x100125c9 and 0x100128b4).
    # The shapes would stay where the file has them, whatever the alignment or the plate's place. So
    # for those the objects themselves are turned and moved (lmc1_RotateEnt, lmc1_MoveEnt: the same
    # CMatrix2d::Rotate and ::Move as lmc1_SetRotateMoveParam, rotate first, then move), and put back
    # before anything else uses the document: a mark would apply the alignment a second time.
    # During such a pass the DLL's own transform is zero, so a DLL that does apply it to the shapes
    # would not move them twice.

    def _can_move_objects(self) -> bool:
        dll = self._load()
        return all(hasattr(dll, f) for f in ("lmc1_MoveEnt", "lmc1_RotateEnt", "lmc1_GetEntityCount",
                                              "lmc1_GetEntityName", "lmc1_SetEntityName"))

    def _move_objects(self, offset) -> None:
        """Turn and move every object by OFFSET (dx, dy, angle in degrees, cx, cy)."""
        self._put_back()
        dx, dy, angle, cx, cy = offset
        done = []  # [index, name used, own name, steps done]: what _put_back undoes
        self._moved = (offset, done)  # filled as it goes, so a failure half way is still put back
        seen = set()
        for idx, own in enumerate(self._names()):
            name = own
            if not own or own in seen:  # moved by name, and a name finds its first object only
                name = MOVE_NAME % idx
                self._call("lmc1_SetEntityName", idx, self._s(name))
            seen.add(own)
            step = [idx, name, own, 0]
            done.append(step)
            if abs(angle) >= ROTATE_MIN_DEG:
                self._call("lmc1_RotateEnt", self._s(name), cx, cy, angle)
            step[3] = 1
            if dx or dy:
                self._call("lmc1_MoveEnt", self._s(name), dx, dy)
            step[3] = 2

    def _put_back(self) -> None:
        """The objects back where the file has them, with their own names."""
        if self._moved is None:
            return
        (dx, dy, angle, cx, cy), done = self._moved
        for idx, name, own, steps in reversed(done):
            if steps >= 2 and (dx or dy):
                self._call("lmc1_MoveEnt", self._s(name), -dx, -dy)
            if steps >= 1 and abs(angle) >= ROTATE_MIN_DEG:
                self._call("lmc1_RotateEnt", self._s(name), cx, cy, -angle)
            if name != own and self._raw("lmc1_SetEntityName", idx, self._s(own)) != 0:
                # It keeps the temporary name until the file is loaded again: nothing asks for it
                # by that name, and the next pass gives it the same one.
                self._trace("!! %s kept its temporary name" % name)
        self._moved = None
        self._set_matrix(self._offset)  # zero during the pass (red_light_once)

    def curves(self) -> List[Tuple[int, List[List[float]]]]:
        self._put_back()  # the objects as the file has them
        dll = self._load()
        if not (hasattr(dll, "lmc1_GetAllCurveFromLib") and hasattr(dll, "lmc1_DestroyAllCurve")):
            raise DriverError("lmc1_GetAllCurveFromLib", -2, "this MarkEzd.dll cannot give the drawn lines")
        count = ctypes.c_int(0)
        arr = self._raw("lmc1_GetAllCurveFromLib", ctypes.byref(count))
        n = count.value
        if not arr or n <= 0:
            return []
        out, points = [], 0
        try:
            ptrs = ctypes.cast(arr, ctypes.POINTER(ctypes.POINTER(_Curve)))
            for i in range(n):
                c = ptrs[i].contents
                k = int(c.n)
                if k <= 0 or not c.x or not c.y:
                    continue
                points += k
                if points > CURVE_POINTS_MAX:
                    raise DriverError("lmc1_GetAllCurveFromLib", -3,
                                      "more than %d points: too many to draw" % CURVE_POINTS_MAX)
                out.append((int(c.pen), [[round(c.x[j], 3), round(c.y[j], 3)] for j in range(k)]))
        finally:
            self._raw("lmc1_DestroyAllCurve", arr, n)
        return out

    def layout_center(self):
        self._put_back()  # the objects as the file has them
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

    def _run(self, fname: str, *args) -> bool:
        """A call that fires the laser or the red light: it blocks until done, and Stop ends it
        with USERSTOP, which is not an error. Returns True when it was stopped."""
        code = self._raw(fname, *args)  # traced: a hang names the call
        if code not in (0, USERSTOP):
            raise DriverError(fname, code, ERROR_NAMES.get(code, ""))
        return code == USERSTOP

    def red_light_once(self, mode: str = "frame", entity: Optional[str] = None) -> None:
        if mode not in self.red_light_modes:
            raise DriverError("red_light_once", -2, "this MarkEzd.dll has no red-light mode %r" % mode)
        dx, dy, angle = self._offset[:3]
        if mode == "contour" and (dx or dy or angle):
            # The shapes ignore lmc1_SetRotateMoveParam: move the objects themselves (see above).
            if self._can_move_objects():
                if self._moved is None or self._moved[0] != self._offset:
                    self._move_objects(self._offset)
                self._set_matrix((0.0, 0.0, 0.0, 0.0, 0.0))
            else:
                mode = "frame"  # the box at least shows where the layout is
        else:
            self._put_back()
        if entity:
            if not self.entity_supported:
                raise DriverError("lmc1_RedLightMarkByEnt", -2, "this MarkEzd.dll has no lmc1_RedLightMarkByEnt")
            self._run("lmc1_RedLightMarkByEnt", self._s(entity), mode == "contour")
        elif mode == "contour":
            self._run("lmc1_RedLightMarkContour")
        else:
            self._run("lmc1_RedLightMark")

    def mark(self) -> bool:
        self._no_burn("lmc1_Mark")
        self._put_back()  # the objects as the file has them
        return self._run("lmc1_Mark", False)

    def mark_entity(self, name: str) -> bool:
        self._no_burn("lmc1_MarkEntity")
        self._put_back()  # the objects as the file has them
        self._need("lmc1_MarkEntity")
        return self._run("lmc1_MarkEntity", self._s(name))

    # -- board, fonts, test burns ----------------------------------------------------

    def _out_int(self, fname: str) -> Optional[int]:
        if not hasattr(self._load(), fname):
            return None
        v = ctypes.c_int(0)
        return v.value if self._raw(fname, ctypes.byref(v)) == 0 else None

    def board_info(self) -> dict:
        dll = self._load()
        out = {}
        ready = self._out_int("lmc1_IsLaserReady")
        if ready is not None:
            out["laser_ready"] = bool(ready)
        for key, fname in (("board_type", "lmc1_GetBoardType"), ("card_sn", "lmc1_GetCardSN")):
            v = self._out_int(fname)
            if v is not None:
                out[key] = v
        if hasattr(dll, "lmc1_IsDemoState"):
            out["demo"] = bool(self._raw("lmc1_IsDemoState"))
        field = self.field_size()
        if field is not None:
            out["field_mm"] = field
        return out

    def field_size(self) -> Optional[float]:
        """Lens field size in mm from the board's configuration (see FIELD_SIZE_DLL_SHA256), or None."""
        dll = self._load()
        if self._dll_sha256 != FIELD_SIZE_DLL_SHA256:
            return None
        base = getattr(dll, "_handle", 0)  # the HMODULE is the DLL's load address
        if not base:
            return None
        dev = ctypes.c_uint32.from_address(base + FIELD_SIZE_DEV_PTR_RVA).value
        if not dev:  # not initialised
            return None
        v = ctypes.c_double.from_address(dev + FIELD_SIZE_OFFSET).value
        self._trace("<- field size at board object +0x%x = %r" % (FIELD_SIZE_OFFSET, v))
        return v if math.isfinite(v) and 1.0 <= v <= 2000.0 else None

    def fonts(self) -> List[dict]:
        from ctypes import wintypes

        self._need("lmc1_GetFontRecordCount")
        self._need("lmc1_GetFontRecord")
        n = ctypes.c_int(0)
        self._call("lmc1_GetFontRecordCount", ctypes.byref(n))
        out = []
        for i in range(max(0, min(n.value, 2000))):
            buf = self._buf(NAME_BUFFER)
            attrib = wintypes.DWORD(0)
            if self._raw("lmc1_GetFontRecord", i, buf, ctypes.byref(attrib)) != 0:
                continue
            out.append({"name": self._text(buf),
                        "kinds": [k for bit, k in sorted(FONT_KINDS.items()) if attrib.value & bit]})
        return out

    def mark_line(self, x1: float, y1: float, x2: float, y2: float, pen: int) -> None:
        self._no_burn("lmc1_MarkLine")
        self._need("lmc1_MarkLine")
        self._run("lmc1_MarkLine", float(x1), float(y1), float(x2), float(y2), int(pen))

    def mark_point(self, x: float, y: float, ms: float, pen: int) -> None:
        self._no_burn("lmc1_MarkPoint")
        self._need("lmc1_MarkPoint")
        self._run("lmc1_MarkPoint", float(x), float(y), float(ms), int(pen))

    def mark_crosses(self, points, half: float) -> None:
        self._no_burn("lmc1_MarkCrossLines")
        self._need("lmc1_MarkCrossLines")
        pts = (ctypes.c_double * (2 * len(points)))(*[float(c) for p in points for c in p])
        self._run("lmc1_MarkCrossLines", len(points), pts, float(half))

    def mark_check_lines(self) -> None:
        self._no_burn("lmc1_MarkStdCheckLines")
        self._need("lmc1_MarkStdCheckLines")
        self._run("lmc1_MarkStdCheckLines")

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
        return self._read_port()

    def read_inputs_live(self) -> int:
        # From a second thread while lmc1_Mark blocks, like lmc1_StopMark, but without stop_mark's
        # lock: if the DLL holds this call back until the mark ends, Stop must still get through.
        # Not verified on hardware (only used with laser.inputs_while_marking).
        return self._read_port()

    def _read_port(self) -> int:
        # Not traced unless the value changed: with a start or stop button the port is read 20
        # times a second. A hang is still named by the agent's own error (read_inputs).
        data = ctypes.c_ushort(0)
        code = getattr(self._load(), "lmc1_ReadPort")(ctypes.byref(data))
        if code != 0:
            self._trace("<- lmc1_ReadPort = %r" % code)
            raise DriverError("lmc1_ReadPort", code, ERROR_NAMES.get(code, ""))
        if data.value != self._last_port:
            self._last_port = data.value
            self._trace("<- lmc1_ReadPort = 0, inputs %s" % format(data.value, "016b"))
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

