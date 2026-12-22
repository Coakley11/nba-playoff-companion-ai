"""Shared draft rooms, the weekly season, strategies and the assistant, on recorded NBA data."""

import copy
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from hoops_fixtures import provider  # noqa: E402

from fantasy import ami, rooms, season  # noqa: E402
from fantasy import draft as dr  # noqa: E402
from fantasy import league as lg  # noqa: E402
from fantasy import store as fs  # noqa: E402
from fantasy.rules import CATEGORIES, POINTS, Settings  # noqa: E402
from fantasy.strategy import STRATEGIES, choices  # noqa: E402
from fantasy.valuation import build_pool  # noqa: E402

HUB = provider()
TOTALS = HUB.player_totals("2026-27").data
SUNDAY = date(2026, 12, 6)
LAST_DAY = max(g["date"] for g in HUB.schedule("2026-27").data if g["type"] == "regular")


def lines(start, end):
    return HUB.player_games("2026-27", start, end).data


def league_in(store, n=4, mode=CATEGORIES, **kw):
    s = Settings(scoring=mode, playoff_teams=2, **kw)
    g = lg.create("Friends", "u0", "User 0", "Team 0", s, n, 0)
    for i in range(1, n):
        lg.join(g, f"u{i}", f"User {i}", f"Team {i}", g["code"], 0)
    fs.create(store, "league", g["id"], g)
    return g["id"], build_pool(TOTALS, s, teams=n, min_games=1)


def drafted(mode=CATEGORIES, n=4):
    store = fs.MemoryStore()
    key, pool = league_in(store, n, mode)
    rooms.open_room(store, key, "u0", pool, shuffle=False)

    def everyone_auto(d):
        for t in d["teams"]:
            dr.set_auto(d, t["id"], True)
        dr.start(d, 0)

    rooms.act(store, key, everyone_auto)
    assert rooms.poll(store, key, 0)["status"] == dr.COMPLETE
    assert rooms.finish(store, key, SUNDAY, LAST_DAY, 0) and not rooms.finish(store, key, SUNDAY, LAST_DAY, 0)
    return store, key, {p["id"]: p for p in pool}


def test_opening_a_room_locks_the_league():
    store = fs.MemoryStore()
    key, pool = league_in(store)
    with pytest.raises(lg.LeagueError):
        rooms.open_room(store, key, "u1", pool)
    rooms.open_room(store, key, "u0", pool)
    g = store.load("league", key)
    assert g["status"] == lg.DRAFTING
    with pytest.raises(lg.LeagueError):
        lg.join(g, "x", "X", "TX", g["code"], 0)
    assert "pool" not in store.load("draft", key)  # picks stay small
    fs.update(store, "league", key, lambda d: lg.cancel_drafting(d, "u0"))
    rooms.open_room(store, key, "u0", pool)  # and it can be opened again
    assert rooms.load(store, key)["status"] == dr.WAITING


def test_too_few_teams_cannot_draft():
    store = fs.MemoryStore()
    g = lg.create("Alone", "u0", "U", "T", Settings(playoff_teams=2), 4, 0)
    fs.create(store, "league", g["id"], g)
    with pytest.raises(lg.LeagueError, match="need 2 teams"):
        rooms.open_room(store, g["id"], "u0", build_pool(TOTALS, Settings()))


@pytest.mark.parametrize("kind", ["memory", "file"])
def test_many_screens_make_each_due_pick_once(kind, tmp_path):
    store = fs.MemoryStore() if kind == "memory" else fs.FileStore(tmp_path)
    key, pool = league_in(store, pick_seconds=30)
    rooms.open_room(store, key, "u0", pool, shuffle=False)
    rooms.act(store, key, lambda d: dr.start(d, 0))
    for step in range(1, 4):
        now = step * 31
        gate = threading.Barrier(6)

        def look(_):
            gate.wait()
            return len(rooms.poll(store, key, now)["picks"])

        with ThreadPoolExecutor(6) as ex:
            assert set(ex.map(look, range(6))) <= {step - 1, step}
        assert len(rooms.load(store, key)["picks"]) == step


def test_two_managers_cannot_take_the_same_player():
    store = fs.MemoryStore()
    key, pool = league_in(store)
    rooms.open_room(store, key, "u0", pool, shuffle=False)
    draft, _ = rooms.act(store, key, lambda d: dr.start(d, 0))
    first, star = draft["teams"][0]["id"], pool[0]["id"]

    def click(_):
        try:
            rooms.act(store, key, lambda d: dr.pick(d, first, star, 1, 1))
            return 1
        except dr.DraftError:
            return 0

    with ThreadPoolExecutor(5) as ex:
        assert sum(ex.map(click, range(5))) == 1
    assert len(rooms.load(store, key)["picks"]) == 1


def test_calendar():
    assert season.next_monday(SUNDAY) == date(2026, 12, 7)
    assert season.next_monday(date(2026, 12, 7)) == date(2026, 12, 14)
    assert season.regular_weeks(date(2027, 3, 1), date(2027, 4, 11), Settings(playoff_teams=4)) == 4
    with pytest.raises(lg.LeagueError):
        season.regular_weeks(date(2027, 4, 5), date(2027, 4, 11), Settings(playoff_teams=4))


