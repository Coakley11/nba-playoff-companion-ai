"""Which NBA season and phase a date falls in, and what a game id means."""

from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")

# The NBA encodes the competition in the first three digits of every game id.
_GAME_TYPES = {
    "001": "preseason",
    "002": "regular",
    "003": "all_star",
    "004": "playoffs",
    "005": "play_in",
    "006": "cup_final",
}


def eastern_today(now: datetime | None = None) -> date:
    """The NBA's calendar day (Eastern), not the server's."""
    return (now or datetime.now(timezone.utc)).astimezone(EASTERN).date()


def season_for(day: date) -> str:
    """'2026-27' for any day from August 2026 through July 2027."""
    start = day.year if day.month >= 8 else day.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def game_type(game_id: str) -> str:
    return _GAME_TYPES.get(str(game_id)[:3], "other")


def season_phase(day: date, games: list[dict]) -> str:
    """offseason | preseason | regular | play_in | playoffs, read from the real schedule."""
    played = {"regular": [], "preseason": [], "play_in": [], "playoffs": []}
    for g in games:
        if g["type"] in played and g.get("date"):
            played[g["type"]].append(g["date"])
    for phase in ("playoffs", "play_in", "regular", "preseason"):
        days = played[phase]
        if days and min(days) <= day <= max(days):
            return phase
    if played["regular"] and day > max(played["regular"]) and not played["playoffs"]:
        return "regular_complete"
    if played["regular"] and played["playoffs"] and max(played["regular"]) < day < min(played["playoffs"]):
        return "play_in"
    return "offseason"
