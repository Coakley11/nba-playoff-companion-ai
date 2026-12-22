"""League settings after the draft, invitations by account name, the start countdown and room presence.

Scenarios adapted from Baseball Explorer's league_official_settings, fantasy_league_invites and draft-room tests:
the stored league decides who is commissioner; an invitation reaches one account id, never a name; a refused
action changes nothing; presence never touches the draft's revision.
"""

import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from fantasy import accounts  # noqa: E402
from fantasy import draft as dr  # noqa: E402
from fantasy import league as lg  # noqa: E402
from fantasy import league_settings as ls  # noqa: E402
from fantasy import rooms  # noqa: E402
from fantasy import store as fs  # noqa: E402
from fantasy.rules import CATEGORIES, POINTS, Settings  # noqa: E402

S = Settings(scoring=POINTS, slots=("G", "C", "UTIL", "BN"), playoff_teams=2)
DAY = lg.DAY


def new(n=4, settings=S):
    g = lg.create("Test", "u0", "User 0", "Team 0", settings, max(n, 2), 0)
    for i in range(1, n):
        lg.join(g, f"u{i}", f"User {i}", f"Team {i}", g["code"], 0)
    return g


def drafted(n=4):
    g = new(n)
    lg.finish_draft(g, "u0", {g["members"][f"u{i}"]["team"]: [f"p{i * 4 + k}" for k in range(4)] for i in range(n)},
                    3, 0)
    return g


def refused(g, call, *args, match=None):
    before = copy.deepcopy(g)
    with pytest.raises(lg.LeagueError, match=match):
        call(g, *args)
    assert g == before


def with_(settings, **kw):
    return Settings.from_state({**settings.to_state(), **kw})


# --- settings ------------------------------------------------------------------------------------------------

def test_before_the_draft_everything_may_change_and_is_recorded():
    g = new()
    changes = lg.change_settings(g, "u0", with_(S, scoring=CATEGORIES, pick_seconds=90), 5, "Friends prefer cats")
    assert g["settings"]["scoring"] == CATEGORIES and g["settings"]["pick_seconds"] == 90
    (h,) = ls.history(g)
    assert h["by_name"] == "User 0" and h["reason"] == "Friends prefer cats" and h["from_week"] is None
    assert any(line.startswith("Scoring: Points → Categories") for line in h["lines"])
    assert changes is None  # league.change_settings returns nothing, the history holds the detail


def test_after_the_draft_slots_are_fixed_but_scoring_may_change_until_a_week_is_final():
    g = drafted()
    refused(g, lg.change_settings, "u0", with_(S, slots=("G", "C", "UTIL", "BN", "BN")), 1, match="Roster slots")
    lg.change_settings(g, "u0", with_(S, weights={"PTS": 2.0}), 1)
    assert g["settings"]["weights"] == {"PTS": 2.0} and ls.history(g)[0]["from_week"] == 1
    g["results"].append({"week": 1, "a": "x", "b": "y", "a_score": 1, "b_score": 0, "winner": "x"})
    refused(g, lg.change_settings, "u0", with_(S, weights={"PTS": 3.0}), 2, match="1 week already final")
    lg.change_settings(g, "u0", with_(S, weights={"PTS": 2.0}, trade_review="commissioner"), 2)
    assert ls.history(g)[0]["from_week"] == 2


def test_playoff_size_fixed_once_the_playoffs_start_and_never_above_the_teams():
    g = drafted(4)
    refused(g, lg.change_settings, "u0", with_(S, playoff_teams=8), 1, match="More teams")
    lg.change_settings(g, "u0", with_(S, playoff_teams=4), 1)
    g["status"] = lg.PLAYOFFS
    refused(g, lg.change_settings, "u0", with_(S, playoff_teams=2), 2, match="playoffs have started")


def test_no_change_and_open_room_and_finished_season_are_refused():
    g = new()
    refused(g, lg.change_settings, "u0", S, 1, match="Nothing would change")
    g["status"] = lg.DRAFTING
    refused(g, lg.change_settings, "u0", with_(S, pick_seconds=30), 1, match="draft room is open")
    g["status"] = lg.COMPLETE
    refused(g, lg.change_settings, "u0", with_(S, pick_seconds=30), 1, match="season is over")


