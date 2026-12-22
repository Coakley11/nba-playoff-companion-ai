"""FAAB waivers and auction drafts: virtual budgets, the usual rules, and the standard formats left unchanged."""

import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from fantasy import auction as au  # noqa: E402
from fantasy import draft as dr  # noqa: E402
from fantasy import league as lg  # noqa: E402
from fantasy import rooms  # noqa: E402
from fantasy import store as fs  # noqa: E402
from fantasy.rules import POINTS, Settings  # noqa: E402

DAY = lg.DAY
PLAYERS = {f"p{i}": {"name": f"P{i}", "positions": ["PG", "SG", "SF", "PF", "C"], "value": 50 - i} for i in range(60)}
SLOTS = ("G", "C", "UTIL", "BN")


def league(waivers="faab", n=3):
    s = Settings(scoring=POINTS, slots=SLOTS, playoff_teams=2, waivers=waivers, faab_budget=100)
    g = lg.create("Test", "u0", "User 0", "Team 0", s, n, 0)
    for i in range(1, n):
        lg.join(g, f"u{i}", f"User {i}", f"Team {i}", g["code"], 0)
    lg.finish_draft(g, "u0", {g["members"][f"u{i}"]["team"]: [f"p{i * 4 + k}" for k in range(3)] for i in range(n)},
                    3, 0)
    g["waived"]["p50"] = 10 * DAY  # on waivers until day 10
    return g


def team(g, i):
    return g["members"][f"u{i}"]["team"]


# --- FAAB ----------------------------------------------------------------------------------------------------

def test_the_highest_blind_bid_wins_and_pays_its_bid():
    g = league()
    lg.claim(g, "u0", "p50", None, 1, bid=10)
    lg.claim(g, "u1", "p50", None, 2, bid=25)
    lg.claim(g, "u2", "p50", None, 3, bid=5)
    assert len(lg.view_for(g, "u0")["claims"]) == 1  # bids stay private
    assert lg.process_waivers(g, PLAYERS, 11 * DAY) == 1
    assert "p50" in g["rosters"][team(g, 1)] and lg.budget_left(g, team(g, 1)) == 75
    assert lg.budget_left(g, team(g, 0)) == 100 and lg.budget_left(g, team(g, 2)) == 100
    assert any("for $25 of waiver budget" in e["text"] for e in g["log"])


def test_equal_bids_go_by_waiver_priority():
    g = league()
    first = g["priority"][0]
    users = {team(g, i): f"u{i}" for i in range(3)}
    for i, t in enumerate(reversed(g["priority"])):
        lg.claim(g, users[t], "p50", None, i, bid=7)
    lg.process_waivers(g, PLAYERS, 11 * DAY)
    assert "p50" in g["rosters"][first] and g["priority"][-1] == first


def test_bid_rules_and_a_bid_beyond_what_is_left_fails_when_processed():
    g = league()
    before = copy.deepcopy(g)
    for bad in (-1, 101, 2.5, True):
        with pytest.raises(lg.LeagueError, match="whole number from 0 to 100"):
            lg.claim(g, "u0", "p50", None, 1, bid=bad)
    assert g == before
    lg.claim(g, "u0", "p50", None, 1, bid=60)
    g["spent"] = {team(g, 0): 50}  # spent elsewhere since the claim
    lg.process_waivers(g, PLAYERS, 11 * DAY)
    assert "p50" not in g["rosters"][team(g, 0)]
    assert any("not enough waiver budget" in e["text"] for e in g["log"] if e["users"] == ["u0"])


def test_a_zero_bid_is_allowed_and_priority_leagues_refuse_bids():
    g = league()
    lg.claim(g, "u0", "p50", None, 1, bid=0)
    lg.process_waivers(g, PLAYERS, 11 * DAY)
    assert "p50" in g["rosters"][team(g, 0)] and lg.budget_left(g, team(g, 0)) == 100
    p = league("priority")
    with pytest.raises(lg.LeagueError, match="waiver priority, not bids"):
        lg.claim(p, "u0", "p50", None, 1, bid=5)
    lg.claim(p, "u0", "p50", None, 1)  # the standard format is unchanged
    lg.process_waivers(p, PLAYERS, 11 * DAY)
    assert "p50" in p["rosters"][team(p, 0)] and "spent" not in p


def test_settings_validate_budgets():
    with pytest.raises(ValueError):
        Settings(waivers="cash")
    with pytest.raises(ValueError):
        Settings(faab_budget=5)
    with pytest.raises(ValueError):
        Settings(draft_type="linear")
    assert Settings.from_state({"scoring": POINTS}).waivers == "priority"  # leagues saved earlier keep priority


# --- auction -------------------------------------------------------------------------------------------------

POOL = [{"id": f"p{i}", "name": f"P{i}", "positions": ["PG", "SG", "SF", "PF", "C"], "rank": i + 1,
         "value": round(40 - i * 0.6, 2), "team": "NYK"} for i in range(60)]


def auction(people=1, computers=3, budget=60):
    settings = Settings(scoring=POINTS, slots=SLOTS, playoff_teams=2, draft_type="auction", auction_budget=budget)
    teams = [{"id": f"h{i}", "name": f"Person {i}"} for i in range(people)]
    teams += [{"id": f"c{i}", "name": f"Computer {i}", "auto": True} for i in range(computers)]
    d = au.new_auction(teams, copy.deepcopy(POOL), settings)
    au.start(d, 0)
    return d


