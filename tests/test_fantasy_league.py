import copy
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from fantasy import league as lg  # noqa: E402
from fantasy import store as fs  # noqa: E402
from fantasy.rules import POINTS, Settings  # noqa: E402

S = Settings(scoring=POINTS, slots=("G", "C", "UTIL", "BN"), playoff_teams=2)
PLAYERS = {f"p{i}": {"name": f"P{i}", "positions": ["PG", "SG"] if i % 2 else ["C"]} for i in range(40)}


def new(n=4, settings=S):
    g = lg.create("Test", "u0", "User 0", "Team 0", settings, max(n, 2), 0)
    for i in range(1, n):
        lg.join(g, f"u{i}", f"User {i}", f"Team {i}", g["code"], 0)
    return g


def team(g, i):
    return g["members"][f"u{i}"]["team"]


def drafted(n=4, weeks=3):
    g = new(n)
    lg.finish_draft(g, "u0", {team(g, i): [f"p{i * 4 + k}" for k in range(4)] for i in range(n)}, weeks, 0)
    return g


def refused(g, call, *args):
    before = copy.deepcopy(g)
    with pytest.raises(lg.LeagueError):
        call(g, *args)
    assert g == before


def test_joining_rules():
    g = new(3)
    g["size"] = 4
    refused(g, lg.join, "x", "X", "TX", "WRONG", 0)
    refused(g, lg.join, "u1", "again", "TX", g["code"], 0)
    refused(g, lg.join, "x", "X", "team 1", g["code"], 0)
    old = g["code"]
    lg.new_code(g, "u0")
    refused(g, lg.join, "x", "X", "TX", old, 0)
    lg.join(g, "x", "X", "TX", g["code"].lower(), 0)
    refused(g, lg.join, "y", "Y", "TY", g["code"], 0)


def test_only_the_commissioner_runs_the_league():
    g = new()
    for call, args in ((lg.new_code, ()), (lg.hand_over, ("u2", 0)), (lg.change_settings, (S, 0)),
                       (lg.remove_member, ("u2", 0)), (lg.finish_draft, ({}, 3, 0))):
        refused(g, call, "u1", *args)
        refused(g, call, "stranger", *args)
    refused(g, lg.remove_member, "u0", "u0", 0)
    lg.hand_over(g, "u0", "u1", 0)
    refused(g, lg.new_code, "u0")
    lg.remove_member(g, "u0", "u0", 0)
    assert "u0" not in g["members"] and len(g["rosters"]) == 3


def test_add_drop_and_waivers():
    g = drafted()
    refused(g, lg.add_drop, "u0", "p30", None, PLAYERS, 0)
    refused(g, lg.add_drop, "u0", "p5", "p1", PLAYERS, 0)
    refused(g, lg.add_drop, "u0", "p30", "p5", PLAYERS, 0)
    lg.add_drop(g, "u0", "p30", "p2", PLAYERS, 100)
    assert "p30" in g["rosters"][team(g, 0)] and "p2" not in g["rosters"][team(g, 0)]
    refused(g, lg.add_drop, "u1", "p2", "p4", PLAYERS, 200)
    lg.claim(g, "u3", "p2", "p12", 200)
    lg.claim(g, "u1", "p2", "p4", 300)
    assert lg.process_waivers(g, PLAYERS, 400) == 0
    assert lg.process_waivers(g, PLAYERS, 100 + lg.DAY) == 1
    assert "p2" in g["rosters"][team(g, 1)] and "p12" in g["rosters"][team(g, 3)]
    assert g["priority"][-1] == team(g, 1) and not g["claims"]


def test_roster_slots_are_enforced():
    g = new(2)
    lg.finish_draft(g, "u0", {team(g, 0): ["p1", "p3", "p5"], team(g, 1): ["p0"]}, 1, 0)
    refused(g, lg.add_drop, "u0", "p7", None, PLAYERS, 0)
    lg.add_drop(g, "u0", "p2", None, PLAYERS, 0)


