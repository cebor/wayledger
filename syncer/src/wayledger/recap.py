"""Recap of one day of play from the event archive in ``data/`` (``wayledger recap``).

A day runs from local midnight to the next local midnight. A session that crosses midnight is split there;
figures follow the rules of ``stats.compute()``.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from wayledger import export
from wayledger.stats import COARSE_MAP_IDS, compute
from wayledger.summary import _duration, _money, _num, _table, _xp


class RecapError(Exception):
    """Raised when data/ has nothing to recap from."""


@dataclass
class DayRecap:
    name: str
    stats: dict[str, Any]  # compute() over the clipped entries
    entries: list[dict[str, Any]]  # real entries of the day, without day-boundary entries
    map_names: dict[int, str]
    start_level: int | None
    end_level: int | None
    quests_accepted: int
    from_previous_day: bool  # a session was running at the start of the day
    into_next_day: bool  # a session was still running at the end of the day


def day_window(day: date) -> tuple[int, int]:
    """Unix times of local midnight at the start and end of ``day`` (23 or 25 hours on DST days)."""
    start = datetime.combine(day, time())
    end = datetime.combine(day + timedelta(days=1), time())
    return int(start.timestamp()), int(end.timestamp())


def _boundary(t: int, kind: str, earlier: list[dict[str, Any]]) -> dict[str, Any]:
    """Day-boundary entry carrying level, xp, money counters and mapID from the entries before it."""
    entry: dict[str, Any] = {"t": t, "type": kind, "dayBoundary": True}
    xp_entry = next((e for e in reversed(earlier) if "level" in e and "xp" in e), None)
    if xp_entry is not None:
        entry["level"], entry["xp"] = xp_entry["level"], xp_entry["xp"]
    money_entry = next(
        (e for e in reversed(earlier) if "moneyEarned" in e and "moneySpent" in e), None
    )
    if money_entry is not None:
        entry["moneyEarned"] = money_entry["moneyEarned"]
        entry["moneySpent"] = money_entry["moneySpent"]
    for e in reversed(earlier):
        if "mapID" in e:
            if e["mapID"] not in COARSE_MAP_IDS:
                entry["mapID"] = e["mapID"]
            break
        if e["type"] == "session_start":
            break
    return entry


def clip_events(
    events: list[dict[str, Any]], start: int, end: int
) -> tuple[list[dict[str, Any]], bool, bool]:
    """Entries in [start, end) of the time-sorted ``events``, plus boundary entries for sessions over midnight.

    Returns (clipped, from_previous_day, into_next_day). The input entries are not modified.
    """
    i = bisect.bisect_left(events, start, key=lambda e: e["t"])
    j = bisect.bisect_left(events, end, key=lambda e: e["t"])
    day, before, after = events[i:j], events[:i], events[j:]
    if not day:
        return [], False, False
    from_prev = (
        bool(before) and before[-1]["type"] != "session_end" and day[0]["type"] != "session_start"
    )
    to_next = (
        bool(after) and day[-1]["type"] != "session_end" and after[0]["type"] != "session_start"
    )
    clipped = list(day)
    if from_prev:
        clipped.insert(0, _boundary(start, "session_start", before))
    if to_next:
        clipped.append(_boundary(end, "session_end", clipped))
    return clipped, from_prev, to_next


def build_day(
    events: list[dict[str, Any]],
    xp_max_by_level: dict[int, int],
    map_names: dict[int, str],
    day: date,
    name: str,
) -> DayRecap | None:
    """Recap of ``day`` for one character, or None without logged activity that day."""
    clipped, from_prev, to_next = clip_events(events, *day_window(day))
    if not clipped:
        return None
    stats = compute(clipped, xp_max_by_level, map_names)
    entries = [e for e in clipped if not e.get("dayBoundary")]
    levels = [e["level"] for e in clipped if "level" in e]
    names = dict(map_names)
    for e in clipped:
        if e["type"] == "zone" and "mapID" in e and "zone" in e:
            names.setdefault(e["mapID"], e["zone"])
    return DayRecap(
        name=name,
        stats=stats,
        entries=entries,
        map_names=names,
        start_level=levels[0] if levels else None,
        end_level=levels[-1] if levels else None,
        quests_accepted=sum(1 for e in entries if e["type"] == "quest_accepted"),
        from_previous_day=from_prev,
        into_next_day=to_next,
    )


def _clock(ts: int) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M")


def _level(v: int | None) -> str:
    return "?" if v is None else str(v)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _timeline(r: DayRecap) -> list[str]:
    lines = []
    last_zone: Any = None
    here: str | None = None  # name of the zone the character is in, if known
    names: dict[Any, str] = r.map_names  # mapID may be absent (None)
    for e in r.entries:
        kind = e["type"]
        # Instances log a zone name without a mapID; keep that name until a mapID says otherwise.
        if kind == "zone" and e.get("mapID") not in COARSE_MAP_IDS:
            here = e.get("zone") or names.get(e.get("mapID"))
        elif "mapID" in e:
            here = None if e["mapID"] in COARSE_MAP_IDS else names.get(e["mapID"])
        elif kind == "session_start":
            here = None

        if kind == "zone":
            map_id = e.get("mapID")
            if map_id in COARSE_MAP_IDS or (map_id is not None and map_id == last_zone):
                continue
            last_zone = map_id
            text = f"zone: {e.get('zone') or names.get(map_id) or f'map {map_id}'}"
        elif kind == "quest_accepted":
            text = f"quest accepted: {e.get('questID', '?')}"
        elif kind == "quest_turned_in":
            text = f"quest turned in: {e.get('questID', '?')}"
            parts = []
            if "xpReward" in e:
                parts.append(f"+{_num(e['xpReward'])} XP")
            if "moneyReward" in e:
                parts.append(_money(e["moneyReward"]))
            if parts:
                text += f" ({', '.join(parts)})"
        elif kind == "level_up":
            text = f"level up: {_level(e.get('level'))}"
        elif kind == "death":
            text = f"died in {here or 'unknown zone'} (level {_level(e.get('level'))})"
        else:
            continue
        lines.append(f"- {_clock(e['t'])} {text}")
    return lines


def _signed_money(copper: int) -> str:
    return ("-" if copper < 0 else "+") + _money(abs(copper))


def _gold_line(t: dict[str, Any]) -> str:
    earned, spent, quest = t["moneyEarned"], t["moneySpent"], t["questMoney"]
    if earned is None or spent is None:
        return f"- Gold earned: not logged (needs addon 0.3.0); quest rewards {_money(quest)}"
    parts = f"quest rewards {_money(quest)}"
    if earned >= quest:
        parts += f", loot/sales/other {_money(earned - quest)}"
    return (
        f"- Gold earned {_money(earned)} ({parts}), spent {_money(spent)}, "
        f"net {_signed_money(earned - spent)}"
    )


def _render_character(r: DayRecap) -> list[str]:
    t = r.stats["totals"]
    lines = [
        "",
        f"## {r.name}",
        "",
        f"- Played {_duration(t['activeTimeSec'])} in {_plural(t['sessions'], 'session')}",
        (
            f"- Level {_level(r.start_level)}→{_level(r.end_level)}, "
            f"{_plural(t['levelUps'], 'level-up')}"
        ),
        f"- XP {_xp(t['xp'], t['xpExact'])}, {_num(t['xpPerHour'])} XP/h",
        (
            f"- Quests turned in {t['questsTurnedIn']} ({_num(t['questXp'])} XP, "
            f"{_money(t['questMoney'])}), accepted {r.quests_accepted}"
        ),
        _gold_line(t),
        f"- Deaths {t['deaths']}",
    ]
    if not t["xpExact"]:
        lines += ["", "XP marked ≥ is a lower bound (XP needed for a level is unknown)."]

    sessions = r.stats["sessions"]
    rows = []
    for k, s in enumerate(sessions):
        continues = r.into_next_day and k == len(sessions) - 1
        notes = []
        if r.from_previous_day and k == 0:
            notes.append("from previous day")
        if continues:
            notes.append("continues next day")
        elif s["endedBy"] == "unknown":
            notes.append("no logout logged")
        rows.append(
            [
                _clock(s["start"]),
                _clock(s["end"]),
                _duration(s["activeTimeSec"]),
                f"{s['startLevel']}→{s['endLevel']}",
                _xp(s["xp"], s["xpExact"]),
                _num(s["xpPerHour"]),
                s["questsTurnedIn"],
                _money(s["moneyEarned"]),
                s["deaths"],
                ", ".join(notes),
            ]
        )
    lines += ["", "### Sessions", ""]
    lines += _table(
        [
            "Start",
            "End",
            "Played",
            "Level",
            "XP",
            "XP/h",
            "Quests",
            "Gold earned",
            "Deaths",
            "Note",
        ],
        rows,
    )

    if r.stats["zones"]:
        lines += ["", "### By zone", ""]
        rows = [
            [
                z["name"] or f"map {z['mapID']}",
                _duration(z["timeSec"]),
                _xp(z["xp"], z["xpExact"]),
                _num(z["xpPerHour"]),
                z["questsTurnedIn"],
                _money(z["moneyEarned"]),
                z["deaths"],
            ]
            for z in r.stats["zones"]
        ]
        lines += _table(["Zone", "Time", "XP", "XP/h", "Quests", "Gold earned", "Deaths"], rows)

    timeline = _timeline(r)
    if timeline:
        lines += ["", "### Timeline", "", *timeline]
    return lines


@dataclass
class CharacterData:
    name: str
    entry: dict[str, Any]  # index.json entry (class, race, level, ...)
    archive: dict[str, Any]  # export.load_archive()


def load_characters(data_dir: Path) -> tuple[dict[str, Any], list[CharacterData]]:
    """index.json and every character's archive, sorted by name. Raises RecapError."""
    index_path = data_dir / export.INDEX_NAME
    index = export.read_json(index_path)
    if index is None:
        raise RecapError(f"{data_dir} has no {export.INDEX_NAME}; run `wayledger sync` first")
    if not isinstance(index, dict) or not isinstance(index.get("characters"), dict):
        raise RecapError(f"{index_path} has an unexpected format; fix or remove it")

    chars = []
    entries = [e for e in index["characters"].values() if isinstance(e, dict)]
    for entry in sorted(entries, key=lambda e: str(e.get("name") or e.get("directory")).casefold()):
        directory = entry.get("directory")
        if not isinstance(directory, str) or not export.DIR_RE.match(directory):
            continue
        archive = export.load_archive(data_dir / export.CHARACTERS_DIR / directory / "events.json")
        name = entry["name"] if isinstance(entry.get("name"), str) else directory
        chars.append(CharacterData(name=name, entry=entry, archive=archive))
    return index, chars


def render_day(data_dir: Path, day: date) -> str:
    """Markdown recap of ``day`` for every character in ``data_dir``. Reads only, writes nothing."""
    index, chars = load_characters(data_dir)
    recaps = []
    for c in chars:
        a = c.archive
        r = build_day(a["entries"], a["xpMaxByLevel"], a["mapNames"], day, c.name)
        if r is not None:
            recaps.append(r)

    lines = [
        f"# Recap {day.isoformat()}",
        "",
        (
            f"Data as of the last sync, {index.get('syncedAtIso') or '?'}. "
            "WoW saves only on /reload, logout or exit."
        ),
    ]
    if not recaps:
        lines += ["", f"No logged activity on {day.isoformat()}."]
    for r in recaps:
        lines += _render_character(r)
    return "\n".join(lines) + "\n"
