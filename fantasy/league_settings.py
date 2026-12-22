"""Changing a league's settings after it has formed, safely: what may change when, what it affects, and a history.

Adapted from Baseball Explorer's ``league_official_settings``: the commissioner decides from the stored league (every
change goes through ``store.update``, which reloads it), sees the difference and its consequences before confirming,
and every change is kept in a settings history that every manager can read. Basketball's locks follow its own season:
roster slots are fixed once players are drafted; scoring is fixed once any week is final, because standings add every
week up under one set of rules.
"""

from __future__ import annotations

from typing import Any

from fantasy import league as lg
from fantasy.rules import Settings

LABELS = {
    "scoring": "Scoring", "categories": "Categories", "weights": "Point values", "slots": "Roster slots",
    "pick_seconds": "Seconds a pick", "playoff_teams": "Playoff teams", "waiver_days": "Waiver days",
    "trade_review": "Trade review", "waivers": "Waiver system", "faab_budget": "Waiver budget",
    "draft_type": "Draft type", "auction_budget": "Auction budget",
}
REASON_LIMIT = 200


def _drafted(league: dict) -> bool:
    return league["status"] not in (lg.FORMING,)


def locks(league: dict) -> dict[str, str]:
    """{setting: why it cannot change now}. A setting missing from the result may change."""
    out: dict[str, str] = {}
    status = league["status"]
    if status == lg.COMPLETE:
        return {k: "The season is over." for k in LABELS}
    if status == lg.DRAFTING:
        return {k: "The draft room is open. Close it to change settings." for k in LABELS}
    if _drafted(league):
        after_draft = "Fixed once players are drafted, because every roster was built for it."
        for k in ("slots", "pick_seconds", "draft_type", "auction_budget", "waivers", "faab_budget"):
            out[k] = after_draft
    if league["results"]:
        weeks = max(r["week"] for r in league["results"])
        why = (f"Scoring is locked: {weeks} week{'s' if weeks != 1 else ''} already final, and the standings add every "
               "week up under one set of rules. Changing it now would rewrite published results.")
        for k in ("scoring", "categories", "weights"):
            out[k] = why
    if status == lg.PLAYOFFS:
        out["playoff_teams"] = "The playoffs have started."
    return out


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return {k: float(v) for k, v in a.items() if float(v)} == {k: float(v) for k, v in b.items() if float(v)}
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return list(a) == list(b)
    return a == b


def _full(state: dict) -> dict:
    try:
        return Settings.from_state(state).to_state()
    except (TypeError, ValueError):
        return dict(state)


def diff(current: dict, new: dict) -> dict[str, tuple[Any, Any]]:
    """{setting: (before, after)} for the values that really change. Weights are ignored under category scoring
    and categories under points scoring, so switching the unused one is not a change."""
    out = {}
    current, new = _full(current), _full(new)  # leagues saved before a setting existed have its default
    for k in LABELS:
        if k not in new and k not in current:
            continue
        before, after = current.get(k), new.get(k)
        if k == "weights" and new.get("scoring") == "categories" and current.get("scoring") == "categories":
            continue
        if k == "categories" and new.get("scoring") == "points" and current.get("scoring") == "points":
            continue
        if not _same(before, after):
            out[k] = (before, after)
    return out


def describe(setting: str, value: Any) -> str:
    if value is None:
        return "—"
    if setting == "weights":
        return ", ".join(f"{k} {float(v):g}" for k, v in value.items() if float(v)) or "—"
    if setting in ("categories", "slots"):
        return ", ".join(value) or "—"
    if setting == "scoring":
        return {"points": "Points", "categories": "Categories, head-to-head"}.get(value, str(value))
    if setting == "trade_review":
        return {"none": "None", "commissioner": "Commissioner reviews"}.get(value, str(value))
    if setting == "waivers":
        return {"priority": "Waiver priority", "faab": "Bidding budget (FAAB)"}.get(value, str(value))
    if setting == "draft_type":
        return {"snake": "Snake", "auction": "Auction"}.get(value, str(value))
    return str(value)


def consequences(league: dict, changes: dict[str, tuple[Any, Any]]) -> list[str]:
    """What the change affects, in plain words, shown before the commissioner confirms."""
    out = []
    if {"scoring", "categories", "weights"} & set(changes) and _drafted(league):
        out.append("Weekly scoring, rankings and advice use the new scoring from the first week that is not final. "
                   "No week is final yet, so no published result changes.")
    if "playoff_teams" in changes and _drafted(league):
        out.append("The playoff field changes when the regular season ends; the regular-season schedule does not.")
    if "waiver_days" in changes:
        out.append("Players dropped from now on wait the new number of days. Claims already made keep their time.")
    if "trade_review" in changes:
        out.append("Applies to trades accepted from now on. Trades already waiting for review stay in review.")
    out.append("Every manager sees the change in the league's settings history.")
    return out


def check(league: dict, new: Settings) -> dict[str, tuple[Any, Any]]:
    """The changes, or LeagueError if any of them is not allowed now."""
    current = league["settings"]
    changes = diff(current, new.to_state())
    if not changes:
        raise lg.LeagueError("Nothing would change.")
    blocked = locks(league)
    for k in changes:
        if k in blocked:
            raise lg.LeagueError(f"{LABELS[k]}: {blocked[k]}")
    if new.playoff_teams > len(league["teams"]) and _drafted(league):
        raise lg.LeagueError("More teams would make the playoffs than are in the league.")
    if new.playoff_teams > league["size"]:
        raise lg.LeagueError("More teams would make the playoffs than are in the league.")
    return changes


def apply(league: dict, actor: str, new: Settings, now: float, reason: str = "") -> dict[str, tuple[Any, Any]]:
    """Commissioner only. Saves the new settings and a history entry; returns the changes."""
    lg._commissioner(league, actor)
    changes = check(league, new)
    note = " ".join(str(reason or "").split())[:REASON_LIMIT]
    week = max((r["week"] for r in league["results"]), default=0) + 1 if _drafted(league) else None
    league["settings"] = new.to_state()
    league.setdefault("settings_history", []).append({
        "at": now, "by": actor, "by_name": league["members"][actor]["name"], "reason": note, "from_week": week,
        "changes": {k: [b, a] for k, (b, a) in changes.items()}})
    lg._log(league, now, "The commissioner changed " + ", ".join(LABELS[k].lower() for k in changes) + ".")
    return changes


def history(league: dict) -> list[dict]:
    """Newest first, each change described in words."""
    rows = []
    for h in reversed(league.get("settings_history", [])):
        rows.append({**h, "lines": [f"{LABELS[k]}: {describe(k, b)} → {describe(k, a)}" for k, (b, a) in h["changes"].items()]})
    return rows
