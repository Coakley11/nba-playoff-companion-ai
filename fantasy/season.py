"""The weekly game: lineups, locks, scoring and the calendar. Weeks run Monday to Sunday, Eastern time."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, timedelta

from fantasy import league as lg
from fantasy import scoring
from fantasy.lineup import assign, roster_fits
from fantasy.rules import Settings

Lines = Callable[[date, date], "list[dict] | None"]


def next_monday(day: date) -> date:
    return day + timedelta(days=(7 - day.weekday()) % 7 or 7)


def _rounds(settings: Settings) -> int:
    return {2: 1, 4: 2, 8: 3}[settings.playoff_teams]


def regular_weeks(start: date, last_day: date, settings: Settings) -> int:
    """Full weeks left in the NBA regular season, less the fantasy playoffs."""
    weeks = ((last_day - start).days + 1) // 7 - _rounds(settings)
    if weeks < 1:
        raise lg.LeagueError("There is not enough of the NBA season left for this league.")
    return min(weeks, 22)


def bounds(league: dict, week: int) -> tuple[date, date]:
    start = date.fromisoformat(league["start"]) + timedelta(weeks=week - 1)
    return start, start + timedelta(days=6)


def current_week(league: dict, today: date) -> int:
    """0 before the first week starts."""
    return max(0, (today - date.fromisoformat(league["start"])).days // 7 + 1)


def starter_slots(settings: Settings) -> list[str]:
    return [s for s in settings.slots if s != "BN"]


def set_lineup(league: dict, user: str, starters: list[str], players: dict[str, dict]) -> None:
    """Choose starters from the next unlocked week on."""
    team = lg.team_of(league, user)
    settings = Settings.from_state(league["settings"])
    if len(set(starters)) != len(starters) or set(starters) - set(league["rosters"][team]):
        raise lg.LeagueError("Starters must be on your own team.")
    if not roster_fits([players.get(p) or {"positions": []} for p in starters], starter_slots(settings)):
        raise lg.LeagueError("Those players do not fit your starting spots.")
    league["lineups"][team] = list(starters)


def starters(league: dict, team: str, players: dict[str, dict]) -> list[str]:
    """The manager's choice, with any gap filled by the best eligible bench player."""
    slots = starter_slots(Settings.from_state(league["settings"]))
    roster = league["rosters"][team]
    chosen = [p for p in league["lineups"].get(team, []) if p in roster]

    def worth(p: dict) -> float:
        return (1000.0 if p["id"] in chosen else 0.0) + p["value"]

    pool = [{"id": p, "positions": (players.get(p) or {}).get("positions", []),
             "value": (players.get(p) or {}).get("value", -99.0)} for p in roster]
    return [p["id"] for p in assign(pool, slots, worth).values()]


def _team_lines(ids: list[str], lines: list[dict]) -> list[dict]:
    wanted = set(ids)
    return [row["stats"] for row in lines if row["player_id"] in wanted]


def score_pair(league: dict, week: int, a: str, b: str, lines: list[dict]) -> dict:
    locked = league["locked"][str(week)]
    return scoring.matchup(_team_lines(locked[a], lines), _team_lines(locked[b], lines),
                           Settings.from_state(league["settings"]))


def pairs(league: dict, week: int) -> list[tuple[str, str]]:
    """This week's matchups, regular season or playoffs."""
    if week <= len(league["schedule"]):
        return [tuple(p) for p in league["schedule"][week - 1]] if week else []
    index = week - len(league["schedule"]) - 1
    return [(g["a"], g["b"]) for g in league["bracket"][index]] if index < len(league["bracket"]) else []


def due(league: dict, today: date, now: float) -> bool:
    """Is there anything for ``tick`` to do? Lets a page avoid pointless saves."""
    if league["status"] not in (lg.ACTIVE, lg.PLAYOFFS):
        return False
    week = current_week(league, today)
    if any(league["waived"].get(c["add"], 0) <= now for c in league["claims"]):
        return True
    computers = lg.computer_teams(league)
    if any(t["status"] == "open" and t["to"] in computers for t in league["trades"]):
        return True
    if any((t["status"] == "open" and now - t["at"] > lg.TRADE_DAYS * 86400)
           or (t["status"] == "review" and now - t["accepted_at"] > lg.REVIEW_HOURS * 3600) for t in league["trades"]):
        return True
    return week >= 1 and (str(week) not in league["locked"] or league["scored"] < week - 1)


def _computer_gain(league: dict) -> Callable[[list, list], float]:
    from fantasy.trades import lineup_value

    settings = Settings.from_state(league["settings"])
    margin = 0.5 if settings.scoring == "categories" else 1.5  # the same clear margin as suggested moves

    def gain(before: list, after: list) -> float:
        return lineup_value(after, settings) - lineup_value(before, settings) - margin

    return gain


def tick(league: dict, today: date, players: dict[str, dict], lines: Lines, now: float) -> bool:
    """Bring a league up to date: waivers, this week's lock, finished weeks. Safe to run as often as you like."""
    if league["status"] not in (lg.ACTIVE, lg.PLAYOFFS):
        return False
    changed = lg.process_waivers(league, players, now) > 0
    before = [t["status"] for t in league["trades"]]
    if lg.computer_teams(league):
        lg.answer_for_computers(league, players, now, _computer_gain(league))
    lg.expire_trades(league, now)
    changed = changed or before != [t["status"] for t in league["trades"]]
    week = current_week(league, today)
    if lg.computer_teams(league):
        margin = 0.5 if league["settings"]["scoring"] == "categories" else 1.5
        week_before = dict(league.get("computer_moves", {}))
        lg.computer_pickups(league, players, now, week, margin)
        changed = changed or league.get("computer_moves", {}) != week_before
        from fantasy.trades import lineup_value

        settings = Settings.from_state(league["settings"])
        changed = lg.computer_offers(league, players, now, week, lambda ps: lineup_value(ps, settings), margin) > 0 \
            or changed
    for w in range(1, week + 1):
        if str(w) not in league["locked"]:
            # If nobody visited during a week, it is locked now, with the rosters as they are.
            league["locked"][str(w)] = {t: starters(league, t, players) for t in league["teams"]}
            changed = True
    while league["scored"] < week - 1 and league["status"] in (lg.ACTIVE, lg.PLAYOFFS):
        w = league["scored"] + 1
        rows = lines(*bounds(league, w))
        if rows is None:  # not available yet: try again on a later visit rather than score zeros
            break

        def scorer(a: str, b: str, w: int = w, rows: list[dict] = rows) -> dict:
            return score_pair(league, w, a, b, rows)

        if league["status"] == lg.ACTIVE:
            lg.record_week(league, scorer, now)
        else:
            lg.record_playoff_round(league, scorer, now)
        league["scored"] = w
        changed = True
    return changed
