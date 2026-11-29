import json
from pathlib import Path

import pytest

from wayledger.cli import main
from wayledger.config import ConfigError, load_config
from wayledger.probe import build_report

FIXTURE = Path(__file__).parent / "fixtures" / "Wayledger.lua"


def test_inspect_text(capsys):
    assert main(["inspect", "--file", str(FIXTURE)]) == 0
    out = capsys.readouterr().out
    assert "schemaVersion 0, addon 0.0.3, client 1.16.0 (build 99999, toc 16001)" in out
    assert "Testchar Testnachname [Player-9999-00000001]" in out
    assert "C_* namespaces: 3" in out
    assert "2 functions (list with --json)" in out
    assert "APIs: 5 available, 2 not" in out
    assert "missing" in out and "GetNumTalentTabs" in out
    assert '["Krieger","WARRIOR",1]' in out
    assert "fired 3" in out


def test_inspect_json(capsys):
    assert main(["inspect", "--file", str(FIXTURE), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["schema_version"] == 0
    (char,) = data["characters"]
    assert char["key"] == "Player-9999-00000001"
    assert char["first_name"] == "Testchar"
    assert char["namespaces"] == ["C_ClassTalents", "C_Map", "C_QuestLog"]
    apis = {a["api"]: a for a in char["apis"]}
    assert apis["GetXPExhaustion"]["returned_nil"] is True
    assert apis["C_ClassTalents"]["members"] == ["GetActiveConfigID", "GetConfigIDsBySpecID"]
    assert apis["C_QuestLog.GetInfo"]["reason"] == "error"
    assert apis["C_QuestLog.GetAllCompletedQuestIDs"]["sample"][0]["count"] == 230


def test_inspect_missing_file(tmp_path, capsys):
    assert main(["inspect", "--file", str(tmp_path / "nope.lua")]) == 1
    assert "not found" in capsys.readouterr().err


def test_inspect_parse_error(tmp_path, capsys):
    bad = tmp_path / "Wayledger.lua"
    bad.write_text('WayledgerDB = os.execute("x")')
    assert main(["inspect", "--file", str(bad)]) == 1
    assert "cannot read" in capsys.readouterr().err


def test_report_tolerates_bad_shapes():
    report = build_report({"WayledgerDB": {"schemaVersion": 5, "probe": {"x": 1}}})
    assert report.characters == []
    assert any("schemaVersion" in w for w in report.warnings)
    assert any("not a table" in w for w in report.warnings)
    assert build_report({}).warnings == ["WayledgerDB missing or not a table"]


def test_config_path_and_placeholder(tmp_path):
    cfg = tmp_path / "wayledger.toml"
    cfg.write_text('[wow]\nroot = "/wow/_forever_"\naccount = "ACC"\n')
    config = load_config(cfg)
    assert config.savedvariables_path == Path(
        "/wow/_forever_/WTF/Account/ACC/SavedVariables/Wayledger.lua"
    )
    assert config.output_dir == tmp_path / "data"

    cfg.write_text('[wow]\nroot = "/wow"\naccount = "YOUR_ACCOUNT"\n')
    with pytest.raises(ConfigError, match="placeholder"):
        load_config(cfg)


def test_report_empty_members_table_is_empty_list():
    saved = {
        "WayledgerDB": {
            "schemaVersion": 0,
            "probe": {"Player-1": {"apis": {"C_X": {"available": True, "members": {}}}}},
        }
    }
    (char,) = build_report(saved).characters
    assert char.apis[0].members == []
