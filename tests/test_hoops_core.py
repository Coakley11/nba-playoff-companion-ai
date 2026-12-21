import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from hoops_fixtures import fetch, load, provider  # noqa: E402

from hoops_core import provider as pv, season, teams  # noqa: E402
from hoops_core import win_probability as wp  # noqa: E402


def test_season_and_eastern_day():
    assert season.season_for(date(2026, 12, 20)) == "2026-27"
    assert season.season_for(date(2027, 6, 10)) == "2026-27"
    assert season.season_for(date(2099, 10, 1)) == "2099-00"
    assert season.eastern_today(datetime(2026, 12, 21, 3, tzinfo=timezone.utc)) == date(2026, 12, 20)


def test_phase_comes_from_the_schedule():
    games = provider().schedule("2026-27").data
    assert season.season_phase(date(2026, 12, 20), games) == "regular"
    assert season.season_phase(date(2026, 8, 20), games) == "offseason"


def test_thirty_teams():
    assert len(teams.TEAMS) == 30 == len(teams.BY_ID)
    assert teams.resolve("New York Knicks") == teams.resolve("nyk") == teams.resolve(1610612752)
    assert teams.resolve("Seattle") is None
    assert teams.nickname("POR") == "Trail Blazers"


def test_scoreboard_reads_live_clock_and_score():
    game = next(g for g in provider().scoreboard(date(2026, 12, 20)).data if g["game_id"] == "0022600407")
    assert (game["status"], game["period"], game["clock_seconds"]) == ("live", 4, 4.0)
    assert (game["away"]["score"], game["home"]["score"]) == (114, 116)


def test_unplayed_games_have_no_score():
    todo = [g for g in provider().schedule("2026-27").data if g["status"] == "scheduled"]
    assert todo and all(g["home"]["score"] is None for g in todo)


def test_cache_then_stale_copy_on_failure():
    now, down = [1000.0], [False]

    def flaky(endpoint, timeout, **params):
        if down[0]:
            raise TimeoutError("read timed out")
        return fetch(endpoint, timeout, **params)

    p = provider(fetch=flaky, clock=lambda: now[0])
    first = p.standings("2026-27")
    down[0] = True
    now[0] += 60
    assert p.standings("2026-27") is first
    now[0] += 5000
    late = p.standings("2026-27")
    assert late.stale and late.data == first.data and late.fetched_at == 1000.0 and "TimeoutError" in late.error


def test_failure_without_a_copy_is_no_data_and_does_not_hammer():
    calls = []

    def dead(endpoint, timeout, **params):
        calls.append(endpoint)
        raise TimeoutError("no")

    p = provider(fetch=dead, clock=lambda: 1000.0)
    assert not p.standings("2026-27").ok
    assert not p.schedule("2026-27").ok
    assert calls == ["LeagueStandingsV3"]


def test_snapshots_survive_a_restart(tmp_path):
    store = pv.SnapshotStore(tmp_path)
    saved = provider(snapshots=store, clock=lambda: 1000.0).schedule("2026-27").data

    def dead(*a, **k):
        raise TimeoutError("no")

    again = provider(fetch=dead, snapshots=store, clock=lambda: 9000.0).schedule("2026-27")
    assert again.stale and again.fetched_at == 1000.0 and again.data == saved


def test_empty_game_is_not_published_rather_than_zero():
    p = provider(fetch=lambda *a, **k: {"meta": {}, "boxScoreTraditional": None, "game": None})
    assert not p.box_score("x").ok and "not published" in p.box_score("x").error
    assert not p.play_by_play("x").ok


def test_box_and_play_by_play_agree_on_the_final_score():
    p = provider()
    box, last = p.box_score("0022600402").data, p.play_by_play("0022600402").data[-1]
    for side in ("home", "away"):
        assert sum(x["PTS"] for x in box[side]["players"]) == last[side]
    assert load("box")["boxScoreTraditional"]["gameId"] == "0022600402"


@pytest.mark.parametrize("lead", [-20, -3, 0, 3, 20])
def test_probability_moves_the_right_way(lead):
    early = wp.home_win_probability(0, lead=lead, seconds_left=2400)
    late = wp.home_win_probability(0, lead=lead, seconds_left=60)
    if lead == 0:
        assert early == late == 0.5
    else:
        assert abs(late - 0.5) > abs(early - 0.5) and (late > 0.5) == (lead > 0)


def test_probability_limits():
    assert wp.home_win_probability(0, lead=5, seconds_left=10) > 0.99
    assert wp.home_win_probability(0, lead=1, seconds_left=0) == 1.0
    assert 0.75 < wp.home_win_probability(0, lead=1, seconds_left=2) < 0.95
    assert wp.home_win_probability(9, lead=0, seconds_left=0) == 0.5
    assert wp.seconds_remaining(4, 30) == 30 and wp.seconds_remaining(1, 720) == 2880
    assert wp.seconds_remaining(5, 300) == 300
