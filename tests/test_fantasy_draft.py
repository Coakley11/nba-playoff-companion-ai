import copy
import random
import sys
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from hoops_fixtures import provider  # noqa: E402

from fantasy import draft as dr  # noqa: E402
from fantasy import scoring  # noqa: E402
from fantasy.lineup import assign, open_slots, roster_fits  # noqa: E402
from fantasy.rules import CATEGORIES, POINTS, Settings, positions_for  # noqa: E402
from fantasy.trades import evaluate  # noqa: E402
from fantasy.valuation import build_pool  # noqa: E402

TOTALS = provider().player_totals("2026-27").data


def make(teams=4, mode=CATEGORIES, auto=True, **kw):
    s = Settings(scoring=mode, **kw)
    return dr.new_draft([{"id": f"t{i}", "name": f"T{i}", "auto": auto} for i in range(teams)],
                        build_pool(TOTALS, s, teams=teams), s)


def test_positions_and_slots():
    assert positions_for("G") == ("PG", "SG") and positions_for("F-C") == ("SF", "PF", "C")
    assert positions_for("") == ()
    c, g = {"positions": ["C"]}, {"positions": ["PG", "SG"]}
    assert roster_fits([c, c], ["C", "UTIL"]) and not roster_fits([c, c], ["C", "G"])
    assert open_slots([g, g], ["PG", "SG", "C"]) == ["C"]


def test_best_lineup_beats_every_other_choice():
    rng = random.Random(4)
    slots = ["PG", "G", "C", "UTIL"]
    from itertools import combinations

    for _ in range(60):
        ps = [{"positions": list(positions_for(rng.choice(["G", "F", "C", "F-C"]))), "v": rng.randint(-3, 20)} for _ in range(7)]
        got = sum(p["v"] for p in assign(ps, slots, lambda p: p["v"]).values())
        full = max((len(c) for n in range(5) for c in combinations(range(7), n) if roster_fits([ps[i] for i in c], slots)))
        best = max(sum(ps[i]["v"] for i in c) for c in combinations(range(7), full) if roster_fits([ps[i] for i in c], slots))
        assert got == best


def test_category_rules():
    line = dict.fromkeys(("PTS", "REB", "AST", "STL", "BLK", "FG3M", "TOV", "FGM", "FGA", "FTM", "FTA"), 0)
    a, b = {**line, "TOV": 3, "FGM": 1, "FGA": 2}, {**line, "TOV": 5, "FGM": 50, "FGA": 101}
    r = scoring.compare_categories(a, b, ("TOV", "FG_PCT", "FT_PCT", "PTS"))
    assert r["winners"] == {"TOV": "a", "FG_PCT": "a", "FT_PCT": "tied", "PTS": "tied"}
    assert scoring.category_value(line, "FT_PCT") is None
    empty = scoring.matchup([], [], Settings())
    assert empty["winner"] is None
    assert scoring.matchup([a], [], Settings())["winner"] == "a"
    assert scoring.fantasy_points({"PTS": 10, "REB": 5, "TOV": 2}, {"PTS": 1, "REB": 1.2, "TOV": -1}) == 14.0


def test_pool_values_look_like_basketball():
    top = [p["name"] for p in build_pool(TOTALS, Settings())[:15]]
    assert "Nikola Jokić" in top and "Victor Wembanyama" in top


@pytest.mark.parametrize("teams,mode", [(2, POINTS), (5, CATEGORIES), (12, POINTS), (12, CATEGORIES)])
def test_full_computer_draft_is_legal(teams, mode):
    d = make(teams, mode)
    dr.start(d, 0)
    dr.advance(d, 0)
    assert d["status"] == dr.COMPLETE and len(d["picks"]) == teams * 13
    assert len({p["player_id"] for p in d["picks"]}) == len(d["picks"])
    for t in d["teams"]:
        r = dr.roster(d, t["id"])
        assert len(r) == 13 and roster_fits(r, d["settings"]["slots"])


