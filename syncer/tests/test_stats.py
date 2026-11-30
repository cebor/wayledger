from pathlib import Path

from wayledger import savedvars
from wayledger.model import normalize
from wayledger.stats import compute, xp_between

FIXTURE = Path(__file__).parent / "fixtures" / "Wayledger.lua"


def events():
    return normalize(savedvars.load(FIXTURE)).characters[0].events


def test_sessions_merge_reload_gap():
    s = compute(events())
    (session,) = s["sessions"]  # 20 s between the two segments: one play session
    assert session["segments"] == 2
    assert session["activeTimeSec"] == 3600 + 1580
    assert (session["startLevel"], session["endLevel"]) == (11, 12)
    assert session["endedBy"] == "logout"
    assert session["deaths"] == 1 and session["questsTurnedIn"] == 1


def test_xp_lower_bound_without_xp_max():
    t = compute(events())["totals"]
    # 600 + 100 + 300, level-up counted as 400 (XP to finish level 11 unknown), + 500, + 0 + 300 + 900
    assert t["xp"] == 3100
    assert t["xpExact"] is False
    assert t["levelUps"] == 1 and t["deaths"] == 1
    assert t["questXp"] == 700 and t["questMoney"] == 1500


def test_xp_exact_with_xp_max():
    s = compute(events(), {11: 8000})
    assert s["totals"]["xp"] == 4100
    assert s["totals"]["xpExact"] is True
    assert s["totals"]["xpPerHour"] == round(4100 * 3600 / 5180)


def test_zones_and_levels():
    s = compute(events(), {11: 8000}, {1411: "Durotar"})
    (zone,) = s["zones"]
    assert zone["name"] == "Durotar" and zone["mapID"] == 1411
    assert zone["deaths"] == 1
    levels = {lv["level"]: lv for lv in s["levels"]}
    assert levels[12]["reachedAt"] == 1764401200
    assert levels[12]["deaths"] == 1 and levels[11]["questsTurnedIn"] == 1
    assert levels[11]["xp"] == 1000 + 1400  # 600+100+300, then 1000 to finish 11 + 400
    assert sum(lv["timeSec"] for lv in s["levels"]) == 5180


def test_crash_without_session_end():
    ev = [
        {"t": 0, "type": "session_start", "level": 5, "xp": 0},
        {"t": 600, "type": "progress", "level": 5, "xp": 300},
        {"t": 5000, "type": "session_start", "level": 5, "xp": 300},
        {"t": 5600, "type": "session_end", "level": 5, "xp": 500},
    ]
    s = compute(ev)
    assert [x["endedBy"] for x in s["sessions"]] == ["unknown", "logout"]
    assert s["totals"]["activeTimeSec"] == 1200


def test_xp_between_rejects_contradictions():
    assert xp_between({"level": 5, "xp": 10}, {"level": 5, "xp": 5}, {}) is None
    assert xp_between({"level": 6, "xp": 0}, {"level": 5, "xp": 5}, {}) is None
    assert xp_between({"level": 5, "xp": 900}, {"level": 7, "xp": 50}, {5: 1000, 6: 2000}) == (
        2150,
        True,
    )


def test_empty():
    s = compute([])
    assert s["sessions"] == [] and s["totals"]["xp"] == 0 and s["totals"]["xpPerHour"] is None


def test_xp_between_segments_counts_and_bad_values_are_skipped():
    ev = [
        {"t": 0, "type": "session_start", "level": 5, "xp": 100},
        {"t": 600, "type": "session_end", "level": 5, "xp": 0},  # torn down client
        {"t": 620, "type": "session_start", "level": 5, "xp": 400},
        {"t": 1220, "type": "session_end", "level": 5, "xp": 500},
    ]
    t = compute(ev)["totals"]
    assert t["xp"] == 400  # 100 -> 400 across the gap, -> 500; the 0 is ignored
    assert t["activeTimeSec"] == 1200


def test_coarse_map_counts_as_unknown():
    ev = [
        {"t": 0, "type": "session_start", "level": 5, "xp": 0, "mapID": 1414},
        {"t": 0, "type": "death", "level": 5, "xp": 0, "mapID": 1414},
        {"t": 60, "type": "zone", "level": 5, "xp": 0, "mapID": 1411, "zone": "Durotar"},
        {"t": 660, "type": "session_end", "level": 5, "xp": 300, "mapID": 1411},
    ]
    s = compute(ev)
    assert [(z["mapID"], z["timeSec"], z["xp"]) for z in s["zones"]] == [(1411, 600, 300)]
    assert s["totals"]["deaths"] == 1


def _money_event(t, kind, earned, spent, **extra):
    return {
        "t": t,
        "type": kind,
        "level": 5,
        "xp": 0,
        "moneyEarned": earned,
        "moneySpent": spent,
        **extra,
    }


def test_money_counters():
    ev = [
        _money_event(0, "session_start", 100, 0, mapID=1411),
        _money_event(600, "progress", 600, 50, mapID=1411),
        _money_event(700, "zone", 600, 50, mapID=1412),
        _money_event(1300, "session_end", 900, 450, mapID=1412),
    ]
    s = compute(ev)
    assert (s["totals"]["moneyEarned"], s["totals"]["moneySpent"]) == (800, 450)
    zones = {z["mapID"]: (z["moneyEarned"], z["moneySpent"]) for z in s["zones"]}
    assert zones == {1411: (500, 50), 1412: (300, 400)}
    (session,) = s["sessions"]
    assert (session["moneyEarned"], session["moneySpent"]) == (800, 450)
    assert s["levels"][0]["moneyEarned"] == 800


def test_money_counter_reset_is_skipped():
    ev = [
        _money_event(0, "session_start", 900, 0),
        _money_event(600, "session_start", 10, 0),
        _money_event(1200, "session_end", 60, 0),
    ]
    assert compute(ev)["totals"]["moneyEarned"] == 50


def test_money_not_measured_without_counters():
    t = compute(events())["totals"]
    assert t["moneyEarned"] is None and t["moneySpent"] is None
    assert t["moneyEarnedBy"] == {} and t["moneySpentBy"] == {}


def test_money_categories():
    ev = [
        _money_event(0, "session_start", 0, 0, mapID=1411),
        _money_event(
            600, "progress", 500, 50, moneyIn={"loot": 400, "quest": 100}, moneyOut={"repair": 50}
        ),
        _money_event(1200, "session_end", 900, 50, moneyIn={"vendor": 400}),
    ]
    s = compute(ev)
    by = {"loot": 400, "quest": 100, "vendor": 400}
    assert s["totals"]["moneyEarnedBy"] == by
    assert s["totals"]["moneySpentBy"] == {"repair": 50}
    (zone,) = s["zones"]
    assert zone["moneyEarnedBy"] == by and zone["moneySpentBy"] == {"repair": 50}
    (session,) = s["sessions"]
    assert session["moneyEarnedBy"] == by