@pytest.mark.parametrize("mode", [CATEGORIES, POINTS])
def test_two_real_weeks_are_locked_and_scored(mode):
    store, key, players = drafted(mode)
    g = store.load("league", key)
    assert g["start"] == "2026-12-07" and season.current_week(g, SUNDAY) == 0
    assert not season.tick(g, SUNDAY, players, lines, 0)
    monday = date(2026, 12, 7)
    assert season.due(g, monday, 0) and season.tick(g, monday, players, lines, 0)
    assert set(g["locked"]) == {"1"} and g["scored"] == 0
    assert all(len(v) == 10 for v in g["locked"]["1"].values())
    assert season.tick(g, date(2026, 12, 21), players, lines, 0)
    assert g["scored"] == 2 and len(g["results"]) == 4
    assert not season.due(g, date(2026, 12, 21), 0) and not season.tick(g, date(2026, 12, 21), players, lines, 0)
    r = g["results"][0]
    own = [row["stats"] for row in lines(date(2026, 12, 7), date(2026, 12, 13)) if row["player_id"] in g["locked"]["1"][r["a"]]]
    assert len(own) > 15
    if mode == POINTS:
        assert r["a_score"] == pytest.approx(sum(
            s["PTS"] + 1.2 * s["REB"] + 1.5 * s["AST"] + 3 * s["STL"] + 3 * s["BLK"] - s["TOV"] for s in own), abs=0.1)
    else:
        assert r["a_score"] + r["b_score"] <= 9


def test_a_week_is_never_scored_without_its_games():
    store, key, players = drafted()
    g = store.load("league", key)
    season.tick(g, date(2026, 12, 15), players, lambda a, b: None, 0)
    assert g["scored"] == 0 and not g["results"] and "2" in g["locked"]
    season.tick(g, date(2026, 12, 15), players, lines, 0)
    assert g["scored"] == 1


def test_lineups():
    store, key, players = drafted()
    g = store.load("league", key)
    team = lg.team_of(g, "u1")
    auto = season.starters(g, team, players)
    bench = [p for p in g["rosters"][team] if p not in auto]
    season.set_lineup(g, "u1", [bench[0]], players)
    now = season.starters(g, team, players)
    assert bench[0] in now and len(now) == 10
    before = copy.deepcopy(g)
    other = g["rosters"][lg.team_of(g, "u2")][0]
    for bad in ([other], [auto[0], auto[0]]):
        with pytest.raises(lg.LeagueError):
            season.set_lineup(g, "u1", bad, players)
    assert g == before
    assert team not in lg.view_for(g, "u2")["lineups"] and team in lg.view_for(g, "u1")["lineups"]
    season.tick(g, date(2026, 12, 7), players, lines, 0)
    season.set_lineup(g, "u1", [], players)
    assert bench[0] in g["locked"]["1"][team]  # a locked week does not change


def test_whole_season_reaches_a_champion():
    store, key, players = drafted(POINTS)
    g = store.load("league", key)
    real = lines(date(2026, 12, 7), date(2026, 12, 20))
    end = date(2026, 12, 7) + timedelta(weeks=len(g["schedule"]) + 1)
    season.tick(g, end, players, lambda a, b: real, 0)
    assert g["status"] == lg.COMPLETE and g["champion"] in g["teams"]
    assert sum(r["W"] for r in lg.standings(g)) == len(g["results"])
    assert not season.due(g, end + timedelta(days=30), 0)


def test_strategies_change_the_advice_in_the_right_direction():
    s = Settings()
    pool = build_pool(TOTALS, s, teams=10)

    def picks(plan):
        d = dr.new_draft([{"id": "a", "name": "A", "auto": True}, {"id": "b", "name": "B", "auto": True}], copy.deepcopy(pool), s)
        dr.set_strategy(d, "a", plan)
        dr.start(d, 0)
        dr.advance(d, 0)
        r = dr.roster(d, "a")
        return {k: sum(p["stats"][k] for p in r) for k in ("AST", "BLK", "FG3M", "REB")}

    big, small = picks("big_men"), picks("guards")
    assert big["BLK"] > small["BLK"] and big["REB"] > small["REB"]
    assert small["AST"] > big["AST"] and small["FG3M"] > big["FG3M"]
    assert choices(Settings(scoring=POINTS)) == ["balanced", "durable"]
    assert set(STRATEGIES) == set(choices(s))


def context(mode=CATEGORIES):
    store, key, players = drafted(mode)
    g = store.load("league", key)
    team = lg.team_of(g, "u0")
    rosters = {g["teams"][t]["name"]: [players[p] for p in r] for t, r in g["rosters"].items() if t != team}
    return ami.Context(Settings.from_state(g["settings"]), sorted(players.values(), key=lambda p: p["rank"]),
                       [players[p] for p in g["rosters"][team]], rosters)


def test_ami_answers_from_the_numbers():
    c = context()
    text = " ".join(ami.answer("Compare Nikola Jokic and Wembanyama", c))
    assert "Nikola Jokić" in text and "Victor Wembanyama" in text and "of 9 categories" in text
    assert "Thinnest" in " ".join(ami.answer("what are my weak categories?", c))
    assert "best available player" in " ".join(ami.answer("Who should I pick up?", c)) or "keep your roster" in " ".join(
        ami.answer("Who should I pick up?", c))
    theirs = next(iter(c.rosters.values()))
    said = " ".join(ami.answer(f"should I trade {c.mine[0]['name']} for {theirs[-1]['name']}?", c))
    assert "Your best lineup would change by" in said
    assert "Name at least one player" in ami.answer("should I trade?", c)[0]
    assert "I can help with" in ami.answer("tell me a joke", c)[0]
    assert "points league" in ami.answer("my weak categories", context(POINTS))[0]


def test_ami_draft_advice_matches_the_coach():
    s = Settings()
    d = dr.new_draft([{"id": "a", "name": "A"}, {"id": "b", "name": "B"}], build_pool(TOTALS, s), s)
    dr.start(d, 0)
    c = ami.Context(s, d["pool"], [], {}, d, "a")
    assert dr.recommend(d, "a")[0]["player"]["name"] in ami.answer("Who should I draft?", c)[0]
