"""The real MarkEzd.dll kept in vendor/ezcad/ offers everything the agent calls.

Reads the PE file only (no Windows needed); see vendor/ezcad/README.md for what was checked by hand.
"""

import hashlib
import os
import struct

import pytest

from laserportal.agent.drivers import ezcad

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DLL = os.path.join(ROOT, "vendor", "ezcad", "MarkEzd.dll")
SHA256 = "5b00ac61b2ea44f7db7e55b791b3e6450a9e1c9c29ea07ab2e908a91933e7bc3"
# Other files of the EzCad folder this DLL loads at start; they must sit next to it on the laser PC.
NEEDS = {"lmc1.dll", "datamgr.dll", "mathlib.dll", "qdib.dll", "lmcmio.dll", "mfc42u.dll"}


class _PE:
    def __init__(self, data: bytes):
        self.d = data
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        assert data[pe:pe + 4] == b"PE\0\0"
        self.machine, nsect = struct.unpack_from("<HH", data, pe + 4)
        opt_size = struct.unpack_from("<H", data, pe + 20)[0]
        opt = pe + 24
        assert struct.unpack_from("<H", data, opt)[0] == 0x10B, "not a PE32 (32-bit) image"
        self.dirs = [struct.unpack_from("<II", data, opt + 96 + 8 * i) for i in range(16)]
        self.sects = []
        for i in range(nsect):
            s = opt + opt_size + 40 * i
            vsize, va, rsize, raw = struct.unpack_from("<IIII", data, s + 8)
            self.sects.append((va, max(vsize, rsize), raw))

    def off(self, rva: int) -> int:
        for va, size, raw in self.sects:
            if va <= rva < va + size:
                return rva - va + raw
        raise ValueError("rva %#x outside the sections" % rva)

    def cstr(self, rva: int) -> str:
        o = self.off(rva)
        return self.d[o:self.d.index(b"\0", o)].decode("ascii")

    def exports(self) -> set:
        o = self.off(self.dirs[0][0])
        n_names = struct.unpack_from("<I", self.d, o + 24)[0]
        names = struct.unpack_from("<I", self.d, o + 32)[0]
        return {self.cstr(struct.unpack_from("<I", self.d, self.off(names) + 4 * i)[0]) for i in range(n_names)}

    def export_rvas(self) -> dict:
        o = self.off(self.dirs[0][0])
        n_names = struct.unpack_from("<I", self.d, o + 24)[0]
        funcs, names, ords = (self.off(x) for x in struct.unpack_from("<III", self.d, o + 28))
        out = {}
        for i in range(n_names):
            ordinal = struct.unpack_from("<H", self.d, ords + 2 * i)[0]
            name = self.cstr(struct.unpack_from("<I", self.d, names + 4 * i)[0])
            out[name] = struct.unpack_from("<I", self.d, funcs + 4 * ordinal)[0]
        return out

    def arg_bytes_read(self, name: str) -> int:
        """Bytes of arguments a cdecl function with an EBP frame reads: the highest [ebp+disp8] it
        loads with mov r32 (8B /r), up to its epilogue (mov esp, ebp; pop ebp; ret). Each argument
        is read whole, a double as two dwords, so the highest slot ends the argument list."""
        o = self.off(self.export_rvas()[name])
        assert self.d[o:o + 3] == bytes([0x55, 0x8B, 0xEC]), "%s has no EBP frame" % name  # push ebp; mov ebp, esp
        body = self.d[o:self.d.index(bytes([0x8B, 0xE5, 0x5D, 0xC3]), o)]  # mov esp, ebp; pop ebp; ret
        top = 4
        for i in range(len(body) - 2):
            if body[i] == 0x8B and body[i + 1] & 0xC7 == 0x45 and body[i + 2] < 0x80:
                top = max(top, body[i + 2])
        return top + 4 - 8

    def imports(self) -> set:
        o, out = self.off(self.dirs[1][0]), set()
        while True:
            name = struct.unpack_from("<I", self.d, o + 12)[0]
            if not name:
                return out
            out.add(self.cstr(name).lower())
            o += 20


