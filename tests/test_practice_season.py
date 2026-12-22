"""A finished mock draft becomes a season against the computer teams (Baseball's simulator-to-league conversion)."""

import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from fantasy import draft as dr  # noqa: E402
from fantasy import league as lg  # noqa: E402
from fantasy import practice_season as ps  # noqa: E402
from fantasy import season  # noqa: E402
from fantasy import store as fs  # noqa: E402
from fantasy.rules import Settings  # noqa: E402
from fantasy.trades import lineup_value  # noqa: E402
from fantasy.valuation import build_pool  # noqa: E402
from fantasy.ui import compact, unfinished  # noqa: E402
from hoops_core.suppliers.practice import PracticeSupplier  # noqa: E402

TODAY, LAST = date(2026, 12, 22), date(2027, 4, 11)


def finished(teams=6):
    totals = PracticeSupplier(today=lambda: TODAY).player_totals("2026-27")
    settings = Settings()
    order = [{"id": "me", "name": "Your team"}] + [{"id": f"cpu{i}", "name": f"Computer {i}", "auto": True}
                                                   for i in range(1, teams)]
    draft = dr.new_draft(order, build_pool(totals, settings, teams=teams), settings)
    dr.start(draft, 0)
    for t in draft["teams"]:
        t["auto"] = True  # let the computer draft for "me" too, quickly
    while draft["status"] != dr.COMPLETE:
        draft["deadline"] = 0
        dr.advance(draft, 1)
    return draft


def test_a_finished_draft_becomes_a_season_with_the_same_rosters():
    draft = finished()
    league = ps.from_draft(compact(draft, "x"), "me", "You", "My team", TODAY, LAST, 0)
    mine = league["members"]["me"]["team"]
    assert league["status"] == lg.ACTIVE and league["practice_season"] and len(league["teams"]) == 6
    assert sorted(league["rosters"][mine]) == sorted(p["player_id"] for p in draft["picks"] if p["team_id"] == "me")
    assert lg.computer_teams(league) == set(league["teams"]) - {mine}
    assert league["start"] == "2026-12-28" and len(league["schedule"]) >= 10
    assert league["settings"]["playoff_teams"] == 4


def test_only_a_finished_draft_converts():
    draft = finished(4)
    half = unfinished({**draft, "status": dr.LIVE, "picks": draft["picks"][:5], "deadline": 10.0}, "x")
    with pytest.raises(lg.LeagueError, match="finished"):
        ps.from_draft(half, "me", "You", "My team", TODAY, LAST, 0)
    with pytest.raises(lg.LeagueError, match="not enough of the NBA season"):
        ps.from_draft(compact(draft, "x"), "me", "You", "My team", date(2027, 4, 10), LAST, 0)


def test_computer_teams_accept_only_trades_that_clearly_help_them():
    draft = finished(4)
    league = ps.from_draft(compact(draft, "x"), "me", "You", "My team", TODAY, LAST, 0)
    players = {p["id"]: p for p in draft["pool"]}
    mine, cpu = league["members"]["me"]["team"], sorted(lg.computer_teams(league))[0]
    worst_mine = min(league["rosters"][mine], key=lambda p: players[p]["value"])
    best_mine = max(league["rosters"][mine], key=lambda p: players[p]["value"])
    best_cpu = max(league["rosters"][cpu], key=lambda p: players[p]["value"])
    worst_cpu = min(league["rosters"][cpu], key=lambda p: players[p]["value"])
    poor = lg.propose_trade(league, "me", cpu, [worst_mine], [best_cpu], 0)
    generous = lg.propose_trade(league, "me", cpu, [best_mine], [worst_cpu], 0)
    assert season.due(league, TODAY, 1)
    gain = season._computer_gain(league)
    lg.answer_for_computers(league, players, 1, gain)
    status = {t["id"]: t["status"] for t in league["trades"]}
    assert status[poor] == "declined"
    before = [players[p] for p in league["rosters"][cpu]]
    assert status[generous] in ("accepted", "declined")
    if status[generous] == "accepted":
        assert best_mine in league["rosters"][cpu]
    assert lineup_value(before, Settings()) >= 0


