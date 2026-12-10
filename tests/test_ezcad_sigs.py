"""The smoke test and the agent must call the DLL the same way, and the header check must work.

The headers below are SYNTHETIC, written in the two usual styles of vendor SDK headers.
They are not copies of the real MarkEzd.h.
"""

import importlib.util
import os

from laserportal.agent.drivers import ezcad

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("smoke_test", os.path.join(ROOT, "tools", "smoke_test.py"))
smoke = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(smoke)

TYPEDEF_STDCALL = """
#pragma once
// function pointers, loaded with GetProcAddress
typedef int (WINAPI *LMC1_INITIAL)(TCHAR* strEzCadPath, BOOL bTestMode, HWND hOwenWnd);
typedef int (WINAPI *LMC1_CLOSE)();
typedef int (WINAPI *LMC1_LOADEZDFILE)(TCHAR* strFileName);
typedef int (WINAPI *LMC1_CHANGETEXTBYNAME)(TCHAR* strTextName, TCHAR* strTextNew);
typedef int (WINAPI *LMC1_GETTEXTBYNAME)(TCHAR* strTextName, TCHAR szText[256]);
typedef int (WINAPI *LMC1_GETENTITYCOUNT)();
typedef int (WINAPI *LMC1_GETENTITYNAME)(int nEntityIndex, TCHAR szEntName[256]);
typedef HBITMAP (WINAPI *LMC1_GETPREVBITMAP)(HWND hwnd, int nBMPWIDTH, int nBMPHEIGHT);
typedef int (WINAPI *LMC1_REDLIGHTMARK)();
typedef int (WINAPI *LMC1_MARK)(BOOL bFlyMark);
typedef int (WINAPI *LMC1_STOPMARK)();
typedef int (WINAPI *LMC1_READPORT)(WORD& data);
typedef void (WINAPI *LMC1_SETROTATEMOVEPARAM)(double dMoveX, double dMoveY, double dCenterX, double dCenterY, double dRotateAng);
typedef int (WINAPI *LMC1_GETENTSIZE)(TCHAR* pEntName, double& dMinx, double& dMiny, double& dMaxx, double& dMaxy, double& dZ);
"""

DIRECT_CDECL_ANSI = """
extern "C" {
/* plain exports */
int lmc1_Initial(const char *path, int testMode, HWND owner);
int lmc1_Close(void);
int lmc1_LoadEzdFile(const char *file);
int lmc1_ChangeTextByName(const char *name, const char *text);
int lmc1_GetTextByName(const char *name, char text[256]);
int lmc1_GetEntityCount(void);
int lmc1_GetEntityName(int index, char name[256]);
HBITMAP lmc1_GetPrevBitmap(HWND hwnd, int w, int h);
int lmc1_RedLightMark(void);
int lmc1_Mark(BOOL fly);
int lmc1_StopMark(void);
int lmc1_ReadPort(unsigned short *data);
void lmc1_SetRotateMoveParam(double dx, double dy, double cx, double cy, double ang);
int lmc1_GetEntSize(const char *name, double *a, double *b, double *c, double *d, double *z);
}
"""


def test_agent_and_smoke_test_use_the_same_signatures():
    assert ezcad.C_SIGS == smoke.C_SIGS


def test_header_typedef_stdcall_matches(tmp_path, capsys):
    h = tmp_path / "MarkEzd.h"
    h.write_text(TYPEDEF_STDCALL)
    assert smoke.check_header(str(h)) == 0
    out = capsys.readouterr().out
    assert "--convention stdcall" in out
    assert "TCHAR" in out and "NO MISMATCH" in out


def test_header_cdecl_ansi_is_detected(tmp_path, capsys):
    h = tmp_path / "MarkEzd.h"
    h.write_text(DIRECT_CDECL_ANSI)
    assert smoke.check_header(str(h)) == 0
    out = capsys.readouterr().out
    assert "cdecl -> default settings are right" in out and "--ansi" in out


def test_header_without_stopmark_warns_but_passes(tmp_path, capsys):
    # Like the public MarkEzdDll.h copy: typedefs without a calling convention, no lmc1_StopMark.
    old_style = (TYPEDEF_STDCALL.replace("WINAPI ", "").replace("typedef int (*LMC1_STOPMARK)();\n", "")
                 .split("typedef void (*LMC1_SETROTATEMOVEPARAM)")[0])
    h = tmp_path / "MarkEzdDll.h"
    h.write_text(old_style)
    assert smoke.check_header(str(h)) == 0
    out = capsys.readouterr().out
    assert "WARNING   lmc1_StopMark" in out and "cdecl -> default settings are right" in out
    assert "WARNING   lmc1_SetRotateMoveParam" in out


def test_header_mismatches_are_reported(tmp_path, capsys):
    bad = (TYPEDEF_STDCALL
           .replace("(BOOL bFlyMark)", "(BOOL bFlyMark, int nPen)")
           .replace("typedef int (WINAPI *LMC1_STOPMARK)();\n", "")
           .replace("typedef int (WINAPI *LMC1_GETENTITYCOUNT)()", "typedef double (WINAPI *LMC1_GETENTITYCOUNT)()"))
    h = tmp_path / "MarkEzd.h"
    h.write_text(bad)
    assert smoke.check_header(str(h)) == 2
    out = capsys.readouterr().out
    assert "MISMATCH  lmc1_Mark: 2 arguments" in out
    assert "WARNING   lmc1_StopMark" in out
    assert "lmc1_GetEntityCount: returns double" in out


def test_type_normalisation():
    n = smoke._norm_type
    assert n("const TCHAR *strFileName") == "TCHAR*"
    assert n("WORD& data") == "WORD*"
    assert n("TCHAR szEntName[256]") == "TCHAR*"
    assert n("int nEntityIndex") == "int"
    assert n("unsigned short *data") == "unsigned short*"
    assert n("void") == ""


def test_header_check_on_stand_in_dll_source(tmp_path, capsys):
    """The stand-in DLL (tests/fake_markezd/MarkEzd.c) declares what the project expects."""
    import re

    src = open(os.path.join(ROOT, "tests", "fake_markezd", "MarkEzd.c"), encoding="utf-8").read()
    protos = ["%s %s;" % (ret, sig) for ret, sig in re.findall(r"API\(([\w *]+?)\) (lmc1_\w+\([^)]*\))", src)]
    assert len(protos) == len(smoke.C_SIGS)
    h = tmp_path / "MarkEzd.h"
    h.write_text("\n".join(protos))
    assert smoke.check_header(str(h)) == 0
    out = capsys.readouterr().out
    assert "cdecl -> default settings are right" in out and "wchar_t* -> default settings are right" in out
