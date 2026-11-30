"""Validation and normalization of ``WayledgerDB`` (data contract, schemaVersion 2, 3 and 4).

The input is untrusted (parsed SavedVariables). Validation is tolerant: a field with the wrong type is
dropped and reported as a warning, a broken section or entry is dropped, and nothing raises for bad data.
Absent fields stay absent (data contract: absent = unknown). The result is plain JSON-ready dicts.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

SCHEMA_VERSIONS = (2, 3, 4)

type Checker = Callable[[Any, str, list[str]], Any]
_DROP = object()  # returned by checkers for invalid values


class UnsupportedSchemaError(Exception):
    """Raised when the file is not a schemaVersion this syncer understands."""


@dataclass
class Character:
    guid: str
    snapshot: dict[str, Any] = field(default_factory=dict)
    completed_quests: dict[str, Any] | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    events_dropped: int = 0  # entries the addon's ring buffer has removed
    warnings: list[str] = field(default_factory=list)

    @property
    def first_name(self) -> str | None:
        return self.snapshot.get("identity", {}).get("firstName")

    @property
    def last_name(self) -> str | None:
        return self.snapshot.get("identity", {}).get("lastName")

    @property
    def display_name(self) -> str:
        name = " ".join(n for n in (self.first_name, self.last_name) if n)
        return name or self.guid


@dataclass
class Database:
    schema_version: int
    addon_version: str | None
    client: dict[str, Any]
    characters: list[Character]
    warnings: list[str] = field(default_factory=list)


def iso(ts: float) -> str:
    """Local time with offset, e.g. ``2026-11-29T13:14:48+01:00``."""
    return datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


# --- primitive checkers -------------------------------------------------------------------------


def _is_int(v: Any) -> bool:
    return (isinstance(v, int) and not isinstance(v, bool)) or (
        isinstance(v, float) and v.is_integer()
    )


def _int(v: Any, where: str, warnings: list[str]) -> Any:
    if _is_int(v):
        return int(v)
    warnings.append(f"{where}: expected an integer, got {type(v).__name__}")
    return _DROP


def _num(v: Any, where: str, warnings: list[str]) -> Any:
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v
    warnings.append(f"{where}: expected a number, got {type(v).__name__}")
    return _DROP


def _str(v: Any, where: str, warnings: list[str]) -> Any:
    if isinstance(v, str):
        return v
    warnings.append(f"{where}: expected a string, got {type(v).__name__}")
    return _DROP


def _bool(v: Any, where: str, warnings: list[str]) -> Any:
    if isinstance(v, bool):
        return v
    warnings.append(f"{where}: expected a boolean, got {type(v).__name__}")
    return _DROP


def record(spec: dict[str, Checker]) -> Checker:
    """A table with known fields. Unknown fields are dropped with a warning."""

    def check(v: Any, where: str, warnings: list[str]) -> Any:
        if not isinstance(v, dict):
            warnings.append(f"{where}: expected a table, got {type(v).__name__}")
            return _DROP
        out: dict[str, Any] = {}
        for key, value in v.items():
            checker = spec.get(key) if isinstance(key, str) else None
            if checker is None:
                warnings.append(f"{where}: unknown field {key!r} dropped")
                continue
            result = checker(value, f"{where}.{key}", warnings)
            if result is not _DROP:
                out[key] = result
        return out

    return check


def list_of(item: Checker) -> Checker:
    """A Lua sequence. An empty Lua table parses as ``{}`` and counts as an empty list."""

    def check(v: Any, where: str, warnings: list[str]) -> Any:
        if v == {}:
            return []
        if not isinstance(v, list):
            warnings.append(f"{where}: expected a list, got {type(v).__name__}")
            return _DROP
        out = []
        for i, value in enumerate(v, start=1):
            result = item(value, f"{where}[{i}]", warnings)
            if result is not _DROP:
                out.append(result)
        return out

    return check


def _nonempty(checker: Checker) -> Checker:
    """For records that are meaningless when every field was dropped (e.g. an item without fields)."""

    def check(v: Any, where: str, warnings: list[str]) -> Any:
        result = checker(v, where, warnings)
        return _DROP if result == {} else result

    return check


# --- contract v2 ------------------------------------------------------------------------------

_NAME_FILE_ID = record({"name": _str, "file": _str, "id": _int})

_OBJECTIVE = record(
    {"text": _str, "type": _str, "finished": _bool, "numFulfilled": _int, "numRequired": _int}
)

_ITEM_FIELDS: dict[str, Checker] = {
    "slot": _int,
    "itemID": _int,
    "link": _str,
    "quality": _int,
    "itemLevel": _int,
}

SECTIONS: dict[str, dict[str, Checker]] = {
    "identity": {
        "guid": _str,
        "firstName": _str,
        "lastName": _str,
        "race": _NAME_FILE_ID,
        "class": _NAME_FILE_ID,
        "sex": _int,
        "faction": _str,
    },
    "gameMode": {
        "experiencePreset": _int,
        "gameMode": _int,
        "hardcore": _bool,
        "selfFound": _bool,
        "warMode": _bool,
        "pvpFlagged": _bool,
    },
    "progress": {
        "level": _int,
        "xp": _int,
        "xpMax": _int,
        "restedXp": _num,
        "restState": _int,
        "xpDisabled": _bool,
        "money": _int,
    },
    "location": {
        "mapID": _int,
        "mapName": _str,
        "mapType": _int,
        "parentMapID": _int,
        "zone": _str,
        "subZone": _str,
        "x": _num,
        "y": _num,
    },
    "questLog": {
        "numEntries": _int,
        "numQuests": _int,
        "quests": list_of(
            _nonempty(
                record(
                    {
                        "questID": _int,
                        "title": _str,
                        "header": _str,
                        "level": _int,
                        "difficultyLevel": _int,
                        "questClassification": _int,
                        "isComplete": _bool,
                        "isFailed": _bool,
                        "isTask": _bool,
                        "frequency": _int,
                        "objectives": list_of(_OBJECTIVE),
                    }
                )
            )
        ),
    },
    "equipment": {"items": list_of(_nonempty(record(_ITEM_FIELDS)))},
    "bags": {
        "bags": list_of(
            record(
                {
                    "bag": _int,
                    "numSlots": _int,
                    "items": list_of(
                        _nonempty(
                            record(
                                {
                                    **_ITEM_FIELDS,
                                    "count": _int,
                                    "isQuestItem": _bool,
                                    "questID": _int,
                                }
                            )
                        )
                    ),
                }
            )
        )
    },
    "talents": {
        "spec": record({"index": _int, "id": _int, "name": _str, "role": _str}),
        "configID": _int,
        "treeID": _int,
        "points": record({"spent": _int, "max": _int, "unspent": _int}),
        "importString": _str,
        "nodes": list_of(
            _nonempty(
                record(
                    {
                        "nodeID": _int,
                        "rank": _int,
                        "maxRank": _int,
                        "entryID": _int,
                        "definitionID": _int,
                        "spellID": _int,
                        "name": _str,
                    }
                )
            )
        ),
    },
    "professions": {
        "list": list_of(
            _nonempty(
                record(
                    {
                        "slot": _str,
                        "name": _str,
                        "skillLine": _int,
                        "skillLevel": _int,
                        "maxSkillLevel": _int,
                        "skillModifier": _int,
                    }
                )
            )
        )
    },
    "skills": {
        "complete": _bool,
        "list": list_of(
            _nonempty(
                record(
                    {
                        "skillID": _int,
                        "name": _str,
                        "header": _str,
                        "rank": _int,
                        "maxRank": _int,
                        "modifier": _int,
                    }
                )
            )
        ),
    },
}

_FAILURE = record({"available": _bool, "reason": _str, "error": _str, "capturedAt": _int})

EVENT_TYPES = {
    "session_start",
    "session_end",
    "progress",
    "quest_accepted",
    "quest_turned_in",
    "zone",
    "level_up",
    "death",
}

# Money categories (data contract, "Money categories"); unknown names are kept for forward compatibility.
MONEY_CATEGORIES = (
    "quest",
    "loot",
    "vendor",
    "repair",
    "training",
    "flight",
    "mail",
    "auction",
    "trade",
    "other",
)


def _money_by(v: Any, where: str, warnings: list[str]) -> Any:
    """``{ [category] = copper }``; bad keys and values are dropped with a warning."""
    if v == {}:
        return {}
    if not isinstance(v, dict):
        warnings.append(f"{where}: expected a table, got {type(v).__name__}")
        return _DROP
    out: dict[str, int] = {}
    for key, value in v.items():
        if not isinstance(key, str):
            warnings.append(f"{where}: key {key!r} dropped")
            continue
        result = _int(value, f"{where}.{key}", warnings)
        if result is not _DROP:
            out[key] = result
    return out


_EVENT = record(
    {
        "t": _int,
        "type": _str,
        "level": _int,
        "xp": _int,
        "restedXp": _num,
        "mapID": _int,
        "zone": _str,
        "questID": _int,
        "xpReward": _int,
        "moneyReward": _int,
        "moneyEarned": _int,
        "moneySpent": _int,
        "moneyIn": _money_by,
        "moneyOut": _money_by,
        "fromSnapshot": list_of(_str),
    }
)

_COMPLETED = record({"capturedAt": _int, "count": _int, "ids": list_of(_int)})

# |Hitem:7048:...|h[Azure Silk Hood]|h
_ITEM_LINK_RE = re.compile(r"\|Hitem:(\d+)[^|]*\|h\[([^\]]*)\]\|h")


def item_name(link: str) -> str | None:
    m = _ITEM_LINK_RE.search(link)
    return m.group(2) if m else None


def _add_item_names(items: list[dict[str, Any]]) -> None:
    for item in items:
        link = item.get("link")
        if isinstance(link, str) and (name := item_name(link)):
            item["name"] = name


def _section(name: str, raw: Any, where: str, warnings: list[str]) -> dict[str, Any] | None:
    if isinstance(raw, dict) and raw.get("available") is False:
        failure = _FAILURE(raw, where, warnings)
        return failure if failure is not _DROP else None
    spec = {**SECTIONS[name], "capturedAt": _int}
    out = record(spec)(raw, where, warnings)
    if out is _DROP:
        return None
    if "capturedAt" not in out:
        warnings.append(f"{where}: capturedAt missing")
    else:
        out["capturedAtIso"] = iso(out["capturedAt"])
    if name == "equipment":
        _add_item_names(out.get("items", []))
    elif name == "bags":
        for bag in out.get("bags", []):
            _add_item_names(bag.get("items", []))
    return out


def _event(raw: Any, where: str, warnings: list[str]) -> dict[str, Any] | None:
    entry = _EVENT(raw, where, warnings)
    if entry is _DROP or "t" not in entry or "type" not in entry:
        warnings.append(f"{where}: entry without t/type dropped")
        return None
    if entry["type"] not in EVENT_TYPES:
        warnings.append(f"{where}: unknown event type {entry['type']!r} (kept)")
    return entry


def _character(guid: str, raw: Any) -> Character | None:
    char = Character(guid=guid)
    w = char.warnings
    if not isinstance(raw, dict):
        return None
    snapshot = raw.get("snapshot", {})
    if isinstance(snapshot, dict):
        for name, value in snapshot.items():
            if name not in SECTIONS:
                w.append(f"snapshot: unknown section {name!r} dropped")
                continue
            section = _section(name, value, f"snapshot.{name}", w)
            if section is not None:
                char.snapshot[name] = section
    else:
        w.append("snapshot: not a table")

    if "completedQuests" in raw:
        completed = _COMPLETED(raw["completedQuests"], "completedQuests", w)
        if completed is not _DROP:
            completed["ids"] = sorted(set(completed.get("ids", [])))
            if "capturedAt" in completed:
                completed["capturedAtIso"] = iso(completed["capturedAt"])
            char.completed_quests = completed

    log = raw.get("eventLog", {})
    if isinstance(log, dict):
        dropped = log.get("dropped", 0)
        char.events_dropped = int(dropped) if _is_int(dropped) else 0
        entries = log.get("entries", [])
        if entries == {}:
            entries = []
        if isinstance(entries, list):
            for i, value in enumerate(entries, start=1):
                entry = _event(value, f"eventLog.entries[{i}]", w)
                if entry is not None:
                    char.events.append(entry)
        else:
            w.append("eventLog.entries: not a list")
    else:
        w.append("eventLog: not a table")
    return char


def normalize(saved: dict[str, Any]) -> Database:
    """Turns parsed SavedVariables into a :class:`Database`. Raises only for unsupported versions."""
    db = saved.get("WayledgerDB")
    if not isinstance(db, dict):
        raise UnsupportedSchemaError("WayledgerDB not found in the file")
    version = db.get("schemaVersion")
    if version not in SCHEMA_VERSIONS:
        raise UnsupportedSchemaError(
            f"schemaVersion {version!r} is not supported (expected 2, 3 or 4); "
            "update the addon (wayledger deploy) and /reload"
        )
    warnings: list[str] = []
    client = record({"version": _str, "build": _str, "buildDate": _str, "tocVersion": _int})(
        db.get("client", {}), "client", warnings
    )
    addon_version = db.get("addonVersion")
    characters = []
    raw_chars = db.get("characters", {})
    if isinstance(raw_chars, dict):
        for guid, raw in raw_chars.items():
            if not isinstance(guid, str) or not guid.startswith("Player-"):
                warnings.append(f"characters: key {guid!r} is not a player GUID, skipped")
                continue
            char = _character(guid, raw)
            if char is None:
                warnings.append(f"characters[{guid}]: not a table, skipped")
            else:
                characters.append(char)
    elif raw_chars != []:
        warnings.append("characters: not a table")
    return Database(
        schema_version=version,
        addon_version=addon_version if isinstance(addon_version, str) else None,
        client=client if client is not _DROP else {},
        characters=characters,
        warnings=warnings,
    )
