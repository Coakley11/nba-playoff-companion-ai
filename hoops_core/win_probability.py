"""Our own win-probability estimate (never a bookmaker's or the NBA's).

The final margin is treated as normal around an expected margin; during a game the remaining margin
shrinks with the square root of the time left. Team strength is average point margin, pulled toward zero
early in the season. How the constants were chosen and tested: docs/2027/WIN_PROBABILITY.md.
"""

from __future__ import annotations

import math

HOME_EDGE = 2.0
MARGIN_SD = 14.5
LIVE_SD = 15.5  # during a game; checked by quarter on 424 games of 2026-27 (docs/2027/WIN_PROBABILITY.md)
SHRINK_GAMES = 10
REGULATION = 48 * 60
LAST_SHOT = 12  # one possession can still swing the score, however little time shows
LABEL = "Daniel AI estimate"


def _phi(z: float) -> float:
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def rating(margins: list[int]) -> float:
    return sum(margins) / (len(margins) + SHRINK_GAMES)


def expected_margin(home_rating: float, away_rating: float, *, neutral: bool = False) -> float:
    return home_rating - away_rating + (0.0 if neutral else HOME_EDGE)


def seconds_remaining(period: int, clock_seconds: float) -> float:
    """Time left in regulation, or in the current overtime."""
    return max(0.0, clock_seconds) + max(0, 4 - period) * 720


def home_win_probability(expected: float, *, lead: int = 0, seconds_left: float = REGULATION) -> float:
    """Chance the home team wins, given its current lead. Clamped to 0.1%-99.9% while time remains."""
    if seconds_left <= 0:
        return 0.5 if lead == 0 else float(lead > 0)
    share = max(seconds_left, LAST_SHOT) / REGULATION
    spread = MARGIN_SD if seconds_left >= REGULATION and lead == 0 else LIVE_SD
    p = _phi((lead + expected * share) / (spread * math.sqrt(share)))
    return min(0.999, max(0.001, p))
