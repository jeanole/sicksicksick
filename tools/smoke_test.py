"""Milestone 1 smoke test for the SIC XLbox (spec section 4, step 5).

Standalone: needs only 32-bit Python on the laser PC, no other packages. Copy this one
file to the laser PC and run it with SIC Laser PC CLOSED and the door SHUT:

    py -3-32 smoke_test.py --ezcad-dir "C:\\Program Files (x86)\\SIC Laser PC" ^
        --ezd "D:\\jobs\\scrap_test.ezd" --text-object SERIAL --text "SMOKE-01"

Each step asks before it does anything to the machine. Everything is written to
smoke_test_<date>.log next to this script. Answer "n" to skip a step.

Unattended check (spec section 4, last step): run once as a scheduled task with no one
signed in, to see whether the DLL starts without a desktop:

    py -3-32 smoke_test.py --ezcad-dir ... --unattended

That only initialises the DLL, reads the inputs and closes it again; check the log after.

UNVERIFIED: the SDK function names and signatures are from memory of the EzCad2 SDK.
Compare them with MarkEzd.h shipped with the DLL before running; correct them in SIGS.
"""

from __future__ import annotations

import argparse
import ctypes
import os
import platform
import struct
import subprocess
import sys
import threading
import time

LOG = None

SIGS = {
    # name: (argtypes, restype)
    "lmc1_Initial": ([ctypes.c_wchar_p, ctypes.c_bool, ctypes.c_void_p], ctypes.c_int),
    "lmc1_Close": ([], ctypes.c_int),
    "lmc1_LoadEzdFile": ([ctypes.c_wchar_p], ctypes.c_int),
    "lmc1_ChangeTextByName": ([ctypes.c_wchar_p, ctypes.c_wchar_p], ctypes.c_int),
    "lmc1_GetEntityCount": ([], ctypes.c_int),
    "lmc1_GetEntityName": ([ctypes.c_int, ctypes.c_wchar_p], ctypes.c_int),
    "lmc1_RedLightMark": ([], ctypes.c_int),
    "lmc1_Mark": ([ctypes.c_bool], ctypes.c_int),
    "lmc1_StopMark": ([], ctypes.c_int),
    "lmc1_ReadPort": ([ctypes.POINTER(ctypes.c_ushort)], ctypes.c_int),
}


def log(msg: str) -> None:
    line = "%s  %s" % (time.strftime("%H:%M:%S"), msg)
    print(line)
    if LOG:
        LOG.write(line + "\n")
        LOG.flush()


def ask(question: str, unattended: bool) -> bool:
    if unattended:
        return True
    return input("\n>>> %s [y/n] " % question).strip().lower().startswith("y")


def load_dll(ezcad_dir: str):
    path = os.path.join(ezcad_dir, "MarkEzd.dll")
    if not os.path.isfile(path):
        log("MarkEzd.dll NOT FOUND in %s -> request the EzCad2 SDK from SIC Marking (section 4, step 3)" % ezcad_dir)
        sys.exit(2)
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(ezcad_dir)
    os.chdir(ezcad_dir)
    dll = ctypes.WinDLL(path)
    for name, (args, res) in SIGS.items():
        try:
            fn = getattr(dll, name)
        except AttributeError:
            log("export %s MISSING from the DLL" % name)
            continue
        fn.argtypes, fn.restype = args, res
    return dll


def call(dll, name: str, *args) -> int:
    t0 = time.perf_counter()
    code = getattr(dll, name)(*args)
    log("%s(%s) -> %s  [%.0f ms]" % (name, ", ".join(repr(a) for a in args), code, (time.perf_counter() - t0) * 1000))
    return code


def read_port(dll) -> int:
    data = ctypes.c_ushort(0)
    call(dll, "lmc1_ReadPort", ctypes.byref(data))
    return data.value


def board_owner_running() -> str:
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout.lower()
    for name in ("sic laser pc", "ezcad"):
        if name in out:
            return name
    return ""


