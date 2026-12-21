"""BALLDONTLIE's free plan: every game with its live score, five requests a minute.

Written from the published documentation (nba.balldontlie.io, read 2026-12-20). NOT yet run against the live
service, because that needs an API key. The free plan has no standings or player statistics; standings are worked
out from results. Paid plans add box scores, play-by-play and player statistics, to be added here when needed.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

_URL = "https://api.balldontlie.io/v1/games"
_LIVE = frozenset({"in_progress", "delayed", "suspended"})
_OFF = frozenset({"postponed", "canceled", "abandoned"})


class RateLimiter:
    """At most ``limit`` requests a minute. Background work leaves room for live scores."""

    def __init__(self, limit: int = 5, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self._limit, self._clock, self._sleep = limit, clock, sleep
        self._times: deque[float] = deque()
        self._lock = threading.Lock()

    def wait(self, *, background: bool = False) -> None:
        allowed = max(1, self._limit - 2) if background else self._limit
        while True:
            with self._lock:
                now = self._clock()
                while self._times and now - self._times[0] >= 60:
                    self._times.popleft()
                if len(self._times) < allowed:
                    self._times.append(now)
                    return
                delay = 60 - (now - self._times[len(self._times) - allowed])
            self._sleep(max(0.05, min(delay, 5)))


def _http_get(url: str, key: str, params: list[tuple[str, str]]) -> dict:
    import requests

    response = requests.get(url, headers={"Authorization": key}, params=params, timeout=10)
    if response.status_code != 200:  # never include headers or the key in the message
        raise ConnectionError(f"BALLDONTLIE answered {response.status_code}")
    return response.json()


def _clock(raw: str) -> float | None:
    try:
        minutes, seconds = str(raw).strip().split(":")
        return int(minutes) * 60 + float(seconds)
    except ValueError:
        return None


def normalize(g: dict) -> dict:
    state = str(g.get("status_state") or "").lower()
    period = int(g.get("period") or 0)
    status = "final" if state == "final" else "live" if state in _LIVE and period else "scheduled"
    text = str(g.get("status") or "").strip()
    clock = _clock(g.get("time")) if status == "live" else None
    if status == "live" and clock is None and text.lower().startswith(("half", "end")):
        clock = 0.0

    def side(which: str) -> dict:
        parts = [g.get(f"{which}_{p}") for p in ("q1", "q2", "q3", "q4", "ot1", "ot2", "ot3")]
        return {"tricode": g[f"{which}_team"]["abbreviation"], "team_id": None, "wins": None, "losses": None,
                "score": None if status == "scheduled" else g.get(f"{which}_team_score"),
                "periods": [p for p in parts if p is not None]}

    stage = str(g.get("ist_stage") or "").lower()
    cup_final = "final" in stage and "semi" not in stage and "quarter" not in stage
    when = g.get("datetime")
    return {
        "game_id": f"bdl-{g['id']}",
        "type": "playoffs" if g.get("postseason") else "cup_final" if cup_final else "regular",
        "status": status, "status_text": text, "period": period, "clock_seconds": clock,
        "postponed": bool(g.get("postponed")) or state in _OFF,
        "date": date.fromisoformat(str(g["date"])[:10]),
        "tip_utc": datetime.fromisoformat(when.replace("Z", "+00:00")) if when else None,
        "arena": "", "neutral": False, "home": side("home"), "away": side("visitor"),
    }


class BallDontLieSupplier:
    name = "balldontlie"
    label = "BALLDONTLIE"
    offers = frozenset({"schedule", "scoreboard"})
    background = frozenset({"schedule"})  # about 13 pages at three a minute
    recorded = False
    pause = 0.0

    def __init__(self, key: str, get: Callable[[str, str, list], dict] = _http_get,
                 limiter: RateLimiter | None = None) -> None:
        if not key:
            raise ValueError("BALLDONTLIE needs an API key (setting balldontlie_key)")
        self._key, self._get, self._limiter = key, get, limiter or RateLimiter()

    def _games(self, params: list[tuple[str, str]], *, background: bool) -> list[dict]:
        out: list[dict] = []
        cursor: Any = None
        for _ in range(40):  # a season is about 14 pages; stop if the cursor never ends
            self._limiter.wait(background=background)
            extra = [("per_page", "100"), *([("cursor", str(cursor))] if cursor else [])]
            page = self._get(_URL, self._key, [*params, *extra])
            rows = page.get("data") or []
            out += [normalize(g) for g in rows]
            cursor = (page.get("meta") or {}).get("next_cursor")
            if not cursor or not rows:
                return out
        raise ConnectionError("BALLDONTLIE kept returning more pages than a season has")

    def schedule(self, season: str) -> list[dict]:
        return self._games([("seasons[]", season[:4])], background=True)

    def scoreboard(self, day: date) -> list[dict]:
        return self._games([("dates[]", day.isoformat())], background=False)
