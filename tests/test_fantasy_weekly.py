"""Schedule-aware weekly planning."""

import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from fantasy import weekly  # noqa: E402
from fantasy.rules import CATEGORIES, POINTS, Settings  # noqa: E402


def g(day, home, away, kind="regular", postponed=False):
    return {"date": day, "type": kind, "postponed": postponed, "home": {"tricode": home}, "away": {"tricode": away}}


def test_games_in_a_week_leave_out_postponed_games_and_the_cup_final():
    week = [g(date(2026, 12, 21), "NYK", "CLE"), g(date(2026, 12, 23), "NYK", "BOS"), g(date(2026, 12, 27), "BOS", "MIA"),
            g(date(2026, 12, 24), "NYK", "MIA", postponed=True), g(date(2026, 12, 22), "BOS", "SAS", "cup_final"),
            g(date(2026, 12, 28), "NYK", "LAL")]
    games = weekly.games_by_team(week, date(2026, 12, 21), date(2026, 12, 27))
    assert games == Counter({"NYK": 2, "BOS": 2, "CLE": 1, "MIA": 1})


def test_more_games_can_beat_a_better_player():
    star = {"id": "a", "name": "Star", "team": "NYK", "value": 40.0, "points": 40.0, "availability": 1.0}
    busy = {"id": "b", "name": "Busy", "team": "BOS", "value": 30.0, "points": 30.0, "availability": 1.0}
    hurt = {"id": "c", "name": "Often out", "team": "BOS", "value": 35.0, "points": 35.0, "availability": 0.5}
    picks = weekly.best_pickups([star, busy, hurt], set(), Counter({"NYK": 2, "BOS": 4}), Settings(scoring=POINTS))
    assert [p["name"] for p in picks] == ["Busy", "Star", "Often out"]
    assert picks[0]["projected_points"] == 120.0 and picks[2]["expected_games"] == 2.0
    assert weekly.best_pickups([star], {"a"}, Counter({"NYK": 2}), Settings(scoring=POINTS)) == []


def test_category_leagues_get_games_but_no_point_projection():
    p = {"id": "a", "name": "A", "team": "NYK", "value": 2.5, "points": 30.0, "availability": 0.8}
    o = weekly.outlook(p, 3, Settings(scoring=CATEGORIES))
    assert "projected_points" not in o and o["expected_games"] == 2.4 and o["week_value"] == 6.0


def test_the_best_weekly_lineup_counts_games_and_respects_positions():
    from fantasy.rules import Settings

    def p(pid, team, value, pos):
        return {"id": pid, "name": pid, "team": team, "value": value, "points": value, "availability": 1.0, "positions": pos}

    roster = [p("star", "NYK", 40, ["PG"]), p("busy", "BOS", 30, ["SG"]), p("busy_pg", "BOS", 31, ["PG"]),
              p("big", "NYK", 25, ["C"])]
    games = Counter({"NYK": 2, "BOS": 4})
    best = weekly.best_lineup(roster, ["PG", "C"], games, Settings(scoring=POINTS))
    assert set(best) == {"busy_pg", "big"}  # 31 x 4 beats 40 x 2 at point guard; only one center
    assert weekly.best_lineup(roster, ["PG", "SG", "C"], games, Settings(scoring=POINTS))


def test_search_ignores_accents_and_case():
    from fantasy.widgets import matching

    pool = [{"id": "1", "name": "Nikola Jokić", "team": "DEN", "positions": ["C"]},
            {"id": "2", "name": "Luka Dončić", "team": "LAL", "positions": ["PG"]}]
    assert [x["id"] for x in matching(pool, "jokic")] == ["1"] and [x["id"] for x in matching(pool, "DONCIC")] == ["2"]
