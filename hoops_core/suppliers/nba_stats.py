"""NBA.com's statistics site.

For development only. NBA.com's terms limit its statistics to personal and news use, and the site does not
answer most cloud servers, so a public or paid release needs another supplier.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from hoops_core import season as season_mod
from hoops_core.sourced import NotPublished

_STATUS = {1: "scheduled", 2: "live", 3: "final"}
_CLOCK = re.compile(r"PT(\d+)M([\d.]+)S")


def clock_seconds(raw: str) -> float | None:
    match = _CLOCK.match(str(raw or "").strip())
    return int(match[1]) * 60 + float(match[2]) if match else None


def _game_clock(g: dict) -> float | None:
    """Between periods the feed drops the clock; that means no time left in the period, not unknown."""
    seconds = clock_seconds(g.get("gameClock"))
    text = str(g.get("gameStatusText") or "").strip().lower()
    return 0.0 if seconds is None and text.startswith(("half", "end")) else seconds


def _parse_utc(raw: str) -> datetime | None:
    try:
        return datetime.fromisoformat(str(raw).strip().replace("Z", "+00:00"))
    except ValueError:
        return None


def _rows(payload: dict) -> list[dict]:
    table = payload["resultSets"][0]
    return [dict(zip(table["headers"], row)) for row in table["rowSet"]]


def _side(team: dict, status: str) -> dict:
    return {
        "tricode": team.get("teamTricode") or "",
        "team_id": team.get("teamId"),
        "wins": team.get("wins"),
        "losses": team.get("losses"),
        # The feed reports 0 before tip-off; that is "no score yet", not a score.
        "score": None if status == "scheduled" else team.get("score"),
        "periods": [p.get("score") for p in team.get("periods") or []],
    }


def normalize_scoreboard(payload: dict) -> list[dict]:
    games = []
    for g in payload["scoreboard"]["games"]:
        status = _STATUS.get(g.get("gameStatus"), "scheduled")
        games.append(
            {
                "game_id": g["gameId"],
                "type": season_mod.game_type(g["gameId"]),
                "status": status,
                "status_text": str(g.get("gameStatusText") or "").strip(),
                "period": g.get("period") or 0,
                "clock_seconds": _game_clock(g),
                "tip_utc": _parse_utc(g.get("gameTimeUTC")),
                "home": _side(g["homeTeam"], status),
                "away": _side(g["awayTeam"], status),
            }
        )
    return games


def normalize_schedule(payload: dict) -> list[dict]:
    games = []
    for day in payload["leagueSchedule"]["gameDates"]:
        for g in day["games"]:
            status = _STATUS.get(g.get("gameStatus"), "scheduled")
            when = _parse_utc(g.get("gameDateTimeUTC"))
            day_text = str(g.get("gameDateEst") or "")[:10]
            games.append(
                {
                    "game_id": g["gameId"],
                    "type": season_mod.game_type(g["gameId"]),
                    "status": status,
                    "status_text": str(g.get("gameStatusText") or "").strip(),
                    "postponed": g.get("postponedStatus") not in (None, "", "N", "A"),
                    "date": date.fromisoformat(day_text) if day_text else None,
                    "tip_utc": when,
                    "arena": g.get("arenaName") or "",
                    "neutral": bool(g.get("isNeutral")),
                    "home": _side(g["homeTeam"], status),
                    "away": _side(g["awayTeam"], status),
                }
            )
    return games


def normalize_standings(payload: dict) -> list[dict]:
    from hoops_core.teams import BY_ID

    out = []
    for r in _rows(payload):
        team = BY_ID.get(r["TeamID"])
        if not team:
            continue
        out.append(
            {
                "tricode": team["tricode"],
                "conference": r["Conference"],
                "rank": r["PlayoffRank"],
                "wins": r["WINS"],
                "losses": r["LOSSES"],
                "games_back": float(r["ConferenceGamesBack"] or 0),
                "last10": str(r["L10"]).strip(),
                "home": str(r["HOME"]).strip(),
                "road": str(r["ROAD"]).strip(),
                "streak": str(r["strCurrentStreak"]).strip(),
                "point_diff": r["DiffPointsPG"],
                # Records when the team wins each of these battles, as the NBA counts them.
                "when": {"shoots better": str(r["LeadInFGPCT"]).strip(),
                         "wins the rebounding battle": str(r["LeadInReb"]).strip(),
                         "commits fewer turnovers": str(r["FewerTurnovers"]).strip()},
            }
        )
    return sorted(out, key=lambda r: (r["conference"], r["rank"]))


_TOTALS = ("GP", "MIN", "FGM", "FGA", "FG3M", "FTM", "FTA", "REB", "AST", "STL", "BLK", "TOV", "PTS")


def normalize_player_totals(payload: dict, index_payload: dict | None = None) -> list[dict]:
    """Season totals per player, with the NBA's own position label when the index is supplied."""
    positions = {r["PERSON_ID"]: r["POSITION"] for r in _rows(index_payload)} if index_payload else {}
    return [
        {
            "player_id": str(r["PLAYER_ID"]),
            "name": r["PLAYER_NAME"],
            "team": r["TEAM_ABBREVIATION"],
            "position": positions.get(r["PLAYER_ID"]) or "",
            **{k: r[k] or 0 for k in _TOTALS},
        }
        for r in _rows(payload)
    ]


def normalize_franchise(payload: dict) -> list[dict]:
    keys = ("GP", "PTS", "REB", "AST", "STL", "BLK", "FG3M")
    return [
        {"player_id": str(r["PERSON_ID"]), "name": r["PLAYER"], "active": bool(r["ACTIVE_WITH_TEAM"]),
         **{k: int(r[k]) if r[k] is not None else None for k in keys}}
        for r in _rows(payload)
    ]


