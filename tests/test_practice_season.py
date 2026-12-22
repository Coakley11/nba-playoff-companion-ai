"""A finished mock draft becomes a season against the computer teams (Baseball's simulator-to-league conversion)."""

import sys
from datetime import date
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