def test_the_season_lives_in_the_accounts_own_state_and_can_be_replaced_or_ended():
    state = {}
    draft = finished(4)
    one = ps.from_draft(compact(draft, "x"), "me", "You", "My team", TODAY, LAST, 0)
    ps.begin(state, one)
    store = ps.SessionStore(state)
    assert ps.current(store)["id"] == one["id"] and store.for_member("me")[0]["id"] == one["id"]
    fs.update(store, "league", one["id"], lambda d: d["log"].append({"at": 1, "text": "hi", "users": None}))
    assert ps.current(store)["revision"] == 2
    assert not store.save_if_revision("league", one["id"], {**one, "revision": 9}, 1)  # stale write refused
    two = ps.from_draft(compact(draft, "y"), "me", "You", "My team", TODAY, LAST, 0)
    ps.begin(state, two)
    assert [d["id"] for d in store.for_member("me")] == [two["id"]]
    ps.end(state)
    assert ps.current(ps.SessionStore(state)) is None


def test_saved_finished_drafts_replace_their_autosaved_copy():
    draft = finished(4)
    draft["save_id"] = "draft-1"
    auto = unfinished({**draft, "status": dr.LIVE, "picks": draft["picks"][:3], "deadline": 10.0}, "a")
    done = compact(draft, "b")
    assert auto["id"] == done["id"] == "draft-1" and done["settings"] == draft["settings"]
    assert auto["state"]["picks"] is not draft["picks"]  # the saved copy never shares lists with the live draft


def test_the_season_button_waits_briefly_for_a_calendar_that_is_still_loading():
    from fantasy import practice_season_ui as ui
    from hoops_core.sourced import Sourced

    class Source:
        calls = 0

        def schedule(self, season):
            Source.calls += 1
            if Source.calls < 3:
                return Sourced(None, None, "x", loading=True)
            return Sourced([{"date": LAST, "type": "regular"}, {"date": date(2027, 4, 20), "type": "playoffs"}], 1.0, "x")

    assert ui._last_day(Source(), TODAY, wait=5) == LAST

    class Down:
        def schedule(self, season):
            return Sourced(None, None, "x", error="down")

    assert ui._last_day(Down(), TODAY, wait=5) is None  # a failure is not waited on


def test_the_usual_last_day_matches_recent_seasons():
    assert [ps.usual_last_day(s) for s in ("2023-24", "2024-25", "2025-26", "2026-27")] == [
        date(2024, 4, 14), date(2025, 4, 13), date(2026, 4, 12), date(2027, 4, 11)]


def test_an_estimated_calendar_is_corrected_when_the_real_one_loads_without_touching_played_weeks():
    draft = finished(4)
    league = ps.from_draft(compact(draft, "x"), "me", "You", "My team", TODAY, LAST, 0)
    league["calendar_estimated"] = True
    before = len(league["schedule"])
    first_weeks = [list(w) for w in league["schedule"][:3]]
    league["results"] = [{"week": 1}, {"week": 2}, {"week": 3}]
    note = ps.correct_calendar(league, date(2027, 3, 28))  # two weeks shorter than the estimate
    assert "calendar_estimated" not in league and league["calendar_last_day"] == "2027-03-28"
    assert len(league["schedule"]) == before - 2 and "weeks" in note
    assert [list(w) for w in league["schedule"][:3]] == first_weeks
    assert ps.correct_calendar(league, date(2027, 3, 1)) is None  # nothing estimated any more


def test_an_estimated_calendar_never_cuts_weeks_already_played():
    draft = finished(4)
    league = ps.from_draft(compact(draft, "x"), "me", "You", "My team", TODAY, LAST, 0)
    league["calendar_estimated"] = True
    before = len(league["schedule"])
    league["results"] = [{"week": w} for w in range(1, before + 1)]
    assert ps.correct_calendar(league, date(2027, 2, 1)) is None
    assert len(league["schedule"]) == before and "calendar_estimated" not in league


def test_simulated_games_are_repeatable_realistic_and_follow_the_calendar():
    from fantasy import simulate

    star = {"id": "p1", "name": "A", "team": "BOS", "availability": 1.0,
            "stats": {"PTS": 27.0, "REB": 8.0, "AST": 5.0, "STL": 1.2, "BLK": 0.6, "TOV": 3.0, "FGM": 9.5,
                      "FGA": 19.5, "FG3M": 3.0, "FTM": 5.0, "FTA": 6.0}}
    bench = {**star, "id": "p2", "availability": 0.0}
    game = lambda d, h, a: {"type": "regular", "date": d, "home": {"tricode": h}, "away": {"tricode": a}}  # noqa: E731
    cal = [game(date(2027, 1, 4), "BOS", "NYK"), game(date(2027, 1, 6), "MIA", "BOS"), game(date(2027, 1, 20), "BOS", "LAL")]
    week = simulate.week_lines([star, bench], cal, date(2027, 1, 4), date(2027, 1, 10))
    assert [r["date"] for r in week] == [date(2027, 1, 4), date(2027, 1, 6)]  # his games only; p2 never plays
    assert week == simulate.week_lines([star, bench], cal, date(2027, 1, 4), date(2027, 1, 10))
    assert all(r["simulated"] and r["game_id"].startswith("simulated-") for r in week)
    many = [simulate.line(star, date(2027, 1, 1) + timedelta(days=i)) for i in range(300)]
    for s in many:
        assert s["FGM"] <= s["FGA"] and s["FTM"] <= s["FTA"] and s["FG3M"] <= s["FGM"]
        assert s["PTS"] == 2 * (s["FGM"] - s["FG3M"]) + 3 * s["FG3M"] + s["FTM"]
    assert 22 < sum(s["PTS"] for s in many) / 300 < 32  # near his average
    assert simulate.week_lines([star], cal, date(2027, 2, 15), date(2027, 2, 21)) == []  # no games that week
    assert len(simulate.week_lines([star], None, date(2027, 2, 15), date(2027, 2, 21))) in (3, 4)  # no calendar


