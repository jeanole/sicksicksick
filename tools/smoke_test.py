"""Milestone 1 smoke test for the SIC XLbox (spec section 4).

Standalone: one file, needs only 32-bit Python on the laser PC, no other packages.

STEP A -- check the SDK header (any PC, any Python; no laser needed):

    py smoke_test.py --check-header "C:\\...\\MarkEzd.h"

  Compares every function this project calls with the header: return type, arguments,
  calling convention (stdcall/cdecl) and string type (Unicode/ANSI). It prints what to
  change. Do not go on to step B until it reports no mismatch.

STEP B -- on the laser PC, SIC Laser PC CLOSED, door SHUT, scrap part ready:

    py -3-32 smoke_test.py --ezcad-dir "C:\\Program Files (x86)\\SIC Laser PC" ^
        --ezd "D:\\jobs\\scrap_test.ezd" --text-object SERIAL --text "SMOKE-01"

  Add --convention stdcall and/or --ansi if step A said so. Each step asks before it does anything to
  the machine; answer "n" to skip. Everything is logged to smoke_test_<date>.log.

  Add --dxf drawing.dxf for the template editing step (what the portal does on upload and DXF
  import, on a copy of the .ezd: names, sizes, pens, adding the DXF, saving).

STEP C -- run once as a scheduled task with no one signed in (spec section 4):

    py -3-32 smoke_test.py --ezcad-dir ... --unattended

  Only initialises the DLL, reads the inputs and closes it; check the log afterwards.

The expected signatures in C_SIGS are from memory of the EzCad2 SDK. They are kept
identical to laserportal/agent/drivers/ezcad.py (a test checks this): change both.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import platform
import re
import struct
import subprocess
import sys
import threading
import time

# function: (return type, [argument types]) in C terms. TCHAR* = string in the DLL's build.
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
    # GetPenDisableState writes through a BOOL*. Order of the settings: PEN_FIELDS below.
    "lmc1_GetPenParam": ("int", ["int", "int*", "double*", "double*", "double*", "int*", "double*", "int*", "int*",
                                 "int*", "int*", "double*", "int*", "int*", "double*", "double*", "double*", "BOOL*",
                                 "int*", "double*"]),
    "lmc1_SetPenParam": ("int", ["int", "int", "double", "double", "double", "int", "double", "int", "int", "int",
                                 "int", "double", "int", "int", "double", "double", "double", "BOOL", "int",
                                 "double"]),
    "lmc1_GetPenDisableState": ("int", ["int", "BOOL*"]),
    "lmc1_GetPenName": ("int", ["int", "TCHAR*"]),
    # Extras (see EXTRA_CALLS): pen colour, wobble, pen off; red-light modes; one object; serial and
    # barcode flags; font settings; fonts; board status; test burns.
    "lmc1_GetPenColor": ("int", ["int", "int*"]),
    "lmc1_GetPenParam2": ("int", ["int", "int*", "double*", "double*", "double*", "int*", "double*", "int*", "int*",
                                  "int*", "int*", "double*", "int*", "int*", "double*", "int*", "BOOL*", "double*",
                                  "double*"]),
    "lmc1_SetPenDisableState": ("int", ["int", "BOOL"]),
    "lmc1_RedLightMarkContour": ("int", []),
    "lmc1_RedLightMarkByEnt": ("int", ["TCHAR*", "BOOL"]),
    "lmc1_MarkEntity": ("int", ["TCHAR*"]),
    "lmc1_IsVarText": ("int", ["TCHAR*", "int*"]),
    "lmc1_EntityIsBarcode": ("int", ["TCHAR*"]),
    "lmc1_GetTextEntParam2": ("int", ["TCHAR*", "TCHAR*", "double*", "double*", "double*", "double*", "double*",
                                      "double*", "BOOL*"]),
    "lmc1_GetFontRecordCount": ("int", ["int*"]),
    "lmc1_GetFontRecord": ("int", ["int", "TCHAR*", "DWORD*"]),
    "lmc1_IsLaserReady": ("int", ["int*"]),
    "lmc1_GetBoardType": ("int", ["int*"]),
    "lmc1_GetCardSN": ("int", ["int*"]),
    "lmc1_IsDemoState": ("int", []),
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
# Not in every SDK version. Older MarkEzdDll.h copies have no lmc1_StopMark: there a running
# mark is stopped through messages to the owner window passed to lmc1_Initial.
OPTIONAL = {"lmc1_StopMark", "lmc1_GetTextByName", "lmc1_SetRotateMoveParam",
            "lmc1_GetEntSize"}  # all missing from the 2009 SDK
TEST_FILE_CALLS = ("lmc1_ClearEntLib", "lmc1_AddTextToLib", "lmc1_SaveEntLibToFile")
OPTIONAL |= set(TEST_FILE_CALLS) | {"lmc1_WritePort", "lmc1_GetOutPort"}  # only needed to create a test .ezd
EDIT_CALLS = ("lmc1_SetEntityName", "lmc1_GetPenNumberFromEnt", "lmc1_AddFileToLib")
OPTIONAL |= set(EDIT_CALLS)  # only for editing templates in the portal (upload naming, DXF import)
PEN_CALLS = ("lmc1_GetPenParam", "lmc1_SetPenParam", "lmc1_GetPenDisableState", "lmc1_GetPenName")
OPTIONAL |= set(PEN_CALLS)  # only for showing a template's pens (and, once this test passes, setting them)
EXTRA_CALLS = ("lmc1_GetPenColor", "lmc1_GetPenParam2", "lmc1_SetPenDisableState", "lmc1_RedLightMarkContour",
               "lmc1_RedLightMarkByEnt", "lmc1_MarkEntity", "lmc1_IsVarText", "lmc1_EntityIsBarcode",
               "lmc1_GetTextEntParam2", "lmc1_GetFontRecordCount", "lmc1_GetFontRecord", "lmc1_IsLaserReady",
               "lmc1_GetBoardType", "lmc1_GetCardSN", "lmc1_IsDemoState", "lmc1_MarkLine", "lmc1_MarkPoint",
               "lmc1_MarkCrossLines", "lmc1_MarkStdCheckLines")
OPTIONAL |= set(EXTRA_CALLS)  # each one optional: the portal works without it
EDITOR_CALLS = ("lmc1_MoveEnt", "lmc1_ScaleEnt", "lmc1_RotateEnt", "lmc1_DeleteEnt", "lmc1_ChangeEntName",
                "lmc1_SetEntAllChildPen")
OPTIONAL |= set(EDITOR_CALLS)  # only for the template editor in the portal
OPTIONAL |= {"lmc1_GetAllCurveFromLib", "lmc1_DestroyAllCurve"}  # only for the preview's lines
# Lens field size: a double at offset 0x298 of the board object, whose pointer the laser's own DLL
# (this SHA-256) keeps at RVA 0x71A0C (same as FIELD_SIZE_* in laserportal/agent/drivers/ezcad.py).
FIELD_SIZE_DLL_SHA256 = "5b00ac61b2ea44f7db7e55b791b3e6450a9e1c9c29ea07ab2e908a91933e7bc3"
FIELD_SIZE_DEV_PTR_RVA = 0x71A0C
FIELD_SIZE_OFFSET = 0x298
# The settings lmc1_GetPenParam writes, in order (same as PEN_FIELDS in laserportal/agent/drivers/base.py).
PEN_FIELDS = (
    ("loops", "int"), ("speed", "double"), ("power", "double"), ("current", "double"), ("freq", "int"),
    ("q_pulse", "double"), ("start_tc", "int"), ("laser_off_tc", "int"), ("end_tc", "int"), ("poly_tc", "int"),
    ("jump_speed", "double"), ("jump_pos_tc", "int"), ("jump_dist_tc", "int"), ("end_comp", "double"),
    ("acc_dist", "double"), ("point_time", "double"), ("pulse_point", "BOOL"), ("pulse_num", "int"),
    ("fly_speed", "double"),
)
# Where (x, y) sits on an object for nAlign 0..8 (2018 manual p. 30): fraction of width, height.
ALIGN_POINTS = {0: (0.0, 0.0), 1: (0.5, 0.0), 2: (1.0, 0.0), 3: (1.0, 0.5), 4: (1.0, 1.0),
                5: (0.5, 1.0), 6: (0.0, 1.0), 7: (0.0, 0.5), 8: (0.5, 0.5)}

# ============================================================================ header check

_STRINGS = {
    "TCHAR*": "tchar", "LPTSTR": "tchar", "LPCTSTR": "tchar", "PTSTR": "tchar",
    "WCHAR*": "wide", "wchar_t*": "wide", "LPWSTR": "wide", "LPCWSTR": "wide", "PWSTR": "wide",
    "char*": "ansi", "LPSTR": "ansi", "LPCSTR": "ansi", "PSTR": "ansi",
}
# Types that are passed the same way on 32-bit Windows.
_SAME = [
    {"int", "BOOL", "LONG", "long", "INT", "int32_t"},
    {"WORD*", "unsigned short*", "USHORT*", "PWORD", "LPWORD", "uint16_t*"},
    {"DWORD*", "unsigned long*", "ULONG*", "PDWORD", "LPDWORD", "uint32_t*", "unsigned int*", "UINT*"},
    {"int*", "BOOL*", "LONG*", "long*", "INT*", "int32_t*", "COLORREF*"},
    {"HWND", "HANDLE", "void*", "LPVOID", "PVOID"},
    {"HBITMAP", "HANDLE", "void*", "LPVOID"},
]
_CONVENTIONS = ("WINAPI", "__stdcall", "_stdcall", "CALLBACK", "APIENTRY", "PASCAL", "__cdecl", "_cdecl", "CDECL")


def _norm_type(decl: str) -> str:
    """'const TCHAR *strFileName' -> 'TCHAR*'; 'WORD& data' -> 'WORD*'; 'TCHAR sz[256]' -> 'TCHAR*'."""
    d = decl.strip()
    if d in ("", "void"):
        return ""
    is_array = "[" in d
    d = re.sub(r"\[[^\]]*\]", "", d)
    d = re.sub(r"\b(const|struct|IN|OUT|OPTIONAL|__in|__out)\b", " ", d)
    d = d.replace("&", "*")
    stars = d.count("*") + (1 if is_array else 0)
    words = d.replace("*", " ").split()
    if len(words) >= 2 and words[-1] not in ("int", "short", "long", "char"):
        words = words[:-1]  # drop the parameter name
    return " ".join(words) + "*" * stars


def _string_kind(t: str):
    return _STRINGS.get(t)


def _same(a: str, b: str) -> bool:
    if a == b:
        return True
    if _string_kind(a) and _string_kind(b):
        return True  # string width is reported separately
    return any(a in s and b in s for s in _SAME)


def parse_header(text: str):
    """Find lmc1_* declarations, direct or as function-pointer typedefs."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    text = re.sub(r"//[^\n]*", " ", text)
    text = re.sub(r"\s+", " ", text)
    conv_alt = "|".join(re.escape(c) for c in _CONVENTIONS)
    found = {}
    # typedef int (WINAPI *LMC1_INITIAL)(TCHAR* p, BOOL b, HWND h);
    for m in re.finditer(r"typedef\s+([\w\s\*]+?)\s*\(\s*((?:%s)\s+)?\*\s*(\w+)\s*\)\s*\(([^)]*)\)" % conv_alt, text):
        ret, conv, name, args = m.group(1), (m.group(2) or "").strip(), m.group(3), m.group(4)
        found[re.sub(r"[^a-z0-9]", "", name.lower())] = (name, _norm_type(ret), conv, args)
    # extern "C" int WINAPI lmc1_Initial(TCHAR* p, BOOL b, HWND h);
    for m in re.finditer(r"([\w\s\*]+?)\s+((?:%s)\s+)?(lmc1_\w+)\s*\(([^)]*)\)\s*;" % conv_alt, text):
        ret, conv, name, args = m.group(1), (m.group(2) or "").strip(), m.group(3), m.group(4)
        ret = re.sub(r"\b(extern|\"C\"|__declspec\s*\(\s*dll\w+\s*\)|DLLEXPORT|EXPORT|static|inline)\b", " ", ret)
        found[re.sub(r"[^a-z0-9]", "", name.lower())] = (name, _norm_type(ret), conv, args)
    out = {}
    for key, (name, ret, conv, args) in found.items():
        ret = ret or "void"  # _norm_type("void") is "" (as for an empty argument list)
        arg_types = [_norm_type(a) for a in args.split(",")] if args.strip() not in ("", "void") else []
        out[key] = {"name": name, "ret": ret, "conv": conv, "args": [a for a in arg_types if a]}
    return out


