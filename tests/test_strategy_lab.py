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
