"""NBA data access: one place that fetches, normalises, caches and time-stamps.

Every call returns ``Sourced``: the data, where it came from and when it was fetched. A failed fetch
returns the last good copy marked ``stale``, or ``data=None`` with ``error`` set. Nothing here invents
or substitutes values, so a page can always tell "no data" from "zero".
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path
from typing import Any

from hoops_core import season as season_mod

SOURCE = "stats.nba.com"
_STATUS = {1: "scheduled", 2: "live", 3: "final"}
_CLOCK = re.compile(r"PT(\d+)M([\d.]+)S")


@dataclass(frozen=True)
class Sourced:
    data: Any
    fetched_at: float | None = None
    source: str = SOURCE
    stale: bool = False
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.data is not None

    def age_seconds(self, now: float | None = None) -> float | None:
        return None if self.fetched_at is None else max(0.0, (now or time.time()) - self.fetched_at)


class NotPublished(Exception):
    """The provider answered, but has no content for this game yet."""


def clock_seconds(raw: str) -> float | None:
    match = _CLOCK.match(str(raw or "").strip())
    return int(match[1]) * 60 + float(match[2]) if match else None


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
                "clock_seconds": clock_seconds(g.get("gameClock")),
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


def _encode(value: Any) -> str:
    return value.isoformat()


def _decode(record: dict) -> dict:
    if isinstance(record.get("date"), str):
        record["date"] = date.fromisoformat(record["date"])
    if isinstance(record.get("tip_utc"), str):
        record["tip_utc"] = datetime.fromisoformat(record["tip_utc"])
    return record


class SnapshotStore:
    """Last good copy of each feed on disk, so a restart or a blocked feed still shows real, dated data."""

    def __init__(self, folder: str | Path) -> None:
        self.folder = Path(folder)

    def _path(self, key: tuple) -> Path:
        return self.folder / (re.sub(r"[^A-Za-z0-9-]+", "_", "_".join(map(str, key))) + ".json")

    def load(self, key: tuple) -> Sourced | None:
        try:
            saved = json.loads(self._path(key).read_text(encoding="utf-8"), object_hook=_decode)
            return Sourced(saved["data"], float(saved["fetched_at"]))
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def save(self, key: tuple, item: Sourced) -> None:
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            path = self._path(key)
            temp = path.with_suffix(f".{threading.get_ident()}.tmp")
            temp.write_text(json.dumps({"fetched_at": item.fetched_at, "data": item.data}, default=_encode),
                            encoding="utf-8")
            temp.replace(path)
        except OSError:
            pass  # a read-only disk only costs us the fallback copy


class NBAProvider:
    # stats.nba.com stops answering after bursts, so requests go one at a time with a pause between them.
    PAUSE = 0.6
    RETRY_AFTER = 60

    def __init__(self, fetch: Callable[..., dict] = _nba_api_fetch, clock: Callable[[], float] = time.time,
                 timeout: float = 8.0, snapshots: SnapshotStore | None = None, pause: float = PAUSE) -> None:
        self._fetch, self._clock, self._timeout = fetch, clock, timeout
        self._snapshots, self._pause = snapshots, pause
        self._line = threading.Lock()
        self._feed_down_until = float("-inf")
        self._cache: dict[tuple, Sourced] = {}
        self._failed_at: dict[tuple, tuple[float, str]] = {}
        self._locks: dict[tuple, threading.Lock] = {}
        self._guard = threading.Lock()

    def _get(self, key: tuple, ttl: float, load: Callable[[], Any]) -> Sourced:
        with self._guard:
            lock = self._locks.setdefault(key, threading.Lock())
        with lock:  # one request per key, however many sessions ask at once
            now, hit = self._clock(), self._cache.get(key)
            if hit is None and self._snapshots and (hit := self._snapshots.load(key)):
                self._cache[key] = hit
            if hit and now - (hit.fetched_at or 0) < ttl:
                return hit
            failed_at, message = self._failed_at.get(key, (float("-inf"), ""))
            if now < self._feed_down_until:
                message = message or "the NBA feed is not answering; retrying shortly"
            elif now - failed_at >= self.RETRY_AFTER:
                try:
                    fresh = Sourced(load(), now)
                    self._cache[key] = fresh
                    self._failed_at.pop(key, None)
                    if self._snapshots:
                        self._snapshots.save(key, fresh)
                    return fresh
                except NotPublished as exc:
                    message = f"not published yet: {exc}"
                except Exception as exc:  # network, block page, changed payload
                    message = f"{type(exc).__name__}: {str(exc)[:120]}"
                    if "timeout" in type(exc).__name__.lower() or "connection" in type(exc).__name__.lower():
                        # The whole feed is out: other calls should not each wait for their own timeout.
                        self._feed_down_until = self._clock() + self.RETRY_AFTER
                self._failed_at[key] = (now, message)
            return replace(hit, stale=True, error=message) if hit else Sourced(None, None, error=message)

    def _call(self, endpoint: str, **params: Any) -> dict:
        with self._line:
            try:
                return self._fetch(endpoint, self._timeout, **params)
            finally:
                time.sleep(self._pause)

    def scoreboard(self, day: date, *, ttl: float = 20) -> Sourced:
        return self._get(("board", day), ttl, lambda: normalize_scoreboard(
            self._call("ScoreboardV3", game_date=day.isoformat(), league_id="00")))

    def schedule(self, season: str) -> Sourced:
        return self._get(("schedule", season), 1800, lambda: normalize_schedule(
            self._call("ScheduleLeagueV2", season=season)))

    def standings(self, season: str) -> Sourced:
        return self._get(("standings", season), 900, lambda: normalize_standings(
            self._call("LeagueStandingsV3", season=season)))

    def player_totals(self, season: str) -> Sourced:
        return self._get(("players", season), 3600, lambda: normalize_player_totals(
            self._call("LeagueDashPlayerStats", season=season), self._call("PlayerIndex", season=season)))

    def franchise(self, team_id: int, *, playoffs: bool) -> Sourced:
        params = {"season_type_all_star": "Playoffs"} if playoffs else {}
        return self._get(("franchise", team_id, playoffs), 21600, lambda: normalize_franchise(
            self._call("FranchisePlayers", team_id=str(team_id), **params)))

    def box_score(self, game_id: str) -> Sourced:
        return self._get(("box", game_id), 60, lambda: normalize_box(
            self._call("BoxScoreTraditionalV3", game_id=game_id)))

    def play_by_play(self, game_id: str) -> Sourced:
        return self._get(("pbp", game_id), 60, lambda: normalize_pbp(
            self._call("PlayByPlayV3", game_id=game_id)))


_default: NBAProvider | None = None


def default_provider() -> NBAProvider:
    """Process-wide instance, so all sessions share one cache."""
    global _default
    if _default is None:
        folder = Path(__file__).resolve().parent.parent / "data" / "nba_snapshots"
        _default = NBAProvider(snapshots=SnapshotStore(folder))
    return _default
