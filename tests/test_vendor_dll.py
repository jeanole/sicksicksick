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
