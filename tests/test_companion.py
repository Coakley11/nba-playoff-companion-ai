import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from hoops_fixtures import provider  # noqa: E402

from companion import briefing, facts, game_story, legacy, profile  # noqa: E402

NOW = datetime(2026, 12, 21, 3, 42, tzinfo=timezone.utc)  # 10:42 pm ET, December 20
P = provider()
SCHEDULE, STANDINGS = P.schedule("2026-27").data, P.standings("2026-27").data
LAST = P.schedule("2025-26").data
BOARD = P.scoreboard(date(2026, 12, 20)).data
GAMES = briefing.merge_board(SCHEDULE, BOARD)


def brief(team, now=NOW, games=GAMES):
    return briefing.build(team, games, STANDINGS, now)


def text(b):
    return " ".join(x.text for x in b.lines)


def test_profile_round_trip_and_bad_input():
    p = profile.from_state({"team": "BOS", "players": ["1628369", "1628369", "x"], "interests": ["Nope", "Injuries"]})
    assert (p.team, p.players, p.interests) == ("BOS", ["1628369"], ["Injuries"])
    assert profile.from_state(p.to_state()) == p
    assert profile.from_state(None, default_team="Boston Celtics").team == "BOS"
    assert profile.from_state("junk").team == "NYK"


def test_results_match_official_records():
    for team in ("NYK", "BOS"):
        row = next(r for r in STANDINGS if r["tricode"] == team)
        rows = facts.results(SCHEDULE, team)
        won = sum(r["margin"] > 0 for r in rows)
        assert abs(won - row["wins"]) <= 1 and abs(len(rows) - won - row["losses"]) <= 1


def test_live_mode_uses_the_live_clock():
    b = brief("BOS")
    assert b.mode == "live" and b.headline == "Celtics 116, Pistons 114"
    assert "up 2 with 4.0 seconds left" in text(b)
    assert b.home_prob > 0.95
    d = brief("DET")
    assert d.headline == "Pistons 114, Celtics 116" and "down 2" in text(d)


def test_an_unfinished_game_is_never_certain():
    assert [briefing.chance_text(p) for p in (0.999, 0.001, 0.984)] == ["over 99%", "under 1%", "98%"]
    assert "100%" not in text(brief("BOS")) and "0% chance" not in text(brief("DET")).replace("10%", "")


def test_postgame_mode():
    b = brief("PHX")
    assert b.mode == "postgame" and b.headline.startswith("Suns win, 105-96 at the Grizzlies")
    assert "Next:" in text(b)


def test_pregame_and_off_day_modes():
    nxt = facts.upcoming(SCHEDULE, "NYK", NOW)[0]
    soon = brief("NYK", nxt["tip_utc"] - timedelta(hours=3))
    assert soon.mode == "pregame" and soon.headline.startswith("Game day: Knicks") and soon.keys
    assert 0.05 < soon.home_prob < 0.95 and "Daniel AI estimate" in text(soon)
    early = [g for g in GAMES if g["status"] == "final" and g["date"] < date(2026, 10, 26)] + [nxt]
    few = brief("NYK", nxt["tip_utc"] - timedelta(hours=3), early)
    assert few.home_prob is None  # too few games to estimate from
    gap = brief("NYK", datetime(2026, 12, 20, 12, tzinfo=timezone.utc))
    assert gap.mode == "off_day" and gap.headline.startswith("Next up")


def test_no_data_invents_nothing():
    b = briefing.build("NYK", [], [], NOW)
    assert b.mode == "no_games" and not b.lines and not b.keys and b.home_prob is None


def test_pregame_estimate_ignores_later_games():
    game = facts.upcoming(SCHEDULE, "NYK", NOW)[0]
    early = {**game, "date": date(2026, 10, 1)}
    assert facts.pregame_estimate(SCHEDULE, early)["sample"] == 0


def test_conference_outlook_gap():
    top = facts.conference_outlook(STANDINGS, "BOS")
    assert top["zone"] == "playoff" and top["vs_six_line"] >= 0
    for r in STANDINGS:
        o = facts.conference_outlook(STANDINGS, r["tricode"])
        assert o["zone"] != "outside" or o["vs_ten_line"] <= 0


def test_runs_lead_changes_and_turning_points():
    def ev(h, a, t):
        return {"period": 1, "clock_seconds": t, "home": h, "away": a}

    e = [ev(2, 0, 700), ev(2, 3, 680), ev(4, 3, 660), ev(6, 3, 640), ev(9, 3, 620), ev(11, 3, 600)]
    assert game_story.lead_changes(e) == 2
    assert game_story.largest_leads(e) == (8, 1)
    assert [(r["side"], r["points"]) for r in game_story.scoring_runs(e)] == [("home", 9)]
    assert game_story.active_run(e)["points"] == 9
    assert game_story.active_run([]) is None
    real = P.play_by_play("0022600402").data
    points = game_story.turning_points(real, 0)
    assert len(points) == 3 and points == sorted(points, key=lambda s: s["at"])
    assert game_story.clock_text(5, 61) == "OT 1:01"


def test_brunson_official_climb():
    rows = P.franchise("NYK", playoffs=True).data
    me = next(r for r in rows if r["name"] == "Jalen Brunson")
    c = legacy.climb(rows, me["player_id"], "PTS")
    assert (c["rank"], c["total"], c["games"]) == (3, 1796, 61)
    assert [(t["name"], t["needed"]) for t in c["next"]] == [("Walt Frazier", 132), ("Patrick Ewing", 992)]
    assert c["next"][0]["games_away"] == 5