def normalize_box(payload: dict) -> dict:
    game = payload.get("boxScoreTraditional")
    if not game or not (game.get("homeTeam") or {}).get("players"):
        raise NotPublished("box score")
    names = {"PTS": "points", "REB": "reboundsTotal", "AST": "assists", "STL": "steals", "BLK": "blocks",
             "TOV": "turnovers", "FGM": "fieldGoalsMade", "FGA": "fieldGoalsAttempted",
             "FG3M": "threePointersMade", "FG3A": "threePointersAttempted", "FTM": "freeThrowsMade",
             "FTA": "freeThrowsAttempted", "PLUS_MINUS": "plusMinusPoints"}

    def side(team: dict) -> dict:
        players = []
        for p in team["players"]:
            stats = p["statistics"]
            players.append({"player_id": str(p["personId"]), "name": f"{p['firstName']} {p['familyName']}".strip(),
                            "MIN": stats.get("minutes") or "", "comment": str(p.get("comment") or "").strip(),
                            **{k: stats.get(v) for k, v in names.items()}})
        return {"tricode": team["teamTricode"], "players": players,
                "totals": {k: (team.get("statistics") or {}).get(v) for k, v in names.items()}}

    return {"game_id": game["gameId"], "home": side(game["homeTeam"]), "away": side(game["awayTeam"])}


def normalize_pbp(payload: dict) -> list[dict]:
    """Scoring events in order: period, seconds left, running score, description."""
    actions = (payload.get("game") or {}).get("actions")
    if not actions:
        raise NotPublished("play-by-play")
    out = []
    for a in actions:
        if a.get("scoreHome") in (None, "") or a.get("scoreAway") in (None, ""):
            continue
        home, away = int(a["scoreHome"]), int(a["scoreAway"])
        if out and (home, away) == (out[-1]["home"], out[-1]["away"]) or not out and home == away == 0:
            continue
        out.append({"period": a["period"], "clock_seconds": clock_seconds(a["clock"]) or 0.0, "home": home,
                    "away": away, "tricode": a.get("teamTricode") or "", "text": a.get("description") or ""})
    return out


def normalize_player_games(payload: dict) -> list[dict]:
    """One line per player per game."""
    keys = ("FGM", "FGA", "FG3M", "FTM", "FTA", "REB", "AST", "STL", "BLK", "TOV", "PTS")
    return [{"player_id": str(r["PLAYER_ID"]), "name": r["PLAYER_NAME"], "team": r["TEAM_ABBREVIATION"],
             "game_id": r["GAME_ID"], "date": date.fromisoformat(str(r["GAME_DATE"])[:10]),
             "stats": {k: r[k] or 0 for k in keys}} for r in _rows(payload)]


def _nba_api_fetch(endpoint: str, timeout: float, **params: Any) -> dict:
    """Default transport. Parses the raw body: nba_api's own parsers crash on empty game payloads."""
    import importlib

    module = importlib.import_module(f"nba_api.stats.endpoints.{endpoint.lower()}")
    request = getattr(module, endpoint)(get_request=False, timeout=timeout, **params)
    from nba_api.stats.library.http import NBAStatsHTTP

    response = NBAStatsHTTP().send_api_request(
        endpoint=request.endpoint, parameters=request.parameters, timeout=timeout
    )
    return json.loads(response.get_response())


class NBAStatsSupplier:
    name = "nba_stats"
    label = "NBA.com"
    offers = frozenset({"schedule", "scoreboard", "standings", "box_score", "play_by_play", "player_totals",
                        "player_games", "franchise"})
    background = frozenset()
    recorded = False
    pause = 0.6  # the site stops answering after bursts

    def __init__(self, fetch: Callable[..., dict] = _nba_api_fetch, timeout: float = 8.0) -> None:
        self._fetch, self._timeout = fetch, timeout

    def _call(self, endpoint: str, **params: Any) -> dict:
        return self._fetch(endpoint, self._timeout, **params)

    def schedule(self, season: str) -> list[dict]:
        return normalize_schedule(self._call("ScheduleLeagueV2", season=season))

    def scoreboard(self, day: date) -> list[dict]:
        return normalize_scoreboard(self._call("ScoreboardV3", game_date=day.isoformat(), league_id="00"))

    def standings(self, season: str) -> list[dict]:
        return normalize_standings(self._call("LeagueStandingsV3", season=season))

    def player_totals(self, season: str) -> list[dict]:
        return normalize_player_totals(self._call("LeagueDashPlayerStats", season=season),
                                       self._call("PlayerIndex", season=season))

    def player_games(self, season: str, start: date, end: date) -> list[dict]:
        return normalize_player_games(self._call(
            "PlayerGameLogs", season_nullable=season, date_from_nullable=f"{start:%m/%d/%Y}",
            date_to_nullable=f"{end:%m/%d/%Y}"))

    def franchise(self, tricode: str, playoffs: bool) -> list[dict]:
        from hoops_core.teams import TEAMS

        params = {"season_type_all_star": "Playoffs"} if playoffs else {}
        return normalize_franchise(self._call("FranchisePlayers", team_id=str(TEAMS[tricode]["id"]), **params))

    def box_score(self, game_id: str) -> dict:
        return normalize_box(self._call("BoxScoreTraditionalV3", game_id=game_id))

    def play_by_play(self, game_id: str) -> list[dict]:
        return normalize_pbp(self._call("PlayByPlayV3", game_id=game_id))
