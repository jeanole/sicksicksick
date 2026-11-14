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
import os
import struct
import sys
import threading
from typing import List, Optional, Tuple

from .base import Driver, DriverError, TextObject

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
    "lmc1_GetPrevBitmap": ("HBITMAP", ["HWND", "int", "int"]),
    "lmc1_RedLightMark": ("int", []),
    "lmc1_Mark": ("int", ["BOOL"]),
    "lmc1_StopMark": ("int", []),
    "lmc1_ReadPort": ("int", ["WORD*"]),
}


class EzCadDriver(Driver):
    name = "ezcad"

    def __init__(self, ezcad_dir: str, dll_name: str = "MarkEzd.dll", owner_window: str = "desktop",
                 calling_convention: str = "stdcall", string_encoding: str = "unicode", **_ignored):
        if sys.platform != "win32":
            raise RuntimeError("the EzCad driver only runs on Windows")
        if struct.calcsize("P") != 4:
            raise RuntimeError("MarkEzd.dll is 32-bit: run the agent with 32-bit Python")
        if calling_convention not in ("stdcall", "cdecl"):
            raise ValueError("calling_convention must be stdcall or cdecl")
        if string_encoding not in ("unicode", "ansi"):
            raise ValueError("string_encoding must be unicode or ansi")
        self.ezcad_dir = os.path.abspath(ezcad_dir)
        self.dll_path = os.path.join(self.ezcad_dir, dll_name)
        self.owner_window = owner_window
        self.cdecl = calling_convention == "cdecl"
        self.ansi = string_encoding == "ansi"
        self._dll = None
        self._lock = threading.Lock()  # guards nothing but stop vs. close races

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
        types = {"int": ctypes.c_int, "BOOL": wintypes.BOOL, "HWND": ctypes.c_void_p,
                 "HBITMAP": ctypes.c_void_p, "TCHAR*": ctypes.c_char_p if self.ansi else ctypes.c_wchar_p,
                 "WORD*": ctypes.POINTER(ctypes.c_ushort)}
        for fname, (ret, args) in C_SIGS.items():
            fn = getattr(dll, fname)
            fn.argtypes = [types[a] for a in args]
            fn.restype = types[ret]
        self._dll = dll
        return dll

    def _s(self, text: str):
        return text.encode("mbcs") if self.ansi else text

    def _buf(self):
        return ctypes.create_string_buffer(NAME_BUFFER) if self.ansi else ctypes.create_unicode_buffer(NAME_BUFFER)

    def _text(self, buf) -> str:
        return buf.value.decode("mbcs") if self.ansi else buf.value

    def _call(self, fname: str, *args) -> int:
        code = getattr(self._load(), fname)(*args)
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
                self._dll.lmc1_Close()

    def load_ezd(self, path: str) -> None:
        self._call("lmc1_LoadEzdFile", self._s(os.path.abspath(path)))

    def text_objects(self) -> List[TextObject]:
        dll = self._load()
        count = dll.lmc1_GetEntityCount()
        objects = []
        for idx in range(max(count, 0)):
            name_buf = self._buf()
            if dll.lmc1_GetEntityName(idx, name_buf) != 0 or not self._text(name_buf):
                continue  # unnamed objects cannot be filled by name
            name = self._text(name_buf)
            text_buf = self._buf()
            if dll.lmc1_GetTextByName(self._s(name), text_buf) != 0:
                continue  # named, but not a text object (NOTTEXT)
            # The SDK gives no reliable flag for variable text (serial/date); the
            # admin confirms it on upload. TODO: check MarkEzd.h for such a call.
            objects.append(TextObject(name, None, self._text(text_buf)))
        return objects

    def set_text(self, name: str, value: str) -> None:
        self._call("lmc1_ChangeTextByName", self._s(name), self._s(value))

    def preview_image(self, width: int = 600, height: int = 400) -> Optional[Tuple[bytes, str]]:
        hbmp = self._load().lmc1_GetPrevBitmap(self._owner_hwnd(), width, height)
        if not hbmp:
            return None
        try:
            return _hbitmap_to_bmp(hbmp), "image/bmp"
        finally:
            ctypes.windll.gdi32.DeleteObject(ctypes.c_void_p(hbmp))

    def red_light_once(self) -> None:
        code = self._load().lmc1_RedLightMark()
        if code not in (0, USERSTOP):
            raise DriverError("lmc1_RedLightMark", code, ERROR_NAMES.get(code, ""))

    def mark(self) -> None:
        code = self._load().lmc1_Mark(False)
        if code not in (0, USERSTOP):
            raise DriverError("lmc1_Mark", code, ERROR_NAMES.get(code, ""))

    def stop_mark(self) -> None:
        # Called from a second thread while lmc1_Mark blocks (spec section 5). The smoke
        # test in section 4 confirms the DLL allows this and measures how fast it stops.
        if self._dll is not None:
            with self._lock:
                self._dll.lmc1_StopMark()

    def read_inputs(self) -> int:
        data = ctypes.c_ushort(0)
        self._call("lmc1_ReadPort", ctypes.byref(data))
        return data.value


def _hbitmap_to_bmp(hbmp) -> bytes:
    """Copy a GDI HBITMAP into the bytes of a 24-bit .bmp file."""

    class BITMAP(ctypes.Structure):
        _fields_ = [("bmType", ctypes.c_long), ("bmWidth", ctypes.c_long), ("bmHeight", ctypes.c_long),
                    ("bmWidthBytes", ctypes.c_long), ("bmPlanes", ctypes.c_ushort),
                    ("bmBitsPixel", ctypes.c_ushort), ("bmBits", ctypes.c_void_p)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                    ("biPlanes", ctypes.c_ushort), ("biBitCount", ctypes.c_ushort),
                    ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
                    ("biXPelsPerMeter", ctypes.c_long), ("biYPelsPerMeter", ctypes.c_long),
                    ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]

    gdi32 = ctypes.windll.gdi32
    user32 = ctypes.windll.user32
    bm = BITMAP()
    gdi32.GetObjectW(ctypes.c_void_p(hbmp), ctypes.sizeof(bm), ctypes.byref(bm))
    width, height = bm.bmWidth, bm.bmHeight
    stride = ((width * 3 + 3) // 4) * 4
    header = BITMAPINFOHEADER()
    header.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    header.biWidth = width
    header.biHeight = height  # bottom-up, as .bmp files store it
    header.biPlanes = 1
    header.biBitCount = 24
    header.biSizeImage = stride * height
    pixels = ctypes.create_string_buffer(stride * height)
    hdc = user32.GetDC(None)
    try:
        gdi32.GetDIBits(hdc, ctypes.c_void_p(hbmp), 0, height, pixels, ctypes.byref(header), 0)
    finally:
        user32.ReleaseDC(None, hdc)
    info = bytes(header)
    offset = 14 + len(info)
    file_header = struct.pack("<2sIHHI", b"BM", offset + len(pixels.raw), 0, 0, offset)
    return file_header + info + pixels.raw
