"""Franchise history from the NBA's official franchise totals.

Rankings here are arithmetic on official totals. Opinions about greatness belong in the fan-model section
of the Legacy Tracker and are labelled as such there.
"""

from __future__ import annotations

import math
import unicodedata

STATS = {"PTS": "points", "AST": "assists", "REB": "rebounds", "STL": "steals", "BLK": "blocks",
         "FG3M": "three-pointers", "GP": "games"}
# The league did not record these before the listed season, so older players rank too low or not at all.
RECORDED_SINCE = {"STL": "1973-74", "BLK": "1973-74", "FG3M": "1979-80"}


def leaderboard(rows: list[dict], stat: str) -> list[dict]:
    """Players with a recorded total, best first. Equal totals share a rank."""
    ordered = sorted((r for r in rows if r.get(stat) is not None), key=lambda r: (-r[stat], r["name"]))
    board, rank = [], 0
    for i, r in enumerate(ordered, 1):
        if i == 1 or r[stat] != ordered[i - 2][stat]:
            rank = i
        board.append({"rank": rank, "player_id": r["player_id"], "name": r["name"], "total": r[stat],
                      "games": r["GP"], "active": r["active"]})
    return board


def climb(rows: list[dict], player_id: str, stat: str) -> dict | None:
    """A player's official place, who is next, and how long it takes at his career-with-team pace."""
    board = leaderboard(rows, stat)
    me = next((r for r in board if r["player_id"] == str(player_id)), None)
    if not me:
        return None
    pace = me["total"] / me["games"] if me["games"] else 0
    targets = []
    for r in reversed([r for r in board if r["total"] > me["total"]]):
        need = r["total"] - me["total"] + 1
        targets.append({**r, "needed": need, "games_away": math.ceil(need / pace) if pace > 0 else None})
        if len(targets) == 3:
            break
    return {**me, "stat": stat, "per_game": pace, "next": targets, "leader": board[0],
            "share_of_record": me["total"] / board[0]["total"] if board[0]["total"] else None,
            "recorded_since": RECORDED_SINCE.get(stat)}


def compare(rows: list[dict], first_id: str, second_id: str) -> list[dict]:
    """Two players' official totals and per-game numbers with this franchise."""
    people = {r["player_id"]: r for r in rows}
    a, b = people.get(str(first_id)), people.get(str(second_id))
    if not a or not b:
        return []

    def per_game(r: dict, stat: str) -> float | None:
        return round(r[stat] / r["GP"], 1) if r.get(stat) is not None and r["GP"] else None

    return [{"stat": label, a["name"]: a.get(k), f"{a['name']} per game": per_game(a, k),
             b["name"]: b.get(k), f"{b['name']} per game": per_game(b, k)}
            for k, label in STATS.items() if k != "GP"]


def _name_key(name: str) -> str:
    plain = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    return "".join(ch for ch in plain.lower() if ch.isalpha())


def with_official_totals(legends: list[dict], rows: list[dict]) -> list[dict]:
    """Replace hand-entered totals with official ones, matched by name. Order and commentary stay curated."""
    official = {_name_key(r["name"]): r for r in rows}
    fields = {"pts": "PTS", "reb": "REB", "ast": "AST", "stl": "STL", "blk": "BLK", "threes": "FG3M", "gp": "GP"}
    out = []
    for p in legends:
        r = official.get(_name_key(p["name"]))
        if not r:
            out.append({**p, "official": False})
            continue
        out.append({**p, **{k: r[v] or 0 for k, v in fields.items()},
                    "ppg": round(r["PTS"] / r["GP"], 1) if r["GP"] else 0.0, "official": True})
    return out