def test_computer_teams_pick_up_a_clearly_better_free_agent_at_most_once_a_week():
    from fantasy.lineup import roster_fits

    draft = finished(4)
    league = ps.from_draft(compact(draft, "x"), "me", "You", "My team", TODAY, LAST, 0)
    settings = Settings()
    players = {p["id"]: dict(p) for p in build_pool(PracticeSupplier(today=lambda: TODAY).player_totals("2026-27"),
                                                   settings, teams=4, min_games=1)}
    mine = league["members"]["me"]["team"]
    cpu = sorted(lg.computer_teams(league))[0]
    weak = league["rosters"][cpu][0]
    players[weak]["value"] = -50.0  # say he has collapsed
    before_mine = list(league["rosters"][mine])
    assert lg.computer_pickups(league, players, 0, 1, 0.5) >= 1
    assert weak not in league["rosters"][cpu] and len(league["rosters"][cpu]) == len(settings.slots)
    assert roster_fits([players[p] for p in league["rosters"][cpu]], settings.slots)
    assert league["rosters"][mine] == before_mine  # never your team
    assert weak in league["waived"] and "dropped" in league["log"][-1]["text"]
    assert lg.computer_pickups(league, players, 0, 1, 0.5) == 0  # once a week
    assert lg.computer_pickups(league, players, 0, 2, 1000.0) == 0  # nobody clearly better


def test_computer_teams_offer_you_trades_that_help_them_without_robbing_you():
    from fantasy.trades import lineup_value

    draft = finished(4)
    league = ps.from_draft(compact(draft, "x"), "me", "You", "My team", TODAY, LAST, 0)
    settings = Settings()
    players = {p["id"]: dict(p) for p in build_pool(PracticeSupplier(today=lambda: TODAY).player_totals("2026-27"),
                                                   settings, teams=4, min_games=1)}
    mine = league["members"]["me"]["team"]
    cpu = sorted(lg.computer_teams(league))[1 % 3]  # the team whose turn it is in week 1
    marker = league["rosters"][cpu][-1]
    _, wanted = min((abs(players[a]["value"] - players[b]["value"]), a) for a in league["rosters"][mine]
                    for b in league["rosters"][cpu][:-1] if set(players[a]["positions"]) & set(players[b]["positions"]))

    def value(ps):  # the computer team badly wants `wanted`; nothing changes for you
        ids = {p["id"] for p in ps}
        return 2.0 if wanted in ids and marker in ids else 0.0

    before = {t: list(r) for t, r in league["rosters"].items()}
    assert lg.computer_offers(league, players, 0, 1, value, 0.5) == 1
    offer = league["trades"][-1]
    assert offer["from"] == cpu and offer["to"] == mine and offer["get"] == [wanted] and offer["computer"]
    assert offer["give"][0] != marker and abs(players[offer["give"][0]]["value"] - players[wanted]["value"]) <= 1.5
    assert league["rosters"] == before and "sent you a trade offer" in league["log"][-1]["text"]
    assert lg.computer_offers(league, players, 0, 1, value, 0.5) == 0  # once a week
    assert lg.computer_offers(league, players, 0, 2, value, 0.5) == 0  # never a second while one is open
    lg.answer_trade(league, "me", offer["id"], True, players, 1)
    assert wanted in league["rosters"][cpu] and offer["give"][0] in league["rosters"][mine]
    fresh = ps.from_draft(compact(draft, "x"), "me", "You", "My team", TODAY, LAST, 0)
    real = lambda ps: lineup_value(ps, settings)  # noqa: E731
    assert lg.computer_offers(fresh, players, 0, 1, real, 1000.0) == 0  # nothing clears a huge margin
