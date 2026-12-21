"""The league tables and store against a real PostgreSQL + PostgREST. Started by db/verify_on_vm.sh; skipped elsewhere."""

import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

import pytest
import requests

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from hoops_fixtures import provider  # noqa: E402

from fantasy import draft as dr  # noqa: E402
from fantasy import league as lg  # noqa: E402
from fantasy import rooms  # noqa: E402
from fantasy import store as fs  # noqa: E402
from fantasy.rest_store import RestStore  # noqa: E402
from fantasy.rules import Settings  # noqa: E402
from fantasy.valuation import build_pool  # noqa: E402

URL, KEY = os.environ.get("HOOPS_LEAGUE_DB_URL", ""), os.environ.get("HOOPS_LEAGUE_DB_KEY", "")
# These tests write rows, so they only ever run against a database on the same machine.
pytestmark = pytest.mark.skipif(urlparse(URL).hostname != "127.0.0.1" or not KEY, reason="no development database here")

TABLES = ("basketball_leagues", "basketball_drafts", "basketball_pools")
PLAYERS = {f"p{i}": {"name": f"P{i}", "positions": ["PG", "SG", "SF", "PF", "C"]} for i in range(60)}


def store():
    return RestStore(URL, KEY)


def make(n=3, prefix="u", **kw):
    g = lg.create("DB test", f"{prefix}0", "User 0", "Team 0", Settings(playoff_teams=2, **kw), n, 0)
    for i in range(1, n):
        lg.join(g, f"{prefix}{i}", f"User {i}", f"Team {i}", g["code"], 0)
    return fs.create(store(), "league", g["id"], g)


def refused(key, call, *args):
    before = store().load("league", key)
    with pytest.raises(lg.LeagueError):
        fs.update(store(), "league", key, lambda d: call(d, *args))
    assert store().load("league", key) == before


def test_save_load_find_and_refuse_stale_writes():
    s = store()
    g = lg.create("DB test", "u0", "User 0", "Team 0", Settings(playoff_teams=2), 3, 0)
    odd = 'a"b,{c}\\d'
    lg.join(g, odd, "Odd Zoë", "Ünïcode 🏀", g["code"], 0)
    doc = fs.create(s, "league", g["id"], g)
    assert s.load("league", g["id"]) == doc and s.revision("league", g["id"]) == 1
    assert s.by_code(g["code"])["id"] == g["id"] and s.by_code("NOPE1234") is None
    assert g["id"] in [x["id"] for x in s.for_member(odd)] and s.for_member("a") == []
    with pytest.raises(fs.Conflict):
        fs.create(s, "league", g["id"], g)
    assert s.save_if_revision("league", g["id"], {**doc, "revision": 2}, 1)
    assert not s.save_if_revision("league", g["id"], {**doc, "revision": 2}, 1)


def test_private_leagues_stay_private():
    a, b = make(prefix="ann"), make(prefix="bob")
    assert [g["id"] for g in fs.leagues_for(store(), "ann1")] == [a["id"]]
    assert [g["id"] for g in fs.leagues_for(store(), "bob0")] == [b["id"]]
    assert fs.leagues_for(store(), "stranger") == []
    for call, args in ((lg.post, ("bob0", "hello", 0)), (lg.new_code, ("bob0",)), (lg.hand_over, ("bob0", "bob0", 0)),
                       (lg.add_drop, ("bob0", "p1", None, PLAYERS, 0)), (lg.join, ("bob0", "B", "T", b["code"], 0))):
        refused(a["id"], call, *args)
    fs.update(store(), "league", a["id"], lambda d: lg.remove_member(d, "ann2", "ann2", 0))
    assert fs.leagues_for(store(), "ann2") == []  # leaving takes effect at once


