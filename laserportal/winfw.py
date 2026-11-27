"""Windows Firewall rules that let office PCs reach the portal (used by install / uninstall).

Adding rules needs admin rights: the netsh commands run in one elevated cmd.exe, so Windows asks
once (UAC). The rules only open the portal port (TCP) and, for the name sickshitserver.local,
mDNS (UDP 5353), only for private and domain networks, and only for this program when it runs
as the exe.
"""

import ctypes
import os
import subprocess
import sys
import tempfile
from typing import List, Optional

from . import oscmd

PORTAL_RULE = "SickShitServer portal"
MDNS_RULE = "SickShitServer name (mDNS)"


def rule_commands(port: int, mdns: bool, program: Optional[str]) -> List[str]:
    """netsh lines that (re)create the rules; any old ones of the same name go first."""
    prog = ' program="%s"' % program if program else ""
    rules = [(PORTAL_RULE, "TCP", port)] + ([(MDNS_RULE, "UDP", 5353)] if mdns else [])
    lines = []
    for name, proto, p in rules:
        lines.append('netsh advfirewall firewall delete rule name="%s" >nul' % name)
        lines.append('netsh advfirewall firewall add rule name="%s" dir=in action=allow%s protocol=%s '
                     'localport=%d profile=private,domain' % (name, prog, proto, p))
    return lines


def delete_commands() -> List[str]:
    return ['netsh advfirewall firewall delete rule name="%s" >nul' % n for n in (PORTAL_RULE, MDNS_RULE)]


def rule_exists(name: str) -> bool:
    """Reading rules needs no admin rights."""
    r = oscmd.run(["netsh", "advfirewall", "firewall", "show", "rule", "name=%s" % name])
    return r.returncode == 0


def run_elevated(lines: List[str], timeout_s: int = 120) -> bool:
    """Run the command lines in one admin cmd.exe (Windows asks the user). False if refused or failed."""
    fd, path = tempfile.mkstemp(suffix=".cmd", prefix="sickshitserver-fw-")
    # cmd.exe reads the batch file in the OEM code page: a path like C:\Users\Jürgen\... must be
    # written in it, or the rule is bound to a program that does not exist.
    with os.fdopen(fd, "wb") as f:
        f.write(("@echo off\r\n" + "\r\n".join(lines) + "\r\nexit /b %errorlevel%\r\n").encode("oem", "replace"))
    try:
        return _shell_execute_runas("cmd.exe", '/c "%s"' % path, timeout_s)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def _shell_execute_runas(exe: str, params: str, timeout_s: int) -> bool:
    from ctypes import wintypes as W

    class SHELLEXECUTEINFOW(ctypes.Structure):
        _fields_ = [("cbSize", W.DWORD), ("fMask", W.ULONG), ("hwnd", W.HWND), ("lpVerb", W.LPCWSTR),
                    ("lpFile", W.LPCWSTR), ("lpParameters", W.LPCWSTR), ("lpDirectory", W.LPCWSTR),
                    ("nShow", ctypes.c_int), ("hInstApp", W.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                    ("lpClass", W.LPCWSTR), ("hkeyClass", W.HANDLE), ("dwHotKey", W.DWORD),
                    ("hIconOrMonitor", W.HANDLE), ("hProcess", W.HANDLE)]

    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(SHELLEXECUTEINFOW)]
    shell32.ShellExecuteExW.restype = W.BOOL
    k32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
    k32.GetExitCodeProcess.argtypes = [W.HANDLE, ctypes.POINTER(W.DWORD)]
    k32.CloseHandle.argtypes = [W.HANDLE]
    info = SHELLEXECUTEINFOW(cbSize=ctypes.sizeof(SHELLEXECUTEINFOW), fMask=0x40 | 0x100,  # NOCLOSEPROCESS, NOASYNC
                             lpVerb="runas", lpFile=exe, lpParameters=params, nShow=0)
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        return False  # 1223: the user said No to the admin prompt
    try:
        k32.WaitForSingleObject(info.hProcess, timeout_s * 1000)
        code = W.DWORD()
        k32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        return code.value == 0
    finally:
        k32.CloseHandle(info.hProcess)


def program_path() -> Optional[str]:
    """The exe the rules are bound to; None when running from source (python.exe is too broad)."""
    return sys.executable if getattr(sys, "frozen", False) else None
