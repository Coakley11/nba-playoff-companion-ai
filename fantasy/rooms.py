"""The shared draft room: one saved draft that every manager's screen reads and changes safely.

The player pool never changes during a draft, so it is saved once on its own and each pick stays a small write.
"""

from __future__ import annotations

import random
import secrets
from collections.abc import Callable
from typing import Any

from fantasy import draft as dr
from fantasy import league as lg
from fantasy import season
from fantasy.rules import Settings
from fantasy.store import Conflict, Store, update

_pools: dict[str, list[dict]] = {}


class _Unchanged(Exception):
    pass


def _put(store: Store, kind: str, key: str, doc: dict) -> None:
    current = store.load(kind, key)
    before = current["revision"] if current else None
    if not store.save_if_revision(kind, key, {**doc, "revision": (before or 0) + 1}, before):
        raise Conflict("Someone else just opened this draft. Refresh the page.")


def _pool(store: Store, league_id: str, pool_id: str) -> list[dict]:
    if pool_id not in _pools:
        doc = store.load("pool", league_id)
        if not doc or doc["id"] != pool_id:
            raise KeyError(league_id)
        if len(_pools) > 30:
            _pools.clear()
        _pools[pool_id] = doc["players"]
    return _pools[pool_id]


def open_room(store: Store, league_id: str, actor: str, pool: list[dict], *, shuffle: bool = True) -> None:
    """Commissioner: lock the teams and settings and open the draft room. The clock does not start yet."""
    league = store.load("league", league_id)
    if league is None:
        raise KeyError(league_id)
    lg.check_ready_to_draft(league, actor)
    order = list(league["teams"])
    if shuffle:
        random.SystemRandom().shuffle(order)
    teams = [{"id": t, "name": league["teams"][t]["name"]} for t in order]
    draft = dr.new_draft(teams, pool, Settings.from_state(league["settings"]))
    draft.pop("pool")
    draft["pool_id"] = secrets.token_hex(8)
    _put(store, "pool", league_id, {"id": draft["pool_id"], "players": pool})
    _put(store, "draft", league_id, draft)
    update(store, "league", league_id, lambda d: lg.start_drafting(d, actor))


def load(store: Store, league_id: str) -> dict | None:
    draft = store.load("draft", league_id)
    if draft:
        draft["pool"] = _pool(store, league_id, draft["pool_id"])
    return draft


def act(store: Store, league_id: str, change: Callable[[dict], Any]) -> tuple[dict, Any]:
    """Apply one change to the shared draft. Two managers acting at once can never both take the same pick."""
    def wrapped(doc: dict) -> Any:
        doc["pool"] = _pool(store, league_id, doc["pool_id"])
        try:
            return change(doc)
        finally:
            doc.pop("pool", None)

    doc, result = update(store, "draft", league_id, wrapped)
    doc["pool"] = _pool(store, league_id, doc["pool_id"])
    return doc, result


def poll(store: Store, league_id: str, now: float, viewer_team: str | None = None) -> dict | None:
    """What a screen shows. Whichever screen notices first makes any pick that is due, and the first pick's clock
    starts when the manager on the clock sees the board (``viewer_team``)."""
    draft = load(store, league_id)
    if not draft or draft["status"] != dr.LIVE:
        return draft
    if dr.should_arm(draft, viewer_team, now):
        def start_clock(d: dict) -> None:
            if not dr.arm(d, now):
                raise _Unchanged

        try:
            draft = act(store, league_id, start_clock)[0]
        except (_Unchanged, Conflict):
            draft = load(store, league_id)
        if not draft or draft["status"] != dr.LIVE:
            return draft
    if draft["deadline"] is None or (not dr.on_clock(draft)["auto"] and now <= draft["deadline"]):
        return draft

    def due(d: dict) -> None:
        if not dr.advance(d, now):
            raise _Unchanged

    try:
        return act(store, league_id, due)[0]
    except (_Unchanged, Conflict):  # another screen got there first
        return load(store, league_id)


def finish(store: Store, league_id: str, today: Any, last_day: Any, now: float) -> bool:
    """Move a completed draft into the league, once, whoever is looking."""
    draft = load(store, league_id)
    if not draft or draft["status"] != dr.COMPLETE:
        return False
    rosters = {t["id"]: [p["player_id"] for p in draft["picks"] if p["team_id"] == t["id"]] for t in draft["teams"]}

    def change(d: dict) -> None:
        if d["status"] != lg.DRAFTING:
            raise _Unchanged
        start = season.next_monday(today)
        weeks = season.regular_weeks(start, last_day, Settings.from_state(d["settings"]))
        lg.finish_draft(d, d["commissioner"], rosters, weeks, now, start=start.isoformat())

    try:
        update(store, "league", league_id, change)
        return True
    except _Unchanged:
        return False