def check_header(path: str) -> int:
    with open(path, "rb") as f:
        raw = f.read()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("latin-1")
    decls = parse_header(text)
    problems = 0
    convs, strings = set(), set()
    print("Header: %s  (%d lmc1_ declarations found)\n" % (path, len(decls)))
    for fname, (ret, args) in C_SIGS.items():
        d = decls.get(re.sub(r"[^a-z0-9]", "", fname.lower()))
        if d is None:
            if fname == "lmc1_StopMark":
                print("WARNING   %s  -- not in this header: this SDK version cannot stop a mark from a second "
                      "thread. The 2018 SDK manual documents it (p. 6): ask SIC Marking for that SDK version; "
                      "spec section 5 needs Stop." % fname)
            elif fname == "lmc1_SetRotateMoveParam":
                print("WARNING   %s  -- not in this header: several plates cannot be marked in one run; "
                      "the portal marks them one at a time." % fname)
            elif fname in TEST_FILE_CALLS:
                print("WARNING   %s  -- not in this header: no test .ezd can be created; make one in "
                      "SIC Laser PC instead." % fname)
            elif fname in OPTIONAL:
                print("WARNING   %s  -- not in this header (older SDK); the agent then treats every named "
                      "object as a text object." % fname)
            else:
                print("MISSING   %s  -- not in the header; the project calls it" % fname)
                problems += 1
            continue
        convs.add(d["conv"] or "(none = cdecl)")
        for t in [d["ret"]] + d["args"]:
            if _string_kind(t):
                strings.add(_string_kind(t))
        issues = []
        if not _same(d["ret"], ret):
            issues.append("returns %s, expected %s" % (d["ret"], ret))
        if len(d["args"]) != len(args):
            issues.append("%d arguments %s, expected %d %s" % (len(d["args"]), d["args"], len(args), args))
        else:
            for i, (got, want) in enumerate(zip(d["args"], args)):
                if not _same(got, want):
                    issues.append("argument %d is %s, expected %s" % (i + 1, got, want))
        if issues:
            problems += 1
            print("MISMATCH  %s: %s" % (fname, "; ".join(issues)))
        else:
            print("ok        %s(%s) -> %s   [%s]" % (fname, ", ".join(d["args"]), d["ret"], d["conv"] or "no convention"))

    print()
    stdcall = {"WINAPI", "__stdcall", "_stdcall", "CALLBACK", "APIENTRY", "PASCAL"}
    if convs and all(c in stdcall for c in convs):
        print("Calling convention: stdcall -> run the smoke test with --convention stdcall, "
              "set calling_convention \"stdcall\" in agent.json.")
    elif convs and all(c.startswith("(none") or "cdecl" in c.lower() for c in convs):
        print("Calling convention: cdecl -> default settings are right.")
    else:
        print("Calling convention: unclear or mixed %s -> check the header by hand." % sorted(convs))
        problems += 1
    if strings == {"ansi"}:
        print("Strings: char* -> run with --ansi, set string_encoding \"ansi\" in agent.json.")
    elif strings == {"wide"}:
        print("Strings: wchar_t* -> default settings are right.")
    else:
        print("Strings: TCHAR -> the SDK manual says MarkEzd.dll's TCHAR is UNICODE: default settings are right. "
              "(If loading the .ezd file still fails with code 12, try --ansi.)")
    print("\n%s" % ("NO MISMATCH: go on to step B." if problems == 0 else
                    "%d PROBLEM(S): correct C_SIGS here AND in laserportal/agent/drivers/ezcad.py first." % problems))
    return problems


