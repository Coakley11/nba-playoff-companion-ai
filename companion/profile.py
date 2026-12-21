"""What the companion knows about a fan. Kept apart from anything to do with fantasy teams."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from hoops_core import teams

SESSION_KEY = "companion_profile"
INTERESTS = ("Injuries", "Standings race", "Player milestones", "Opponent scouting", "Franchise history")
MAX_PLAYERS = 5


@dataclass
class CompanionProfile:
    team: str = "NYK"
    players: list[str] = field(default_factory=list)  # NBA player ids
    interests: list[str] = field(default_factory=lambda: list(INTERESTS))

    def to_state(self) -> dict:
        return asdict(self)


def from_state(state: object, *, default_team: object = None) -> CompanionProfile:
    """Rebuild a saved profile, ignoring anything unrecognised."""
    saved = state if isinstance(state, dict) else {}
    team = teams.resolve(saved.get("team")) or teams.resolve(default_team) or teams.TEAMS["NYK"]
    players = list(dict.fromkeys(str(p) for p in saved.get("players") or [] if str(p).isdigit()))
    interests = saved.get("interests")
    return CompanionProfile(
        team=team["tricode"],
        players=players[:MAX_PLAYERS],
        interests=[i for i in interests if i in INTERESTS] if isinstance(interests, list) else list(INTERESTS),
    )