def test_the_nominator_opens_and_the_top_bid_buys_when_the_clock_runs_out():
    d = auction(people=2, computers=0)
    au.nominate(d, "h0", "p0", 3, 1)
    with pytest.raises(dr.DraftError, match="still open"):
        au.nominate(d, "h0", "p1", 1, 1)
    with pytest.raises(dr.DraftError, match="Bid more than"):
        au.bid(d, "h1", 3, 2)
    au.bid(d, "h1", 4, 2)
    with pytest.raises(dr.DraftError, match="already have the top bid"):
        au.bid(d, "h1", 5, 3)
    assert au.advance(d, 2 + au.BID_SECONDS - 1) == []  # still open
    (sold,) = au.advance(d, 2 + au.BID_SECONDS)
    assert sold["team_id"] == "h1" and sold["price"] == 4 and d["budgets"]["h1"] == 56
    assert au.nominator(d)["id"] == "h1"  # the turn moves on


def test_a_team_keeps_a_dollar_for_every_empty_spot():
    d = auction(people=2, computers=0, budget=60)
    assert au.max_bid(d, "h0") == 60 - 3
    with pytest.raises(dr.DraftError, match="whole number from \\$1 to \\$57"):
        au.nominate(d, "h0", "p0", 58, 1)
    au.nominate(d, "h0", "p0", 57, 1)
    au.advance(d, 100)
    assert d["budgets"]["h0"] == 3 and au.max_bid(d, "h0") == 1
    au.nominate(d, "h1", "p1", 1, 101)
    assert "at most $1" in au.can_bid(d, "h0", 2)  # the rest of the money is needed for the empty spots
    assert au.can_bid(d, "h0", 1) == "Bid more than $1."


def test_computers_bid_by_proxy_and_never_beyond_their_limit():
    d = auction(people=1, computers=3, budget=200)
    au.nominate(d, "h0", "p0", 1, 1)
    lot = d["lot"]
    limits = sorted((au.willing(d, f"c{i}", "p0") for i in range(3)), reverse=True)
    assert lot["leader"].startswith("c") and lot["bid"] == min(limits[0], max(1, limits[1]) + 1)
    assert lot["bid"] <= limits[0]


def test_a_whole_auction_finishes_with_full_legal_rosters_and_money_left_over():
    d = auction(people=1, computers=3, budget=60)
    t = 0.0
    while d["status"] != dr.COMPLETE and t < 100000:
        t += 5
        if not d["lot"] and au.nominator(d)["id"] == "h0":
            pick = dr.addable(d, "h0")[0]
            au.nominate(d, "h0", pick["id"], 1, t)
        au.advance(d, t)
    assert d["status"] == dr.COMPLETE
    for team_ in d["teams"]:
        mine = [p for p in d["picks"] if p["team_id"] == team_["id"]]
        assert len(mine) == len(SLOTS) and d["budgets"][team_["id"]] >= 0
        assert sum(p["price"] for p in mine) + d["budgets"][team_["id"]] == 60
    assert len({p["player_id"] for p in d["picks"]}) == len(d["picks"])


def test_an_absent_managers_turn_is_nominated_for_them_after_the_clock():
    d = auction(people=2, computers=0)
    d["deadline"] = 10.0
    assert not au.due(d, 9)
    assert au.due(d, 10)
    au.advance(d, 10)
    assert d["lot"] and d["lot"]["nominated_by"] == "h0" and d["lot"]["bid"] == 1 and d["lot"]["source"] == dr.AUTO


def test_fair_prices_spend_the_whole_league_budget():
    d = auction(people=0, computers=4, budget=100)
    prices = au.prices(d)
    top = sorted(prices.values(), reverse=True)[: 4 * len(SLOTS)]
    assert abs(sum(top) - 4 * 100) <= 4 * len(SLOTS)  # rounding
    assert prices["p0"] > prices["p10"] >= 1


def test_the_shared_room_runs_an_auction_safely():
    store = fs.MemoryStore()
    settings = Settings(scoring=POINTS, slots=SLOTS, playoff_teams=2, draft_type="auction", auction_budget=60)
    g = lg.create("Test", "u0", "User 0", "Team 0", settings, 2, 0)
    lg.join(g, "u1", "User 1", "Team 1", g["code"], 0)
    fs.create(store, "league", g["id"], g)
    rooms.open_room(store, g["id"], "u0", copy.deepcopy(POOL), shuffle=False)
    t0, t1 = g["members"]["u0"]["team"], g["members"]["u1"]["team"]
    rooms.act(store, g["id"], lambda d: au.start(d, 0, armed=False))
    first = rooms.poll(store, g["id"], 1, viewer_team=t1)
    assert first["deadline"] is None  # waits for the first nominator's screen
    armed = rooms.poll(store, g["id"], 2, viewer_team=t0)
    assert armed["deadline"] == 2 + settings.pick_seconds
    rooms.act(store, g["id"], lambda d: au.nominate(d, t0, "p0", 2, 3))
    with pytest.raises(dr.DraftError):
        rooms.act(store, g["id"], lambda d: au.bid(d, t1, 2, 4))
    rooms.act(store, g["id"], lambda d: au.bid(d, t1, 5, 4))
    done = rooms.poll(store, g["id"], 4 + au.BID_SECONDS)
    assert done["picks"][0]["team_id"] == t1 and done["budgets"][t1] == 55


def test_snake_leagues_are_unchanged():
    store = fs.MemoryStore()
    settings = Settings(scoring=POINTS, slots=SLOTS, playoff_teams=2)
    g = lg.create("Test", "u0", "User 0", "Team 0", settings, 2, 0)
    lg.join(g, "u1", "User 1", "Team 1", g["code"], 0)
    fs.create(store, "league", g["id"], g)
    rooms.open_room(store, g["id"], "u0", copy.deepcopy(POOL), shuffle=False)
    assert not au.is_auction(rooms.load(store, g["id"]))