def test_ties_share_a_rank_and_unrecorded_stats_are_left_out():
    def r(i, pts, blk=None):
        return {"player_id": str(i), "name": f"P{i}", "PTS": pts, "BLK": blk, "GP": 10, "active": False}

    rows = [r(1, 50), r(2, 50), r(3, 40, 0)]
    assert [x["rank"] for x in legacy.leaderboard(rows, "PTS")] == [1, 1, 3]
    assert len(legacy.leaderboard(rows, "BLK")) == 1
    assert legacy.climb(rows, "3", "BLK")["next"] == []


def test_official_totals_replace_hand_entered_ones():
    rows = P.franchise("NYK", playoffs=True).data
    out = legacy.with_official_totals([{"name": "Jalen Brunson", "pts": 760, "why": "w"}, {"name": "Nobody", "pts": 5}], rows)
    assert (out[0]["pts"], out[0]["official"], out[0]["why"]) == (1796, True, "w")
    assert (out[1]["pts"], out[1]["official"]) == (5, False)


def live_game(us, them, period, clock, quarters_us, quarters_them):
    g = next(g for g in GAMES if g["game_id"] == "0022600407")
    return {**g, "status": "live", "period": period, "clock_seconds": clock,
            "home": {**g["home"], "score": us, "periods": quarters_us},
            "away": {**g["away"], "score": them, "periods": quarters_them}}


def test_a_losing_team_gets_honest_encouragement():
    def say(*a, **k):
        g = live_game(*a)
        return text(briefing.build("BOS", GAMES, STANDINGS, NOW, focus=g, **k))

    close = say(80, 84, 4, 700.0, [20, 30, 29, 1], [22, 30, 30, 2])
    assert "very much a game" in close and "Teams down 1 to 4 after three quarters" in close
    gone = say(70, 95, 4, 300.0, [20, 20, 20, 10], [30, 30, 25, 10])
    assert "rare comeback" in gone and "0 of 62" in gone and "very much a game" not in gone
    assert "What it takes: outscore the Pistons by 26" in gone


def test_momentum_comes_from_seen_scores():
    ev = [{"period": 3, "clock_seconds": c, "home": h, "away": a} for c, h, a in ((600, 60, 70), (480, 66, 70), (360, 74, 72))]
    assert game_story.recent_swing(ev) == {"home": 14, "away": 2, "seconds": 240}
    assert game_story.recent_swing(ev[:1]) is None
    assert game_story.recent_swing([ev[0], {**ev[0], "clock_seconds": 550}]) is None
    g = live_game(74, 72, 3, 360.0, [20, 30, 24], [30, 30, 12])
    out = text(briefing.build("BOS", GAMES, STANDINGS, NOW, focus=g, events=ev))
    assert "the Celtics have won the last 4 minutes of play 14-2" in out


def test_playoffs_and_offseason_with_the_real_2026_postseason():
    s = facts.playoff_series(LAST, "NYK")
    assert [(x["opponent"], x["wins"], x["losses"]) for x in s] == [("ATL", 4, 2), ("PHI", 4, 0), ("CLE", 4, 0), ("SAS", 4, 1)]
    assert s[-1]["round"] == "NBA Finals"
    summer = briefing.build("NYK", LAST, [], datetime(2026, 7, 10, tzinfo=timezone.utc))
    assert summer.mode == "offseason" and "won the NBA championship" in text(summer)
    before = [g for g in LAST if g["date"] < date(2026, 6, 8)] + [
        {**g, "status": "scheduled", "home": {**g["home"], "score": None}, "away": {**g["away"], "score": None}}
        for g in LAST if g["date"] >= date(2026, 6, 8)]
    during = briefing.build("NYK", before, STANDINGS, datetime(2026, 6, 8, 12, tzinfo=timezone.utc))
    assert "NBA Finals: " in text(during) and "Playoff picture" not in text(during)
    fall = [{**g, "status": "scheduled", "home": {**g["home"], "score": None}, "away": {**g["away"], "score": None}}
            for g in SCHEDULE]
    b = briefing.build("CHA", fall, [], datetime(2026, 9, 1, tzinfo=timezone.utc), last_season=("2025-26", LAST))
    assert b.mode == "offseason" and "until the Hornets season opener" in b.headline and "in 2025-26" in text(b)


def test_every_team_has_a_briefing_in_every_phase():
    from hoops_core.teams import TEAMS

    for t in TEAMS:
        for games, now in ((GAMES, NOW), (LAST, datetime(2026, 7, 10, tzinfo=timezone.utc)),
                           (LAST, datetime(2026, 4, 22, 23, tzinfo=timezone.utc))):
            b = briefing.build(t, games, STANDINGS, now)
            assert b.headline and b.lines, (t, now)


def test_legacy_watch_counts_from_official_totals():
    calls = legacy.close_calls(P.franchise("NYK", playoffs=True).data, True)
    assert any(c["text"] == "Jalen Brunson needs 132 more to pass Walt Frazier for No. 2 in franchise playoff points."
               for c in calls)
    assert all(1 <= c["games"] <= 6 for c in calls)
