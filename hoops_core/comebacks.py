"""How often teams really come back, counted from this season's games.

``count`` works it out from the quarter scores in the schedule, so the numbers stay current. When the schedule has no
quarter scores, the table below is used: 325 regular-season games, October 20 to December 8, 2026. These are small
samples, so a group is only quoted when it has at least 20 games.
"""

from __future__ import annotations

SAMPLE = "in 325 games this season, through December 8"
MINIMUM = 20
ENOUGH = 200  # games with quarter scores before the season's own count replaces the table below
BANDS = ((1, 4), (5, 9), (10, 14), (15, 19), (20, 99))
# (quarters played, smallest deficit, largest deficit): (games, comebacks)
_TABLE = {
    (1, 1, 4): (118, 59), (1, 5, 9): (105, 34), (1, 10, 14): (51, 16), (1, 15, 19): (22, 7), (1, 20, 99): (11, 1),
    (2, 1, 4): (75, 24), (2, 5, 9): (91, 30), (2, 10, 14): (77, 15), (2, 15, 19): (35, 3), (2, 20, 99): (33, 2),
    (3, 1, 4): (69, 28), (3, 5, 9): (83, 20), (3, 10, 14): (61, 4), (3, 15, 19): (37, 2), (3, 20, 99): (62, 0),
}


def count(games: list[dict]) -> tuple[dict, str] | None:
    """(table, sample text) from this season's finished regular-season games, or None with too few quarter scores."""
    table: dict[tuple, list[int]] = {(q, low, high): [0, 0] for q in (1, 2, 3) for low, high in BANDS}
    done = [g for g in games if g["type"] == "regular" and g["status"] == "final" and g["home"]["score"] is not None
            and len(g["home"]["periods"]) >= 4 and len(g["away"]["periods"]) >= 4]
    if len(done) < ENOUGH:
        return None
    for g in done:
        home_won = g["home"]["score"] > g["away"]["score"]
        for q in (1, 2, 3):
            lead = sum(g["home"]["periods"][:q]) - sum(g["away"]["periods"][:q])
            if lead == 0:
                continue
            band = next(b for b in BANDS if b[0] <= abs(lead) <= b[1])
            cell = table[(q, *band)]
            cell[0] += 1
            cell[1] += (lead > 0) != home_won  # the team behind won
    last = max(g["date"] for g in done)
    return {k: (v[0], v[1]) for k, v in table.items()}, f"in {len(done)} games this season, through {last:%B} {last.day}"


def rate(quarters: int, deficit: int, table: dict | None = None) -> dict | None:
    for (q, low, high), (games, won) in (table or _TABLE).items():
        if q == quarters and low <= deficit <= high and games >= MINIMUM:
            return {"low": low, "high": high, "games": games, "won": won, "share": won / games}
    return None


def sentence(quarters: int, deficit: int, counted: tuple[dict, str] | None = None) -> str:
    """``counted``: the result of ``count`` for this season, when there is one."""
    table, sample = counted or (None, SAMPLE)
    r = rate(quarters, deficit, table)
    if not r:
        return ""
    size = f"{r['low']} or more" if r["high"] == 99 else f"{r['low']} to {r['high']}"
    when = {1: "after one quarter", 2: "at halftime", 3: "after three quarters"}[quarters]
    return f"Teams down {size} {when} came back to win {r['won']} of {r['games']} times {sample}."
