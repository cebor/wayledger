import time
from pathlib import Path

import pytest

from wayledger.cli import main
from wayledger.dashboard import level_curve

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


def test_level_curve():
    events = [
        _e(M, "session_start", 5, 0, mapID=1411, moneyEarned=0, moneySpent=0),
        _e(M + 600, "progress", 5, 500, mapID=1411, moneyEarned=100, moneySpent=0),
        _e(M + 900, "death", 5, 500, mapID=1411),
        _e(M + 1200, "zone", 5, 600, mapID=1412, zone="Barrens"),
        _e(M + 1800, "level_up", 6, 0),
        _e(M + 2400, "session_end", 6, 300, mapID=1412, moneyEarned=300, moneySpent=50),
        _e(M + 2500, "session_start", 6, 300, mapID=1412),
        _e(M + 3100, "quest_turned_in", 6, 350, questID=1, moneyEarned=400, moneySpent=50),
    ]
    expected = [
        (0, 5.0),
        (600, 5.5),
        (900, 5.5),
        (1200, 5.6),
        (1800, 6.0),
        (2400, 6.15),
        (2400, 6.15),
        (3000, 6.175),
    ]
    points = level_curve(events, {5: 1000, 6: 2000})
    flat = [v for x, y in expected for v in (x / 3600, y)]
    assert [v for p in points for v in p] == pytest.approx(flat)


def test_dashboard_cli(tmp_path, capsys):
    config = tmp_path / "wayledger.toml"
    config.write_text(f'[wow]\nroot = "{tmp_path / "wow"}"\naccount = "ACC"\n')
    assert main(["sync", "--file", str(FIXTURE), "--config", str(config)]) == 0
    capsys.readouterr()
    assert main(["dashboard", "--config", str(config)]) == 0
    html = (tmp_path / "data" / "dashboard.html").read_text(encoding="utf-8")
    for text in ("Testchar Example", "<svg", "Level over play time", "Durotar"):
        assert text in html
    assert "wrote " in capsys.readouterr().out


def test_dashboard_without_sync(tmp_path, capsys):
    assert main(["dashboard", "--data", str(tmp_path)]) == 1
    assert "run `wayledger sync` first" in capsys.readouterr().err