def test_trades():
    g = drafted()
    refused(g, lg.propose_trade, "u0", team(g, 1), ["p5"], ["p4"], 0)
    first = lg.propose_trade(g, "u0", team(g, 1), ["p0"], ["p4"], 0)
    second = lg.propose_trade(g, "u2", team(g, 1), ["p8"], ["p4"], 0)
    for who in ("u0", "u2", "stranger"):
        refused(g, lg.answer_trade, who, first, True, PLAYERS, 1)
    refused(g, lg.withdraw_trade, "u1", first)
    lg.answer_trade(g, "u1", first, True, PLAYERS, 1)
    assert "p4" in g["rosters"][team(g, 0)] and "p0" in g["rosters"][team(g, 1)]
    assert {t["id"]: t["status"] for t in g["trades"]} == {first: "accepted", second: "void"}
    refused(g, lg.answer_trade, "u1", second, True, PLAYERS, 2)
    everyone = [p for r in g["rosters"].values() for p in r]
    assert len(everyone) == len(set(everyone)) == 16


def test_members_only_see_what_they_should():
    g = drafted()
    lg.add_drop(g, "u0", None, "p2", PLAYERS, 0)
    lg.claim(g, "u1", "p2", "p4", 1)
    lg.propose_trade(g, "u0", team(g, 1), ["p0"], ["p5"], 1)
    mine, other = lg.view_for(g, "u1"), lg.view_for(g, "u3")
    assert len(mine["claims"]) == len(mine["trades"]) == 1
    assert other["claims"] == other["trades"] == [] and "code" not in other
    assert not any("trade offer" in e["text"] for e in other["log"])
    with pytest.raises(lg.LeagueError):
        lg.view_for(g, "stranger")
    with pytest.raises(lg.LeagueError):
        lg.post(g, "stranger", "hi", 0)


@pytest.mark.parametrize("n", [4, 5, 10])
def test_schedule_is_fair(n):
    weeks = lg.round_robin([str(i) for i in range(n)], n if n % 2 else n - 1)
    pairs = [frozenset(g) for w in weeks for g in w]
    assert len(pairs) == len(set(pairs)) == n * (n - 1) // 2
    assert all(len({t for g in w for t in g}) == 2 * len(w) for w in weeks)


def test_season_to_champion():
    g = drafted()
    strength = {team(g, i): i for i in range(4)}

    def score(a, b):
        x, y = strength[a], strength[b]
        return {"a_score": x, "b_score": y, "winner": "a" if x > y else "b"}

    for _ in range(3):
        lg.record_week(g, score, 0)
    assert [r["team"] for r in lg.standings(g)] == [team(g, i) for i in (3, 2, 1, 0)]
    assert g["status"] == lg.PLAYOFFS
    refused(g, lg.record_week, score, 0)
    lg.record_playoff_round(g, lambda a, b: {"a_score": 1, "b_score": 1, "winner": None}, 0)
    assert g["champion"] == team(g, 3) and g["status"] == lg.COMPLETE


@pytest.mark.parametrize("kind", ["memory", "file"])
def test_simultaneous_changes_are_all_kept(kind, tmp_path):
    st = fs.MemoryStore() if kind == "memory" else fs.FileStore(tmp_path)
    fs.create(st, "league", "a", new())

    def say(i):
        fs.update(st, "league", "a", lambda d: lg.post(d, f"u{i % 4}", f"m{i}", i), attempts=200)

    with ThreadPoolExecutor(6) as ex:
        list(ex.map(say, range(24)))
    doc = st.load("league", "a")
    assert sorted(m["body"] for m in doc["messages"]) == sorted(f"m{i}" for i in range(24))
    assert doc["revision"] == 25