def test_only_the_stored_commissioner_changes_settings():
    s = fs.MemoryStore()
    g = fs.create(s, "league", "L", {**new(), "id": "L"})
    forged = copy.deepcopy(g)
    forged["commissioner"] = "u1"  # a manager's own copy
    with pytest.raises(lg.LeagueError, match="Only the commissioner"):
        fs.update(s, "league", "L", lambda d: lg.change_settings(d, "u1", with_(S, pick_seconds=30), 1))
    assert s.load("league", "L")["settings"]["pick_seconds"] == S.pick_seconds


def test_unused_scoring_values_are_not_a_change():
    cats = Settings(scoring=CATEGORIES, slots=("G", "C", "UTIL", "BN"), playoff_teams=2)
    assert ls.diff(cats.to_state(), with_(cats, weights={"PTS": 9.0}).to_state()) == {}
    assert ls.diff(S.to_state(), with_(S, weights={**S.weights, "FGM": 0.0}).to_state()) == {}


def test_consequences_explain_what_changes():
    g = drafted()
    text = " ".join(ls.consequences(g, ls.diff(g["settings"], with_(S, waiver_days=2, trade_review="commissioner")
                                               .to_state())))
    assert "Players dropped from now on" in text and "trades accepted from now on" in text and "history" in text


# --- invitations ---------------------------------------------------------------------------------------------

def test_an_invitation_is_for_one_account_and_joining_takes_a_team():
    g = new(2)
    g["size"] = 4
    iv = lg.invite(g, "u0", "acct-9", "nine", 10)
    refused(g, lg.accept_invite, "acct-8", "Eight", "T8", iv, 11, match="not for this account")
    assert lg.invite_preview(g, "acct-8", 11) is None
    preview = lg.invite_preview(g, "acct-9", 11)
    assert preview["name"] == "Test" and preview["commissioner"] == "User 0" and "code" not in preview
    team = lg.accept_invite(g, "acct-9", "Nine", "Team Nine", iv, 12)
    assert g["teams"][team]["owner"] == "acct-9" and g["invites"][0]["status"] == "accepted"
    refused(g, lg.accept_invite, "acct-9", "Nine", "Again", iv, 13, match="was accepted")


def test_invitation_rules():
    g = new(2)
    g["size"] = 3
    refused(g, lg.invite, "u1", "acct-9", "nine", 0, match="Only the commissioner")
    refused(g, lg.invite, "u0", "u0", "me", 0, match="your own account")
    refused(g, lg.invite, "u0", "u1", "one", 0, match="already in this league")
    refused(g, lg.invite, "u0", "", "nobody", 0, match="Nothing was sent")
    iv = lg.invite(g, "u0", "acct-9", "nine", 0)
    refused(g, lg.invite, "u0", "acct-9", "nine", 1, match="already has an invitation")
    lg.revoke_invite(g, "u0", iv, 2)
    refused(g, lg.accept_invite, "acct-9", "Nine", "T9", iv, 3, match="revoked")
    lg.invite(g, "u0", "acct-9", "nine", 4)  # a fresh one after revoking
    lg.join(g, "u2", "Two", "T2", g["code"], 5)
    refused(g, lg.invite, "u0", "acct-7", "seven", 6, match="full")


def test_invitations_expire_and_close_with_the_draft_room():
    g = new(2)
    g["size"] = 4
    iv = lg.invite(g, "u0", "acct-9", "nine", 0)
    refused(g, lg.accept_invite, "acct-9", "Nine", "T9", iv, lg.INVITE_DAYS * DAY + 1, match="expired")
    lg.invite(g, "u0", "acct-9", "nine", lg.INVITE_DAYS * DAY + 2)  # the old one no longer blocks a new one
    assert [i["status"] for i in g["invites"]] == ["expired", "pending"]
    g["status"] = lg.DRAFTING
    refused(g, lg.invite, "u0", "acct-8", "eight", 0, match="close once the draft room opens")
    assert lg.invite_preview(g, "acct-9", lg.INVITE_DAYS * DAY + 3) is None


def test_decline_tells_only_the_commissioner_and_others_never_see_invited_accounts():
    g = new(2)
    g["size"] = 4
    iv = lg.invite(g, "u0", "acct-9", "nine", 0)
    assert lg.view_for(g, "u1")["invites"] == [] and len(lg.view_for(g, "u0")["invites"]) == 1
    lg.decline_invite(g, "acct-9", iv, 1)
    assert lg.view_for(g, "u0")["invites"] == []
    assert any("declined" in e["text"] for e in lg.view_for(g, "u0")["log"])
    assert not any("declined" in e["text"] for e in lg.view_for(g, "u1")["log"])


