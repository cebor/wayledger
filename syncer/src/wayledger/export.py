"""Export to ``data/`` for agents (format: docs/data-output.md).

Writes only inside the output folder. The event history is an archive: entries from the SavedVariables
are merged into ``events.json`` on every sync, so entries the addon's ring buffer drops stay available.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from wayledger import stats as stats_mod
from wayledger.model import Character, Database, iso
from wayledger.summary import render_summary

DATA_FORMAT_VERSION = 1
INDEX_NAME = "index.json"
CHARACTERS_DIR = "characters"
DERIVED_EVENT_FIELDS = ("tIso",)


class ExportError(Exception):
    """Raised when the output folder is not safe to write to."""


@dataclass
class CharacterResult:
    guid: str
    name: str
    directory: Path
    new_events: int
    total_events: int
    warnings: list[str] = field(default_factory=list)


@dataclass
class SyncResult:
    output_dir: Path
    characters: list[CharacterResult]
    warnings: list[str]


def check_output_dir(output_dir: Path, wow_root: Path) -> None:
    """The WoW folder is read-only for the syncer; refuse to export into it."""
    out, wow = output_dir.resolve(), wow_root.resolve()
    if out == wow or wow in out.parents:
        raise ExportError(f"output folder {output_dir} is inside the WoW folder {wow_root}")


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _write_json(path: Path, data: Any) -> None:
    write_atomic(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise ExportError(f"cannot read {path}: {e}; fix or remove it") from e


def _slug(text: str) -> str:
    return "".join(ch for ch in text if ch.isalnum())


def directory_name(char: Character) -> str:
    """``First-Last_<last GUID part>``, e.g. ``Testchar-Example_00000001``."""
    name = "-".join(s for s in (_slug(char.first_name or ""), _slug(char.last_name or "")) if s)
    suffix = _slug(char.guid.rsplit("-", 1)[-1]) or _slug(char.guid)
    return f"{name}_{suffix}" if name else suffix


_DIR_RE = re.compile(r"^[^/\\:.][^/\\:]*$")


def _event_key(entry: dict[str, Any]) -> str:
    core = {k: v for k, v in entry.items() if k not in DERIVED_EVENT_FIELDS}
    return json.dumps(core, sort_keys=True, ensure_ascii=False)


def merge_events(
    archive: list[dict[str, Any]], current: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], int]:
    """Archive plus the entries of ``current`` it does not have yet. Returns (merged, number added).

    Identical entries can occur more than once (same second, same values), so entries are matched by
    count, not just by presence.
    """
    have = Counter(_event_key(e) for e in archive)
    seen: Counter[str] = Counter()
    added = []
    for e in current:
        key = _event_key(e)
        seen[key] += 1
        if seen[key] > have[key]:
            added.append(dict(e))
    merged = [*archive, *added]
    merged.sort(key=lambda e: e["t"])  # stable: keeps the addon's order within one second
    for e in merged:
        e["tIso"] = iso(e["t"])
    return merged, len(added)


def _load_archive(path: Path) -> dict[str, Any]:
    data = _read_json(path)
    if data is None:
        return {"entries": [], "xpMaxByLevel": {}, "mapNames": {}, "addonDropped": 0}
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise ExportError(f"{path} has an unexpected format; fix or remove it")
    entries = [
        e
        for e in data["entries"]
        if isinstance(e, dict) and isinstance(e.get("t"), int) and isinstance(e.get("type"), str)
    ]
    return {
        "entries": entries,
        "xpMaxByLevel": {
            int(k): v
            for k, v in (data.get("xpMaxByLevel") or {}).items()
            if str(k).isdigit() and isinstance(v, int)
        },
        "mapNames": {
            int(k): v
            for k, v in (data.get("mapNames") or {}).items()
            if str(k).isdigit() and isinstance(v, str)
        },
        "addonDropped": data.get("addonDropped", 0)
        if isinstance(data.get("addonDropped"), int)
        else 0,
    }


def _export_character(
    char: Character, db: Database, directory: Path, synced_at: int
) -> CharacterResult:
    archive = _load_archive(directory / "events.json")
    events, added = merge_events(archive["entries"], char.events)

    xp_max = dict(archive["xpMaxByLevel"])
    progress = char.snapshot.get("progress", {})
    if isinstance(progress.get("level"), int) and progress.get("xpMax", 0) > 0:
        xp_max[progress["level"]] = progress["xpMax"]
    map_names = dict(archive["mapNames"])
    location = char.snapshot.get("location", {})
    if isinstance(location.get("mapID"), int) and isinstance(location.get("mapName"), str):
        map_names[location["mapID"]] = location["mapName"]
    for e in events:
        if e["type"] == "zone" and "mapID" in e and "zone" in e:
            map_names.setdefault(e["mapID"], e["zone"])

    figures = stats_mod.compute(events, xp_max, map_names)
    character = {
        "dataFormatVersion": DATA_FORMAT_VERSION,
        "guid": char.guid,
        "name": char.display_name,
        "syncedAt": synced_at,
        "syncedAtIso": iso(synced_at),
        "source": {
            "schemaVersion": db.schema_version,
            "addonVersion": db.addon_version,
            "client": db.client,
        },
        "snapshot": char.snapshot,
        "completedQuests": char.completed_quests,
        "stats": figures,
        "warnings": char.warnings,
    }
    archive_out = {
        "dataFormatVersion": DATA_FORMAT_VERSION,
        "guid": char.guid,
        "updatedAt": synced_at,
        "addonDropped": max(archive["addonDropped"], char.events_dropped),
        "xpMaxByLevel": {str(k): v for k, v in sorted(xp_max.items())},
        "mapNames": {str(k): v for k, v in sorted(map_names.items())},
        "entries": events,
    }
    _write_json(directory / "events.json", archive_out)
    _write_json(directory / "character.json", character)
    write_atomic(directory / "summary.md", render_summary(character, events))
    return CharacterResult(
        guid=char.guid,
        name=char.display_name,
        directory=directory,
        new_events=added,
        total_events=len(events),
        warnings=char.warnings,
    )


def sync(db: Database, output_dir: Path, now: int | None = None) -> SyncResult:
    """Writes ``index.json`` and one folder per character into ``output_dir``."""
    synced_at = now if now is not None else int(datetime.now().timestamp())
    index_path = output_dir / INDEX_NAME
    index = _read_json(index_path)
    if index is None:
        index = {"characters": {}}
    if not isinstance(index, dict) or not isinstance(index.get("characters"), dict):
        raise ExportError(f"{index_path} has an unexpected format; fix or remove it")
    known: dict[str, Any] = index["characters"]

    results = []
    for char in db.characters:
        entry = known.get(char.guid)
        name = entry.get("directory") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not _DIR_RE.match(name):
            name = directory_name(char)  # fixed on first sync, kept across renames
        result = _export_character(char, db, output_dir / CHARACTERS_DIR / name, synced_at)
        results.append(result)
        identity = char.snapshot.get("identity", {})
        progress = char.snapshot.get("progress", {})
        known[char.guid] = {
            "directory": name,
            "name": char.display_name,
            "class": identity.get("class", {}).get("name"),
            "race": identity.get("race", {}).get("name"),
            "faction": identity.get("faction"),
            "level": progress.get("level"),
            "syncedAt": synced_at,
            "syncedAtIso": iso(synced_at),
        }
    _write_json(
        index_path,
        {
            "dataFormatVersion": DATA_FORMAT_VERSION,
            "syncedAt": synced_at,
            "syncedAtIso": iso(synced_at),
            "characters": known,
        },
    )
    return SyncResult(output_dir=output_dir, characters=results, warnings=db.warnings)
