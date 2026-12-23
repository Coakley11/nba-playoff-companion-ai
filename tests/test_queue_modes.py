"""Queue modes and the automatic-pick choice (Baseball's queue modes and auto-pick preferences)."""

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from fantasy import draft as dr  # noqa: E402
from fantasy.rules import Settings  # noqa: E402
from fantasy.valuation import build_pool  # noqa: E402
from hoops_core.suppliers.practice import PracticeSupplier  # noqa: E402

POOL = build_pool(PracticeSupplier(today=lambda: date(2026, 12, 22)).player_totals("2026-27"), Settings(), teams=2)


def fresh():
    d = dr.new_draft([{"id": "a", "name": "A"}, {"id": "b", "name": "B"}], POOL, Settings())
    dr.start(d, 0)
    return d


def test_a_fixed_queue_takes_the_first_queued_player_and_an_adaptive_one_the_best_fit():
    d = fresh()
    late, early = POOL[30]["id"], POOL[2]["id"]  # queued worst first
    dr.set_queue(d, "a", [late, early])
    assert dr.auto_choice(d, "a") == (late, dr.QUEUE)
    dr.set_queue_mode(d, "a", "adaptive")
    assert dr.auto_choice(d, "a") == (early, dr.QUEUE)
    with pytest.raises(dr.DraftError):
        dr.set_queue_mode(d, "a", "random")


def test_with_nothing_queued_the_app_takes_the_coachs_pick_or_the_best_left_on_the_board():
    d = fresh()
    coach = dr.recommend(d, "a", 1)[0]["player"]["id"]
    assert dr.auto_choice(d, "a") == (coach, dr.AUTO)
    dr.set_auto_pref(d, "a", "board")
    best = min(dr.addable(d, "a"), key=lambda p: p["rank"])["id"]
    assert dr.auto_choice(d, "a") == (best, dr.AUTO)
    with pytest.raises(dr.DraftError):
        dr.set_auto_pref(d, "a", "anyone")
    assert "queue_modes" not in fresh()  # a draft nobody changed keeps the old behaviour
