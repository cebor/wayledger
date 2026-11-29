"""Turns a parsed WayledgerDB (schemaVersion 0, probe phase) into a report.

Independent of the CLI, so a later MCP server can reuse it. Input is untrusted: unexpected
shapes are reported as such instead of raising.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

DB_NAME = "WayledgerDB"


@dataclass
class ApiResult:
    api: str
    available: bool
    reason: str | None = None
    error: str | None = None
    sample: Any = None
    returned_nil: bool = False
    members: list[str] | None = None


@dataclass
class EventResult:
    event: str
    registered: bool
    fired: int | None = None
    error: str | None = None


@dataclass
class CharacterProbe:
    key: str
    captured_at: int | None
    first_name: str | None = None
    last_name: str | None = None
    namespaces: list[str] = field(default_factory=list)
    apis: list[ApiResult] = field(default_factory=list)
    events: list[EventResult] = field(default_factory=list)


@dataclass
class ProbeReport:
    schema_version: Any
    addon_version: Any
    client: dict[str, Any]
    characters: list[CharacterProbe]
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _str_or_none(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def _str_list(value: Any) -> list[str] | None:
    if value == {}:  # an empty Lua table parses as an empty dict
        return []
    if not isinstance(value, list):
        return None
    return [v for v in value if isinstance(v, str)]


def build_report(saved: dict[str, Any]) -> ProbeReport:
    """Build a report from the result of :func:`wayledger.savedvars.parse`."""
    warnings: list[str] = []
    db = saved.get(DB_NAME)
    if not isinstance(db, dict):
        return ProbeReport(None, None, {}, [], [f"{DB_NAME} missing or not a table"])

    schema = db.get("schemaVersion")
    if schema != 0:
        warnings.append(f"expected schemaVersion 0 (probe), found {schema!r}")
    client = db.get("client") if isinstance(db.get("client"), dict) else {}

    characters: list[CharacterProbe] = []
    probes = db.get("probe")
    if not isinstance(probes, dict):
        warnings.append("no probe data")
        probes = {}

    for key, entry in sorted(probes.items(), key=lambda kv: str(kv[0])):
        if not isinstance(entry, dict):
            warnings.append(f"probe entry {key!r} is not a table")
            continue
        captured = entry.get("capturedAt")
        char = CharacterProbe(
            key=str(key),
            captured_at=captured if isinstance(captured, int) else None,
            first_name=_str_or_none(entry.get("firstName")),
            last_name=_str_or_none(entry.get("lastName")),
            namespaces=_str_list(entry.get("namespaces")) or [],
        )
        apis = entry.get("apis") if isinstance(entry.get("apis"), dict) else {}
        for api, result in sorted(apis.items(), key=lambda kv: str(kv[0])):
            if not isinstance(result, dict):
                warnings.append(f"{key}: api {api!r} is not a table")
                continue
            char.apis.append(
                ApiResult(
                    api=str(api),
                    available=result.get("available") is True,
                    reason=_str_or_none(result.get("reason")),
                    error=_str_or_none(result.get("error")),
                    sample=result.get("sample"),
                    returned_nil=result.get("returnedNil") is True,
                    members=_str_list(result.get("members")),
                )
            )
        events = entry.get("events") if isinstance(entry.get("events"), dict) else {}
        for event, result in sorted(events.items(), key=lambda kv: str(kv[0])):
            if not isinstance(result, dict):
                warnings.append(f"{key}: event {event!r} is not a table")
                continue
            fired = result.get("fired")
            char.events.append(
                EventResult(
                    event=str(event),
                    registered=result.get("registered") is True,
                    fired=fired if isinstance(fired, int) else None,
                    error=_str_or_none(result.get("error")),
                )
            )
        characters.append(char)

    return ProbeReport(
        schema_version=schema,
        addon_version=db.get("addonVersion"),
        client=client,
        characters=characters,
        warnings=warnings,
    )
