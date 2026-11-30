"""Static HTML dashboard over ``data/`` (``wayledger dashboard``): inline SVG charts, no JavaScript, no network."""

from __future__ import annotations

import math
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from wayledger import export, recap
from wayledger.stats import compute
from wayledger.summary import _duration, _money, _num, _signed_money, _xp

DASHBOARD_NAME = "dashboard.html"

MAX_CURVE_POINTS = 2000
NO_DATA = '<p class="muted">Not enough data yet.</p>'

CSS = """
body{font-family:system-ui,sans-serif;max-width:960px;margin:0 auto;padding:1rem}
.muted{opacity:.7}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:.5rem;margin:1rem 0}
.card{border:1px solid rgba(128,128,128,.4);border-radius:6px;padding:.5rem}
.card b{display:block;font-size:1.2rem}
svg{width:100%;height:auto}
.bar{fill:#4e9be8}
.hit{fill:transparent}
.line{fill:none;stroke:#5cc46b;stroke-width:2}
.grid{stroke:currentColor;opacity:.15}
svg text{fill:currentColor;font-size:12px}
table{border-collapse:collapse;width:100%}
th,td{border:1px solid rgba(128,128,128,.4);padding:.2rem .4rem;text-align:right}
th:first-child,td:first-child{text-align:left}
@media (prefers-color-scheme: dark){body{background:#16181d;color:#e6e6e6}}
""".strip()


def level_curve(
    entries: list[dict[str, Any]], xp_max_by_level: dict[int, int]
) -> list[tuple[float, float]]:
    """(hours of active play so far, level + fraction of the level) for every entry with level and XP."""
    observed: dict[int, int] = {}
    for e in entries:
        if "level" in e and "xp" in e:
            observed[e["level"]] = max(observed.get(e["level"], e["xp"]), e["xp"])

    points: list[tuple[float, float]] = []
    active = 0
    prev: dict[str, Any] | None = None
    for e in entries:
        if prev is not None and e["type"] != "session_start" and prev["type"] != "session_end":
            active += max(e["t"] - prev["t"], 0)
        if "level" in e and "xp" in e:
            need = xp_max_by_level.get(e["level"]) or observed.get(e["level"])
            frac = min(e["xp"] / need, 0.999) if need else 0.0
            points.append((active / 3600, e["level"] + frac))
        prev = e

    if len(points) > MAX_CURVE_POINTS:
        step = math.ceil(len(points) / MAX_CURVE_POINTS)
        sampled = points[::step]
        if (len(points) - 1) % step:
            sampled.append(points[-1])
        points = sampled
    return points


def _f(v: float) -> str:
    return f"{v:.1f}"


def _vbars(
    items: list[tuple[str, float, str]], heading: str, groups: list[str] | None = None
) -> str:
    """Vertical bars: (label, value, tooltip). ``groups`` (one per item, e.g. the day) adds a second label row
    with each group's name under its first bar and a separator line where the group changes."""
    if not items:
        return NO_DATA
    width, left, top = 900, 50, 24
    bottom = 38 if groups else 22
    height = 220 + bottom - 22
    plot_h = height - bottom - top
    n = len(items)
    slot = (width - left) / n
    bar = 0.7 * slot
    max_v = max(v for _, v, _ in items) or 1
    every = math.ceil(n / 15)
    base = height - bottom
    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img">',
        f'<text x="{left}" y="14">{escape(heading)}</text>',
        f'<line class="grid" x1="{left}" y1="{base}" x2="{width}" y2="{base}"/>',
        f'<text x="{left - 5}" y="{base}" text-anchor="end">0</text>',
        f'<text x="{left - 5}" y="{top + 10}" text-anchor="end">{_num(round(max_v))}</text>',
    ]
    for i, (label, value, tip) in enumerate(items):
        x = left + i * slot
        h = value / max_v * plot_h
        parts.append(
            f"<g><title>{escape(tip)}</title>"
            f'<rect class="hit" x="{_f(x)}" y="{top}" width="{_f(slot)}" height="{plot_h}"/>'
            f'<rect class="bar" x="{_f(x + (slot - bar) / 2)}" y="{_f(base - h)}" '
            f'width="{_f(bar)}" height="{_f(h)}"/></g>'
        )
        if i % every == 0:
            parts.append(
                f'<text x="{_f(x + slot / 2)}" y="{base + 16}" text-anchor="middle">{escape(label)}</text>'
            )
        if groups and (i == 0 or groups[i] != groups[i - 1]):
            if i > 0:
                parts.append(
                    f'<line class="grid" x1="{_f(x)}" y1="{top}" x2="{_f(x)}" y2="{height}"/>'
                )
            parts.append(f'<text x="{_f(x + 4)}" y="{height - 4}">{escape(groups[i])}</text>')
    parts.append("</svg>")
    return "".join(parts)