@pytest.fixture(scope="module")
def pe():
    if not os.path.isfile(DLL):
        pytest.skip("vendor/ezcad/MarkEzd.dll not present")
    with open(DLL, "rb") as f:
        data = f.read()
    assert hashlib.sha256(data).hexdigest() == SHA256, "vendor/ezcad/MarkEzd.dll changed: update its README"
    return _PE(data)


def test_32_bit(pe):
    assert pe.machine == 0x14C


def test_exports_every_function_the_agent_calls(pe):
    missing = set(ezcad.C_SIGS) - pe.exports()
    assert not missing, "not exported: %s" % sorted(missing)


@pytest.mark.parametrize("fname", ezcad.PEN_CALLS)
def test_pen_calls_take_the_arguments_the_agent_passes(pe, fname):
    """The manuals print these wrongly (docs/sdk-notes.md "Pen parameters"): the argument bytes in
    C_SIGS must be what the laser's own DLL reads, or the DLL writes past our cells or reads garbage."""
    size = {"double": 8}
    expected = sum(size.get(a, 4) for a in ezcad.C_SIGS[fname][1])
    assert pe.arg_bytes_read(fname) == expected


@pytest.mark.parametrize("fname", ["lmc1_GetPenParam2", "lmc1_GetTextEntParam2", "lmc1_MarkLine", "lmc1_MarkPoint",
                                   "lmc1_MarkCrossLines", "lmc1_RedLightMarkByEnt", "lmc1_IsVarText",
                                   "lmc1_GetFontRecord", "lmc1_RedLightMarkContour", "lmc1_MarkEntity",
                                   "lmc1_SetPenDisableState", "lmc1_GetPenColor"])
def test_extra_calls_take_the_arguments_the_agent_passes(pe, fname):
    """The extras not in the manual, or printed with references, as the laser's own DLL reads them
    (docs/sdk-notes.md "Station extras"). Only functions with a full EBP frame: for the others the
    byte scan would run on into the next function."""
    size = {"double": 8}
    expected = sum(size.get(a, 4) for a in ezcad.C_SIGS[fname][1])
    assert pe.arg_bytes_read(fname) == expected


def test_every_extra_call_is_exported(pe):
    assert set(ezcad.EXTRA_CALLS) <= pe.exports()


def test_field_size_is_read_only_from_this_build():
    # The offsets in FIELD_SIZE_* were read from exactly this file (vendor/ezcad/README.md).
    assert ezcad.FIELD_SIZE_DLL_SHA256 == SHA256


def test_has_stop(pe):
    assert "lmc1_StopMark" in pe.exports()


def test_unicode_build(pe):
    # MFC42u is the Unicode MFC: TCHAR is wchar_t, so string_encoding stays "unicode".
    assert "mfc42u.dll" in pe.imports() and "mfc42.dll" not in pe.imports()


def test_needs_the_rest_of_the_ezcad_folder(pe):
    assert NEEDS <= pe.imports()


def test_check_reads_stop_support_from_the_dll_itself(pe, tmp_path):
    from laserportal.app_config import AppConfig
    from laserportal.station_setup import checks, dll_exports

    assert dll_exports(DLL) == pe.exports()
    p = tmp_path / "sickshitserver.json"
    raw = AppConfig.write_default(str(p))
    raw["laser"]["ezcad_dir"] = os.path.dirname(DLL)
    raw["data_dir"] = str(tmp_path / "data")
    import json

    p.write_text(json.dumps(raw), encoding="utf-8")
    texts = [c["text"] for c in checks(AppConfig.load(str(p))) if c["group"] == "Laser"]
    assert "the DLL has every function the program needs" in texts
    assert "Stop: lmc1_StopMark is in the DLL" in texts
    assert not any("SDK" in x for x in texts)  # no header next to it: nothing to ask SIC Marking for