# ============================================================================ DLL calls

LOG = None


def log(msg: str) -> None:
    line = "%s  %s" % (time.strftime("%H:%M:%S"), msg)
    print(line)
    if LOG:
        LOG.write(line + "\n")
        LOG.flush()


def ask(question: str) -> bool:
    return input("\n>>> %s [y/n] " % question).strip().lower().startswith("y")


class Dll:
    """MarkEzd.dll with the signatures from C_SIGS, Unicode or ANSI, stdcall or cdecl."""

    def __init__(self, ezcad_dir: str, convention: str, ansi: bool):
        from ctypes import wintypes

        self.ansi = ansi
        path = os.path.join(ezcad_dir, "MarkEzd.dll")
        if not os.path.isfile(path):
            log("MarkEzd.dll NOT FOUND in %s -> request the EzCad2 SDK from SIC Marking (section 4, step 3)" % ezcad_dir)
            sys.exit(2)
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(ezcad_dir)
        os.chdir(ezcad_dir)
        self.dll = (ctypes.CDLL if convention == "cdecl" else ctypes.WinDLL)(path)
        string = ctypes.c_char_p if ansi else ctypes.c_wchar_p
        types = {"int": ctypes.c_int, "void": None, "double": ctypes.c_double,
                 "double*": ctypes.POINTER(ctypes.c_double),
                 "int*": ctypes.POINTER(ctypes.c_int), "BOOL*": ctypes.POINTER(wintypes.BOOL),
                 "BOOL": wintypes.BOOL, "HWND": ctypes.c_void_p, "void*": ctypes.c_void_p, "TCHAR*": string, "WORD*": ctypes.POINTER(ctypes.c_ushort),
                 "WORD": ctypes.c_ushort, "DWORD*": ctypes.POINTER(wintypes.DWORD)}
        self.path = path
        for name, (ret, args) in C_SIGS.items():
            try:
                fn = getattr(self.dll, name)
            except AttributeError:
                log("export %s MISSING from the DLL" % name)
                continue
            fn.argtypes = [types[a] for a in args]
            fn.restype = types[ret]

    def s(self, text):
        return text.encode("mbcs") if self.ansi else text

    def buf(self, n: int = 256):
        return ctypes.create_string_buffer(n) if self.ansi else ctypes.create_unicode_buffer(n)

    def text(self, buf) -> str:
        v = buf.value
        return v.decode("mbcs") if self.ansi else v

    def call(self, name: str, *args) -> int:
        t0 = time.perf_counter()
        code = getattr(self.dll, name)(*args)
        log("%s(%s) -> %s  [%.0f ms]" % (name, ", ".join(repr(a) for a in args), code, (time.perf_counter() - t0) * 1000))
        return code

    def read_port(self) -> int:
        data = ctypes.c_ushort(0)
        self.call("lmc1_ReadPort", ctypes.byref(data))
        return data.value