def _hbars(items: list[tuple[str, float, str, str]]) -> str:
    """Horizontal bars: (label, value, right text, tooltip)."""
    if not items:
        return NO_DATA
    row = 22
    height = len(items) * row + 4
    max_v = max(v for _, v, _, _ in items) or 1
    parts = [f'<svg viewBox="0 0 900 {height}" role="img">']
    for i, (label, value, right, tip) in enumerate(items):
        y = i * row + 2
        text_y = y + 15
        parts.append(
            f"<g><title>{escape(tip)}</title>"
            f'<rect class="hit" x="0" y="{y}" width="900" height="{row}"/>'
            f'<text x="210" y="{text_y}" text-anchor="end">{escape(label)}</text>'
            f'<rect class="bar" x="220" y="{y + 3}" width="{_f(value / max_v * 460)}" height="16"/>'
            f'<text x="690" y="{text_y}">{escape(right)}</text></g>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _line(points: list[tuple[float, float]]) -> str:
    """Line chart of (hours, level) points."""
    if len(points) < 2:
        return NO_DATA
    width, height, left, bottom, top, right = 900, 260, 40, 24, 10, 10
    plot_w, plot_h = width - left - right, height - top - bottom
    x_max = max(points[-1][0], 1 / 60)
    y_min = math.floor(min(y for _, y in points))
    y_max = math.floor(max(y for _, y in points)) + 1

    def px(x: float) -> float:
        return left + x / x_max * plot_w

    def py(y: float) -> float:
        return top + plot_h - (y - y_min) / (y_max - y_min) * plot_h

    every = 1 if y_max - y_min <= 20 else 5
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img">']
    for level in range(y_min, y_max + 1):
        if level % every == 0:
            y = _f(py(level))
            parts.append(f'<line class="grid" x1="{left}" y1="{y}" x2="{width - right}" y2="{y}"/>')
            parts.append(f'<text x="{left - 5}" y="{y}" text-anchor="end" dy="4">{level}</text>')
    coords = " ".join(f"{_f(px(x))},{_f(py(y))}" for x, y in points)
    parts.append(f'<polyline class="line" points="{coords}"/>')
    parts.append(f'<text x="{left}" y="{height - 6}">0h</text>')
    parts.append(
        f'<text x="{width - right}" y="{height - 6}" text-anchor="end">{x_max:.1f}h</text>'
    )
    parts.append("</svg>")
    return "".join(parts)


def _money_or_unknown(earned: int | None, spent: int | None) -> str:
    if earned is None or spent is None:
        return "?"
    return _signed_money(earned - spent)


def _zone_name(zone: dict[str, Any]) -> str:
    return zone["name"] or f"map {zone['mapID']}"


def _cards(t: dict[str, Any]) -> str:
    cards = [
        ("Played", _duration(t["activeTimeSec"])),
        ("Sessions", _num(t["sessions"])),
        ("XP/h", _num(t["xpPerHour"])),
        ("Quests", _num(t["questsTurnedIn"])),
        ("Deaths", _num(t["deaths"])),
        ("Gold earned", _money(t["moneyEarned"])),
        ("Gold spent", _money(t["moneySpent"])),
    ]
    inner = "".join(
        f'<div class="card"><span class="muted">{escape(k)}</span><b>{escape(v)}</b></div>'
        for k, v in cards
    )
    return f'<div class="cards">{inner}</div>'


def _sessions_chart(sessions: list[dict[str, Any]]) -> str:
    items, days = [], []
    for s in sessions[-30:]:
        start = datetime.fromtimestamp(s["start"])
        tip = "\n".join(
            [
                start.strftime("%Y-%m-%d %H:%M"),
                f"played: {_duration(s['activeTimeSec'])}",
                f"XP: {_xp(s['xp'], s['xpExact'])}",
                f"XP/h: {_num(s['xpPerHour'])}",
                f"quests: {s['questsTurnedIn']}",
                f"deaths: {s['deaths']}",
                f"gold earned: {_money(s['moneyEarned'])}",
            ]
        )
        items.append((start.strftime("%H:%M"), s["xpPerHour"] or 0, tip))
        days.append(start.strftime("%d.%m."))
    return _vbars(items, "XP/h per session", days)


def _zones_chart(zones: list[dict[str, Any]]) -> str:
    items = []
    for z in zones[:15]:
        name = _zone_name(z)
        tip = "\n".join(
            [
                name,
                f"XP: {_xp(z['xp'], z['xpExact'])}",
                f"quests: {z['questsTurnedIn']}",
                f"deaths: {z['deaths']}",
                f"gold earned: {_money(z['moneyEarned'])}",
            ]
        )
        right = f"{_duration(z['timeSec'])} · {_num(z['xpPerHour'])} XP/h"
        items.append((name, z["timeSec"], right, tip))
    return _hbars(items)


def _days_section(c: recap.CharacterData) -> str:
    a = c.archive
    entries = a["entries"]
    days = sorted({datetime.fromtimestamp(e["t"]).date() for e in entries})[-30:]
    recaps = []
    for day in days:
        r = recap.build_day(entries, a["xpMaxByLevel"], a["mapNames"], day, c.name)
        if r is not None:
            recaps.append((day, r.stats["totals"]))
    if not recaps:
        return NO_DATA
    chart = _vbars(
        [
            (
                day.strftime("%d.%m."),
                t["activeTimeSec"] / 3600,
                f"{day.isoformat()}: {_duration(t['activeTimeSec'])}",
            )
            for day, t in recaps
        ],
        "Hours played per day",
    )
    header = [
        "Date",
        "Played",
        "XP",
        "XP/h",
        "Quests",
        "Gold earned",
        "Gold spent",
        "Net",
        "Deaths",
    ]
    rows = []
    for day, t in reversed(recaps):
        cells = [
            day.isoformat(),
            _duration(t["activeTimeSec"]),
            _xp(t["xp"], t["xpExact"]),
            _num(t["xpPerHour"]),
            _num(t["questsTurnedIn"]),
            _money(t["moneyEarned"]),
            _money(t["moneySpent"]),
            _money_or_unknown(t["moneyEarned"], t["moneySpent"]),
            _num(t["deaths"]),
        ]
        rows.append("<tr>" + "".join(f"<td>{escape(v)}</td>" for v in cells) + "</tr>")
    head = "<tr>" + "".join(f"<th>{escape(h)}</th>" for h in header) + "</tr>"
    return f"{chart}<table><thead>{head}</thead><tbody>{''.join(rows)}</tbody></table>"


def _deaths_section(stats: dict[str, Any]) -> str:
    if stats["totals"]["deaths"] == 0:
        return '<p class="muted">No deaths logged.</p>'
    zones = sorted((z for z in stats["zones"] if z["deaths"] > 0), key=lambda z: -z["deaths"])
    by_zone = [(_zone_name(z), z["deaths"], f"{z['deaths']} deaths", _zone_name(z)) for z in zones]
    by_level = [
        (f"Level {lv['level']}", lv["deaths"], f"{lv['deaths']} deaths", f"Level {lv['level']}")
        for lv in stats["levels"]
        if lv["deaths"] > 0
    ]
    return f"<h4>By zone</h4>{_hbars(by_zone)}<h4>By level</h4>{_hbars(by_level)}"


def _character_section(c: recap.CharacterData) -> str:
    e = c.entry

    def field(key: str) -> str:
        v = e.get(key)
        return "?" if v is None else str(v)

    parts = [
        "<section>",
        f"<h2>{escape(c.name)}</h2>",
        f"<p>{escape(field('race'))} {escape(field('class'))}, level {escape(field('level'))}</p>",
    ]
    a = c.archive
    entries = a["entries"]
    if not entries:
        parts += ['<p class="muted">No logged events yet.</p>', "</section>"]
        return "\n".join(parts)
    stats = compute(entries, a["xpMaxByLevel"], a["mapNames"])
    parts += [
        _cards(stats["totals"]),
        "<h3>Level over play time</h3>",
        _line(level_curve(entries, a["xpMaxByLevel"])),
        "<h3>XP per hour by session</h3>",
        _sessions_chart(stats["sessions"]),
        "<h3>Zones</h3>",
        _zones_chart(stats["zones"]),
        "<h3>Days</h3>",
        _days_section(c),
        "<h3>Deaths</h3>",
        _deaths_section(stats),
        "</section>",
    ]
    return "\n".join(parts)


def render(data_dir: Path) -> str:
    """The dashboard page for every character in ``data_dir``. Raises recap.RecapError without data."""
    index, chars = recap.load_characters(data_dir)
    synced = index.get("syncedAtIso") or "?"
    parts = [
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>Wayledger dashboard</title>",
        f"<style>\n{CSS}\n</style>",
        "</head>",
        "<body>",
        "<h1>Wayledger</h1>",
        (
            f'<p class="muted">Data as of the last sync, {escape(str(synced))}. '
            "WoW saves only on /reload, logout or exit.</p>"
        ),
    ]
    if not chars:
        parts.append('<p class="muted">No characters synced yet.</p>')
    parts += [_character_section(c) for c in chars]
    parts += ["</body>", "</html>"]
    return "\n".join(parts) + "\n"


def write_dashboard(data_dir: Path) -> Path:
    """Writes ``data_dir/dashboard.html`` and returns its path."""
    path = data_dir / DASHBOARD_NAME
    export.write_atomic(path, render(data_dir))
    return path
