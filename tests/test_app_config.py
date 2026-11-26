import json

import pytest

from laserportal.app_config import AppConfig
from laserportal.launcher import main


def test_default_file_maps_to_both_processes(tmp_path):
    p = tmp_path / "laserportal.json"
    AppConfig.write_default(str(p))
    raw = json.loads(p.read_text(encoding="utf-8"))
    assert raw["laser"]["_field_mm"].startswith("UNCLEAR") and len(raw["security"]["api_key"]) > 20
    cfg = AppConfig.load(str(p))
    a, pc = cfg.agent(), cfg.portal()
    assert a.api_key == pc.agent_api_key and a.host == "127.0.0.1"
    assert a.template_dir == pc.template_dir == str(tmp_path / "data" / "templates")
    assert pc.agent_url == "http://127.0.0.1:8701" and pc.source == "local"
    assert a.calling_convention == "cdecl" and a.isolate_driver is True
    assert [k for k, _v, _w in cfg.unclear()][:3] == ["laser.ezcad_dir", "laser.door_input_bit",
                                                       "laser.start_input_bit"]


def test_values_set_on_site_are_no_longer_unclear(tmp_path):
    p = tmp_path / "laserportal.json"
    raw = AppConfig.write_default(str(p))
    raw["laser"].update({"door_input_bit": 3, "start_input_bit": 5, "field_width_mm": 110, "field_height_mm": 110,
                         "door_close_output_bit": 2})
    raw["backup"]["dir"] = r"\\srv\backup"
    p.write_text(json.dumps(raw), encoding="utf-8")
    cfg = AppConfig.load(str(p))
    left = [k for k, _v, _w in cfg.unclear()]
    assert left == ["laser.ezcad_dir", "laser.board_owner_processes"]
    a, pc = cfg.agent(), cfg.portal()
    assert (a.door_input_bit, a.start_input_bit) == (3, 5) and pc.field_width_mm == 110.0


def test_typos_are_refused(tmp_path):
    p = tmp_path / "laserportal.json"
    raw = AppConfig.write_default(str(p))
    raw["laser"]["door_bit"] = 3
    p.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="laser.door_bit"):
        AppConfig.load(str(p))


def test_sql_source(tmp_path):
    p = tmp_path / "laserportal.json"
    raw = AppConfig.write_default(str(p))
    raw["source"].update({"type": "sql", "sql_connection": "DSN=erp", "sql_queries": {"search": "s", "get": "g",
                                                                                    "order": "o"}})
    p.write_text(json.dumps(raw), encoding="utf-8")
    pc = AppConfig.load(str(p)).portal()
    assert pc.source == "sql:DSN=erp" and pc.source_driver == "pyodbc" and pc.source_queries["get"] == "g"


def test_launcher_init_and_check(tmp_path, capsys):
    cfgp = str(tmp_path / "lp.json")
    main(["init", "--config", cfgp, "--admin-user", "admin", "--admin-password", "admin-pass1"])
    raw = json.loads(open(cfgp, encoding="utf-8").read())
    raw["laser"]["driver"] = "mock"
    open(cfgp, "w", encoding="utf-8").write(json.dumps(raw))
    with pytest.raises(SystemExit) as e:
        main(["check", "--config", cfgp])
    out = capsys.readouterr().out
    assert e.value.code == 0 and "1 admin(s)" in out and "laser.door_input_bit" in out