def test_a_refused_change_is_not_saved_and_leagues_stay_apart(tmp_path):
    st = fs.FileStore(tmp_path)
    a, b = new(2), lg.create("Other", "z", "Z", "TZ", S, 2, 0)
    fs.create(st, "league", a["id"], a)
    fs.create(st, "league", b["id"], b)
    with pytest.raises(lg.LeagueError):
        fs.update(st, "league", a["id"], lambda d: lg.new_code(d, "z"))
    assert st.load("league", a["id"])["revision"] == 1
    assert [g["id"] for g in fs.leagues_for(st, "z")] == [b["id"]]
    assert fs.leagues_for(st, "nobody") == []
    with pytest.raises(fs.Conflict):
        fs.create(st, "league", a["id"], a)
    with pytest.raises(ValueError):
        st.load("league", "../../secrets")


def test_offers_expire_and_can_be_countered():
    g = drafted()
    a, b = team(g, 1), team(g, 2)
    old = lg.propose_trade(g, "u1", b, [g["rosters"][a][0]], [g["rosters"][b][0]], 0)
    refused(g, lg.answer_trade, "u2", old, True, PLAYERS, lg.TRADE_DAYS * 86400 + 1)  # too late
    lg.expire_trades(g, lg.TRADE_DAYS * 86400 + 1)
    assert next(t for t in g["trades"] if t["id"] == old)["status"] == "expired"
    offer = lg.propose_trade(g, "u1", b, [g["rosters"][a][0]], [g["rosters"][b][0]], 10)
    refused(g, lg.counter_trade, "u1", offer, [g["rosters"][a][1]], [g["rosters"][b][1]], 11)  # not theirs to counter
    back = lg.counter_trade(g, "u2", offer, [g["rosters"][b][1]], [g["rosters"][a][1]], 11)
    by = {t["id"]: t for t in g["trades"]}
    assert by[offer]["status"] == "countered" and by[back]["counter_of"] == offer and by[back]["from"] == b
    lg.answer_trade(g, "u1", back, True, PLAYERS, 12)
    assert by[back]["status"] == "accepted"


def test_commissioner_review_can_veto_or_lets_a_trade_through():
    g = new(4, Settings(scoring=POINTS, slots=("G", "C", "UTIL", "BN"), playoff_teams=2, trade_review="commissioner"))
    lg.finish_draft(g, "u0", {team(g, i): [f"p{i * 4 + k}" for k in range(4)] for i in range(4)}, 3, 0)
    a, b = team(g, 1), team(g, 2)
    give, get = g["rosters"][a][0], g["rosters"][b][0]
    offer = lg.propose_trade(g, "u1", b, [give], [get], 0)
    lg.answer_trade(g, "u2", offer, True, PLAYERS, 1)
    assert next(t for t in g["trades"] if t["id"] == offer)["status"] == "review" and give in g["rosters"][a]
    assert any(t["id"] == offer for t in lg.view_for(g, "u0")["trades"])  # the commissioner sees it
    assert not any(t["id"] == offer for t in lg.view_for(g, "u3")["trades"])  # other teams do not
    refused(g, lg.review_trade, "u1", offer, True, 2)  # only the commissioner reviews
    lg.review_trade(g, "u0", offer, False, 2)
    assert next(t for t in g["trades"] if t["id"] == offer)["status"] == "vetoed" and give in g["rosters"][a]
    second = lg.propose_trade(g, "u1", b, [give], [get], 3)
    lg.answer_trade(g, "u2", second, True, PLAYERS, 4)
    lg.expire_trades(g, 4 + lg.REVIEW_HOURS * 3600 + 1)  # nobody reviewed it in time
    assert next(t for t in g["trades"] if t["id"] == second)["status"] == "accepted" and get in g["rosters"][a]


