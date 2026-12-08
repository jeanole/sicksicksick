"""tools/sic_sniffer.py without Frida: the log lines and the summary of ports seen."""

import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("sic_sniffer", os.path.join(ROOT, "tools", "sic_sniffer.py"))
sn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sn)


def msg(kind, text, **kw):
    return {"type": "send", "payload": dict(kind=kind, text=text, t=1_700_000_000_000, tid=7, **kw)}


def test_summary_names_output_and_input_bits(tmp_path):
    path = str(tmp_path / "s.log")
    s = sn.Sniffer(path, echo=False)
    s.on_message(msg("port", "lmc1_ReadPort: in ...", port="in", value=0b1100), None)
    s.on_message(msg("port", "CLmcDev::WritePort: out ...", port="out", value=0b100), None)
    s.on_message(msg("port", "lmc1_ReadPort: in ...", port="in", value=0b11100), None)
    s.on_message(msg("port", "CLmcDev::WritePort: out ...", port="out", value=0), None)
    s.on_message({"type": "error", "description": "boom"}, None)
    s.summary({"lmc1_ReadPort": 2, "CLmcDev::WritePort": 2})
    s.close()
    text = open(path, encoding="utf-8").read()
    assert "[    7] lmc1_ReadPort: in" in text
    assert "AGENT ERROR: boom" in text
    assert "outputs: bits ever 1: 2; bits that changed: 2" in text
    assert "inputs: bits ever 1: 2, 3, 4; bits that changed: 4" in text
    assert "calls      2  lmc1_ReadPort" in text


def test_agent_watches_the_laser_dlls():
    assert "Lmc1.dll" in sn.MODULES and "MarkEzd.dll" in sn.MODULES
    for name in ("CLmcDev::WritePort", "CLmcDev::ReadPort", "lmc1_WritePort", "lmc1_ReadPort", "lmc1_Mark"):
        assert name.split("::")[-1] in sn.AGENT_JS or __import__("re").search(sn.PATTERN, name)


def test_spawn_finds_sic_laser_pc_from_the_settings(tmp_path):
    sic = tmp_path / "SIC Laser PC"
    sic.mkdir()
    (sic / "SIC Laser PC.exe").write_bytes(b"")
    settings = tmp_path / "sickshitserver.json"
    settings.write_text('{"laser": {"ezcad_dir": %s}}' % __import__("json").dumps(str(sic)), encoding="utf-8")
    assert sn.settings_ezcad_dir(str(settings)) == str(sic)
    found = sn.find_program(sn.PROGRAM_NAMES, [sn.settings_ezcad_dir(str(settings))] + sn.COMMON_DIRS)
    assert found == str(sic / "SIC Laser PC.exe")


def test_spawn_without_settings_or_program(tmp_path):
    assert sn.settings_ezcad_dir(str(tmp_path / "missing.json")) == ""
    (tmp_path / "bad.json").write_text("{not json", encoding="utf-8")
    assert sn.settings_ezcad_dir(str(tmp_path / "bad.json")) == ""
    assert sn.find_program(sn.PROGRAM_NAMES, ["", str(tmp_path)]) == ""


def test_spawn_and_pid_exclude_each_other(capsys):
    import pytest

    with pytest.raises(SystemExit):
        sn.main(["--pid", "1", "--spawn"])
    assert "only one of them" in capsys.readouterr().err


def test_spawn_dirs_match_the_portals_search():
    from laserportal.app_config import COMMON_EZCAD_DIRS

    assert sn.COMMON_DIRS == COMMON_EZCAD_DIRS


