import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from hoops_fixtures import fetch, load, provider  # noqa: E402

from hoops_core import comebacks, season, standings, suppliers, teams  # noqa: E402
from hoops_core import provider as pv  # noqa: E402
from hoops_core import win_probability as wp  # noqa: E402
from hoops_core.suppliers import balldontlie as bdl  # noqa: E402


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
    saved = provider(fetch=fetch, snapshots=store, clock=lambda: 1000.0).schedule("2026-27").data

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
    assert load("box_0022600402")["boxScoreTraditional"]["gameId"] == "0022600402"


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


def test_recorded_data_is_always_marked_and_never_saved(tmp_path):
    p = provider(snapshots=pv.SnapshotStore(tmp_path))
    item = p.schedule("2026-27")
    assert item.recorded and p.recorded and not list(tmp_path.iterdir())
    assert p.now().isoformat() == "2026-12-21T03:42:00+00:00"
    assert not p.scoreboard(date(2026, 12, 1)).ok


def test_worked_out_standings_match_the_official_season():
    p = provider()
    official = {r["tricode"]: r for r in p.standings("2025-26").data}
    ours = standings.from_results(p.schedule("2025-26").data)
    assert len(ours) == 30
    for r in ours:
        o = official[r["tricode"]]
        assert (r["wins"], r["losses"], r["games_back"]) == (o["wins"], o["losses"], o["games_back"])
        assert abs(r["rank"] - o["rank"]) <= 1  # only the order of tied teams differs


GAME = {"id": 7, "date": "2026-12-20", "status": "4th Qtr", "status_state": "in_progress", "period": 4, "time": "3:44",
        "postseason": False, "postponed": False, "home_team_score": 100, "visitor_team_score": 98,
        "datetime": "2026-12-21T00:30:00.000Z", "home_q1": 30, "home_q2": 25, "home_q3": 25, "home_q4": 20,
        "home_ot1": None, "visitor_q1": 20, "visitor_q2": 28, "visitor_q3": 30, "visitor_q4": 20, "visitor_ot1": None,
        "ist_stage": None, "home_team": {"abbreviation": "NYK"}, "visitor_team": {"abbreviation": "BOS"}}


def test_balldontlie_games_take_the_shared_shape():
    g = bdl.normalize(GAME)
    ours = provider().scoreboard(date(2026, 12, 20)).data[0]
    assert set(ours) <= set(g) and set(ours["home"]) == set(g["home"])
    assert (g["status"], g["clock_seconds"], g["home"]["score"], g["away"]["periods"]) == ("live", 224, 100, [20, 28, 30, 20])
    before = bdl.normalize({**GAME, "status_state": "scheduled", "period": 0, "time": " ", "home_team_score": 0})
    assert before["status"] == "scheduled" and before["home"]["score"] is None
    half = bdl.normalize({**GAME, "status": "Halftime", "period": 2, "time": ""})
    assert half["clock_seconds"] == 0.0
    assert bdl.normalize({**GAME, "status_state": "final"})["status"] == "final"
    assert bdl.normalize({**GAME, "status_state": "postponed", "period": 0})["postponed"]


def test_balldontlie_pages_and_background_loading():
    pages = {None: {"data": [GAME], "meta": {"next_cursor": 9}}, "9": {"data": [{**GAME, "id": 8}], "meta": {}}}
    seen = []

    def get(url, key, params):
        seen.append(dict(params))
        return pages[dict(params).get("cursor")]

    s = bdl.BallDontLieSupplier("k", get=get, limiter=bdl.RateLimiter(sleep=lambda x: None))
    hub = pv.DataHub(s, None)
    first = hub.schedule("2026-27")
    for _ in range(200):
        if hub.schedule("2026-27").ok:
            break
        import time

        time.sleep(0.01)
    assert first.ok or first.loading
    assert [g["game_id"] for g in hub.schedule("2026-27").data] == ["bdl-7", "bdl-8"]
    assert seen[0]["seasons[]"] == "2026" and len(seen) == 2
    assert not hub.offers("franchise") and hub.offers("standings")
    assert "does not offer" in hub.player_totals("2026-27").error


def test_rate_limit_leaves_room_for_live_scores():
    now = [0.0]

    def sleep(s):
        now[0] += s

    r = bdl.RateLimiter(5, clock=lambda: now[0], sleep=sleep)
    for _ in range(3):
        r.wait(background=True)
    r.wait()
    r.wait()
    assert now[0] == 0
    r.wait()
    assert now[0] >= 60


def test_supplier_is_a_setting(monkeypatch):
    for k in ("DATA_SUPPLIER", "PLAYER_SUPPLIER", "BALLDONTLIE_KEY"):
        monkeypatch.delenv(f"HOOPS_{k}", raising=False)
    assert [s.name for s in suppliers.configured()] == ["nba_stats", "nba_stats"]
    monkeypatch.setenv("HOOPS_BALLDONTLIE_KEY", "k")
    games, players = suppliers.configured()
    assert games.name == "balldontlie" and players is None
    monkeypatch.setenv("HOOPS_DATA_SUPPLIER", "recorded")
    assert suppliers.configured()[0].recorded
    monkeypatch.setenv("HOOPS_DATA_SUPPLIER", "nonsense")
    with pytest.raises(ValueError):
        suppliers.configured()


def test_live_scores_are_remembered_for_momentum():
    boards = [load("scoreboard"), load("scoreboard")]
    boards[1]["scoreboard"]["games"][7]["homeTeam"]["score"] = 118
    now = [0.0]
    p = provider(fetch=lambda *a, **k: boards[0 if now[0] < 100 else 1], clock=lambda: now[0])
    p.scoreboard(date(2026, 12, 20))
    p.scoreboard(date(2026, 12, 20))
    now[0] = 200.0
    p.scoreboard(date(2026, 12, 20))
    assert [e["home"] for e in p.trail("0022600407")] == [116, 118]


def test_comebacks_are_only_quoted_with_enough_games():
    assert "4 of 61" in comebacks.sentence(3, 12)
    assert comebacks.sentence(1, 25) == "" and comebacks.sentence(3, 0) == ""