def read_pen(d: Dll, no: int):
    """(code, {setting: value}) from lmc1_GetPenParam, one cell of the right C type per setting."""
    from ctypes import wintypes

    kinds = {"int": ctypes.c_int, "double": ctypes.c_double, "BOOL": wintypes.BOOL}
    cells = [kinds[k]() for _, k in PEN_FIELDS]
    code = d.call("lmc1_GetPenParam", no, *[ctypes.byref(c) for c in cells])
    return code, {f: c.value for (f, _), c in zip(PEN_FIELDS, cells)}


def pen_state(d: Dll, no: int):
    from ctypes import wintypes

    if not hasattr(d.dll, "lmc1_GetPenDisableState"):
        return None
    flag = wintypes.BOOL()
    return bool(flag.value) if d.call("lmc1_GetPenDisableState", no, ctypes.byref(flag)) == 0 else None


def pen_test(d: Dll, args) -> None:
    """Read the pens the .ezd's objects use, write the same values back with lmc1_SetPenParam and read
    again: equal values mean the signatures are right and the portal may one day set pens. In memory
    only: the .ezd is loaded again at the end, nothing is saved, nothing is marked."""
    if d.call("lmc1_LoadEzdFile", d.s(os.path.abspath(args.ezd))) != 0:
        log("RESULT: loading the .ezd for the pen test failed")
        return
    pens = set()
    for i in range(max(d.dll.lmc1_GetEntityCount(), 0)):
        b = d.buf()
        if d.dll.lmc1_GetEntityName(i, b) == 0 and d.text(b) and hasattr(d.dll, "lmc1_GetPenNumberFromEnt"):
            n = d.dll.lmc1_GetPenNumberFromEnt(d.s(d.text(b)))
            if 0 <= n <= 255:
                pens.add(n)
    for no in sorted(pens) or [0]:
        name = d.buf(256)
        if hasattr(d.dll, "lmc1_GetPenName") and d.dll.lmc1_GetPenName(no, name) == 0:
            log("pen %d name %r" % (no, d.text(name)))
        disabled = pen_state(d, no)
        code, before = read_pen(d, no)
        log("pen %d (switched off: %s): %s" % (no, disabled, before))
        if code != 0:
            log("RESULT: lmc1_GetPenParam(%d) failed with %d" % (no, code))
            continue
        if disabled:
            log("pen %d is switched off: not written (lmc1_SetPenParam would switch it on)" % no)
            continue
        if not hasattr(d.dll, "lmc1_SetPenParam"):
            log("RESULT: this DLL has no lmc1_SetPenParam: the portal can only show pens")
            break
        code = d.call("lmc1_SetPenParam", no, *[before[f] for f, _ in PEN_FIELDS])
        _, after = read_pen(d, no)
        diff = {f: (before[f], after[f]) for f, _ in PEN_FIELDS if before[f] != after[f]}
        log("RESULT: pen %d written back (code %d): %s" % (no, code, "all %d settings the same -> the pen "
            "signatures are right" % len(PEN_FIELDS) if not diff else "CHANGED %s -> report it, the portal must "
            "not write pens" % diff))
        if pen_state(d, no) is not False:
            log("RESULT: pen %d is not reported as switched on after writing -> report it" % no)
    d.call("lmc1_LoadEzdFile", d.s(os.path.abspath(args.ezd)))  # drop the in-memory changes


def ent_size(d: Dll, name: str):
    if not hasattr(d.dll, "lmc1_GetEntSize"):
        return None
    v = [ctypes.c_double() for _ in range(5)]
    if d.call("lmc1_GetEntSize", d.s(name), *[ctypes.byref(x) for x in v]) != 0:
        return None
    return [round(x.value, 3) for x in v[:4]]