def main() -> None:
    global LOG
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ezcad-dir", required=True, help="SIC Laser PC installation folder (holds MarkEzd.dll)")
    ap.add_argument("--ezd", help="an existing .ezd job for a scrap part")
    ap.add_argument("--text-object", help="name of a text object in that file")
    ap.add_argument("--text", default="SMOKE-01", help="text to put into it")
    ap.add_argument("--owner-window", choices=("desktop", "none"), default="desktop")
    ap.add_argument("--unattended", action="store_true", help="initialise, read inputs, close; no marking")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    LOG = open(os.path.join(here, "smoke_test_%s.log" % time.strftime("%Y%m%d-%H%M%S")), "w", encoding="utf-8")

    log("Python %s, %d-bit, %s" % (platform.python_version(), struct.calcsize("P") * 8, platform.platform()))
    log("user %s, session %s" % (os.environ.get("USERNAME"), os.environ.get("SESSIONNAME", "?")))
    if struct.calcsize("P") != 4:
        log("STOP: this is 64-bit Python. MarkEzd.dll is 32-bit: run with 32-bit Python (py -3-32).")
        sys.exit(2)
    owner = board_owner_running()
    if owner:
        log("STOP: %s is running. Close it first: the board has one owner at a time." % owner)
        sys.exit(2)

    dll = load_dll(args.ezcad_dir)
    hwnd = ctypes.windll.user32.GetDesktopWindow() if args.owner_window == "desktop" else None

    # 1. Initialise
    code = call(dll, "lmc1_Initial", args.ezcad_dir, False, hwnd)
    if code != 0:
        log("RESULT: initialisation failed with code %d. Try --owner-window none; check the board and dongle." % code)
        sys.exit(1)
    try:
        log("inputs after init: %s" % format(read_port(dll), "016b"))
        if args.unattended:
            log("RESULT: unattended initialisation worked (no dialog blocked the call).")
            return

        if not args.ezd:
            log("no --ezd given: stopping after initialisation.")
            return

        # 2. Load a job
        if call(dll, "lmc1_LoadEzdFile", os.path.abspath(args.ezd)) != 0:
            log("RESULT: loading the .ezd failed.")
            return
        count = dll.lmc1_GetEntityCount()
        names = []
        for i in range(max(count, 0)):
            buf = ctypes.create_unicode_buffer(256)
            if dll.lmc1_GetEntityName(i, buf) == 0 and buf.value:
                names.append(buf.value)
        log("%d objects, named: %s" % (count, names))

        # 3. Change one named text object
        if args.text_object:
            call(dll, "lmc1_ChangeTextByName", args.text_object, args.text)

        # 4. Red light, then one real mark on a scrap part
        if ask("Run one red-light pass?", False):
            call(dll, "lmc1_RedLightMark")
        if ask("SCRAP PART in place and door shut? Fire ONE real mark?", False):
            code = call(dll, "lmc1_Mark", False)
            log("mark returned %d; check the part shows %r" % (code, args.text))

        # 5. Stop from a second thread: does it work, and how fast?
        if ask("Start a mark and stop it from a second thread after 1 s (scrap part, door shut)?", False):
            result = {}

            def worker():
                t0 = time.perf_counter()
                result["code"] = dll.lmc1_Mark(False)
                result["end"] = time.perf_counter()
                result["start"] = t0

            th = threading.Thread(target=worker)
            th.start()
            time.sleep(1.0)
            t_stop = time.perf_counter()
            call(dll, "lmc1_StopMark")
            th.join(timeout=30)
            if th.is_alive():
                log("RESULT: lmc1_Mark did NOT return within 30 s after lmc1_StopMark -> stop from a second thread fails")
            else:
                log("RESULT: lmc1_Mark returned %s, %.0f ms after lmc1_StopMark (limit 500 ms; also watch the laser)"
                    % (result["code"], (result["end"] - t_stop) * 1000))

        # 6. Which input is the door?
        if ask("Read inputs now with the door CLOSED?", False):
            closed = read_port(dll)
            if ask("Now OPEN the door (laser idle) and read again?", False):
                opened = read_port(dll)
                diff = closed ^ opened
                bits = [b for b in range(16) if diff >> b & 1]
                log("closed %s, open %s, changed bit(s): %s" % (format(closed, "016b"), format(opened, "016b"), bits))
                if len(bits) == 1:
                    log("RESULT: door input bit %d, open level %d -> agent settings door_input_bit / door_open_level"
                        % (bits[0], opened >> bits[0] & 1))
                else:
                    log("RESULT: no single door bit found; the door check in section 8 stays off")
    finally:
        call(dll, "lmc1_Close")
        log("DLL closed. Now open SIC Laser PC and confirm it still works (section 4, step 5).")


if __name__ == "__main__":
    if sys.platform != "win32":
        sys.exit("run this on the laser PC (Windows)")
    main()
