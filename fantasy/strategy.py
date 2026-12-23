"""Draft strategies: which categories to chase, and which to give up on purpose.

Built-in strategies live in ``STRATEGIES``. A manager can also save their own (Baseball's saved named strategies):
a name, the categories to chase and to give up, positions to favour, how strongly to follow it, whether to avoid
players who miss games, and notes. A custom strategy travels inside each draft that uses it
(``draft["custom_strategies"]``), so recommendations, computer picks and auction bids all follow it.
"""

from __future__ import annotations

import re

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
CUSTOM_PREFIX = "my-"
ALL_CATEGORIES = ("PTS", "REB", "AST", "STL", "BLK", "FG3M", "FG_PCT", "FT_PCT", "TOV")
POSITIONS = ("PG", "SG", "SF", "PF", "C")
STRENGTHS = {1: "Lightly", 2: "Firmly", 3: "Strictly"}


class StrategyError(ValueError):
    pass


def custom(name: str, favour: list[str] = (), ignore: list[str] = (), positions: list[str] = (),
           durable: bool = False, strength: int = 2, notes: str = "") -> dict:
    """A checked custom strategy. Chased and given-up categories may not overlap; a strategy that only favours
    positions or durability also works in points leagues."""
    name = re.sub(r"\s+", " ", str(name or "")).strip()[:40]
    if not name:
        raise StrategyError("Give the strategy a name.")
    favour = [c for c in ALL_CATEGORIES if c in set(favour)]
    ignore = [c for c in ALL_CATEGORIES if c in set(ignore)]
    if set(favour) & set(ignore):
        raise StrategyError("A category cannot be both chased and given up.")
    if len(ignore) > 3:
        raise StrategyError("Give up at most three categories; more than that rarely wins a week.")
    positions = [p for p in POSITIONS if p in set(positions)]
    strength = int(strength) if int(strength) in STRENGTHS else 2
    parts = []
    if favour:
        parts.append("Chase " + ", ".join(favour) + ".")
    if ignore:
        parts.append("Give up " + ", ".join(ignore) + ".")
    if positions:
        parts.append("Favour " + "/".join(positions) + ".")
    if durable:
        parts.append("Avoid players who miss games.")
    return {"name": name, "favour": tuple(favour), "ignore": tuple(ignore), "positions": tuple(positions),
            "durable": bool(durable), "strength": strength, "notes": str(notes or "")[:300],
            "modes": ("categories", "points") if not (favour or ignore) else ("categories",),
            "about": " ".join(parts) or "Take the best player available.", "custom": True}


def new_key(name: str, taken: set[str]) -> str:
    base = CUSTOM_PREFIX + (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24] or "strategy")
    key, n = base, 2
    while key in taken or key in STRATEGIES:
        key, n = f"{base}-{n}", n + 1
    return key


def resolve(key: str, mine: dict | None = None) -> dict:
    """The strategy behind a key: a built-in one, or one of the manager's own."""
    return STRATEGIES.get(key) or (mine or {}).get(key) or STRATEGIES[BALANCED]


def choices(settings: Settings, mine: dict | None = None) -> list[str]:
    built_in = [k for k, s in STRATEGIES.items() if settings.scoring in s["modes"]]
    return built_in + [k for k, s in (mine or {}).items() if settings.scoring in s.get("modes", ())]


def name_of(key: str, mine: dict | None = None) -> str:
    plan = resolve(key, mine)
    return plan["name"] + (" (yours)" if plan.get("custom") else "")


def plan_value(player: dict, strategy: str, settings: Settings, mine: dict | None = None) -> float:
    """A player's value to someone following ``strategy``."""
    plan, value = resolve(strategy, mine), player["value"]
    strength = plan.get("strength", 1) if plan.get("custom") else 1
    categories = settings.scoring == CATEGORIES
    if categories:
        z = player.get("z", {})
        value += sum(_BOOST * strength * z.get(c, 0.0) for c in plan["favour"] if c in settings.categories)
        value -= sum(z.get(c, 0.0) for c in plan["ignore"] if c in settings.categories)
    if plan.get("positions") and set(player.get("positions", [])) & set(plan["positions"]):
        value += (0.4 if categories else 2.0) * strength
    if strategy == "durable" or plan.get("durable"):
        missed = 1 - min(1.0, player.get("availability", 1.0))
        value -= missed * (6 if categories else 15)
    return round(value, 2)
