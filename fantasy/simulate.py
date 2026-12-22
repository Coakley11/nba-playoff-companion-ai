"""Simulated game lines, for practice-season weeks the NBA has not played yet.

Only the practice season uses these, and only when the player chooses to play ahead of the NBA calendar. Each
player's line for a game is drawn around his per-game averages so far, with game-to-game variation, and he misses
games about as often as he has so far. The same player on the same day always gets the same line, so a page that
redraws never changes a result. Simulated weeks are always labelled as simulated.
"""

from __future__ import annotations

import math
import random
from datetime import date, timedelta

COUNTS = ("PTS", "REB", "AST", "STL", "BLK", "TOV", "FG3M")


def game_days(schedule: list[dict] | None, start: date, end: date) -> dict[str, list[date]]:
    """Each team's regular-season game days from start to end, from the NBA calendar."""
    days: dict[str, list[date]] = {}
    for g in schedule or []:
        if g.get("type") != "regular" or g.get("postponed") or not g.get("date") or not start <= g["date"] <= end:
            continue
        for side in ("home", "away"):
            days.setdefault(g[side]["tricode"], []).append(g["date"])
    return days


def _fallback(team: str, start: date, end: date) -> list[date]:
    """No calendar for this team: a game every other day, a usual NBA rhythm."""
    offset = sum(map(ord, team)) % 2
    return [start + timedelta(days=i) for i in range((end - start).days + 1) if (start.toordinal() + i + offset) % 2 == 0]


def _draw(rng: random.Random, mean: float) -> int:
    """A whole number near the average, spread about as much as real game-to-game totals are."""
    if mean <= 0:
        return 0
    return max(0, round(rng.gauss(mean, 1.15 * math.sqrt(mean))))


def _made(rng: random.Random, attempts: int, rate: float) -> int:
    return sum(rng.random() < rate for _ in range(attempts))


def line(player: dict, day: date) -> dict | None:
    """One simulated game, or None if he sits this one out."""
    rng = random.Random(f"simulated|{player['id']}|{day.isoformat()}")
    if rng.random() > player.get("availability", 1.0):
        return None
    avg = player["stats"]
    fga = _draw(rng, avg.get("FGA", 0))
    fta = _draw(rng, avg.get("FTA", 0))
    fgm = _made(rng, fga, avg["FGM"] / avg["FGA"] if avg.get("FGA") else 0.0)
    ftm = _made(rng, fta, avg["FTM"] / avg["FTA"] if avg.get("FTA") else 0.0)
    out = {k: _draw(rng, avg.get(k, 0)) for k in COUNTS}
    out["FG3M"] = min(out["FG3M"], fgm)
    out.update(FGA=fga, FGM=fgm, FTA=fta, FTM=ftm, PTS=2 * (fgm - out["FG3M"]) + 3 * out["FG3M"] + ftm)
    return out


def week_lines(players: list[dict], schedule: list[dict] | None, start: date, end: date) -> list[dict]:
    """Every player's simulated games from start to end, both included, shaped like real game lines."""
    if end < start:
        return []
    days = game_days(schedule, start, end) if schedule else None  # a week with no games (the All-Star break) stays empty
    out = []
    for p in players:
        for day in days.get(p["team"], []) if days is not None else _fallback(p["team"], start, end):
            stats = line(p, day)
            if stats is not None:
                out.append({"player_id": p["id"], "name": p["name"], "team": p["team"], "date": day,
                            "game_id": f"simulated-{p['team']}-{day.isoformat()}", "simulated": True, "stats": stats})
    return out
