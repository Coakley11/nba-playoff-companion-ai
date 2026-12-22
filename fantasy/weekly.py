"""Schedule-aware weekly planning: how many games each player's team plays in a fantasy week, and what that is worth.

Leagues score week by week, so a player whose team plays four times is usually worth more that week than a better
player whose team plays twice. The schedule is on the free data plan. Projections are estimates: per-game production
so far this season, times games, times how often the player has been available.
"""

from __future__ import annotations

from collections import Counter
from datetime import date

from fantasy.rules import CATEGORIES, Settings


def games_by_team(schedule: list[dict], start: date, end: date) -> Counter:
    """Games each team plays from start to end, both included. Postponed games and the NBA Cup final do not count."""
    played: Counter = Counter()
    for g in schedule:
        if g.get("type") not in ("regular",) or g.get("postponed") or not g.get("date") or not start <= g["date"] <= end:
            continue
        played[g["home"]["tricode"]] += 1
        played[g["away"]["tricode"]] += 1
    return played


def outlook(player: dict, games: int, settings: Settings) -> dict:
    """games, expected games played (allowing for missed games), projected points (points leagues) and week value."""
    expected = round(games * player.get("availability", 1.0), 1)
    out = {"games": games, "expected_games": expected, "week_value": round(player["value"] * expected, 2)}
    if settings.scoring != CATEGORIES:
        out["projected_points"] = round(player["points"] * expected, 1)
    return out


def best_lineup(players: list[dict], slots: list[str], games: Counter, settings: Settings) -> list[str]:
    """Starter ids that make the most expected value over the week: value times expected games, matched to slots."""
    from fantasy.lineup import assign

    worth = {p["id"]: outlook(p, games.get(p["team"], 0), settings)["week_value"] for p in players}
    return [p["id"] for p in assign(players, slots, value=lambda p: worth[p["id"]]).values()]


def best_pickups(pool: list[dict], taken: set[str], games: Counter, settings: Settings, limit: int = 10) -> list[dict]:
    """Free agents with the most expected value over the week."""
    rows = []
    for p in pool:
        if p["id"] in taken or p["value"] <= 0:
            continue
        rows.append({**p, **outlook(p, games.get(p["team"], 0), settings)})
    rows.sort(key=lambda r: (-r["week_value"], -r["value"], r["name"]))
    return rows[:limit]
