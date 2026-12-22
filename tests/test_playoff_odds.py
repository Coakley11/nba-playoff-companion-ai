"""Playoff chances: simulated from the recorded 2026-27 season, and back-tested on 2025-26 in docs/2027/PLAYOFF_ODDS.md."""

import sys
from datetime import date
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from hoops_fixtures import provider  # noqa: E402

from hoops_core import playoff_odds as po  # noqa: E402

SEASON = provider().schedule("2026-27").data


def test_every_simulated_season_fills_the_bracket_exactly():
    odds = po.simulate(SEASON, sims=500)
    assert len(odds) == 30
    total = {k: sum(v[k] for v in odds.values()) for k in ("seed1", "top6", "playoffs", "title")}
    assert total == {"seed1": 2.0, "top6": 12.0, "playoffs": 16.0, "title": 1.0}
    for v in odds.values():
        assert 0 <= v["title"] <= v["playoffs"] and v["seed1"] <= v["top6"] <= v["playoffs"] <= 1


def test_better_teams_get_better_chances_and_runs_repeat():
    from hoops_core.standings import from_results

    table = {r["tricode"]: r for r in from_results(SEASON)}
    odds = po.simulate(SEASON, sims=500)
    for conference in ("East", "West"):
        rows = sorted((r for r in table.values() if r["conference"] == conference), key=lambda r: r["rank"])
        assert odds[rows[0]["tricode"]]["playoffs"] > odds[rows[-1]["tricode"]]["playoffs"]
    assert po.simulate(SEASON, sims=500) == odds


def test_nothing_is_simulated_once_the_regular_season_is_over():
    over = [g for g in provider().schedule("2025-26").data]
    assert po.simulate(over) == {}
    assert po.simulate([]) == {}


def test_a_team_out_of_reach_is_never_shown_as_certain():
    assert po.percent(1.0) == "over 99%" and po.percent(0.0) == "under 1%" and po.percent(0.456) == "46%"


def test_a_late_season_leader_is_near_certain_but_not_called_certain():
    season = provider().schedule("2025-26").data
    cut = date(2026, 4, 5)
    left = [dict(g, status="scheduled", home=dict(g["home"], score=None), away=dict(g["away"], score=None))
            if g["date"] >= cut else g for g in season if g["type"] == "regular"]
    odds = po.simulate(left, sims=500)
    best = max(odds.values(), key=lambda v: v["playoffs"])
    assert best["playoffs"] == 1.0 and po.percent(best["playoffs"]) == "over 99%"
    # Teams between 5% and 95% a week before the end. In the three play-in seasons of the 17-season back-test
    # (docs/2027/PLAYOFF_ODDS.md) the count was 8, 9 and 11; across all 16 usable seasons its standard deviation was
    # 2.9. The play-in keeps four teams a conference uncertain to the end, so the count is higher than before 2020-21
    # (0 to 7). Allowed: the play-in range widened by about one standard deviation each way. Below 5 would mean the
    # model has become overconfident; above 14, that it has stopped learning from the standings.
    in_doubt = sum(1 for v in odds.values() if 0.05 < v["playoffs"] < 0.95)
    assert 5 <= in_doubt <= 14


def test_comeback_rates_are_counted_from_this_seasons_quarter_scores():
    import json

    from hoops_core import comebacks
    from hoops_core.suppliers import balldontlie as bdl

    real = json.loads((Path(__file__).parent / "fixtures/balldontlie_games.json").read_text())["data"]
    done = [bdl.normalize(g) for g in real if g["status_state"] == "final"]
    assert comebacks.count(done) is None  # too few games: the dated table is used
    many = [dict(g, game_id=f"{g['game_id']}-{i}") for i in range(100) for g in done]
    table, sample = comebacks.count(many)
    assert sample == f"in {len(many)} games this season, through December 20"
    assert sum(games for (q, *_), (games, _) in table.items() if q == 3) <= len(many)
    line = comebacks.sentence(1, 7, (table, sample))
    assert line.endswith(f"{sample}.") or line == ""
    assert "through December 8" in comebacks.sentence(3, 12)


def test_what_a_game_means_averages_back_to_todays_chance():
    left = [g for g in SEASON if g["type"] == "regular" and g["status"] != "final" and not g.get("postponed")]
    ids = [g["game_id"] for g in left[:6]]
    odds, swing = po.simulate(SEASON, sims=800), po.swings(SEASON, ids, sims=800)
    assert set(swing) == set(ids)
    for gid, s in swing.items():
        q = s["home_share"]
        for team in ("NYK", s["home"], s["away"]):
            assert abs(q * s["if_home"][team] + (1 - q) * s["if_away"][team] - odds[team]["playoffs"]) < 1e-9
        # a team's own win helps it (allowing for simulation noise: two standard errors)
        for team, sign in ((s["home"], 1), (s["away"], -1)):
            assert sign * (s["if_home"][team] - s["if_away"][team]) >= -2 * s["se"][team]
            assert 0 <= s["se"][team] < 0.1
    big = po.swings(SEASON, ids, sims=4000)  # with the full simulation, own games clearly matter on average
    gains = [s["if_home"][s["home"]] - s["if_away"][s["home"]] for s in big.values()]
    assert sum(gains) / len(gains) > 0
    assert po.swings(SEASON, ["no-such-game"], sims=200) == {}