def test_snake_order():
    d = make(3)
    assert [dr.team_at(d, n)["id"] for n in range(1, 8)] == ["t0", "t1", "t2", "t2", "t1", "t0", "t0"]


def test_wrong_turn_double_click_and_taken_player_change_nothing():
    d = make(auto=False)
    dr.start(d, 0)
    a, b = d["pool"][0]["id"], d["pool"][1]["id"]
    dr.pick(d, "t0", a, 1, 5)
    before = copy.deepcopy(d)
    for team, player, number in (("t0", b, 1), ("t0", b, 2), ("t1", a, 2), ("t1", "nobody", 2)):
        with pytest.raises(dr.DraftError):
            dr.pick(d, team, player, number, 6)
    with pytest.raises(dr.DraftError):
        dr.pick(d, "t1", b, 2, 500)
    assert d == before


def test_expired_clock_makes_exactly_one_pick_and_uses_the_queue():
    d = make(auto=False, pick_seconds=30)
    dr.start(d, 0)
    want = d["pool"][20]["id"]
    dr.set_queue(d, "t0", [want])
    assert dr.advance(d, 30) == []
    made = dr.advance(d, 31)
    assert [(p["player_id"], p["source"]) for p in made] == [(want, "queue")]
    assert dr.advance(d, 32) == [] and dr.on_clock(d)["id"] == "t1" and d["deadline"] == 61
    assert dr.advance(d, 5000)[0]["source"] == "auto"


def test_drafted_players_leave_every_queue():
    d = make(auto=False)
    dr.start(d, 0)
    x, y = d["pool"][0]["id"], d["pool"][1]["id"]
    dr.set_queue(d, "t1", [x, y, x])
    dr.pick(d, "t0", x, 1, 1)
    assert d["queues"]["t1"] == [y]


def test_pause_keeps_the_time_left_and_undo_returns_the_player():
    d = make(auto=False)
    dr.start(d, 0)
    dr.pause(d, 20)
    assert dr.advance(d, 9999) == [] and dr.seconds_left(d, 9999) == 40
    dr.resume(d, 10000)
    assert dr.seconds_left(d, 10000) == 40
    dr.pick(d, "t0", d["pool"][0]["id"], 1, 10001)
    dr.undo(d, 10002)
    assert dr.on_clock(d)["id"] == "t0" and d["pool"][0] in dr.available(d)


def test_undo_reopens_a_finished_draft():
    d = make(2)
    dr.start(d, 0)
    dr.advance(d, 0)
    dr.undo(d, 1)
    assert d["status"] == dr.LIVE and len(d["picks"]) == 25


def test_recommendations_can_all_be_drafted_and_explain_themselves():
    d = make(4, auto=False)
    dr.start(d, 0)
    while d["status"] == dr.LIVE:
        team = dr.on_clock(d)["id"]
        recs = dr.recommend(d, team)
        assert recs and all(dr.can_add(d, team, r["player"]) and r["reasons"] for r in recs)
        dr.pick(d, team, recs[-1]["player"]["id"], len(d["picks"]) + 1, 0)


def test_too_few_players_is_refused():
    with pytest.raises(dr.DraftError):
        dr.new_draft([{"id": "a", "name": "A"}, {"id": "b", "name": "B"}], [], Settings())


def test_trade_evaluation():
    d = make(2, POINTS)
    dr.start(d, 0)
    dr.advance(d, 0)
    s = Settings(scoring=POINTS)
    a, b = dr.roster(d, "t0"), dr.roster(d, "t1")
    best, worst = max(a, key=lambda p: p["value"]), min(b, key=lambda p: p["value"])
    r = evaluate(a, b, [best["id"]], [worst["id"]], s)
    assert not r["legal"] or (r["my_change"] < 0 and r["verdict"] == "Hurts your lineup")
    same = evaluate(a, b, [], [], s)
    assert same["my_change"] == same["their_change"] == 0


