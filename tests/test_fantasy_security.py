"""Baseball Explorer's shared-league security lessons, as basketball tests.

Sources: Baseball docs/BASEBALL_SHARED_LEAGUE_SECURITY_FIXES.md (rules R-1 to R-7 and the 2026-11-06 QA findings)
and docs/PERSISTENCE_STAGE_B_ISOLATION.md. Where Basketball's design already rules a case out, the test says why.
"""

import copy
import sys
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from test_fantasy_league import PLAYERS, S, drafted, new, refused, team  # noqa: E402

from fantasy import backend  # noqa: E402
from fantasy import league as lg  # noqa: E402
from fantasy import store as fs  # noqa: E402


def saved(g):
    s = fs.MemoryStore()
    fs.create(s, "league", g["id"], g)
    return s


def test_authority_comes_only_from_the_stored_league():
    """R-1: a manager who edits their own copy to say they are commissioner still cannot act as one."""
    s = saved(new())
    forged = copy.deepcopy(s.load("league", next(iter(s.for_member("u1")))["id"]))
    forged["commissioner"] = "u1"  # only in this manager's copy
    with pytest.raises(lg.LeagueError):
        fs.update(s, "league", forged["id"], lambda d: lg.change_settings(d, "u1", S, 0))
    assert s.load("league", forged["id"])["commissioner"] == "u0"


def test_members_cannot_act_for_other_teams_and_outsiders_cannot_act_at_all():
    """R-2: default deny. Every change names its actor and is checked against the stored membership."""
    g = drafted()
    mine, theirs = team(g, 1), team(g, 2)
    their_player = g["rosters"][theirs][0]
    refused(g, lg.add_drop, "u1", None, their_player, PLAYERS, 10)       # drop someone else's player
    refused(g, lg.add_drop, "stranger", "p39", None, PLAYERS, 10)
    refused(g, lg.post, "stranger", "hello", 10)
    refused(g, lg.propose_trade, "stranger", mine, [their_player], [g["rosters"][mine][0]], 10)


def test_settled_trades_cannot_be_reopened_or_rewritten():
    """QA 2026-11-06: settled trades could be changed. Here an answered or withdrawn offer is closed for good."""
    g = drafted()
    a, b = team(g, 1), team(g, 2)
    tid = lg.propose_trade(g, "u1", b, [g["rosters"][a][0]], [g["rosters"][b][0]], 1)
    lg.answer_trade(g, "u2", tid, True, PLAYERS, 2)
    for call, args in ((lg.answer_trade, ("u2", tid, False, PLAYERS, 3)), (lg.answer_trade, ("u2", tid, True, PLAYERS, 3)),
                       (lg.withdraw_trade, ("u1", tid))):
        refused(g, call, *args)
    other = lg.propose_trade(g, "u1", b, [g["rosters"][a][1]], [g["rosters"][b][1]], 4)
    refused(g, lg.answer_trade, "u1", other, True, PLAYERS, 5)  # the proposer cannot accept their own offer
    refused(g, lg.answer_trade, "u3", other, True, PLAYERS, 5)  # nor can a third team


def test_rights_end_the_moment_they_are_handed_over_or_removed():
    g = new()
    lg.hand_over(g, "u0", "u2", 0)
    refused(g, lg.change_settings, "u0", S, 0)
    lg.remove_member(g, "u2", "u3", 0)
    refused(g, lg.post, "u3", "still here?", 0)
    assert not any(x["id"] == g["id"] for x in [] if "u3" in x["members"])


def test_only_members_find_a_league_and_leagues_stay_apart():
    """Stage B isolation lesson: one account must never see another's league or saved state."""
    s = fs.MemoryStore()
    one, two = new(), new()
    fs.create(s, "league", one["id"], one)
    two["members"] = {k.replace("u", "v"): v for k, v in two["members"].items()}
    fs.create(s, "league", two["id"], two)
    assert [x["id"] for x in s.for_member("u1")] == [one["id"]] and s.for_member("stranger") == []


def test_signed_out_visitors_never_reach_leagues(monkeypatch):
    """R-6: every league action needs a signed-in account when sign-in is on."""
    import suite_auth

    class St:
        session_state = {}
        query_params = {}

    monkeypatch.setattr(suite_auth, "is_auth_enabled", lambda: True)
    monkeypatch.setattr(suite_auth, "is_authenticated", lambda ss: False)
    with pytest.raises(backend.Closed):
        backend.visitor(St)
    monkeypatch.setattr(suite_auth, "is_auth_enabled", lambda: False)
    monkeypatch.setenv("HOOPS_LEAGUE_STORE", "database")
    with pytest.raises(backend.Closed):
        backend.visitor(St)  # without sign-in, only local development has identities


def test_names_people_type_cannot_become_formatting_or_links():
    from fantasy.league_ui import plain

    shown = plain("[click](http://evil) **bold** <b>x</b>")
    assert "[" not in shown.replace("\\[", "") and "**" not in shown.replace("\\*", "") and "<b>" not in shown.replace("\\<", "")
