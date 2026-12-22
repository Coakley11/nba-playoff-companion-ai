"""Turn a finished mock draft into a season: your drafted team against the computer teams, week by week.

Adapted from Baseball Explorer's simulator-to-league conversion. The season is one league document, kept with the
account's other saved Fantasy state (so it needs no league database), and played by the same league rules and
screens as a private league: weekly lineups, free agents, waivers, trades, standings and playoffs. Computer teams
set their best lineup each week and answer trade offers on their merits.
"""

from __future__ import annotations

import copy
from typing import Any

from fantasy import league as lg
from fantasy import season
from fantasy.rules import Settings
from fantasy.store import _Scan

KEY = "fantasy_practice_season"  # saved with the account, like saved drafts
ME = "me"


class SessionStore(_Scan):
    """The league store, inside one account's saved state. Only that account ever reads or writes it."""

    def __init__(self, state: Any) -> None:
        self._state = state

    def _docs(self) -> dict:
        return self._state.setdefault(KEY, {})

    def load(self, kind: str, key: str) -> dict | None:
        doc = self._docs().get(kind, {}).get(key)
        return copy.deepcopy(doc) if doc else None

    def save_if_revision(self, kind: str, key: str, doc: dict, expected: int | None) -> bool:
        current = self._docs().get(kind, {}).get(key)
        if (current["revision"] if current else None) != expected:
            return False
        docs = dict(self._docs())  # a new mapping, so the saved-state writer sees the change
        docs[kind] = {**docs.get(kind, {}), key: copy.deepcopy(doc)}
        self._state[KEY] = docs
        return True

    def keys(self, kind: str) -> list[str]:
        return sorted(self._docs().get(kind, {}))


def settings_of(entry: dict) -> Settings:
    """A saved or live draft's settings; drafts saved before settings were kept use the defaults."""
    state = entry.get("settings") or (entry.get("state") or {}).get("settings")
    base = Settings.from_state(state) if state else Settings(scoring=entry.get("scoring", "categories"))
    teams = len(entry["teams"])
    playoffs = 4 if teams >= 6 else 2
    return Settings.from_state({**base.to_state(), "playoff_teams": playoffs})


def from_draft(entry: dict, owner: str, owner_name: str, team_name: str, today: Any, last_day: Any,
               now: float) -> dict:
    """A league document from a finished draft (live or saved): the same teams and rosters, a new schedule."""
    picks = entry["picks"]
    teams = entry["teams"]
    total = len(teams) * len(settings_of(entry).slots)
    if len(picks) < total or not any(t["id"] == ME for t in teams):
        raise lg.LeagueError("Only a finished mock draft can start a season.")
    settings = settings_of(entry)
    league = lg.create("Practice season", owner, owner_name, team_name, settings, len(teams), now)
    league["practice_season"] = True
    ids = {ME: league["members"][owner]["team"]}
    for t in teams:
        if t["id"] == ME:
            continue
        tid = lg._id("tm")
        ids[t["id"]] = tid
        league["teams"][tid] = {"name": t["name"], "owner": None, "computer": True}
        league["rosters"][tid] = []
        league["priority"].append(tid)
    rosters = {ids[t["id"]]: [p["player_id"] for p in picks if p["team_id"] == t["id"]] for t in teams}
    start = season.next_monday(today)
    weeks = season.regular_weeks(start, last_day, settings)
    if weeks < 1:
        raise lg.LeagueError("Too little of the NBA regular season is left for a fantasy season.")
    lg.finish_draft(league, owner, rosters, weeks, now, start=start.isoformat())
    return league


def usual_last_day(season: str):
    """The second Sunday of April, when the NBA regular season has ended in recent seasons (April 14 2024, April 13
    2025, April 12 2026). Used only when the real calendar has not loaded yet."""
    from datetime import date, timedelta

    april = date(int(season[:4]) + 1, 4, 1)
    first_sunday = april + timedelta(days=(6 - april.weekday()) % 7)
    return first_sunday + timedelta(days=7)


def correct_calendar(league: dict, last_day: Any) -> str | None:
    """Once the real NBA calendar loads, fix the length of a season that was started on the estimated last day.
    The week-by-week schedule keeps every earlier week, so only weeks not yet played change. Returns a note to show."""
    if not league.get("calendar_estimated"):
        return None
    from datetime import date

    league.pop("calendar_estimated", None)
    league["calendar_last_day"] = last_day.isoformat()
    if league["status"] != lg.ACTIVE:
        return None
    settings = Settings.from_state(league["settings"])
    try:
        weeks = season.regular_weeks(date.fromisoformat(league["start"]), last_day, settings)
    except lg.LeagueError:
        return None
    played = max((r["week"] for r in league["results"]), default=0)
    if weeks == len(league["schedule"]) or weeks <= played:
        return None
    league["schedule"] = lg.round_robin(list(league["teams"]), weeks)
    return (f"The NBA calendar has loaded. Your regular season now has {weeks} weeks, to fit the real calendar; "
            "the weeks already played are unchanged.")


def current(store: SessionStore) -> dict | None:
    keys = store.keys("league")
    return store.load("league", keys[0]) if keys else None


def begin(state: Any, league: dict) -> None:
    """Replace any earlier practice season with this one."""
    state[KEY] = {}
    SessionStore(state).save_if_revision("league", league["id"], {**league, "revision": 1}, None)


def end(state: Any) -> None:
    state.pop(KEY, None)
