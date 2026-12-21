"""Where NBA data comes from. Changing supplier is a setting; adding one is a class here.

A supplier has: ``name``, ``label`` (shown to users), ``offers`` (the calls it supports), ``background``
(calls too slow to make a page wait for), ``recorded``, ``pause`` (seconds between requests), and one method
per call it offers, returning the same shapes as ``nba_stats``. Team tricodes are shared by all suppliers. Game
and player ids are not, so calls that take an id must go to the supplier that issued it.
"""

from __future__ import annotations

from hoops_core.config import setting

GAME_CALLS = frozenset({"schedule", "scoreboard", "standings", "box_score", "play_by_play"})
PLAYER_CALLS = frozenset({"player_totals", "player_games", "franchise"})


def build(name: str):
    if name == "nba_stats":
        from hoops_core.suppliers.nba_stats import NBAStatsSupplier

        return NBAStatsSupplier()
    if name == "balldontlie":
        from hoops_core.suppliers.balldontlie import BallDontLieSupplier

        return BallDontLieSupplier(setting("balldontlie_key"))
    if name == "recorded":
        from hoops_core.suppliers.recorded import RecordedSupplier

        return RecordedSupplier()
    if name in ("", "none"):
        return None
    raise ValueError(f"unknown data supplier: {name}")


def configured() -> tuple:
    """(supplier for games, supplier for player statistics).

    ``data_supplier`` picks the games source: BALLDONTLIE when its key is present, otherwise NBA.com.
    ``player_supplier`` defaults to the same source, and to none when that source has no player calls.
    """
    games_name = setting("data_supplier") or ("balldontlie" if setting("balldontlie_key") else "nba_stats")
    games = build(games_name)
    wanted = setting("player_supplier")
    if wanted:
        return games, games if wanted == games_name else build(wanted)
    return games, games if games and games.offers & PLAYER_CALLS else None
