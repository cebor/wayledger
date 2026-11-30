"""Markdown summary of one character for agents and the player (``summary.md``)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from wayledger.model import MONEY_CATEGORIES

SLOT_NAMES = {
    1: "Head",
    2: "Neck",
    3: "Shoulder",
    4: "Shirt",
    5: "Chest",
    6: "Waist",
    7: "Legs",
    8: "Feet",
    9: "Wrist",
    10: "Hands",
    11: "Finger 1",
    12: "Finger 2",
    13: "Trinket 1",
    14: "Trinket 2",
    15: "Back",
    16: "Main hand",
    17: "Off hand",
    18: "Ranged",
    19: "Tabard",
}
QUALITY = {0: "poor", 1: "common", 2: "uncommon", 3: "rare", 4: "epic", 5: "legendary"}
PRESETS = {0: "Classic", 1: "Enhanced"}
GAME_MODES = {1: "Standard"}
REST_STATES = {1: "rested", 2: "normal"}
RECENT_SESSIONS = 10


def _time(ts: int | None) -> str:
    if ts is None:
        return "?"
    return datetime.fromtimestamp(ts).astimezone().strftime("%Y-%m-%d %H:%M")


def _duration(seconds: int | None) -> str:
    if seconds is None:
        return "?"
    h, m = divmod(round(seconds / 60), 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def _money(copper: int | None) -> str:
    if copper is None:
        return "?"
    g, rest = divmod(copper, 10000)
    s, c = divmod(rest, 100)
    return f"{g}g {s}s {c}c"


def _signed_money(copper: int) -> str:
    return ("-" if copper < 0 else "+") + _money(abs(copper))


def _by_category(total: int, by: dict[str, int]) -> str:
    """``quest 0g 30s 0c, loot …, not categorized …``: known categories first, then unknown ones."""
    keys = [k for k in MONEY_CATEGORIES if k in by] + sorted(
        k for k in by if k not in MONEY_CATEGORIES
    )
    parts = [f"{k} {_money(by[k])}" for k in keys if by[k]]
    rest = total - sum(by.values())
    if rest > 0:
        parts.append(f"not categorized {_money(rest)}")
    return ", ".join(parts)


def _gold_line(t: dict[str, Any]) -> str:
    earned, spent, quest = t["moneyEarned"], t["moneySpent"], t["questMoney"]
    if earned is None or spent is None:
        return f"- Gold earned: not logged (needs addon 0.3.0); quest rewards {_money(quest)}"
    net = f"net {_signed_money(earned - spent)}"
    if t["moneyEarnedBy"] or t["moneySpentBy"]:
        src = _by_category(earned, t["moneyEarnedBy"])
        use = _by_category(spent, t["moneySpentBy"])
        return (
            f"- Gold earned {_money(earned)}"
            + (f" ({src})" if src else "")
            + f", spent {_money(spent)}"
            + (f" ({use})" if use else "")
            + f", {net}"
        )
    parts = f"quest rewards {_money(quest)}"
    if earned >= quest:
        parts += f", loot/sales/other {_money(earned - quest)}"
    return f"- Gold earned {_money(earned)} ({parts}), spent {_money(spent)}, {net}"


def _num(v: Any) -> str:
    if v is None:
        return "?"
    return f"{v:,}".replace(",", " ") if isinstance(v, int) else str(v)


def _xp(v: int, exact: bool) -> str:
    return _num(v) if exact else f"≥ {_num(v)}"


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _table(header: list[str], rows: list[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]
    return lines


def _unavailable(section: Any) -> str | None:
    if not isinstance(section, dict):
        return "not collected"
    if section.get("available") is False:
        return f"not available ({section.get('reason', '?')}: {section.get('error', '')})".strip()
    return None


def _header(char: dict[str, Any]) -> list[str]:
    s = char["snapshot"]
    ident, prog = s.get("identity", {}), s.get("progress", {})
    level = prog.get("level")
    parts = [
        f"Level {level}" if level is not None else None,
        ident.get("race", {}).get("name"),
        ident.get("class", {}).get("name"),
    ]
    sub = " ".join(p for p in parts if p)
    faction = ident.get("faction")
    title = f"# {char['name']}"
    if sub:
        title += f": {sub}"
    if faction:
        title += f" ({faction})"
    src = char["source"]
    return [
        title,
        "",
        (
            f"Synced {_time(char['syncedAt'])} from addon {src.get('addonVersion') or '?'} "
            f"(schemaVersion {src.get('schemaVersion')}, client {src.get('client', {}).get('version', '?')}). "
            "Each section shows when it was captured in game."
        ),
    ]


def _progress(s: dict[str, Any]) -> list[str]:
    lines = ["", "## Progress"]
    prog = s.get("progress")
    if (why := _unavailable(prog)) is not None:
        return [*lines, why]
    xp, xp_max = prog.get("xp"), prog.get("xpMax")
    pct = f" ({xp / xp_max:.0%})" if isinstance(xp, int) and xp_max else ""
    lines += [
        f"- Level {prog.get('level', '?')}, XP {_num(xp)} / {_num(xp_max)}{pct}",
        f"- Rested XP {_num(prog.get('restedXp'))}, "
        f"{REST_STATES.get(prog.get('restState'), 'rest state unknown')}"
        + (", XP gain disabled" if prog.get("xpDisabled") else ""),
        f"- Money {_money(prog.get('money'))}",
    ]
    gm = s.get("gameMode", {})
    if _unavailable(gm) is None:
        flags = [
            PRESETS.get(gm.get("experiencePreset"), f"preset {gm.get('experiencePreset')}"),
            GAME_MODES.get(gm.get("gameMode"), f"game mode {gm.get('gameMode')}"),
        ]
        flags += [
            label
            for key, label in (
                ("hardcore", "Hardcore"),
                ("selfFound", "Self-found"),
                ("warMode", "War Mode"),
                ("pvpFlagged", "PvP flagged"),
            )
            if gm.get(key)
        ]
        lines.append(f"- Mode: {', '.join(flags)}")
    lines.append(f"- Captured {_time(prog.get('capturedAt'))}")
    return lines


def _location(s: dict[str, Any]) -> list[str]:
    lines = ["", "## Location"]
    loc = s.get("location")
    if (why := _unavailable(loc)) is not None:
        return [*lines, why]
    place = ", ".join(p for p in (loc.get("subZone"), loc.get("zone") or loc.get("mapName")) if p)
    coords = ""
    if "x" in loc and "y" in loc:
        coords = f" at {loc['x'] * 100:.1f}, {loc['y'] * 100:.1f}"
    map_id = f" (mapID {loc['mapID']})" if "mapID" in loc else ""
    return [
        *lines,
        f"{place or 'unknown'}{coords}{map_id}, captured {_time(loc.get('capturedAt'))}",
    ]


def _stats(stats: dict[str, Any]) -> list[str]:
    t = stats["totals"]
    lines = [
        "",
        "## Play statistics",
        "From the event log archive. Time between two log entries counts as play time.",
        "",
        (
            f"- Since {_time(t.get('firstEvent'))}: {t['sessions']} session{'' if t['sessions'] == 1 else 's'}, "
            f"{_duration(t['activeTimeSec'])} played"
        ),
        f"- XP {_xp(t['xp'], t['xpExact'])}, {_num(t['xpPerHour'])} XP/h",
        (
            f"- Quests turned in {t['questsTurnedIn']} ({_num(t['questXp'])} XP, "
            f"{_money(t['questMoney'])}), deaths {t['deaths']}, level-ups {t['levelUps']}"
        ),
        _gold_line(t),
    ]
    sessions = stats["sessions"][-RECENT_SESSIONS:]
    if sessions:
        lines += ["", f"### Recent sessions (last {len(sessions)})", ""]
        rows = [
            [
                _time(x["start"]),
                _duration(x["activeTimeSec"]),
                f"{x['startLevel']}→{x['endLevel']}",
                _xp(x["xp"], x["xpExact"]),
                _num(x["xpPerHour"]),
                x["questsTurnedIn"],
                x["deaths"],
            ]
            for x in reversed(sessions)
        ]
        lines += _table(["Start", "Played", "Level", "XP", "XP/h", "Quests", "Deaths"], rows)
    if stats["zones"]:
        lines += ["", "### By zone", ""]
        rows = [
            [
                z["name"] or f"map {z['mapID']}",
                _duration(z["timeSec"]),
                _xp(z["xp"], z["xpExact"]),
                _num(z["xpPerHour"]),
                z["questsTurnedIn"],
                z["deaths"],
            ]
            for z in stats["zones"]
        ]
        lines += _table(["Zone", "Time", "XP", "XP/h", "Quests", "Deaths"], rows)
    if stats["levels"]:
        lines += ["", "### By level", ""]
        rows = [
            [
                lv["level"],
                _time(lv.get("reachedAt")) if lv.get("reachedAt") else "",
                _duration(lv["timeSec"]),
                _xp(lv["xp"], lv["xpExact"]),
                _num(lv["xpPerHour"]),
            ]
            for lv in stats["levels"]
        ]
        lines += _table(["Level", "Reached", "Time", "XP", "XP/h"], rows)
    return lines


def _quest_log(s: dict[str, Any]) -> list[str]:
    lines = ["", "## Quest log"]
    ql = s.get("questLog")
    if (why := _unavailable(ql)) is not None:
        return [*lines, why]
    quests = ql.get("quests", [])
    lines.append(f"{len(quests)} quests, captured {_time(ql.get('capturedAt'))}.")
    header = object()
    for q in quests:
        if q.get("header") != header:
            header = q.get("header")
            lines += ["", f"### {header or 'Other'}"]
        state = (
            " **failed**" if q.get("isFailed") else " **complete**" if q.get("isComplete") else ""
        )
        level = f"[{q['level']}] " if "level" in q else ""
        lines.append(f"- {level}{q.get('title', '?')} (questID {q.get('questID', '?')}){state}")
        for o in q.get("objectives", []):
            mark = "x" if o.get("finished") else " "
            lines.append(f"  - [{mark}] {o.get('text', '?')}")
    return lines


def _talents(s: dict[str, Any]) -> list[str]:
    lines = ["", "## Talents"]
    t = s.get("talents")
    if (why := _unavailable(t)) is not None:
        return [*lines, why]
    spec, pts = t.get("spec", {}), t.get("points", {})
    lines.append(
        f"Spec {spec.get('name', '?')} ({spec.get('role', '?')}), "
        f"points {pts.get('spent', '?')}/{pts.get('max', '?')}, unspent {pts.get('unspent', '?')}."
    )
    for n in t.get("nodes", []):
        lines.append(
            f"- {n.get('name', 'spell ' + str(n.get('spellID', '?')))} {n.get('rank', '?')}/{n.get('maxRank', '?')}"
        )
    if t.get("importString"):
        lines += ["", "Import string:", "", "```", t["importString"], "```"]
    return lines


def _professions(s: dict[str, Any]) -> list[str]:
    lines = ["", "## Professions"]
    p = s.get("professions")
    if (why := _unavailable(p)) is not None:
        return [*lines, why]
    rows = [
        [x.get("name", "?"), f"{x.get('skillLevel', '?')}/{x.get('maxSkillLevel', '?')}"]
        for x in p.get("list", [])
    ]
    return [*lines, *(_table(["Profession", "Skill"], rows) if rows else ["none"])]


def _skills(s: dict[str, Any]) -> list[str]:
    lines = ["", "## Skills"]
    sk = s.get("skills")
    if (why := _unavailable(sk)) is not None:
        return [*lines, why]
    if sk.get("complete") is False:
        lines.append("Incomplete: a skill header was collapsed in game.")
    # Forever lists some skills twice (e.g. Enchanting as skillID 333 and 2940); character.json keeps both.
    rows: list[list[Any]] = []
    for x in sk.get("list", []):
        row = [
            x.get("header", ""),
            x.get("name", "?"),
            f"{x.get('rank', '?')}/{x.get('maxRank', '?')}",
        ]
        if row not in rows:
            rows.append(row)
    return [*lines, *_table(["Group", "Skill", "Rank"], rows)]


def _equipment(s: dict[str, Any]) -> list[str]:
    lines = ["", "## Equipment"]
    eq = s.get("equipment")
    if (why := _unavailable(eq)) is not None:
        return [*lines, why]
    rows = [
        [
            SLOT_NAMES.get(i.get("slot"), i.get("slot")),
            i.get("name", f"item {i.get('itemID', '?')}"),
            i.get("itemLevel", "?"),
            QUALITY.get(i.get("quality"), "?"),
            i.get("itemID", "?"),
        ]
        for i in eq.get("items", [])
    ]
    return [*lines, *_table(["Slot", "Item", "iLvl", "Quality", "itemID"], rows)]


def _bags(s: dict[str, Any]) -> list[str]:
    lines = ["", "## Bags"]
    b = s.get("bags")
    if (why := _unavailable(b)) is not None:
        return [*lines, why]
    bags = b.get("bags", [])
    slots = sum(x.get("numSlots", 0) for x in bags)
    used = sum(len(x.get("items", [])) for x in bags)
    lines.append(f"{used}/{slots} slots used.")
    quest_items = [i for x in bags for i in x.get("items", []) if i.get("isQuestItem")]
    if quest_items:
        lines += ["", "Quest items:"]
        lines += [
            f"- {i.get('name', i.get('itemID'))} x{i.get('count', 1)}"
            + (f" (questID {i['questID']})" if "questID" in i else "")
            for i in quest_items
        ]
    return lines


def _issues(char: dict[str, Any]) -> list[str]:
    s = char["snapshot"]
    problems = [
        f"- {name}: {why}"
        for name, section in s.items()
        if (why := _unavailable(section)) is not None
    ]
    problems += [f"- {w}" for w in char["warnings"]]
    return ["", "## Data issues", *problems] if problems else []


def render_summary(char: dict[str, Any], events: list[dict[str, Any]]) -> str:
    s = char["snapshot"]
    completed = char.get("completedQuests") or {}
    lines = [
        *_header(char),
        *_progress(s),
        *_location(s),
        *_stats(char["stats"]),
        *_quest_log(s),
        "",
        "## Completed quests",
        f"{completed.get('count', len(completed.get('ids', [])))} quests "
        f"(IDs in character.json), captured {_time(completed.get('capturedAt'))}."
        if completed
        else "not collected",
        *_talents(s),
        *_professions(s),
        *_skills(s),
        *_equipment(s),
        *_bags(s),
        *_issues(char),
        "",
        f"Event log archive: {len(events)} entries (events.json).",
    ]
    return "\n".join(lines) + "\n"
