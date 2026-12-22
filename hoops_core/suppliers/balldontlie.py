"""BALLDONTLIE's free plan: every game with its live score, five requests a minute.

Checked against the live service on 2026-12-21 with a free key. The free plan has no standings, injuries or player
statistics (they answer 401); standings are worked out from results. Paid plans add box scores, play-by-play and player statistics, to be added here when needed.
"""

from __future__ import annotations

import re
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

_URL = "https://api.balldontlie.io/v1/games"
_LIVE = frozenset({"in_progress", "delayed", "suspended"})
_OFF = frozenset({"postponed", "canceled", "abandoned"})


_DAY = 86400


class RateLimited(ConnectionError):
    """The service said 429: over its limit for this minute."""


class RateLimiter:
    """At most ``limit`` requests a minute. Background work leaves room for live scores, which need three a minute,
    and still gets two a minute of its own while people are watching, so the season always finishes loading."""

    def __init__(self, limit: int = 5, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self._limit, self._clock, self._sleep = limit, clock, sleep
        self._times: deque[tuple[float, bool]] = deque()  # (when, was it background work)
        self._lock = threading.Lock()

    def wait(self, *, background: bool = False) -> None:
        while True:
            with self._lock:
                now = self._clock()
                while self._times and now - self._times[0][0] >= 60:
                    self._times.popleft()
                behind = sum(b for _, b in self._times)
                watching = len(self._times) > behind
                own = max(1, self._limit - 3) if watching else max(1, self._limit - 2)
                if len(self._times) < self._limit and (not background or behind < own):
                    self._times.append((now, background))
                    return
                delay = 60 - (now - self._times[0][0])
            self._sleep(max(0.05, min(delay, 5)))

    def pause(self, seconds: float) -> None:
        self._sleep(seconds)


def _http_get(url: str, key: str, params: list[tuple[str, str]]) -> dict:
    import requests

    response = requests.get(url, headers={"Authorization": key}, params=params, timeout=10)
    if response.status_code == 429:
        raise RateLimited("BALLDONTLIE answered 429: too many requests this minute")
    if response.status_code != 200:  # never include headers or the key in the message
        raise ConnectionError(f"BALLDONTLIE answered {response.status_code}")
    return response.json()


def _clock(raw: Any) -> float | None:
    """Seconds left in the period from "3:44", "Q3 3:44" or, in the last minute, "Q1 :49.2" (as sent live) or "44.1"."""
    found = re.fullmatch(r"(?:(?:Q|OT)\d*\s+)?(?:(\d{1,2})?:)?(\d{1,2}(?:\.\d+)?)", str(raw or "").strip(), re.I)
    seconds = int(found[1] or 0) * 60 + float(found[2]) if found else None
    return seconds if seconds is not None and seconds <= 720 else None


def normalize(g: dict) -> dict:
    state = str(g.get("status_state") or "").lower()
    period = int(g.get("period") or 0)
    status = "final" if state == "final" else "live" if state in _LIVE and period else "scheduled"
    text = str(g.get("status") or "").strip()
    clock = _clock(g.get("time")) if status == "live" else None
    raw_time = str(g.get("time") or "").strip().lower()
    if status == "live" and clock is None and raw_time.startswith("half"):  # sent live as status "2nd Qtr", time "Half"
        text, clock = "Halftime", 0.0
    elif status == "live" and clock is None and (text.lower().startswith(("half", "end")) or raw_time.startswith("end")):
        clock = 0.0

    def side(which: str) -> dict:
        parts = [g.get(f"{which}_{p}") for p in ("q1", "q2", "q3", "q4", "ot1", "ot2", "ot3")]
        return {"tricode": g[f"{which}_team"]["abbreviation"], "team_id": None, "wins": None, "losses": None,
                "score": None if status == "scheduled" else g.get(f"{which}_team_score"),
                "periods": [p for p in parts if p is not None]}

    stage = str(g.get("ist_stage") or "").lower()
    # The service calls the Cup final "Championship". It is the one Cup game that does not count in the standings.
    cup_final = stage == "championship" or ("final" in stage and "semi" not in stage and "quarter" not in stage)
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
        self._whole: dict[str, float] = {}  # when each season was last read in full

    def _games(self, params: list[tuple[str, str]], *, background: bool) -> list[dict]:
        out: list[dict] = []
        cursor: Any = None
        for _ in range(40):  # a season is about 14 pages; stop if the cursor never ends
            extra = [("per_page", "100"), *([("cursor", str(cursor))] if cursor else [])]
            page = self._page([*params, *extra], background)
            rows = page.get("data") or []
            out += [normalize(g) for g in rows]
            cursor = (page.get("meta") or {}).get("next_cursor")
            if not cursor or not rows:
                return out
        raise ConnectionError("BALLDONTLIE kept returning more pages than a season has")

    def _page(self, params: list[tuple[str, str]], background: bool) -> dict:
        for attempt in range(3):
            self._limiter.wait(background=background)
            try:
                return self._get(_URL, self._key, params)
            except RateLimited:
                if not background or attempt == 2:  # a page should not wait; loading a season can
                    raise
                self._limiter.pause(30)
        raise AssertionError("unreachable")

    def schedule(self, season: str) -> list[dict]:
        out = self._games([("seasons[]", season[:4])], background=True)
        self._whole[season] = time.time()
        return out

    def refresh_schedule(self, season: str, old: list[dict], read_at: float) -> list[dict]:
        """Bring a recent copy up to date with one request for the days around now, and the whole season daily."""
        now = time.time()
        if now - self._whole.setdefault(season, read_at) > _DAY or now - read_at > _DAY:
            return self.schedule(season)
        first = date.fromtimestamp(read_at) - timedelta(days=2)
        last = date.fromtimestamp(now) + timedelta(days=4)
        new = self._games([("start_date", first.isoformat()), ("end_date", last.isoformat())], background=True)
        ids = {g["game_id"] for g in new}
        kept = [g for g in old if g["game_id"] not in ids and not first <= g["date"] <= last]
        return sorted([*kept, *new], key=lambda g: (g["date"], g["game_id"]))

    def scoreboard(self, day: date) -> list[dict]:
        return self._games([("dates[]", day.isoformat())], background=False)
