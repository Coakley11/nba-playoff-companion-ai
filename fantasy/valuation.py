"""Player values for drafting and trades, from real season totals."""

from __future__ import annotations

from statistics import fmean, pstdev

from fantasy.rules import CATEGORIES, LOWER_IS_BETTER, RATIOS, Settings, positions_for
from fantasy.scoring import fantasy_points

_STATS = ("PTS", "REB", "AST", "STL", "BLK", "TOV", "FGM", "FGA", "FG3M", "FTM", "FTA")


def build_pool(totals: list[dict], settings: Settings, *, teams: int = 10, min_games: int = 5) -> list[dict]:
    """Players with per-game stats and a value, best first.

    Points leagues: fantasy points per game. Category leagues: the sum of z-scores against the players
    likely to be rostered; percentages count by volume, so 90% on eight free throws beats 90% on one.
    """
    pool = []
    for p in totals:
        if p["GP"] < min_games:
            continue
        pool.append({"id": p["player_id"], "name": p["name"], "team": p["team"], "GP": p["GP"],
                     "positions": list(positions_for(p.get("position", ""))),
                     "stats": {k: p[k] / p["GP"] for k in _STATS}})
    if not pool:
        return []
    most: dict[str, int] = {}
    for p in totals:
        most[p["team"]] = max(most.get(p["team"], 0), p["GP"])
    for p in pool:
        p["availability"] = round(p["GP"] / max(1, most.get(p["team"], p["GP"])), 2)
    for p in pool:
        p["points"] = fantasy_points(p["stats"], settings.weights)
    if settings.scoring == CATEGORIES:
        field = sorted(pool, key=lambda p: -p["points"])[: max(2, teams * settings.roster_size)]
        _add_z_scores(pool, field, settings.categories)
    else:
        for p in pool:
            p["value"] = p["points"]
    pool.sort(key=lambda p: (-p["value"], p["name"]))
    for i, p in enumerate(pool, 1):
        p["rank"] = i
    return pool


def _add_z_scores(pool: list[dict], field: list[dict], categories: tuple[str, ...]) -> None:
    for p in pool:
        p["z"] = {}
    for c in categories:
        if c in RATIOS:
            made, tried = RATIOS[c]
            attempts = sum(p["stats"][tried] for p in field)
            average = sum(p["stats"][made] for p in field) / attempts if attempts else 0.0

            def raw(p: dict, made: str = made, tried: str = tried, average: float = average) -> float:
                return p["stats"][made] - average * p["stats"][tried]
        else:
            def raw(p: dict, c: str = c) -> float:
                return p["stats"][c]
        values = [raw(p) for p in field]
        mean, spread = fmean(values), pstdev(values) or 1.0
        sign = -1 if c in LOWER_IS_BETTER else 1
        for p in pool:
            p["z"][c] = sign * (raw(p) - mean) / spread
    for p in pool:
        p["value"] = round(sum(p["z"].values()), 2)


def team_profile(players: list[dict], categories: tuple[str, ...]) -> dict[str, float]:
    """Average z-score per category: where a roster is strong or thin."""
    return {c: round(fmean(p["z"][c] for p in players), 2) if players else 0.0 for c in categories}
