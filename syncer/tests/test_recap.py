import json
import time
from datetime import date
from pathlib import Path

import pytest

from wayledger.cli import main
from wayledger.recap import build_day, render_day
from wayledger.stats import compute
from wayledger.summary import _gold_line

FIXTURE = Path(__file__).parent / "fixtures" / "Wayledger.lua"
M = 1764374400  # 2025-11-29 00:00 UTC


@pytest.fixture(autouse=True)
def utc(monkeypatch):
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def _e(t, kind, level=None, xp=None, **extra):
    e = {"t": t, "type": kind, **extra}
    if level is not None:
        e["level"], e["xp"] = level, xp
    return e


def _over_midnight():
    return [
        _e(M - 3600, "session_start", 5, 0, mapID=1411),
        _e(M - 600, "progress", 5, 500, mapID=1411),
        _e(M + 300, "progress", 5, 800, mapID=1411),
        _e(M + 900, "quest_turned_in", 5, 900, questID=42, xpReward=100, moneyReward=50),
        _e(M + 3600, "session_end", 5, 1000, mapID=1411),
    ]


def test_session_over_midnight_is_split():
    ev = _over_midnight()
    names = {1411: "Durotar"}
    today = build_day(ev, {}, names, date(2025, 11, 29), "X")
    assert today is not None
    t = today.stats["totals"]
    assert (t["activeTimeSec"], t["xp"], t["questsTurnedIn"]) == (3600, 500, 1)
    assert today.stats["sessions"][0]["start"] == M
    assert today.from_previous_day is True and today.into_next_day is False
    assert [(z["mapID"], z["timeSec"]) for z in today.stats["zones"]] == [(1411, 3600)]

    before = build_day(ev, {}, names, date(2025, 11, 28), "X")
    assert before is not None
    b = before.stats["totals"]
    assert (b["activeTimeSec"], b["xp"]) == (3600, 500)
    assert before.into_next_day is True and before.from_previous_day is False

    whole = compute(ev)["totals"]
    assert (whole["xp"], whole["activeTimeSec"]) == (1000, 7200)
    assert t["xp"] + b["xp"] == whole["xp"]
    assert t["activeTimeSec"] + b["activeTimeSec"] == whole["activeTimeSec"]
    assert not any("dayBoundary" in e for e in ev)


def test_day_without_activity():
    assert build_day(_over_midnight(), {}, {}, date(2025, 11, 30), "X") is None


def test_session_ended_before_midnight():
    ev = [
        _e(M - 3600, "session_start", 5, 0),
        _e(M - 60, "session_end", 5, 100),
        _e(M + 60, "session_start", 5, 100),
        _e(M + 660, "session_end", 5, 200),
    ]
    r = build_day(ev, {}, {}, date(2025, 11, 29), "X")
    assert r is not None
    assert r.from_previous_day is False
    assert r.stats["totals"]["activeTimeSec"] == 600


def test_cli_recap(tmp_path, capsys):
    config = tmp_path / "wayledger.toml"
    config.write_text(f'[wow]\nroot = "{tmp_path / "wow"}"\naccount = "ACC"\n')
    assert main(["sync", "--file", str(FIXTURE), "--config", str(config)]) == 0
    capsys.readouterr()

    assert main(["recap", "--config", str(config), "--date", "2025-11-29"]) == 0
    out = capsys.readouterr().out
    for expected in (
        "# Recap 2025-11-29",
        "## Testchar Example",
        "- Played 1h 26m in 1 session",
        "Level 11→12",
        "XP ≥ 3 100",
        "quest turned in: 800 (+700 XP, 0g 15s 0c)",
        "quest accepted: 801",
        "07:26 level up: 12",
        "08:13 died in Durotar (level 12)",
        "- Gold earned: not logged (needs addon 0.3.0); quest rewards 0g 15s 0c",
    ):
        assert expected in out
    assert out.count("zone: Durotar") == 1

    assert main(["recap", "--config", str(config), "--date", "2025-11-30"]) == 0
    assert "No logged activity on 2025-11-30." in capsys.readouterr().out

    assert main(["recap", "--data", str(tmp_path / "nope")]) == 1
    assert "run `wayledger sync` first" in capsys.readouterr().err