def edit_test(d: Dll, args, here: str) -> None:
    """What the portal does with a template on upload and on DXF import, on a copy (the .ezd given is not
    changed): name unnamed text objects, read sizes and pens, add a DXF, save, load the result again."""
    if d.call("lmc1_LoadEzdFile", d.s(os.path.abspath(args.ezd))) != 0:
        log("RESULT: loading the .ezd for the editing test failed")
        return
    count = d.dll.lmc1_GetEntityCount()
    names = []
    for i in range(max(count, 0)):
        b = d.buf()
        names.append(d.text(b) if d.dll.lmc1_GetEntityName(i, b) == 0 else "")
    log("%d objects: %s" % (count, names))
    given = []
    for i, name in enumerate(names):
        if name:
            continue
        probe = "SMOKE_T%d" % i
        if d.call("lmc1_SetEntityName", i, d.s(probe)) != 0:
            log("RESULT: lmc1_SetEntityName(%d) failed: the portal cannot name unnamed objects" % i)
            continue
        is_text = hasattr(d.dll, "lmc1_GetTextByName") and d.dll.lmc1_GetTextByName(d.s(probe), d.buf(16384)) == 0
        log("  unnamed object %d: %s, size %s" % (i, "TEXT" if is_text else "not text", ent_size(d, probe)))
        if is_text:
            given.append(probe)
            continue
        d.call("lmc1_SetEntityName", i, d.s(""))
        b = d.buf()
        d.dll.lmc1_GetEntityName(i, b)
        log("  name given back to \"\": now %r (%s)" % (d.text(b), "OK" if not d.text(b) else
                                                         "REPORT: the portal leaves such names behind"))
    for name in [n for n in names if n] + given:
        pen = d.dll.lmc1_GetPenNumberFromEnt(d.s(name)) if hasattr(d.dll, "lmc1_GetPenNumberFromEnt") else None
        log("  %s: box %s, pen %s" % (name, ent_size(d, name), pen))
    if args.dxf:
        if not hasattr(d.dll, "lmc1_AddFileToLib"):
            log("RESULT: this DLL has no lmc1_AddFileToLib: no DXF import in the portal")
        else:
            code = d.call("lmc1_AddFileToLib", d.s(os.path.abspath(args.dxf)), d.s("SMOKE_DXF"), args.dxf_x,
                          args.dxf_y, 0.0, args.dxf_align, args.dxf_scale, args.dxf_pen, False)
            box = ent_size(d, "SMOKE_DXF") if code == 0 else None
            if box:
                fx, fy = ALIGN_POINTS[args.dxf_align]
                px, py = box[0] + fx * (box[2] - box[0]), box[1] + fy * (box[3] - box[1])
                log("RESULT: DXF added, box %s, %.1f x %.1f mm; its align-%d point is at (%.2f, %.2f), asked for "
                    "(%.2f, %.2f): the same means the portal places DXFs right. Compare the size with the CAD "
                    "drawing (x scale %g) for the units." % (box, box[2] - box[0], box[3] - box[1], args.dxf_align,
                                                             px, py, args.dxf_x, args.dxf_y, args.dxf_scale))
            else:
                log("RESULT: adding the DXF failed (code %s)" % code)
    out = os.path.join(here, "smoke_test_edit.ezd")
    if d.call("lmc1_SaveEntLibToFile", d.s(out)) != 0:
        log("RESULT: saving %s failed" % out)
        return
    d.call("lmc1_LoadEzdFile", d.s(out))
    after = []
    for i in range(max(d.dll.lmc1_GetEntityCount(), 0)):
        b = d.buf()
        after.append(d.text(b) if d.dll.lmc1_GetEntityName(i, b) == 0 else "")
    log("RESULT: saved and loaded again: %s. Open %s in SIC Laser PC: the names %s and the DXF must be there, "
        "nothing else changed." % (after, out, given))
    editor_test(d, [n for n in after if n], out)
    if ask("Run one red-light pass of the edited file?"):
        d.call("lmc1_RedLightMark")


def editor_test(d: Dll, names, reload_path: str) -> None:
    """The portal's template editor, in memory only (nothing is saved): move, turn, scale, pen and
    rename one object and read its box and pen back. The file is loaded again afterwards."""
    missing = [f for f in EDITOR_CALLS if not hasattr(d.dll, f)]
    if missing:
        log("RESULT: no template editor in the portal for: %s (this DLL lacks them)" % ", ".join(missing))
        return
    if not names or not hasattr(d.dll, "lmc1_GetEntSize") or not ent_size(d, names[0]):
        log("RESULT: editor test skipped (no named object, or no lmc1_GetEntSize)")
        return
    name = names[0]
    b0 = ent_size(d, name)
    d.call("lmc1_MoveEnt", d.s(name), 1.0, 2.0)
    b1 = ent_size(d, name)
    ok_move = b0 and b1 and all(abs(b1[i] - b0[i] - (1.0 if i % 2 == 0 else 2.0)) < 0.01 for i in range(4))
    log("RESULT: lmc1_MoveEnt(%s, 1, 2): box %s -> %s: %s" % (name, b0, b1, "OK" if ok_move else "REPORT IT"))
    cx, cy = (b1[0] + b1[2]) / 2, (b1[1] + b1[3]) / 2
    d.call("lmc1_RotateEnt", d.s(name), cx, cy, 90.0)
    b2 = ent_size(d, name)
    w1, h1, w2, h2 = b1[2] - b1[0], b1[3] - b1[1], b2[2] - b2[0], b2[3] - b2[1]
    turned = abs(w2 - h1) < 0.05 and abs(h2 - w1) < 0.05
    log("RESULT: lmc1_RotateEnt(%s, 90): %.2f x %.2f mm -> %.2f x %.2f mm: %s" % (
        name, w1, h1, w2, h2, "OK, degrees" if turned else "NOT turned by 90 degrees: REPORT IT (unit?)"))
    d.call("lmc1_ScaleEnt", d.s(name), cx, cy, 2.0, 2.0)
    b3 = ent_size(d, name)
    log("RESULT: lmc1_ScaleEnt(%s, 2): %.2f x %.2f mm -> %.2f x %.2f mm (expected twice the size)" % (
        name, w2, h2, b3[2] - b3[0], b3[3] - b3[1]))
    d.call("lmc1_SetEntAllChildPen", d.s(name), 7)
    pen = d.dll.lmc1_GetPenNumberFromEnt(d.s(name)) if hasattr(d.dll, "lmc1_GetPenNumberFromEnt") else None
    log("RESULT: lmc1_SetEntAllChildPen(%s, 7): pen now %s (%s)" % (name, pen, "OK" if pen == 7 else "REPORT IT"))
    d.call("lmc1_ChangeEntName", d.s(name), d.s("SMOKE_RENAMED"))
    log("RESULT: lmc1_ChangeEntName: %s" % ("OK" if ent_size(d, "SMOKE_RENAMED") else "REPORT IT"))
    d.call("lmc1_LoadEzdFile", d.s(reload_path))  # drop the in-memory changes


def _out_int(d: Dll, name: str):
    if not hasattr(d.dll, name):
        return "not in this DLL"
    v = ctypes.c_int(0)
    code = d.call(name, ctypes.byref(v))
    return v.value if code == 0 else "error %d" % code