def test_account_names_ignore_case_accents_and_email_endings():
    assert accounts.key_for("Zoë Smith") == "zoe_smith"
    assert accounts.key_for("Fan@Example.com") == "fan"
    assert accounts.key_for("  ") == "" and accounts.key_for("../x") == "x"


def test_account_directory_and_inbox():
    s = fs.MemoryStore()
    accounts._registered.clear()
    accounts.register(s, "id-a", "Alex", "alex")
    assert accounts.find(s, "ALEX") == {"uid": "id-a", "name": "alex", "username": "alex"}
    assert accounts.find(s, "nobody") is None
    g = fs.create(s, "league", "L", {**new(2), "id": "L", "size": 4})
    _, iv = fs.update(s, "league", "L", lambda d: lg.invite(d, "u0", "id-a", "alex", 0))
    accounts.deliver(s, "alex", "id-a", "L", iv)
    import time
    fs.update(s, "league", "L", lambda d: d["invites"][0].update(at=time.time()))
    (row,) = accounts.inbox(s, "id-a", "alex")
    assert row["invite"] == iv and row["teams"] == 2
    assert accounts.inbox(s, "id-b", "alex") == []  # someone else typing that name sees nothing
    # The name moves to another account: the old invitations do not follow it, and new ones to the old id stop.
    accounts.register(s, "id-b", "alex", "alex")
    assert accounts.inbox(s, "id-b", "alex") == []
    with pytest.raises(fs.Conflict, match="different account"):
        accounts.deliver(s, "alex", "id-a", "L", iv)
    assert g["id"] == "L"


# --- countdown and presence ---------------------------------------------------------------------------------

def room(n=3):
    s = fs.MemoryStore()
    g = fs.create(s, "league", "L", {**new(n), "id": "L"})
    pool = [{"id": f"p{i}", "name": f"P{i}", "positions": ["PG", "SG", "SF", "PF", "C"], "rank": i, "value": 100 - i}
            for i in range(60)]
    rooms.open_room(s, "L", "u0", pool, shuffle=False)
    return s, g


def test_countdown_starts_the_draft_for_everyone_once():
    s, _ = room()
    rooms.act(s, "L", lambda d: dr.count_down(d, 100.0, 30))
    assert dr.countdown_left(rooms.load(s, "L"), 110.0) == 20.0
    assert rooms.poll(s, "L", 120.0)["status"] == dr.WAITING
    first = rooms.poll(s, "L", 130.0)
    assert first["status"] == dr.LIVE and first["started_at"] == 130.0 and first["deadline"] is None
    again = rooms.poll(s, "L", 131.0)
    assert again["started_at"] == 130.0  # a second screen does not start it twice


def test_countdown_rules():
    s, _ = room()
    with pytest.raises(dr.DraftError, match="no countdown"):
        rooms.act(s, "L", dr.stop_countdown)
    with pytest.raises(dr.DraftError, match="countdown lengths"):
        rooms.act(s, "L", lambda d: dr.count_down(d, 0.0, 7))
    rooms.act(s, "L", lambda d: dr.count_down(d, 0.0, 10))
    rooms.act(s, "L", dr.stop_countdown)
    assert rooms.poll(s, "L", 50.0)["status"] == dr.WAITING
    rooms.act(s, "L", lambda d: dr.start(d, 60.0, armed=False))
    with pytest.raises(dr.DraftError, match="already started"):
        rooms.act(s, "L", lambda d: dr.count_down(d, 61.0, 10))


def test_presence_is_separate_from_the_draft_and_fades():
    s, g = room()
    revision = s.load("draft", "L")["revision"]
    rooms._checked_in.clear()
    t0, t1 = (g["members"][u]["team"] for u in ("u0", "u1"))
    rooms.check_in(s, "L", t0, 1000.0)
    rooms.check_in(s, "L", t1, 1005.0)
    rooms.check_in(s, "L", t1, 1006.0)  # too soon: no second write
    assert s.load("seen", "L")["revision"] == 2
    assert rooms.present(s, "L", 1010.0) == {t0, t1}
    assert rooms.present(s, "L", 1000.0 + rooms.HERE_SECONDS + 1) == {t1}
    assert s.load("draft", "L")["revision"] == revision


def test_presence_failure_never_breaks_the_room():
    class Broken(fs.MemoryStore):
        def load(self, kind, key):
            if kind == "seen":
                raise ConnectionError("down")
            return super().load(kind, key)

    s = Broken()
    rooms._checked_in.clear()
    rooms.check_in(s, "L", "t", 0.0)
    assert rooms.present(s, "L", 0.0) == set()
