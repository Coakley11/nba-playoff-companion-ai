"""The live draft room's status strip: who is up next and when you pick next (Baseball's strip)."""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from fantasy import draft as dr  # noqa: E402
from fantasy.league_ui import status_strip  # noqa: E402
from fantasy.rules import Settings  # noqa: E402
from fantasy.valuation import build_pool  # noqa: E402
from hoops_core.suppliers.practice import PracticeSupplier  # noqa: E402


def test_the_strip_names_the_next_team_and_counts_down_to_your_pick():
    totals = PracticeSupplier(today=lambda: date(2026, 12, 22)).player_totals("2026-27")
    teams = [{"id": t, "name": f"Team {t}"} for t in "abcd"]
    draft = dr.new_draft(teams, build_pool(totals, Settings(), teams=4), Settings())
    dr.start(draft, 0)
    assert status_strip(draft, "a") == "Up next: Team b"  # a is on the clock: no "next pick" line
    assert status_strip(draft, "c") == "Up next: Team b · your next pick: No. 3 (2 away)"
    assert status_strip(draft, "b") == "Up next: you · your next pick: No. 2 (1 away)"
    for n, t in enumerate("abc", 1):
        dr.pick(draft, t, dr.available(draft)[0]["id"], n, 0)
    # pick 4 (d), then the snake turns: d again at 5
    assert status_strip(draft, "d") == "Up next: you"
    assert status_strip(draft, "a") == "Up next: Team d · your next pick: No. 8 (4 away)"
