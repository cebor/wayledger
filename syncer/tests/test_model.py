from pathlib import Path

import pytest

from wayledger import savedvars
from wayledger.model import UnsupportedSchemaError, item_name, normalize

FIXTURE = Path(__file__).parent / "fixtures" / "Wayledger.lua"


@pytest.fixture
def char():
    db = normalize(savedvars.load(FIXTURE))
    (c,) = db.characters
    return c


def test_envelope():
    db = normalize(savedvars.load(FIXTURE))
    assert db.schema_version == 2
    assert db.addon_version == "0.2.1"
    assert db.client["tocVersion"] == 16001
    assert db.warnings == []


def test_sections(char):
    s = char.snapshot
    assert char.display_name == "Testchar Example"
    assert s["identity"]["class"] == {"name": "Mage", "file": "MAGE", "id": 8}
    assert s["progress"]["xpMax"] == 8800
    assert s["progress"]["capturedAtIso"].startswith("2025-11-29T")
    assert s["location"]["x"] == 0.5246
    assert s["skills"] == {
        "available": False,
        "reason": "missing",
        "error": "C_SkillInfo.GetNumSkillLines",
        "capturedAt": 1764400008,
    }
    assert [p["slot"] for p in s["professions"]["list"]] == ["primary1", "firstAid"]


def test_items_get_names(char):
    items = char.snapshot["equipment"]["items"]
    assert [i["name"] for i in items] == ["Example Hood", "Example Staff"]
    assert "itemLevel" not in items[1]  # absent stays absent
    bag0, bag1 = char.snapshot["bags"]["bags"]
    assert bag0["items"][1]["name"] == "Example Tusk"
    assert bag1["items"] == []  # empty Lua table


def test_bad_fields_are_dropped_with_warnings(char):
    quests = char.snapshot["questLog"]["quests"]
    assert "level" not in quests[1]
    assert quests[1]["title"] == 'Another "Quoted" Quest'
    assert quests[1]["objectives"] == []
    assert "futureField" not in char.snapshot["progress"]
    w = "\n".join(char.warnings)
    assert "questLog.quests[2].level: expected an integer" in w
    assert "progress: unknown field 'futureField' dropped" in w
    assert "eventLog.entries[13]: entry without t/type dropped" in w


def test_events(char):
    assert len(char.events) == 12
    assert char.events[-1]["fromSnapshot"] == ["progress", "location"]
    assert char.completed_quests["ids"] == [2, 24, 25, 264]


def test_unsupported_and_broken_input():
    with pytest.raises(UnsupportedSchemaError):
        normalize({})
    with pytest.raises(UnsupportedSchemaError, match="schemaVersion 1"):
        normalize({"WayledgerDB": {"schemaVersion": 1}})
    db = normalize(
        {
            "WayledgerDB": {
                "schemaVersion": 2,
                "characters": {"Realm-Name": {}, "Player-1": 5, "Player-2": {"snapshot": 3}},
            }
        }
    )
    assert [c.guid for c in db.characters] == ["Player-2"]
    assert any("not a player GUID" in w for w in db.warnings)
    assert any("not a table" in w for w in db.warnings)
    assert db.characters[0].warnings[0] == "snapshot: not a table"


def test_schema_version_3_money_fields():
    db = normalize(
        {
            "WayledgerDB": {
                "schemaVersion": 3,
                "characters": {
                    "Player-1": {
                        "moneyLedger": {"earned": 10, "spent": 2},
                        "eventLog": {
                            "entries": [
                                {
                                    "t": 1,
                                    "type": "progress",
                                    "level": 5,
                                    "xp": 0,
                                    "moneyEarned": 10,
                                    "moneySpent": 2,
                                }
                            ]
                        },
                    }
                },
            }
        }
    )
    (c,) = db.characters
    assert c.events[0]["moneyEarned"] == 10 and c.events[0]["moneySpent"] == 2
    assert db.warnings == [] and c.warnings == []
    with pytest.raises(UnsupportedSchemaError, match="expected 2, 3 or 4"):
        normalize({"WayledgerDB": {"schemaVersion": 5}})


def _v4_entry(**money):
    db = normalize(
        {
            "WayledgerDB": {
                "schemaVersion": 4,
                "characters": {
                    "Player-1": {
                        "eventLog": {
                            "entries": [
                                {
                                    "t": 1,
                                    "type": "progress",
                                    "moneyEarned": 400,
                                    "moneySpent": 50,
                                    **money,
                                }
                            ]
                        },
                    }
                },
            }
        }
    )
    (c,) = db.characters
    return c.events[0], c.warnings


def test_schema_version_4_money_categories():
    entry, warnings = _v4_entry(moneyIn={"loot": 340, "vendor": 60}, moneyOut={"repair": 50})
    assert entry["moneyIn"] == {"loot": 340, "vendor": 60}
    assert entry["moneyOut"] == {"repair": 50}
    assert warnings == []
    entry, warnings = _v4_entry(moneyIn={"loot": "x"})
    assert entry["moneyIn"] == {}
    assert len(warnings) == 1


def test_item_name():
    assert item_name("|cnIQ2:|Hitem:7::::|h[Hood]|h|r") == "Hood"
    assert item_name("garbage") is None


def test_settings_global_is_ignored():
    saved = savedvars.parse(
        "WayledgerDB = { schemaVersion = 3, characters = {} }\n"
        "WayledgerSettings = { minimap = { angle = 225, hidden = false } }"
    )
    db = normalize(saved)
    assert db.warnings == []
    assert db.characters == []
