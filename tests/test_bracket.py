"""The playoff bracket, rebuilt from the real 2025-26 playoffs (recorded data)."""

import sys
from datetime import date
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from hoops_fixtures import provider  # noqa: E402

from companion import bracket  # noqa: E402
from hoops_core.standings import from_results  # noqa: E402

SEASON = provider().schedule("2025-26").data
TABLE = from_results(SEASON)


def upto(day):
    return [g for g in SEASON if g["date"] < day]


def test_the_whole_bracket_comes_out_right():
    s = bracket.series_list(SEASON, TABLE)
    assert [sum(x["round"] == r for x in s) for r in (1, 2, 3, 4)] == [8, 4, 2, 1]
    final = next(x for x in s if x["round"] == 4)
    assert set(final["teams"]) == {"NYK", "SAS"} and final["winner"] == "NYK"
    east_r2 = {frozenset(x["teams"]) for x in s if x["round"] == 2 and x["conference"] == "East"}
    assert east_r2 == {frozenset({"NYK", "PHI"}), frozenset({"CLE", "DET"})}
    assert {x["half"] for x in s if x["round"] == 1} == {"a", "b"}


def test_series_chances_behave():
    r = bracket.ratings(SEASON)
    assert bracket.series_chance("NYK", "ATL", 3, 0, True, r) > 0.9
    p = bracket.series_chance("NYK", "ATL", 0, 0, True, r)
    assert abs(p + bracket.series_chance("ATL", "NYK", 0, 0, False, r) - 1) < 1e-9
    assert bracket.series_chance("NYK", "ATL", 4, 2, True, r) == 1.0


def test_title_chances_follow_the_bracket():
    start = bracket.title_chances(upto(date(2026, 4, 19)), TABLE, sims=800)
    assert len(start) >= 10 and abs(sum(start.values()) - 1) < 1e-9
    finals = bracket.title_chances(upto(date(2026, 6, 3)), TABLE, sims=800)
    assert set(finals) == {"NYK", "SAS"} and abs(sum(finals.values()) - 1) < 1e-9
    assert bracket.title_chances(upto(date(2026, 4, 1)), TABLE) == {}  # no bracket yet


def test_rooting_names_the_next_opponent_and_why():
    during = bracket.rooting(upto(date(2026, 5, 9)), TABLE, "NYK")
    assert during and "Cavaliers" in during[0] and "Pistons" in during[0]
    after = bracket.rooting(upto(date(2026, 5, 19)), TABLE, "NYK")  # both East semifinals over
    assert any("Next opponent" in x and "Cavaliers" in x for x in after)
    assert bracket.rooting(SEASON, TABLE, "BOS") == []  # out in the first round
