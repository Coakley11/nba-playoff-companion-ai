"""Strategy lab: each strategy drafts from the same seats and plays the same simulated seasons."""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from fantasy import draft as dr  # noqa: E402
from fantasy import strategy_lab as lab  # noqa: E402
from fantasy.rules import POINTS, Settings  # noqa: E402
from fantasy.strategy import BALANCED  # noqa: E402
from fantasy.valuation import build_pool  # noqa: E402
from hoops_core.suppliers.practice import PracticeSupplier  # noqa: E402

SETTINGS = Settings()
TOTALS = PracticeSupplier(today=lambda: date(2026, 12, 22)).player_totals("2026-27")
POOL = build_pool(TOTALS, SETTINGS, teams=8)


def per_game(draft, team, stat):
    return sum(p["stats"][stat] for p in dr.roster(draft, team))


def test_computer_teams_draft_in_different_ways():
    styles = lab.computer_styles(SETTINGS, 9)
    assert styles.count(BALANCED) == 5 and len(set(styles)) >= 4
    assert set(lab.computer_styles(Settings(scoring=POINTS), 7)) <= {BALANCED, "durable"}


def test_seats_spread_from_first_to_last():
    assert lab.seats(8, 3)[0] == 1 and lab.seats(8, 3)[-1] == 8 and len(set(lab.seats(8, 4))) == 4
    assert lab.seats(8, 1) == [4]


def test_a_lab_draft_finishes_and_follows_the_plan():
    big = lab.draft_with(POOL, SETTINGS, 8, 4, "big_men")
    small = lab.draft_with(POOL, SETTINGS, 8, 4, "guards")
    for d in (big, small):
        assert d["status"] == dr.COMPLETE and len(dr.roster(d, lab.ME)) == SETTINGS.roster_size
        assert {d["strategies"][t["id"]] for t in d["teams"] if t["id"] != lab.ME} != {BALANCED}
    assert big["strategies"][lab.ME] == "big_men" and small["strategies"][lab.ME] == "guards"
    assert per_game(big, lab.ME, "BLK") > per_game(small, lab.ME, "BLK")
    assert per_game(small, lab.ME, "AST") > per_game(big, lab.ME, "AST")


def test_a_lab_season_is_played_to_a_champion():
    out = lab.play_season(lab.draft_with(POOL, SETTINGS, 8, 1, BALANCED))
    assert out["complete"] and out["teams"] == 8 and 1 <= out["rank"] <= 8
    assert out["W"] + out["L"] + out["T"] == lab.LAB_WEEKS
    assert out["playoffs"] == (out["rank"] <= 4) and (not out["champion"] or out["playoffs"])


def test_the_lab_compares_strategies_fairly_and_repeatably():
    seen = []
    first = lab.run(POOL, SETTINGS, 8, ["big_men", "guards"], 2, seen.append)
    again = lab.run(POOL, SETTINGS, 8, ["guards", "big_men"], 2)
    assert seen[-1] == 1.0 and len(seen) == 4
    assert [r["plan"] for r in first] == [r["plan"] for r in again]
    assert [r["finish"] for r in first] == sorted(r["finish"] for r in first)
    for r in first:
        assert [s["seat"] for s in r["seasons"]] == [1, 8]
        assert 0 <= r["playoffs"] <= 1 and r["titles"] <= 2
    assert lab.run(POOL, Settings(scoring=POINTS), 8, ["big_men"], 1) == []  # not a points-league plan


def test_a_custom_strategy_is_checked_and_followed():
    import pytest

    from fantasy import strategy as sg

    with pytest.raises(sg.StrategyError):
        sg.custom("", ["REB"])
    with pytest.raises(sg.StrategyError):
        sg.custom("Both", ["REB"], ["REB"])
    with pytest.raises(sg.StrategyError):
        sg.custom("Too many", [], ["REB", "AST", "STL", "BLK"])
    plan = sg.custom("  Bigs   only ", ["REB", "BLK"], ["FT_PCT"], ["C"], True, 3, "my note")
    assert plan["name"] == "Bigs only" and plan["modes"] == ("categories",) and plan["custom"]
    assert sg.custom("Centers", positions=["C"])["modes"] == ("categories", "points")
    mine = {"my-bigs": plan}
    center = next(p for p in POOL if "C" in p["positions"] and p["z"].get("BLK", 0) > 1)
    assert sg.plan_value(center, "my-bigs", SETTINGS, mine) > sg.plan_value(center, BALANCED, SETTINGS) + 1
    assert sg.new_key("Bigs only", {"my-bigs-only"}) == "my-bigs-only-2"
    assert sg.choices(Settings(scoring=POINTS), mine) == ["balanced", "durable"]


