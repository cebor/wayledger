"""Simple figures derived from the event log: sessions, XP per hour, XP per zone and level, quests, deaths.

This is data preparation, not strategy. Time between two consecutive entries of one addon session counts
as play time for the level and map the character was in. Events carry no ``xpMax``, so XP across a
level-up is exact only when the XP needed for that level is known (``xp_max_by_level``, collected from
snapshots over time); otherwise the figure is a lower bound and marked ``xpExact = false``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from wayledger.model import iso

# Segments (one UI lifetime each, from session_start to session_end) closer than this belong to one
# play session: a /reload or a quick reconnect after a disconnect.
SESSION_GAP = 300

# Cosmic, Azeroth, Kalimdor, Eastern Kingdoms. The data contract counts maps coarser than a zone as unknown;
# addon versions before 0.2.1 still logged them right after login, and the archive keeps those entries.
COARSE_MAP_IDS = frozenset({946, 947, 1414, 1415})


@dataclass
class _Segment:
    entries: list[dict[str, Any]] = field(default_factory=list)
    closed: bool = False  # ended by a session_end


def _segments(events: list[dict[str, Any]]) -> list[_Segment]:
    segments: list[_Segment] = []
    current: _Segment | None = None
    for e in events:
        if e["type"] == "session_start" or current is None or current.closed:
            current = _Segment()
            segments.append(current)
        current.entries.append(e)
        if e["type"] == "session_end":
            current.closed = True
    return segments


def _has_xp(e: dict[str, Any]) -> bool:
    return "level" in e and "xp" in e


def xp_between(
    a: dict[str, Any], b: dict[str, Any], xp_max_by_level: dict[int, int]
) -> tuple[int, bool] | None:
    """XP gained from entry a to entry b as (xp, exact). None if the values contradict each other."""
    if b["level"] == a["level"]:
        gained = b["xp"] - a["xp"]
        return (gained, True) if gained >= 0 else None
    if b["level"] < a["level"]:
        return None
    exact = True
    gained = b["xp"]
    for level in range(a["level"], b["level"]):
        needed = xp_max_by_level.get(level)
        if needed is None:
            exact = False
            continue
        gained += needed - a["xp"] if level == a["level"] else needed
    return max(gained, 0), exact


def _bucket() -> dict[str, Any]:
    return {
        "timeSec": 0,
        "xp": 0,
        "xpExact": True,
        "deaths": 0,
        "questsTurnedIn": 0,
        "moneyEarned": None,
        "moneySpent": None,
        "moneyEarnedBy": {},
        "moneySpentBy": {},
    }


def _add_by(target: dict[str, int], source: dict[str, int]) -> None:
    for key, copper in source.items():
        target[key] = target.get(key, 0) + copper


def _add_money(target: dict[str, Any], earned: int, spent: int, entry: dict[str, Any]) -> None:
    target["moneyEarned"] = (target["moneyEarned"] or 0) + earned
    target["moneySpent"] = (target["moneySpent"] or 0) + spent
    _add_by(target["moneyEarnedBy"], entry.get("moneyIn", {}))
    _add_by(target["moneySpentBy"], entry.get("moneyOut", {}))


def _opt_sum(a: int | None, b: int | None) -> int | None:
    return None if a is None and b is None else (a or 0) + (b or 0)


def _per_hour(xp: int, seconds: int) -> int | None:
    return round(xp * 3600 / seconds) if seconds >= 60 else None


def compute(
    events: list[dict[str, Any]],
    xp_max_by_level: dict[int, int] | None = None,
    map_names: dict[int, str] | None = None,
) -> dict[str, Any]:
    """Figures over ``events`` (sorted by time). Returns a JSON-ready dict."""
    xp_max_by_level = xp_max_by_level or {}
    names: dict[int, str] = dict(map_names or {})
    for e in events:
        if e["type"] == "zone" and "mapID" in e and "zone" in e:
            names.setdefault(e["mapID"], e["zone"])

    zones: dict[int, dict[str, Any]] = {}
    levels: dict[int, dict[str, Any]] = {}
    totals = {
        "activeTimeSec": 0,
        "xp": 0,
        "xpExact": True,
        "questsTurnedIn": 0,
        "questXp": 0,
        "questMoney": 0,
        "deaths": 0,
        "levelUps": 0,
        "moneyEarned": None,
        "moneySpent": None,
        "moneyEarnedBy": {},
        "moneySpentBy": {},
    }
    sessions: list[dict[str, Any]] = []
    # Last entry with level and xp. It carries over segment boundaries, so XP gained between two
    # segments (e.g. while reconnecting) still counts, but that gap is not play time.
    anchor: dict[str, Any] | None = None
    # Last entry with money counters. Like the XP anchor it carries over segment boundaries; the counters
    # do not move while the addon is not running.
    money_anchor: dict[str, Any] | None = None

    for seg in _segments(events):
        entries = seg.entries
        stat = {
            "start": entries[0]["t"],
            "end": entries[-1]["t"],
            "endedBy": "logout" if seg.closed else "unknown",
            "xp": 0,
            "xpExact": True,
            "questsTurnedIn": 0,
            "deaths": 0,
            "segments": 1,
            "moneyEarned": None,
            "moneySpent": None,
            "moneyEarnedBy": {},
            "moneySpentBy": {},
        }
        first_xp = next((e for e in entries if _has_xp(e)), None)
        last_xp = next((e for e in reversed(entries) if _has_xp(e)), None)
        stat["startLevel"] = first_xp["level"] if first_xp else None
        stat["endLevel"] = last_xp["level"] if last_xp else None

        map_id: int | None = None
        prev: dict[str, Any] | None = None
        for e in entries:
            if prev is not None:
                dt = max(e["t"] - prev["t"], 0)
                totals["activeTimeSec"] += dt
                if map_id is not None:
                    zones.setdefault(map_id, _bucket())["timeSec"] += dt
                if "level" in prev:
                    levels.setdefault(prev["level"], _bucket())["timeSec"] += dt
            if _has_xp(e):
                gain = xp_between(anchor, e, xp_max_by_level) if anchor is not None else None
                if gain is not None:
                    xp, exact = gain
                    targets = [totals, stat]
                    if map_id is not None:
                        targets.append(zones.setdefault(map_id, _bucket()))
                    targets.append(levels.setdefault(anchor["level"], _bucket()))
                    for t in targets:
                        t["xp"] += xp
                        t["xpExact"] = t["xpExact"] and exact
                # On a contradiction (XP went down) keep the old anchor; a fresh login is trusted.
                if gain is not None or anchor is None or e["type"] == "session_start":
                    anchor = e
            if "moneyEarned" in e and "moneySpent" in e:
                if money_anchor is not None:
                    earned = e["moneyEarned"] - money_anchor["moneyEarned"]
                    spent = e["moneySpent"] - money_anchor["moneySpent"]
                    # Counters only grow; a drop means the ledger was reset.
                    if earned >= 0 and spent >= 0:
                        targets = [totals, stat]
                        if map_id is not None:
                            targets.append(zones.setdefault(map_id, _bucket()))
                        if "level" in money_anchor:
                            targets.append(levels.setdefault(money_anchor["level"], _bucket()))
                        for t in targets:
                            _add_money(t, earned, spent, e)
                money_anchor = e  # always re-anchor, also after a reset
            if "mapID" in e:
                map_id = None if e["mapID"] in COARSE_MAP_IDS else e["mapID"]
            here = [zones.setdefault(map_id, _bucket())] if map_id is not None else []
            if "level" in e:
                here.append(levels.setdefault(e["level"], _bucket()))
            if e["type"] == "quest_turned_in":
                for t in (totals, stat, *here):
                    t["questsTurnedIn"] += 1
                totals["questXp"] += e.get("xpReward", 0)
                totals["questMoney"] += e.get("moneyReward", 0)
            elif e["type"] == "death":
                for t in (totals, stat, *here):
                    t["deaths"] += 1
            elif e["type"] == "level_up":
                totals["levelUps"] += 1
                if "level" in e:
                    levels.setdefault(e["level"], _bucket()).setdefault("reachedAt", e["t"])
            prev = e

        last = sessions[-1] if sessions else None
        if last is not None and stat["start"] - last["end"] <= SESSION_GAP:
            last["end"] = stat["end"]
            last["endedBy"] = stat["endedBy"]
            last["endLevel"] = stat["endLevel"] or last["endLevel"]
            last["xp"] += stat["xp"]
            last["xpExact"] = last["xpExact"] and stat["xpExact"]
            last["questsTurnedIn"] += stat["questsTurnedIn"]
            last["deaths"] += stat["deaths"]
            last["segments"] += 1
            last["moneyEarned"] = _opt_sum(last["moneyEarned"], stat["moneyEarned"])
            last["moneySpent"] = _opt_sum(last["moneySpent"], stat["moneySpent"])
            _add_by(last["moneyEarnedBy"], stat["moneyEarnedBy"])
            _add_by(last["moneySpentBy"], stat["moneySpentBy"])
            last["activeTimeSec"] += stat["end"] - stat["start"]
        else:
            stat["activeTimeSec"] = stat["end"] - stat["start"]
            sessions.append(stat)

    for s in sessions:
        s["startIso"], s["endIso"] = iso(s["start"]), iso(s["end"])
        s["xpPerHour"] = _per_hour(s["xp"], s["activeTimeSec"])
    totals["xpPerHour"] = _per_hour(totals["xp"], totals["activeTimeSec"])
    totals["sessions"] = len(sessions)
    if events:
        totals["firstEvent"], totals["lastEvent"] = events[0]["t"], events[-1]["t"]

    zone_list = []
    for map_id, z in sorted(zones.items(), key=lambda kv: -kv[1]["timeSec"]):
        z = {"mapID": map_id, "name": names.get(map_id), **z}
        z["xpPerHour"] = _per_hour(z["xp"], z["timeSec"])
        zone_list.append(z)
    level_list = []
    for level, lv in sorted(levels.items()):
        lv = {"level": level, **lv}
        lv["xpPerHour"] = _per_hour(lv["xp"], lv["timeSec"])
        level_list.append(lv)
    return {"totals": totals, "sessions": sessions, "zones": zone_list, "levels": level_list}