def test_finds_a_32_bit_process_by_its_loaded_dll():
    import ctypes
    import sys

    import pytest

    if sys.platform != "win32":
        pytest.skip("Windows only")
    me = os.getpid()
    # This test runs in 32-bit Python like the sniffer: it sees its own DLLs (not only 64-bit ones).
    assert sn.processes_with_modules(["kernel32.dll"]).get(me, "").lower().startswith("python")
    if ctypes.sizeof(ctypes.c_void_p) == 4:
        assert me in sn.processes_with_modules(["python%d%d.dll" % sys.version_info[:2]])
    assert me not in sn.processes_with_modules(["no-such-module.dll"])


def test_a_sic_laser_pc_run_as_administrator_is_found_by_its_name():
    # Its modules cannot be read (not in with_modules), but the process list has it by name: --spawn
    # must refuse rather than start a second SIC Laser PC that takes the board from the first.
    procs = {4: "System", 100: "explorer.exe", 200: "SIC Laser PC.exe", 300: "sic-sniffer.exe"}
    assert sn.match_candidates(procs, {}, sn.PROGRAM_NAMES, me=300) == [(200, "SIC Laser PC.exe")]
    assert sn.match_candidates(procs, {}, ["sic laser pc.exe"], me=300) == [(200, "SIC Laser PC.exe")]


def test_candidates_by_dll_and_by_name_together_without_the_sniffer():
    procs = {200: "SIC Laser PC.exe", 300: "sic-sniffer.exe", 400: "python.exe"}
    with_modules = {200: "SIC Laser PC.exe", 300: "sic-sniffer.exe", 400: "python.exe"}
    assert sn.match_candidates(procs, with_modules, sn.PROGRAM_NAMES, me=300) == [
        (200, "SIC Laser PC.exe"), (400, "python.exe")]
    assert sn.match_candidates({1: "notepad.exe"}, {}, sn.PROGRAM_NAMES, me=300) == []


def test_spawn_refuses_while_sic_laser_pc_runs(monkeypatch, tmp_path, capsys):
    import sys
    import types

    import pytest

    monkeypatch.setitem(sys.modules, "frida", types.SimpleNamespace(
        __version__="0", spawn=lambda *a, **k: pytest.fail("a second SIC Laser PC was started")))
    monkeypatch.setattr(sn, "find_candidates", lambda names: [(200, "SIC Laser PC.exe")])
    exe = tmp_path / "SIC Laser PC.exe"
    exe.write_bytes(b"")
    log = tmp_path / "s.log"
    assert sn.main(["--no-pause", "--out", str(log), "--spawn", str(exe)]) == 2
    assert "Already running: SIC Laser PC.exe (pid 200)" in capsys.readouterr().out
    assert "Already running: SIC Laser PC.exe (pid 200)" in log.read_text(encoding="utf-8")


def test_com_traffic_hooks_wait_for_a_com_port():
    # WriteFile/ReadFile/CloseHandle run on every thread of the program: hooked only after a COM open.
    js = sn.AGENT_JS
    assert js.index("function watchComIo") < js.index("exp('kernel32.dll', 'WriteFile')")
    assert "watchComIo();" in js


def test_sniffer_version_is_the_portals():
    import laserportal

    assert sn.SNIFFER_VERSION == laserportal.__version__


def test_log_is_written_before_frida_is_even_loaded(monkeypatch, tmp_path):
    # The sniffer window vanished on site with SIC Laser PC: the log must say how far it got.
    import sys

    monkeypatch.setitem(sys.modules, "frida", None)  # "import frida" fails
    log = tmp_path / "s.log"
    assert sn.main(["--no-pause", "--out", str(log)]) == 2
    text = log.read_text(encoding="utf-8")
    assert "sic-sniffer %s" % sn.SNIFFER_VERSION in text and "Frida is not installed" in text


def test_hooks_none_changes_nothing_in_the_program():
    js = sn.AGENT_JS
    hello = js[js.index("  hello(path) {"):js.index("  hook(mods")]
    assert "Interceptor.attach" not in hello and "watchModule" not in hello and "watchFiles" not in hello
    assert "if (PORTS_ONLY && !DECODE[name]) return;" in js
