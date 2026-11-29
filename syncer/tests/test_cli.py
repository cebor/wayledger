import json
from pathlib import Path

import pytest

from wayledger.cli import main
from wayledger.config import ConfigError, load_config

FIXTURE = Path(__file__).parent / "fixtures" / "Wayledger.lua"


def test_inspect_text(capsys):
    assert main(["inspect", "--file", str(FIXTURE)]) == 0
    out = capsys.readouterr().out
    assert "schemaVersion 2, addon 0.2.1, client 1.16.0 (build 99999)" in out
    assert "Testchar Example [Player-0000-00000001]" in out
    assert "Orc Mage, level 12, XP 2100/8800" in out
    assert "location: Razor Hill, Durotar" in out
    assert "not available: skills (missing)" in out
    assert "completed quests: 4" in out
    assert "event log: 12 entries" in out


def test_inspect_json(capsys):
    assert main(["inspect", "--file", str(FIXTURE), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["schema_version"] == 2
    (char,) = data["characters"]
    assert char["guid"] == "Player-0000-00000001"
    assert char["snapshot"]["equipment"]["items"][0]["name"] == "Example Hood"


def test_inspect_rejects_other_schema(tmp_path, capsys):
    old = tmp_path / "Wayledger.lua"
    old.write_text("WayledgerDB = { schemaVersion = 1 }")
    assert main(["inspect", "--file", str(old)]) == 1
    assert "schemaVersion 1 is not supported" in capsys.readouterr().err


def test_sync(tmp_path, capsys):
    config = tmp_path / "wayledger.toml"
    config.write_text(f'[wow]\nroot = "{tmp_path / "wow"}"\naccount = "ACC"\n')
    assert main(["sync", "--file", str(FIXTURE), "--config", str(config)]) == 0
    out = capsys.readouterr().out
    assert "Testchar Example: 12 new events, 12 in the archive" in out
    char_dir = tmp_path / "data" / "characters" / "Testchar-Example_00000001"
    assert (char_dir / "summary.md").is_file()
    assert main(["sync", "--file", str(FIXTURE), "--config", str(config)]) == 0
    assert "0 new events, 12 in the archive" in capsys.readouterr().out


def test_sync_refuses_output_inside_wow(tmp_path, capsys):
    config = tmp_path / "wayledger.toml"
    config.write_text(f'[wow]\nroot = "{tmp_path}"\naccount = "ACC"\n')
    assert main(["sync", "--file", str(FIXTURE), "--config", str(config)]) == 1
    assert "inside the WoW folder" in capsys.readouterr().err
    assert not (tmp_path / "data").exists()


def test_inspect_missing_file(tmp_path, capsys):
    assert main(["inspect", "--file", str(tmp_path / "nope.lua")]) == 1
    assert "not found" in capsys.readouterr().err


def test_inspect_parse_error(tmp_path, capsys):
    bad = tmp_path / "Wayledger.lua"
    bad.write_text('WayledgerDB = os.execute("x")')
    assert main(["inspect", "--file", str(bad)]) == 1
    assert "cannot read" in capsys.readouterr().err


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
