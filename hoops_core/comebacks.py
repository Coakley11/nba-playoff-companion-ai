"""How often teams really come back, counted from this season's games.

Counted from the quarter scores of 325 regular-season games, October 20 to December 8, 2026. These are small
samples, so a group is only quoted when it has at least 20 games.
"""

from __future__ import annotations

SAMPLE = "in 325 games this season, through December 8"
MINIMUM = 20
# (quarters played, smallest deficit, largest deficit): (games, comebacks)
_TABLE = {
    (1, 1, 4): (118, 59), (1, 5, 9): (105, 34), (1, 10, 14): (51, 16), (1, 15, 19): (22, 7), (1, 20, 99): (11, 1),
    (2, 1, 4): (75, 24), (2, 5, 9): (91, 30), (2, 10, 14): (77, 15), (2, 15, 19): (35, 3), (2, 20, 99): (33, 2),
    (3, 1, 4): (69, 28), (3, 5, 9): (83, 20), (3, 10, 14): (61, 4), (3, 15, 19): (37, 2), (3, 20, 99): (62, 0),
}


def rate(quarters: int, deficit: int) -> dict | None:
    for (q, low, high), (games, won) in _TABLE.items():
        if q == quarters and low <= deficit <= high and games >= MINIMUM:
            return {"low": low, "high": high, "games": games, "won": won, "share": won / games}
    return None


def sentence(quarters: int, deficit: int) -> str:
    r = rate(quarters, deficit)
    if not r:
        return ""
    size = f"{r['low']} or more" if r["high"] == 99 else f"{r['low']} to {r['high']}"
    when = {1: "after one quarter", 2: "at halftime", 3: "after three quarters"}[quarters]
    return f"Teams down {size} {when} came back to win {r['won']} of {r['games']} times {SAMPLE}."