def test_the_playoff_race_marks_clinched_and_eliminated_teams():
    played = [(1, "A", "D", "A"), (1, "B", "C", "B"), (2, "A", "C", "A"), (2, "B", "D", "B"),
              (3, "A", "B", "A"), (3, "C", "D", "C"), (4, "A", "C", "A"), (4, "B", "D", "B")]
    league = {"status": lg.ACTIVE, "settings": {"playoff_teams": 2}, "schedule": [[]] * 6,
              "teams": {t: {"name": t} for t in "ABCD"},
              "results": [{"week": w, "a": a, "b": b, "a_score": 5, "b_score": 4, "winner": win}
                          for w, a, b, win in played]}
    # Two weeks left: A (4-0) cannot be caught by two teams; D (0-4) cannot catch two; B and C are still open.
    assert lg.playoff_race(league) == {"A": "clinched", "D": "eliminated"}
    league["schedule"] = [[]] * 4  # no weeks left: the table is final
    assert lg.playoff_race(league) == {"A": "clinched", "B": "clinched", "C": "eliminated", "D": "eliminated"}
    league["status"] = lg.PLAYOFFS
    assert lg.playoff_race(league) == {}


def test_the_commissioner_can_set_an_absent_managers_best_lineup():
    refused(new(), lg.best_lineup_for, "u0", "x", PLAYERS, 1)  # not before the season
    g = drafted()
    refused(g, lg.best_lineup_for, "u1", team(g, 2), PLAYERS, 1)  # only the commissioner
    refused(g, lg.best_lineup_for, "u0", "no-such-team", PLAYERS, 1)
    best = lg.best_lineup_for(g, "u0", team(g, 2), PLAYERS, 1)
    assert best and set(best) <= set(g["rosters"][team(g, 2)]) and g["lineups"][team(g, 2)] == best
    assert "commissioner set the best lineup for Team 2" in g["log"][-1]["text"]


def test_private_messages_are_seen_only_by_the_two_managers():
    g = drafted()
    lg.post(g, "u1", "Want to swap guards?", 1, to="u2")
    lg.post(g, "u3", "Good luck all", 2)
    for user, sees_private in (("u1", True), ("u2", True), ("u3", False), ("u0", False)):  # u0 is commissioner
        bodies = [m["body"] for m in lg.view_for(g, user)["messages"]]
        assert ("Want to swap guards?" in bodies) == sees_private and "Good luck all" in bodies
    private = next(m for m in g["messages"] if m.get("to"))
    assert private["to_name"] == "User 2"
    refused(g, lg.post, "u1", "to myself", 3, "u1")
    refused(g, lg.post, "u1", "to a stranger", 3, "nobody")
    refused(g, lg.delete_message, "u0", private["id"])  # the commissioner does not moderate private messages
    public = next(m for m in g["messages"] if not m.get("to"))
    lg.delete_message(g, "u0", public["id"])  # but does moderate league talk
    lg.delete_message(g, "u1", private["id"])
    assert g["messages"] == []


def test_an_offer_closes_at_the_deadline_its_sender_chose():
    g = drafted()
    day = 86400
    short = lg.propose_trade(g, "u0", team(g, 1), ["p0"], ["p4"], 0, days=1)
    long = lg.propose_trade(g, "u0", team(g, 2), ["p1"], ["p8"], 0, days=7)
    refused(g, lg.propose_trade, "u0", team(g, 3), ["p2"], ["p12"], 0, 5)  # not one of the choices
    assert lg.expires_at(next(t for t in g["trades"] if t["id"] == short)) == day
    refused(g, lg.answer_trade, "u1", short, True, PLAYERS, day + 1)  # too late
    lg.expire_trades(g, 2 * day)
    status = {t["id"]: t["status"] for t in g["trades"]}
    assert status[short] == "expired" and status[long] == "open"
    lg.answer_trade(g, "u2", long, True, PLAYERS, 6 * day)
    assert {t["id"]: t["status"] for t in g["trades"]}[long] == "accepted"
    old_style = {"at": 0}
    assert lg.expires_at(old_style) == lg.TRADE_DAYS * day  # offers saved before deadlines existed