def test_commissioner_permissions_and_rosters():
    g = make(4)
    team = {u: m["team"] for u, m in g["members"].items()}
    refused(g["id"], lg.new_code, "u1")
    refused(g["id"], lg.remove_member, "u1", "u2", 0)
    rosters = {team[f"u{i}"]: [f"p{i * 5 + k}" for k in range(5)] for i in range(4)}
    refused(g["id"], lg.finish_draft, "u2", rosters, 3, 0)
    fs.update(store(), "league", g["id"], lambda d: lg.finish_draft(d, "u0", rosters, 3, 0, start="2026-12-21"))
    fs.update(store(), "league", g["id"], lambda d: lg.add_drop(d, "u1", "p40", "p5", PLAYERS, 0))
    refused(g["id"], lg.add_drop, "u2", "p40", None, PLAYERS, 0)
    _, offer = fs.update(store(), "league", g["id"], lambda d: lg.propose_trade(d, "u0", team["u1"], ["p0"], ["p40"], 0))
    refused(g["id"], lg.answer_trade, "u2", offer, True, PLAYERS, 0)
    fs.update(store(), "league", g["id"], lambda d: lg.answer_trade(d, "u1", offer, True, PLAYERS, 0))
    saved = store().load("league", g["id"])
    assert "p40" in saved["rosters"][team["u0"]] and "p0" in saved["rosters"][team["u1"]]
    everyone = [p for r in saved["rosters"].values() for p in r]
    assert len(everyone) == len(set(everyone)) == 20


def test_simultaneous_messages_are_all_kept():
    g = make()

    def say(i):
        fs.update(store(), "league", g["id"], lambda d: lg.post(d, f"u{i % 3}", f"m{i}", i), attempts=100)

    with ThreadPoolExecutor(5) as ex:
        list(ex.map(say, range(15)))
    assert sorted(m["body"] for m in store().load("league", g["id"])["messages"]) == sorted(f"m{i}" for i in range(15))


def test_two_people_claiming_one_free_agent():
    g = make()
    rosters = {m["team"]: [] for m in g["members"].values()}
    fs.update(store(), "league", g["id"], lambda d: lg.finish_draft(d, "u0", rosters, 3, 0, start="2026-12-21"))

    def grab(i):
        try:
            fs.update(store(), "league", g["id"], lambda d: lg.add_drop(d, f"u{i}", "p1", None, PLAYERS, 0), attempts=100)
            return 1
        except lg.LeagueError:
            return 0

    with ThreadPoolExecutor(3) as ex:
        assert sum(ex.map(grab, range(3))) == 1


def test_shared_draft_over_the_database():
    s, g = store(), make(pick_seconds=30)
    pool = build_pool(provider().player_totals("2026-27").data, Settings(), teams=3, min_games=1)
    rooms.open_room(s, g["id"], "u0", pool, shuffle=False)
    draft, _ = rooms.act(s, g["id"], lambda d: dr.start(d, 0))
    first = draft["teams"][0]["id"]

    def click(i):
        try:
            rooms.act(store(), g["id"], lambda d: dr.pick(d, first, pool[i]["id"], 1, 1))
            return 1
        except dr.DraftError:
            return 0

    with ThreadPoolExecutor(5) as ex:
        assert sum(ex.map(click, range(5))) == 1
    with ThreadPoolExecutor(5) as ex:  # the next clock runs out while five screens watch
        list(ex.map(lambda _: rooms.poll(store(), g["id"], 40), range(5)))
    assert len(rooms.load(s, g["id"])["picks"]) == 2


@pytest.mark.parametrize("role", ["HOOPS_TEST_ANON_KEY", "HOOPS_TEST_USER_KEY", None])
@pytest.mark.parametrize("table", TABLES)
def test_a_browser_can_never_reach_the_tables(role, table):
    make()  # there is something to find
    head = {"Authorization": f"Bearer {os.environ[role]}"} if role else {}
    url, body = f"{URL}/{table}", {"key": "x", "doc": {}, "revision": 1}
    for answer in (requests.get(url, headers=head, timeout=5), requests.post(url, headers=head, json=body, timeout=5),
                   requests.patch(f"{url}?key=neq.none", headers=head, json={"revision": 9}, timeout=5),
                   requests.delete(f"{url}?key=neq.none", headers=head, timeout=5)):
        assert answer.status_code in (401, 403), (table, role, answer.status_code)


def test_a_forged_key_is_refused():
    head, _, tail = KEY.rpartition(".")
    with pytest.raises(ConnectionError, match="401"):
        RestStore(URL, f"{head}.{tail[::-1]}").for_member("u0")
