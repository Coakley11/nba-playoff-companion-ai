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


def test_suggested_moves_help_the_lineup_and_keep_it_legal():
    from fantasy.trades import suggest_moves

    def p(pid, value, pos):
        return {"id": pid, "name": pid, "team": "NYK", "value": value, "points": value, "availability": 1.0, "positions": pos}

    settings = Settings(scoring=POINTS, slots=("PG", "C", "BN"))
    mine = [p("pg", 30, ["PG"]), p("c", 10, ["C"]), p("bench", 5, ["PG"])]
    free = [p("big", 25, ["C"]), p("guard", 12, ["PG"]), p("tiny", 1, ["C"])]
    moves = suggest_moves(mine, free, settings)
    assert moves[0]["add"]["id"] == "big" and moves[0]["drop"]["id"] in ("c", "bench") and moves[0]["gain"] == 15
    assert all(m["add"]["id"] != "tiny" for m in moves)  # never a move that does not help
    assert len({m["drop"]["id"] for m in moves}) == len(moves)


def test_player_comparison_marks_who_is_ahead():
    from fantasy.ui import compare_rows

    base = {"PTS": 20, "REB": 5, "AST": 5, "STL": 1, "BLK": 1, "FG3M": 2, "TOV": 3, "FGM": 8, "FGA": 16, "FTM": 4, "FTA": 5}
    a = {"name": "A", "stats": dict(base), "GP": 20, "value": 5.0}
    b = {"name": "B", "stats": {**base, "PTS": 25, "TOV": 1, "FTA": 0, "FTM": 0}, "GP": 18, "value": 6.0}
    rows = {r["Per game"]: r for r in compare_rows(a, b)}
    assert rows["Points"]["Ahead"] == "B" and rows["Turnovers"]["Ahead"] == "B" and rows["Rebounds"]["Ahead"] == ""
    assert rows["Free throw %"]["B"] == "-" and rows["Free throw %"]["Ahead"] == "" and rows["Games played"]["Ahead"] == "A"
    assert all(isinstance(r["A"], str) and isinstance(r["B"], str) for r in rows.values())  # the table needs one type
