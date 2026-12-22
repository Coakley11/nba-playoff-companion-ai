"""What a trade does to both teams, in numbers."""

from __future__ import annotations

from fantasy.lineup import assign, roster_fits
from fantasy.rules import CATEGORIES, Settings
from fantasy.valuation import team_profile


def lineup_value(players: list[dict], settings: Settings) -> float:
    """Total value of the best starting lineup. The bench does not count."""
    starters = [s for s in settings.slots if s != "BN"]
    return round(sum(p["value"] for p in assign(players, starters, lambda p: p["value"]).values()), 2)


def evaluate(mine: list[dict], theirs: list[dict], give: list[str], get: list[str], settings: Settings) -> dict:
    out = [p for p in mine if p["id"] in set(give)]
    back = [p for p in theirs if p["id"] in set(get)]
    my_after = [p for p in mine if p not in out] + back
    their_after = [p for p in theirs if p not in back] + out
    slots = list(settings.slots)
    result = {
        "legal": all(len(r) <= len(slots) and roster_fits(r, slots) for r in (my_after, their_after)),
        "my_change": round(lineup_value(my_after, settings) - lineup_value(mine, settings), 2),
        "their_change": round(lineup_value(their_after, settings) - lineup_value(theirs, settings), 2),
        "categories": {},
    }
    if settings.scoring == CATEGORIES:
        a, b = team_profile(mine, settings.categories), team_profile(my_after, settings.categories)
        result["categories"] = {c: round(b[c] - a[c], 2) for c in settings.categories}
    close = 0.5 if settings.scoring == CATEGORIES else 1.5
    me, them = result["my_change"], result["their_change"]
    result["verdict"] = (
        "Not allowed: a roster would not fit its slots" if not result["legal"]
        else "Helps both lineups" if me > close and them > close
        else "Helps you" if me > close
        else "Hurts your lineup" if me < -close
        else "About even for your lineup")
    return result
