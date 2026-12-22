"""League rules: positions, roster slots and scoring settings."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

POSITIONS = ("PG", "SG", "SF", "PF", "C")
# The NBA feed only says G, F or C. A guard may play either guard slot, a forward either forward slot.
_FROM_FEED = {"G": ("PG", "SG"), "F": ("SF", "PF"), "C": ("C",)}
_SLOT_ACCEPTS = {
    **{p: frozenset({p}) for p in POSITIONS},
    "G": frozenset({"PG", "SG"}),
    "F": frozenset({"SF", "PF"}),
    "UTIL": frozenset(POSITIONS),
    "BN": frozenset(POSITIONS),
}

POINTS, CATEGORIES = "points", "categories"
# Percentages are compared by makes and attempts; fewer turnovers win.
NINE_CATEGORIES = ("PTS", "REB", "AST", "STL", "BLK", "FG3M", "FG_PCT", "FT_PCT", "TOV")
LOWER_IS_BETTER = frozenset({"TOV"})
RATIOS = {"FG_PCT": ("FGM", "FGA"), "FT_PCT": ("FTM", "FTA")}
COUNTING = ("PTS", "REB", "AST", "STL", "BLK", "FG3M", "TOV", "FGM", "FGA", "FTM", "FTA")
DEFAULT_WEIGHTS = {"PTS": 1.0, "REB": 1.2, "AST": 1.5, "STL": 3.0, "BLK": 3.0, "TOV": -1.0}
DEFAULT_SLOTS = ("PG", "SG", "G", "SF", "PF", "F", "C", "UTIL", "UTIL", "UTIL", "BN", "BN", "BN")
ROSTER_PRESETS = {  # name: slots. Standard is the common 13-player head-to-head roster.
    "Standard (13: 10 starters, 3 bench)": DEFAULT_SLOTS,
    "Small (10: 8 starters, 2 bench)": ("PG", "SG", "SF", "PF", "C", "G", "F", "UTIL", "BN", "BN"),
    "Deep (15: 10 starters, 5 bench)": DEFAULT_SLOTS + ("BN", "BN"),
}


def positions_for(feed_position: str) -> tuple[str, ...]:
    """Fantasy positions from an NBA label such as 'G', 'F-C' or 'PG'."""
    found: list[str] = []
    for part in str(feed_position or "").upper().split("-"):
        for p in _FROM_FEED.get(part, (part,) if part in POSITIONS else ()):
            if p not in found:
                found.append(p)
    return tuple(p for p in POSITIONS if p in found)


def fits(positions: tuple[str, ...] | list[str], slot: str) -> bool:
    if slot in ("UTIL", "BN"):
        return True  # also covers players the feed has not given a position
    return bool(_SLOT_ACCEPTS[slot] & set(positions))


@dataclass(frozen=True)
class Settings:
    scoring: str = CATEGORIES
    slots: tuple[str, ...] = DEFAULT_SLOTS
    weights: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    categories: tuple[str, ...] = NINE_CATEGORIES
    pick_seconds: int = 60
    playoff_teams: int = 4
    waiver_days: int = 1
    trade_review: str = "none"  # "none", or "commissioner": an accepted trade waits for the commissioner
    waivers: str = "priority"  # "priority" (rolling order) or "faab": blind bids from a virtual season budget
    faab_budget: int = 100  # virtual dollars for the season; never real money
    draft_type: str = "snake"  # "snake" or "auction": nominate and bid from a virtual draft budget
    auction_budget: int = 200

    def __post_init__(self) -> None:
        if self.scoring not in (POINTS, CATEGORIES):
            raise ValueError(f"unknown scoring: {self.scoring}")
        if not self.slots or any(s not in _SLOT_ACCEPTS for s in self.slots):
            raise ValueError("unknown roster slot")
        if self.scoring == CATEGORIES and (not self.categories or set(self.categories) - set(NINE_CATEGORIES)):
            raise ValueError("unknown category")
        if set(self.weights) - set(COUNTING):
            raise ValueError("unknown scoring statistic")
        if self.playoff_teams not in (2, 4, 8):
            raise ValueError("playoffs take 2, 4 or 8 teams")
        if self.trade_review not in ("none", "commissioner"):
            raise ValueError("unknown trade review")
        if self.waivers not in ("priority", "faab"):
            raise ValueError("unknown waiver system")
        if not 10 <= int(self.faab_budget) <= 1000:
            raise ValueError("the waiver budget is 10 to 1000")
        if self.draft_type not in ("snake", "auction"):
            raise ValueError("unknown draft type")
        if not 50 <= int(self.auction_budget) <= 1000 or int(self.auction_budget) < len(self.slots):
            raise ValueError("the auction budget is 50 to 1000, and at least one per roster spot")

    @property
    def roster_size(self) -> int:
        return len(self.slots)

    def to_state(self) -> dict:
        return {**asdict(self), "slots": list(self.slots), "categories": list(self.categories)}

    @classmethod
    def from_state(cls, state: dict) -> Settings:
        known = {k: v for k, v in state.items() if k in cls.__dataclass_fields__}
        for k in ("slots", "categories"):
            if k in known:
                known[k] = tuple(known[k])
        return cls(**known)
