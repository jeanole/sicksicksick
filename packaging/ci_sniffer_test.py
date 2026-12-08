"""Test the built sic-sniffer.exe on Windows: a 32-bit Python that loads the stand-in MarkEzd.dll and
writes outputs and reads inputs stands in for SIC Laser PC.

    py -3.8-32 packaging/ci_sniffer_test.py dist/SickShitServer build/fake/cdecl

Run it with a real python.exe, not a venv's Scripts\\python.exe: that one is a launcher whose child
process loads the DLL, so the sniffer would watch the wrong process.

1. Find the running stand-in by its loaded DLL (no --pid) and attach: outputs and inputs while it runs.
2. --spawn: the sniffer starts the stand-in itself and must also see the output it writes right after
   loading the DLL, which attaching later misses.
"""

import os
import re
import subprocess
import sys
import tempfile
import time

DIST, DLL_DIR = (os.path.abspath(a) for a in sys.argv[1:3])
EXE = os.path.join(DIST, "sic-sniffer", "sic-sniffer.exe")
DLL = os.path.join(DLL_DIR, "MarkEzd.dll")

# Writes output bit 4 once at start-up (like a "ready" signal), then toggles bit 2 while reading inputs.
FAKE_SIC = r'''
import ctypes, sys, time
dll = ctypes.CDLL(sys.argv[1])
dll.lmc1_WritePort(0x0010)
print("ready", flush=True)
v = ctypes.c_ushort(0)
for i in range(int(sys.argv[2])):
    dll.lmc1_ReadPort(ctypes.byref(v))
    if i % 40 == 20:
        dll.lmc1_WritePort(0x0004)
        dll.lmc1_GetOutPort(ctypes.byref(v))
    if i % 40 == 30:
        dll.lmc1_WritePort(0)
    time.sleep(0.05)
'''


def sniff(args, log):
    r = subprocess.run([EXE] + args, capture_output=True, text=True, timeout=180)
    print(r.stdout[-5000:], r.stderr[-3000:])
    return (open(log, encoding="utf-8").read() if os.path.exists(log) else ""), r.stdout


def need(text, wants, case):
    for want in wants:
        if want not in text:
            sys.exit("FAILED (%s): %r not in the sniffer log" % (case, want))


# A space in the folder name: SIC Laser PC lives in "C:\Program Files (x86)\SIC Laser PC".
with tempfile.TemporaryDirectory(prefix="sniff test ") as tmp:
    script = os.path.join(tmp, "fake sic.py")
    with open(script, "w") as f:
        f.write(FAKE_SIC)

    # 1. find the running program by its laser DLL and attach (a 32-bit sniffer must use the 64-bit
    #    tasklist on 64-bit Windows: the 32-bit one hangs on 'tasklist /m')
    proc = subprocess.Popen([sys.executable, script, DLL, "400"], stdout=subprocess.PIPE, text=True)
    assert proc.stdout.readline().strip() == "ready"
    log = os.path.join(tmp, "attach.log")
    t0 = time.time()
    text, out = sniff(["--seconds", "8", "--out", log, "--no-pause"], log)
    proc.kill()
    if "(pid %d)" % proc.pid not in out:
        sys.exit("FAILED (find): the stand-in (pid %d) was not found by its DLL" % proc.pid)
    if time.time() - t0 > 60:
        sys.exit("FAILED (find): finding the program took %.0f s" % (time.time() - t0))
    need(text, ("watching", "lmc1_ReadPort: in", "lmc1_WritePort: out 0000000000000100", "=== summary",
                "outputs: bits ever 1: 2"), "find + attach")

    # 1b. --hooks none: connects and looks, hooks nothing, and the program keeps running
    proc = subprocess.Popen([sys.executable, script, DLL, "200"], stdout=subprocess.PIPE, text=True)
    assert proc.stdout.readline().strip() == "ready"
    log = os.path.join(tmp, "none.log")
    text, _ = sniff(["--pid", str(proc.pid), "--hooks", "none", "--seconds", "3", "--out", log, "--no-pause"], log)
    need(text, ("step 1/4: connected", "step 2/4: in ", "nothing hooked", "=== summary"), "--hooks none")
    if "lmc1_ReadPort" in text:
        sys.exit("FAILED (--hooks none): a call was logged although nothing was to be hooked")
    if proc.poll() is not None:
        sys.exit("FAILED (--hooks none): the program ended while the sniffer was in it")
    proc.kill()

    # 2. start it from the sniffer: the start-up write must be there too
    log = os.path.join(tmp, "spawn.log")
    text, _ = sniff(["--seconds", "8", "--out", log, "--no-pause", "--spawn", sys.executable, script, DLL, "200"], log)
    m = re.search(r"started .* \(pid (\d+)\)", text)
    if m:
        try:
            os.kill(int(m.group(1)), 9)
        except OSError:
            pass  # already ended
    need(text, ("started ", "watching", "lmc1_WritePort: out 0000000000010000",
                "lmc1_WritePort: out 0000000000000100", "lmc1_ReadPort: in", "outputs: bits ever 1: 2, 4",
                "SIC Laser PC keeps running"), "--spawn")
print("SNIFFER CHECKS PASSED")