def field_size(d: Dll):
    """The lens field size the board was configured with, read as the agent reads it, or why not."""
    import hashlib

    with open(d.path, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    if sha != FIELD_SIZE_DLL_SHA256:
        return "not read: this is not the DLL build it was found in (SHA-256 %s)" % sha
    dev = ctypes.c_uint32.from_address(d.dll._handle + FIELD_SIZE_DEV_PTR_RVA).value
    if not dev:
        return "not read: no board object (not initialised?)"
    return ctypes.c_double.from_address(dev + FIELD_SIZE_OFFSET).value


def extras_test(d: Dll, args) -> None:
    """The calls added for the Station screen's extras: read-only first, then (each asked) red-light
    modes, one object, switching a pen off, and test burns on scrap."""
    from ctypes import wintypes

    log("board: laser ready %s, board type %s, card SN %s, demo (no licence) %s"
        % (_out_int(d, "lmc1_IsLaserReady"), _out_int(d, "lmc1_GetBoardType"), _out_int(d, "lmc1_GetCardSN"),
           d.call("lmc1_IsDemoState") if hasattr(d.dll, "lmc1_IsDemoState") else "not in this DLL"))
    field = field_size(d)
    log("RESULT: lens field size read from the board: %s -> compare with SIC Laser PC, Parameters > Field size. "
        "The same value means the portal may show it; otherwise report it." % (field,))
    if hasattr(d.dll, "lmc1_GetFontRecordCount"):
        n = ctypes.c_int(0)
        d.call("lmc1_GetFontRecordCount", ctypes.byref(n))
        fonts = []
        for i in range(max(0, min(n.value, 2000))):
            b, a = d.buf(), wintypes.DWORD(0)
            if d.dll.lmc1_GetFontRecord(i, b, ctypes.byref(a)) == 0:
                fonts.append("%s (0x%x)" % (d.text(b), a.value))
        log("%d fonts: %s" % (len(fonts), ", ".join(fonts)))
    if d.call("lmc1_LoadEzdFile", d.s(os.path.abspath(args.ezd))) != 0:
        log("RESULT: loading the .ezd for the extras test failed")
        return
    names = []
    for i in range(max(d.dll.lmc1_GetEntityCount(), 0)):
        b = d.buf()
        if d.dll.lmc1_GetEntityName(i, b) == 0 and d.text(b):
            names.append(d.text(b))
    for name in names:
        var = ctypes.c_int(-1)
        vcode = d.call("lmc1_IsVarText", d.s(name), ctypes.byref(var)) if hasattr(d.dll, "lmc1_IsVarText") else None
        bar = d.call("lmc1_EntityIsBarcode", d.s(name)) if hasattr(d.dll, "lmc1_EntityIsBarcode") else None
        font = None
        if hasattr(d.dll, "lmc1_GetTextEntParam2"):
            fb, nums, eq = d.buf(1024), [ctypes.c_double() for _ in range(6)], wintypes.BOOL()
            if d.call("lmc1_GetTextEntParam2", d.s(name), fb, *[ctypes.byref(x) for x in nums], ctypes.byref(eq)) == 0:
                font = [d.text(fb)] + [round(x.value, 3) for x in nums] + [bool(eq.value)]
        log("  %s: variable %s (code %s), barcode %s, font [name, height, width, angle, char space, line space, "
            "space width, equal width] %s" % (name, var.value, vcode, bar, font))
    log("RESULT: compare the line above with each object in SIC Laser PC: 'variable 1' must be exactly the serial/"
        "date objects, 'barcode 1' exactly the codes, the font and height as shown there. Otherwise report it.")
    pens = sorted({p for p in (d.dll.lmc1_GetPenNumberFromEnt(d.s(n)) for n in names
                               if hasattr(d.dll, "lmc1_GetPenNumberFromEnt")) if 0 <= p <= 255}) or [0]
    for no in pens:
        clr = ctypes.c_int(0)
        if hasattr(d.dll, "lmc1_GetPenColor") and d.call("lmc1_GetPenColor", no, ctypes.byref(clr)) == 0:
            v = clr.value & 0xFFFFFF
            log("  pen %d colour #%02x%02x%02x" % (no, v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF))
        if hasattr(d.dll, "lmc1_GetPenParam2"):
            kinds = ["int", "double", "double", "double", "int", "double", "int", "int", "int", "int", "double",
                     "int", "int", "double", "int", "BOOL", "double", "double"]
            mk = {"int": ctypes.c_int, "double": ctypes.c_double, "BOOL": wintypes.BOOL}
            cells = [mk[k]() for k in kinds]
            code = d.call("lmc1_GetPenParam2", no, *[ctypes.byref(c) for c in cells])
            _, p1 = read_pen(d, no)
            log("  pen %d GetPenParam2 (code %d): loops %s speed %s power %s freq %s point time %s | SPI wave %s, "
                "wobble %s, diameter %s, distance %s; GetPenParam gives loops %s speed %s power %s freq %s"
                % (no, code, *[cells[i].value for i in (0, 1, 2, 4, 13, 14, 15, 16, 17)],
                   p1["loops"], p1["speed"], p1["power"], p1["freq"]))
        if hasattr(d.dll, "lmc1_SetPenDisableState"):
            before = pen_state(d, no)
            d.call("lmc1_SetPenDisableState", no, True)
            off = pen_state(d, no)
            d.call("lmc1_SetPenDisableState", no, bool(before))
            log("RESULT: pen %d off/on round trip: was %s, after switching off %s, now %s again (expected %s, True, "
                "%s)" % (no, before, off, pen_state(d, no), before, before))
    log("RESULT: the GetPenParam2 numbers must match GetPenParam's and SIC Laser PC's pen window (wobble too).")
    obj = args.text_object if args.text_object in names else (names[0] if names else None)
    if hasattr(d.dll, "lmc1_RedLightMarkContour") and ask("Red light: one pass tracing the shapes (contour)?"):
        d.call("lmc1_RedLightMarkContour")
    if obj and hasattr(d.dll, "lmc1_RedLightMarkByEnt") and ask(
            "Red light of object %s only: box, then contour?" % obj):
        d.call("lmc1_RedLightMarkByEnt", d.s(obj), False)
        d.call("lmc1_RedLightMarkByEnt", d.s(obj), True)
    if obj and hasattr(d.dll, "lmc1_MarkEntity") and ask(
            "SCRAP PART, door shut: mark object %s ONLY (lmc1_MarkEntity)?" % obj):
        log("RESULT: lmc1_MarkEntity returned %d; check only %s was marked"
            % (d.call("lmc1_MarkEntity", d.s(obj)), obj))
    if hasattr(d.dll, "lmc1_MarkLine") and ask("SCRAP PART, door shut: test burn: a 10 mm line from (-5, 0) to "
                                               "(5, 0) with pen 0, then a 20 ms point at (0, 5)?"):
        d.call("lmc1_MarkLine", -5.0, 0.0, 5.0, 0.0, 0)
        if hasattr(d.dll, "lmc1_MarkPoint"):
            d.call("lmc1_MarkPoint", 0.0, 5.0, 20.0, 0)
        log("RESULT: measure the line (10.00 mm) and look for the point 5 mm above its middle.")
    if hasattr(d.dll, "lmc1_MarkCrossLines") and isinstance(field, float) and ask(
            "SCRAP SHEET over the field, door shut: crosses (2 mm arms) at the middle and at +-%.1f mm "
            "(a quarter of the field)?" % (field / 4)):
        q = field / 4
        pts = [(x, y) for y in (-q, 0.0, q) for x in (-q, 0.0, q)]
        arr = (ctypes.c_double * 18)(*[c for p in pts for c in p])
        log("NOTE: if a window 'FindParam Error' opens, SIC Laser PC's parameter library has no 'Default' "
            "entry: close it and report it")
        d.call("lmc1_MarkCrossLines", len(pts), arr, 2.0)
        log("RESULT: measure the crosses: %.2f mm apart means the field scale is right" % q)
    if hasattr(d.dll, "lmc1_MarkStdCheckLines") and ask(
            "SCRAP SHEET over the WHOLE field, door shut: the DLL's check pattern (lmc1_MarkStdCheckLines; it "
            "does nothing without the licence feature)?"):
        log("RESULT: check pattern returned %d; note whether anything was marked"
            % d.call("lmc1_MarkStdCheckLines"))
    d.call("lmc1_LoadEzdFile", d.s(os.path.abspath(args.ezd)))  # drop the in-memory changes


def board_owner_running() -> str:
    # tasklist prints in the console code page (cp850 on German Windows), not cp1252.
    out = (subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                          encoding="oem" if sys.platform == "win32" else None, errors="replace").stdout or "").lower()
    for name in ("sic laser pc", "ezcad"):
        if name in out:
            return name
    return ""


