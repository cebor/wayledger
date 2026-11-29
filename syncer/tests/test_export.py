import json
from pathlib import Path

import pytest

from wayledger import savedvars
from wayledger.export import ExportError, check_output_dir, merge_events, sync
from wayledger.model import normalize

FIXTURE = Path(__file__).parent / "fixtures" / "Wayledger.lua"
NOW = 1764500000


def db():
    return normalize(savedvars.load(FIXTURE))


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_sync_writes_index_and_character(tmp_path):
    result = sync(db(), tmp_path, now=NOW)
    (c,) = result.characters
    assert c.directory == tmp_path / "characters" / "Testchar-Example_00000001"
    index = read(tmp_path / "index.json")
    entry = index["characters"]["Player-0000-00000001"]
    assert entry["directory"] == "Testchar-Example_00000001"
    assert entry["level"] == 12 and entry["class"] == "Mage"
    character = read(c.directory / "character.json")
    assert character["source"]["schemaVersion"] == 2
    assert character["completedQuests"]["count"] == 4
    assert character["stats"]["totals"]["sessions"] == 1
    events = read(c.directory / "events.json")
    assert len(events["entries"]) == 12
    assert events["entries"][0]["tIso"]
    assert events["xpMaxByLevel"] == {"12": 8800}
    assert events["mapNames"] == {"1411": "Durotar"}
    summary = (c.directory / "summary.md").read_text(encoding="utf-8")
    assert summary.startswith("# Testchar Example: Level 12 Orc Mage (Horde)")
    assert "- [ ] 3/8 Example Boar slain" in summary
    assert "skills: not available (missing" in summary
    assert "| Head | Example Hood | 14 | uncommon | 1001 |" in summary
    assert "Example Tusk x3 (questID 801)" in summary
    assert "EXAMPLEIMPORTSTRING" in summary
    assert not list(tmp_path.rglob(".*.tmp"))


def test_archive_keeps_entries_the_addon_dropped(tmp_path):
    sync(db(), tmp_path, now=NOW)
    later = db()
    char = later.characters[0]
    char.events = char.events[6:] + [{"t": 1764409999, "type": "death", "level": 12, "xp": 2200}]
    (c,) = sync(later, tmp_path, now=NOW + 1).characters
    assert c.new_events == 1
    entries = read(c.directory / "events.json")["entries"]
    assert len(entries) == 13
    assert entries[0]["type"] == "session_start" and entries[-1]["t"] == 1764409999


def test_directory_name_survives_rename(tmp_path):
    sync(db(), tmp_path, now=NOW)
    renamed = db()
    renamed.characters[0].snapshot["identity"]["lastName"] = "Renamed"
    (c,) = sync(renamed, tmp_path, now=NOW + 1).characters
    assert c.directory.name == "Testchar-Example_00000001"
    assert read(tmp_path / "index.json")["characters"]["Player-0000-00000001"]["name"] == (
        "Testchar Renamed"
    )


def test_merge_counts_duplicates():
    a = {"t": 1, "type": "progress", "level": 1, "xp": 5}
    merged, added = merge_events([dict(a)], [dict(a), dict(a)])
    assert added == 1 and len(merged) == 2
    merged, added = merge_events(merged, [dict(a), dict(a)])
    assert added == 0


def test_corrupt_archive_is_reported(tmp_path):
    (c,) = sync(db(), tmp_path, now=NOW).characters
    (c.directory / "events.json").write_text("{not json")
    with pytest.raises(ExportError, match="events.json"):
        sync(db(), tmp_path, now=NOW)


def test_output_inside_wow_is_refused(tmp_path):
    with pytest.raises(ExportError):
        check_output_dir(tmp_path / "wow" / "data", tmp_path / "wow")
    check_output_dir(tmp_path / "data", tmp_path / "wow")
