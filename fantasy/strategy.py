"""Draft strategies: which categories to chase, and which to give up on purpose."""

from __future__ import annotations

from fantasy.rules import CATEGORIES, Settings

BALANCED = "balanced"
STRATEGIES = {
    BALANCED: {"name": "Balanced", "ignore": (), "favour": (), "modes": ("categories", "points"),
               "about": "Take the best player available and fill your lineup."},
    "big_men": {"name": "Big men", "ignore": ("FT_PCT", "FG3M"), "favour": ("REB", "BLK", "FG_PCT"),
                "modes": ("categories",),
                "about": "Win rebounds, blocks and FG%. Give up free-throw percentage and threes."},
    "guards": {"name": "Guards and shooters", "ignore": ("BLK", "FG_PCT"), "favour": ("AST", "STL", "FG3M", "FT_PCT"),
               "modes": ("categories",),
               "about": "Win assists, steals, threes and FT%. Give up blocks and FG%."},
    "low_turnover": {"name": "Low turnovers", "ignore": ("AST",), "favour": ("TOV", "FG_PCT", "BLK"),
                     "modes": ("categories",),
                     "about": "Win turnovers and the percentages with efficient role players. Give up assists."},
    "durable": {"name": "Durable", "ignore": (), "favour": (), "modes": ("categories", "points"),
                "about": "Prefer players who have played nearly every game this season."},
}
_BOOST = 0.35


def choices(settings: Settings) -> list[str]:
    return [k for k, s in STRATEGIES.items() if settings.scoring in s["modes"]]


def plan_value(player: dict, strategy: str, settings: Settings) -> float:
    """A player's value to someone following ``strategy``."""
    plan, value = STRATEGIES[strategy], player["value"]
    if settings.scoring == CATEGORIES:
        z = player.get("z", {})
        value += sum(_BOOST * z.get(c, 0.0) for c in plan["favour"] if c in settings.categories)
        value -= sum(z.get(c, 0.0) for c in plan["ignore"] if c in settings.categories)
    if strategy == "durable":
        missed = 1 - min(1.0, player.get("availability", 1.0))
        value -= missed * (6 if settings.scoring == CATEGORIES else 15)
    return round(value, 2)