def smoke(args) -> None:
    global LOG
    here = os.environ.get("SMOKE_LOG_DIR") or os.path.dirname(os.path.abspath(__file__))
    LOG = open(os.path.join(here, "smoke_test_%s.log" % time.strftime("%Y%m%d-%H%M%S")), "w", encoding="utf-8")
    log("Python %s, %d-bit, %s" % (platform.python_version(), struct.calcsize("P") * 8, platform.platform()))
    log("user %s, session %s, convention=%s, ansi=%s" % (os.environ.get("USERNAME"),
                                                         os.environ.get("SESSIONNAME", "?"), args.convention, args.ansi))
    if struct.calcsize("P") != 4:
        log("STOP: this is 64-bit Python. MarkEzd.dll is 32-bit: run with 32-bit Python (py -3-32).")
        sys.exit(2)
    owner = board_owner_running()
    if owner:
        log("STOP: %s is running. Close it first: the board has one owner at a time." % owner)
        sys.exit(2)

    d = Dll(args.ezcad_dir, args.convention, args.ansi)
    has_stop = hasattr(d.dll, "lmc1_StopMark")
    if not has_stop:
        log("NOTE: this DLL exports no lmc1_StopMark (older SDK); the stop test is skipped")
    hwnd = ctypes.windll.user32.GetDesktopWindow() if args.owner_window == "desktop" else None

    try:
        code = d.call("lmc1_Initial", d.s(args.ezcad_dir), False, hwnd)
    except ValueError as e:  # older ctypes builds may report a stdcall/cdecl mismatch this way
        other = "stdcall" if args.convention == "cdecl" else "cdecl"
        log("STOP: %s -> wrong calling convention or argument list; rerun step A, try --convention %s" % (e, other))
        sys.exit(1)
    if code != 0:
        log("RESULT: initialisation failed with code %d. Try --owner-window none; check board and dongle." % code)
        sys.exit(1)
    try:
        log("inputs after init: %s" % format(d.read_port(), "016b"))
        if args.unattended:
            log("RESULT: unattended initialisation worked (no dialog blocked the call).")
            return
        if not args.ezd:
            if not all(hasattr(d.dll, f) for f in TEST_FILE_CALLS):
                log("no --ezd given and this DLL cannot create one: stopping after initialisation.")
                return
            if not ask("No .ezd given. Create a test file with one text object SMOKE and go on? "
                       "(font, height and pen 0 as set in SIC Laser PC)"):
                log("no --ezd given: stopping after initialisation.")
                return
            args.ezd = os.path.join(here, "smoke_test.ezd")
            for name, fargs in (("lmc1_ClearEntLib", ()),
                                ("lmc1_AddTextToLib", (d.s(args.text), d.s("SMOKE"), 0.0, 0.0, 0.0, 8, 0.0, 0, False)),
                                ("lmc1_SaveEntLibToFile", (d.s(args.ezd),))):
                if d.call(name, *fargs) != 0:
                    log("RESULT: creating the test file failed in %s; make one in SIC Laser PC instead." % name)
                    return
            log("test file written: %s (text object SMOKE, centred on the field origin)" % args.ezd)
            args.text_object = args.text_object or "SMOKE"

        # Load a job
        code = d.call("lmc1_LoadEzdFile", d.s(os.path.abspath(args.ezd)))
        if code != 0:
            log("RESULT: loading the .ezd failed%s." % (" -- code 12 often means the wrong string type: try --ansi"
                                                       if code == 12 and not args.ansi else ""))
            return
        count = d.dll.lmc1_GetEntityCount()
        names = []
        for i in range(max(count, 0)):
            b = d.buf()
            if d.dll.lmc1_GetEntityName(i, b) == 0 and d.text(b):
                names.append(d.text(b))
        log("%d objects, named: %s" % (count, names))
        for n in names if hasattr(d.dll, "lmc1_GetTextByName") else []:
            b = d.buf()
            if d.dll.lmc1_GetTextByName(d.s(n), b) == 0:
                log("  text object %r = %r" % (n, d.text(b)))

        # Change one named text object
        if args.text_object:
            d.call("lmc1_ChangeTextByName", d.s(args.text_object), d.s(args.text))

        # Red light, then one real mark on a scrap part
        if ask("Run one red-light pass?"):
            d.call("lmc1_RedLightMark")
        if ask("SCRAP PART in place and door shut? Fire ONE real mark?"):
            code = d.call("lmc1_Mark", False)
            log("mark returned %d; check the part shows %r" % (code, args.text))

        # Stop from a second thread: does it work, and how fast?
        if has_stop and ask("Start a mark and stop it from a second thread after 1 s (scrap part, door shut)?"):
            result = {}

            def worker():
                result["code"] = d.dll.lmc1_Mark(False)
                result["end"] = time.perf_counter()

            th = threading.Thread(target=worker)
            th.start()
            time.sleep(1.0)
            t_stop = time.perf_counter()
            d.call("lmc1_StopMark")
            th.join(timeout=30)
            if th.is_alive():
                log("RESULT: lmc1_Mark did NOT return within 30 s after lmc1_StopMark -> stop from a second thread fails")
            else:
                log("RESULT: lmc1_Mark returned %s, %.0f ms after lmc1_StopMark (limit 500 ms; also watch the laser)"
                    % (result["code"], (result["end"] - t_stop) * 1000))

        # Several plates in one run: is lmc1_SetRotateMoveParam an absolute offset?
        if hasattr(d.dll, "lmc1_SetRotateMoveParam") and ask(
                "Layout test: mark the job twice on a scrap sheet, moved %.0f mm then %.0f mm right?"
                % (args.pitch, 2 * args.pitch)):
            for k in (1, 2):
                d.dll.lmc1_SetRotateMoveParam(float(k * args.pitch), 0.0, 0.0, 0.0, 0.0)
                log("lmc1_SetRotateMoveParam(%.1f, 0, 0, 0, 0)" % (k * args.pitch))
                d.call("lmc1_Mark", False)
            d.dll.lmc1_SetRotateMoveParam(0.0, 0.0, 0.0, 0.0, 0.0)
            log("RESULT: measure the marks: %.0f mm and %.0f mm right of the original position means the offset "
                "is absolute (as the agent expects); %.0f mm and %.0f mm means it adds up -> report it"
                % (args.pitch, 2 * args.pitch, args.pitch, 3 * args.pitch))

        # Pens: read them, write the same values back, read again (in memory, no marking).
        if hasattr(d.dll, "lmc1_GetPenParam") and ask(
                "Pen test: read the pens of the .ezd, write the same values back and compare (nothing is saved)?"):
            pen_test(d, args)

        # Template editing, as the portal does on upload and DXF import (on a copy, no marking).
        if any(hasattr(d.dll, f) for f in EDIT_CALLS) and ask(
                "Template editing test: name unnamed objects, read sizes and pens%s, save as a new file?"
                % (", add %s" % args.dxf if args.dxf else "")):
            edit_test(d, args, here)

        # Extras: board status, field size, serial/barcode/font of each object, pen colour and wobble
        # (read-only), then each asked: red-light modes, one object, pen off, test burns.
        if any(hasattr(d.dll, f) for f in EXTRA_CALLS) and ask(
                "Extras test: board status, field size, object and pen details (read-only; marking is asked "
                "separately)?"):
            extras_test(d, args)

        # Which input is the door?
        if ask("Read inputs now with the door CLOSED?"):
            closed = d.read_port()
            if ask("Now OPEN the door (laser idle) and read again?"):
                opened = d.read_port()
                bits = [b for b in range(16) if (closed ^ opened) >> b & 1]
                log("closed %s, open %s, changed bit(s): %s" % (format(closed, "016b"), format(opened, "016b"), bits))
                if len(bits) == 1:
                    log("RESULT: door input bit %d, open level %d -> agent settings door_input_bit / door_open_level"
                        % (bits[0], opened >> bits[0] & 1))
                else:
                    log("RESULT: no single door bit found; the door check in section 8 stays off")
    finally:
        d.call("lmc1_Close")
        log("DLL closed. Now open SIC Laser PC and confirm it still works (section 4, step 5).")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check-header", metavar="MarkEzd.h", help="step A: compare the SDK header with this project")
    ap.add_argument("--ezcad-dir", help="SIC Laser PC installation folder (holds MarkEzd.dll)")
    ap.add_argument("--ezd", help="an existing .ezd job for a scrap part")
    ap.add_argument("--text-object", help="name of a text object in that file")
    ap.add_argument("--text", default="SMOKE-01", help="text to put into it")
    ap.add_argument("--owner-window", choices=("desktop", "none"), default="desktop")
    ap.add_argument("--convention", choices=("cdecl", "stdcall"), default="cdecl",
                    help="calling convention of the DLL (step A says; the public header copy has cdecl)")
    ap.add_argument("--ansi", action="store_true", help="the DLL takes char* strings, not wchar_t* (step A says)")
    ap.add_argument("--unattended", action="store_true", help="initialise, read inputs, close; no marking")
    ap.add_argument("--pitch", type=float, default=30.0, help="offset in mm for the layout test (default 30)")
    ap.add_argument("--dxf", help="a small DXF drawing for the template editing test (lmc1_AddFileToLib)")
    ap.add_argument("--dxf-x", type=float, default=0.0, help="where its align point goes, mm (default 0)")
    ap.add_argument("--dxf-y", type=float, default=0.0)
    ap.add_argument("--dxf-align", type=int, choices=range(9), default=8, help="0..8, 8 = centre (default)")
    ap.add_argument("--dxf-scale", type=float, default=1.0)
    ap.add_argument("--dxf-pen", type=int, default=0)
    args = ap.parse_args()
    if args.check_header:
        sys.exit(1 if check_header(args.check_header) else 0)
    if not args.ezcad_dir:
        ap.error("--ezcad-dir is required (or use --check-header)")
    if sys.platform != "win32":
        sys.exit("run this on the laser PC (Windows)")
    smoke(args)


if __name__ == "__main__":
    main()