def test_two_managers_with_the_same_strategy_key_keep_their_own():
    from fantasy import strategy as sg

    teams = [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}]
    draft = dr.new_draft(teams, POOL, SETTINGS)
    dr.use_custom_strategy(draft, "a", "my-plan", sg.custom("Mine", ["REB"]))
    dr.use_custom_strategy(draft, "b", "my-plan", sg.custom("Theirs", ["AST"]))
    assert draft["strategies"] == {"a": "my-plan@a", "b": "my-plan@b"}
    assert draft["custom_strategies"]["my-plan@a"]["favour"] == ("REB",)
    assert draft["custom_strategies"]["my-plan@b"]["favour"] == ("AST",)
    assert "notes" not in draft["custom_strategies"]["my-plan@a"] or not draft["custom_strategies"]["my-plan@a"]["notes"]


def test_auction_bids_follow_the_strategy():
    from fantasy import auction as au

    teams = [{"id": "a", "name": "A", "auto": True}, {"id": "b", "name": "B", "auto": True}]
    draft = au.new_auction(teams, POOL, Settings(draft_type="auction"))
    dr.set_strategy(draft, "b", "big_men")
    center = next(p for p in POOL if p["z"].get("BLK", 0) > 1.5 and p["z"].get("REB", 0) > 1)
    shooter = next(p for p in POOL if p["z"].get("FG3M", 0) > 1.5 and p["z"].get("FT_PCT", 0) > 1)
    assert au.taste(draft, "a", center) == 1.0  # balanced pays the fair price
    assert au.taste(draft, "b", center) > 1.0 > au.taste(draft, "b", shooter)
    assert 0.5 <= au.taste(draft, "b", shooter) and au.taste(draft, "b", center) <= 1.5


def test_the_lab_compares_formats_and_draft_types_and_explains_itself():
    res = lab.compare(TOTALS, ["balanced", "big_men", "durable"], teams=8, runs=2,
                      scorings=("categories", "points"), kinds=("snake", "auction"))
    rows = res["rows"]
    # big_men only exists in category leagues: 3 + 2 plans per draft type
    assert len(rows) == 10 and res["seasons"] == 20
    assert {r["kind"] for r in rows} == {"snake", "auction"} and {r["scoring"] for r in rows} == {"categories", "points"}
    for r in rows:
        assert all(s["complete"] for s in r["seasons"]) and r["runs"] == 2 and r["margin"] is not None
        assert set(r["positions"]) == {"G", "F", "C"} and sum(r["positions"].values()) >= 13
        assert all(1 <= v <= 8 for v in r["ranks"].values())
    big = next(r for r in rows if r["plan"] == "big_men" and r["kind"] == "snake")
    bal = next(r for r in rows if r["plan"] == "balanced" and r["kind"] == "snake" and r["scoring"] == "categories")
    assert big["ranks"]["BLK"] < bal["ranks"]["BLK"] and big["ranks"]["FT_PCT"] > bal["ranks"]["FT_PCT"]
    text = lab.why(big, rows)
    assert "Balanced" in text and "average rank of 8" in text
    assert ("No clear difference" in text) != ("places better" in text or "places worse" in text)


def test_the_lab_never_claims_a_difference_inside_the_margin_of_error():
    seasons = [{"rank": r, "teams": 8, "W": 9, "L": 9, "T": 0, "playoffs": r <= 4, "champion": r == 1, "seat": 1,
                "profile": {"ranks": {"REB": 4}, "positions": {"G": 5, "F": 5, "C": 3}, "availability": 0.9}}
               for r in (1, 8)]
    near = lab._summary("big_men", None, seasons, "categories", "snake")
    base = lab._summary("balanced", None, [{**s, "rank": 9 - s["rank"]} for s in seasons], "categories", "snake")
    assert near["margin"] == 4.9 and "No clear difference" in lab.why(near, [near, base])