def test_addable_agrees_with_the_one_by_one_check():
    d = make(3, auto=False)
    dr.start(d, 0)
    while d["status"] == dr.LIVE:
        team = dr.on_clock(d)["id"]
        assert dr.addable(d, team) == [p for p in dr.available(d) if dr.can_add(d, team, p)]
        dr.pick(d, team, dr.addable(d, team)[0]["id"], len(d["picks"]) + 1, 0)


def test_survival_odds_and_scarcity_follow_baseballs_rules():
    """Ported design with the direction fixed: the best players left are the least likely to last."""
    from fantasy import draft as d

    top, deep = d.survival(1 + 2, 20, 10), d.survival(1 + 59, 20, 10)
    assert top < 0.2 and deep > 0.95
    assert d.survival(3, None, 10) is None
    assert d.survival_label(0.8).startswith("likely") and d.survival_label(0.1).startswith("very unlikely")
    assert d.survival(25, 20, 10, tight=2.0) < d.survival(25, 20, 10)


def test_the_coach_says_when_a_player_will_not_last():
    pool = build_pool(provider().player_totals("2026-27").data, Settings())
    draft = dr.new_draft([{"id": f"t{i}", "name": f"T{i}"} for i in range(10)], pool, Settings())
    dr.start(draft, 0)
    first = dr.recommend(draft, "t0", 5)
    assert first[0]["survival"] < 0.2 and "take him now" in " ".join(first[0]["reasons"]) or first[0]["survival"] < 0.3
    assert all(r["survival"] is not None for r in first) and dr.next_turn(draft, "t0") == 20
    assert set(dr.scarcity(draft)) == {"PG", "SG", "SF", "PF", "C"}


def test_the_first_clock_waits_for_the_manager_on_the_clock():
    """Baseball's lesson: a slow first page load must not cost anyone the first pick."""
    pool = build_pool(provider().player_totals("2026-27").data, Settings())
    fresh = dr.new_draft([{"id": "a", "name": "A"}, {"id": "b", "name": "B"}], pool, Settings())
    dr.start(fresh, 0, armed=False)
    assert dr.advance(fresh, 100) == [] and fresh["deadline"] is None  # nobody has seen it yet: no auto-pick
    assert not dr.should_arm(fresh, "b", 100) and dr.should_arm(fresh, "a", 100)  # only the manager on the clock
    assert dr.arm(fresh, 100) and fresh["deadline"] == 100 + fresh["settings"]["pick_seconds"]
    assert not dr.arm(fresh, 101)  # once
    late = dr.new_draft([{"id": "a", "name": "A"}, {"id": "b", "name": "B"}], pool, Settings())
    dr.start(late, 0, armed=False)
    assert dr.should_arm(late, None, dr.ARM_GRACE)  # an absent manager cannot stall the draft
    dr.pick(late, "a", late["pool"][0]["id"], 1, 5)  # a manager may pick before the clock starts
    assert late["deadline"] == 5 + late["settings"]["pick_seconds"]
    paused = dr.new_draft([{"id": "a", "name": "A"}, {"id": "b", "name": "B"}], pool, Settings())
    dr.start(paused, 0, armed=False)
    dr.pause(paused, 10)
    assert paused["left"] == paused["settings"]["pick_seconds"]


def test_every_roster_preset_drafts_to_the_end():
    from fantasy.rules import ROSTER_PRESETS

    pool = build_pool(provider().player_totals("2026-27").data, Settings())
    for name, slots in ROSTER_PRESETS.items():
        settings = Settings(slots=slots)
        d = dr.new_draft([{"id": f"t{i}", "name": f"T{i}", "auto": True} for i in range(8)], pool, settings)
        dr.start(d, 0)
        dr.advance(d, 1)
        assert d["status"] == dr.COMPLETE and len(d["picks"]) == 8 * len(slots), name
        assert all(roster_fits(dr.roster(d, f"t{i}"), list(slots)) for i in range(8))
