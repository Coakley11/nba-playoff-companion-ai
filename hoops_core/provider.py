"""The one door to NBA data: caches, time-stamps, saves copies, and asks whichever supplier is configured.

Every call returns ``Sourced``. A failed fetch returns the last good copy marked ``stale``, or ``data=None`` with
``error`` set. Nothing here invents or substitutes values, so a page can always tell "no data" from "zero".
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from hoops_core.season import eastern_today, season_for
from hoops_core.sourced import NotPublished, Sourced
from hoops_core.suppliers import GAME_CALLS
from hoops_core.suppliers.nba_stats import clock_seconds  # noqa: F401  (used by the 2026 archive pages)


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

    def load(self, key: tuple, source: str = "") -> Sourced | None:
        try:
            saved = json.loads(self._path(key).read_text(encoding="utf-8"), object_hook=_decode)
            return Sourced(saved["data"], float(saved["fetched_at"]), source)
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


class DataHub:
    RETRY_AFTER = 60

    def __init__(self, games: Any = None, players: Any = None, *, clock: Callable[[], float] = time.time,
                 snapshots: SnapshotStore | None = None, pause: float | None = None) -> None:
        self.games, self.players = games, players
        self._clock, self._snapshots, self._pause = clock, snapshots, pause
        self._cache: dict[tuple, Sourced] = {}
        self._failed_at: dict[tuple, tuple[float, str]] = {}
        self._locks: dict[tuple, threading.Lock] = {}
        self._guard = threading.Lock()
        self._lines: dict[str, threading.Lock] = {}
        self._down_until: dict[str, float] = {}
        self._working: set[tuple] = set()
        self._trails: dict[str, list[dict]] = {}

    def now(self) -> datetime:
        """The current moment, or the recorded moment when data is being replayed."""
        return self.games.now() if self.games and self.games.recorded else datetime.now(timezone.utc)

    @property
    def recorded(self) -> bool:
        return any(s is not None and s.recorded for s in (self.games, self.players))

    def offers(self, call: str) -> bool:
        s = self._supplier(call)
        return s is not None and (call in s.offers or call == "standings")

    def _supplier(self, call: str) -> Any:
        return self.games if call in GAME_CALLS else self.players

    # --- fetching -----------------------------------------------------------------------------------

    def _ask(self, call: str, ttl: float | Callable[[Sourced], float], *args: Any) -> Sourced:
        supplier = self._supplier(call)
        if supplier is None or call not in supplier.offers:
            who = supplier.label if supplier else "The configured data source"
            return Sourced(None, None, supplier.label if supplier else "", error=f"{who} does not offer this.")
        key = (supplier.name, call, *args)
        with self._guard:
            lock = self._locks.setdefault(key, threading.Lock())
        if call in supplier.background:
            return self._in_background(supplier, call, key, ttl, lock, args)
        with lock:  # one request per key, however many sessions ask at once
            hit = self._cached(supplier, key)
            if hit and self._clock() - (hit.fetched_at or 0) < (ttl(hit) if callable(ttl) else ttl):
                return hit
            return self._fetch(supplier, call, key, hit, args)

    def _cached(self, supplier: Any, key: tuple) -> Sourced | None:
        hit = self._cache.get(key)
        if hit is None and self._snapshots and not supplier.recorded:
            hit = self._snapshots.load(key, supplier.label)
            if hit:
                self._cache[key] = hit
        return hit

    def _fetch(self, supplier: Any, call: str, key: tuple, hit: Sourced | None, args: tuple) -> Sourced:
        now = self._clock()
        failed_at, message = self._failed_at.get(key, (float("-inf"), ""))
        if now < self._down_until.get(supplier.name, float("-inf")):
            message = message or f"{supplier.label} is not answering; retrying shortly"
        elif now - failed_at >= self.RETRY_AFTER:
            try:
                fresh = Sourced(self._send(supplier, call, args, hit), now, supplier.label, recorded=supplier.recorded)
                self._cache[key] = fresh
                self._failed_at.pop(key, None)
                if self._snapshots and not supplier.recorded:
                    self._snapshots.save(key, fresh)
                return fresh
            except NotPublished as exc:
                message = f"not published yet: {exc}"
            except Exception as exc:  # network, block page, changed payload
                message = f"{type(exc).__name__}: {str(exc)[:120]}"
                if any(w in type(exc).__name__.lower() for w in ("timeout", "connection")):
                    # The whole feed is out: other calls should not each wait for their own timeout.
                    self._down_until[supplier.name] = self._clock() + self.RETRY_AFTER
            self._failed_at[key] = (now, message)
        return replace(hit, stale=True, error=message) if hit else Sourced(None, None, supplier.label, error=message)

    def _send(self, supplier: Any, call: str, args: tuple, hit: Sourced | None = None) -> Any:
        if call == "schedule" and hit and hit.data and hasattr(supplier, "refresh_schedule"):
            return supplier.refresh_schedule(*args, hit.data, hit.fetched_at or 0)
        pause = supplier.pause if self._pause is None else self._pause
        if not pause:
            return getattr(supplier, call)(*args)
        with self._guard:
            line = self._lines.setdefault(supplier.name, threading.Lock())
        with line:  # one request at a time, with a gap, for feeds that dislike bursts
            try:
                return getattr(supplier, call)(*args)
            finally:
                time.sleep(pause)

    def _in_background(self, supplier: Any, call: str, key: tuple, ttl: float, lock: threading.Lock,
                       args: tuple) -> Sourced:
        """Return what we have at once and refresh behind the page."""
        with lock:
            hit = self._cached(supplier, key)
            due = not hit or self._clock() - (hit.fetched_at or 0) >= ttl
            if due and key not in self._working:
                self._working.add(key)

                def work() -> None:
                    try:
                        self._fetch(supplier, call, key, hit, args)
                    finally:
                        self._working.discard(key)

                threading.Thread(target=work, daemon=True, name=f"hoops-{call}").start()
        failure = self._failed_at.get(key)
        hit = self._cache.get(key) or hit  # the refresh may already have finished
        if hit:
            return replace(hit, stale=True, error=failure[1]) if failure else hit
        return Sourced(None, None, supplier.label, loading=not failure, error=failure[1] if failure else "")

    # --- games --------------------------------------------------------------------------------------

    def schedule(self, season: str) -> Sourced:
        over = season < season_for(eastern_today(self.now()))
        return self._ask("schedule", 7 * 86400 if over else 1800, season)

    def _board_ttl(self, board: Sourced) -> float:
        """Live scores every 20 seconds. Nothing changes before the next tip-off or once every game is over."""
        waiting = [g for g in board.data if g["status"] == "scheduled" and not g.get("postponed")]
        if any(g["status"] == "live" for g in board.data) or any(not g.get("tip_utc") for g in waiting):
            return 20
        first = min((g["tip_utc"].timestamp() for g in waiting), default=float("inf"))
        return max(20, min(600, first - (board.fetched_at or 0)))

    def scoreboard(self, day: date) -> Sourced:
        board = self._ask("scoreboard", self._board_ttl, day)
        if board.ok:
            self._follow(board.data)
        return board

    def standings(self, season: str) -> Sourced:
        """The supplier's own table, or one worked out from results."""
        if self.games and "standings" in self.games.offers:
            return self._ask("standings", 900, season)
        from hoops_core.standings import from_results

        games = self.schedule(season)
        return replace(games, data=from_results(games.data) or None) if games.ok else games

    def box_score(self, game_id: str) -> Sourced:
        return self._ask("box_score", 60, game_id)

    def play_by_play(self, game_id: str) -> Sourced:
        return self._ask("play_by_play", 60, game_id)

    def _follow(self, games: list[dict]) -> None:
        """Remember each score we see in a live game, so momentum works even without play-by-play."""
        with self._guard:
            for g in games:
                if g["status"] != "live" or g["clock_seconds"] is None or g["home"]["score"] is None:
                    if g["status"] == "final":
                        self._trails.pop(g["game_id"], None)
                    continue
                trail = self._trails.setdefault(g["game_id"], [])
                now = {"period": g["period"], "clock_seconds": g["clock_seconds"], "home": g["home"]["score"],
                       "away": g["away"]["score"]}
                if not trail or trail[-1] != now:
                    trail.append(now)

    def trail(self, game_id: str) -> list[dict]:
        """Scores seen so far in a live game: snapshots, not every basket."""
        with self._guard:
            return list(self._trails.get(game_id, []))

    # --- players ------------------------------------------------------------------------------------

    def player_totals(self, season: str) -> Sourced:
        return self._ask("player_totals", 3600, season)

    def player_games(self, season: str, start: date, end: date) -> Sourced:
        return self._ask("player_games", 900, season, start, end)

    def franchise(self, tricode: str, *, playoffs: bool) -> Sourced:
        return self._ask("franchise", 21600, tricode, playoffs)


_default: DataHub | None = None
_default_lock = threading.Lock()


def default_provider() -> DataHub:
    """Process-wide instance, so all sessions share one cache."""
    global _default
    with _default_lock:
        if _default is None:
            from hoops_core.suppliers import configured

            folder = Path(__file__).resolve().parent.parent / "data" / "nba_snapshots"
            _default = DataHub(*configured(), snapshots=SnapshotStore(folder))
        return _default