def test_timeline_quest_ids_and_instance_deaths(tmp_path):
    char = tmp_path / "characters" / "X_1"
    char.mkdir(parents=True)
    (tmp_path / "index.json").write_text(
        json.dumps({"characters": {"g": {"directory": "X_1", "name": "X"}}})
    )
    entries = [
        _e(M + 60, "session_start", 46, 0, mapID=1446),
        _e(M + 120, "quest_turned_in", 46, 0, questID=82084, xpReward=4017),
        _e(M + 180, "zone", 46, 4017, zone="Zul'Farrak"),  # instance: no mapID
        _e(M + 240, "death", 46, 4017),
        _e(M + 300, "zone", 46, 4017, mapID=1446, zone="Tanaris"),
        _e(M + 360, "death", 46, 4017),
    ]
    (char / "events.json").write_text(json.dumps({"entries": entries}))
    out = render_day(tmp_path, date(2025, 11, 29))
    assert "quest turned in: 82084 (+4 017 XP)" in out
    assert "00:04 died in Zul'Farrak (level 46)" in out
    assert "00:06 died in Tanaris (level 46)" in out


def test_gold_line(tmp_path):
    char = tmp_path / "characters" / "X_1"
    char.mkdir(parents=True)
    (tmp_path / "index.json").write_text(
        json.dumps({"characters": {"g": {"directory": "X_1", "name": "X"}}})
    )
    entries = [
        _e(M + 60, "session_start", 46, 0, mapID=1446, moneyEarned=0, moneySpent=0),
        _e(
            M + 120,
            "quest_turned_in",
            46,
            0,
            questID=1,
            moneyReward=3000,
            moneyEarned=0,
            moneySpent=0,
        ),
        _e(M + 400, "progress", 46, 100, mapID=1446, moneyEarned=10000, moneySpent=2000),
        _e(M + 600, "session_end", 46, 100, mapID=1446, moneyEarned=10000, moneySpent=2000),
    ]
    (char / "events.json").write_text(json.dumps({"entries": entries}))
    out = render_day(tmp_path, date(2025, 11, 29))
    assert (
        "- Gold earned 1g 0s 0c (quest rewards 0g 30s 0c, loot/sales/other 0g 70s 0c), "
        "spent 0g 20s 0c, net +0g 80s 0c"
    ) in out
    assert "| Gold earned |" in out


def test_gold_line_with_categories():
    ev = [
        _e(M + 60, "session_start", 46, 0, mapID=1446, moneyEarned=0, moneySpent=0),
        _e(
            M + 400,
            "progress",
            46,
            100,
            mapID=1446,
            moneyEarned=10000,
            moneySpent=2000,
            moneyIn={"loot": 5000, "quest": 3000},
            moneyOut={"repair": 2000},
        ),
        _e(M + 600, "session_end", 46, 100, mapID=1446, moneyEarned=10000, moneySpent=2000),
    ]
    t = build_day(ev, {}, {}, date(2025, 11, 29), "X").stats["totals"]
    assert _gold_line(t) == (
        "- Gold earned 1g 0s 0c (quest 0g 30s 0c, loot 0g 50s 0c, not categorized 0g 20s 0c), "
        "spent 0g 20s 0c (repair 0g 20s 0c), net +0g 80s 0c"
    )


def test_gold_split_at_midnight():
    ev = [
        _e(M - 600, "session_start", 5, 0, mapID=1411, moneyEarned=100, moneySpent=0),
        _e(M + 600, "session_end", 5, 0, mapID=1411, moneyEarned=500, moneySpent=0),
    ]
    before = build_day(ev, {}, {}, date(2025, 11, 28), "X")
    after = build_day(ev, {}, {}, date(2025, 11, 29), "X")
    assert before.stats["totals"]["moneyEarned"] == 0
    assert after.stats["totals"]["moneyEarned"] == 400
    assert compute(ev)["totals"]["moneyEarned"] == 400
