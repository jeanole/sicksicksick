"""Run a Windows command-line tool and read its output as text.

Tools such as netsh, tasklist and schtasks print in the console (OEM) code page, e.g. cp850 on
German Windows, not in the ANSI code page Python uses for text=True (cp1252). Decoding with the
wrong one crashes on letters like "ü" (byte 0x81 in cp850). Undecodable bytes become "?".
"""

import subprocess
import sys

ENCODING = "oem" if sys.platform == "win32" else None


def run(args, **kw) -> subprocess.CompletedProcess:
    kw.setdefault("capture_output", True)
    return subprocess.run(args, text=True, encoding=ENCODING, errors="replace", **kw)
