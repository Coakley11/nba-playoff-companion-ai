"""Strategy lab: draft with each strategy against computer teams, play every draft through a simulated season, and
compare how the strategies finish. Everything here is simulated from per-game averages, never real NBA results."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from statistics import mean
from typing import Callable

from fantasy import draft as dr
from fantasy import league as lg
from fantasy import practice_season, season, simulate
from fantasy.rules import Settings
from fantasy.strategy import BALANCED, STRATEGIES, choices

ME = practice_season.ME
LAB_START = date(2026, 11, 2)  # a Monday; the lab's seasons are simulated, so the dates only seed the games
LAB_WEEKS = 18


def computer_styles(settings: Settings, count: int) -> list[str]:
    """How the computer teams draft: about half take the best player available, the rest follow a plan, so a
    mock draft is not ten copies of the same manager."""
    others = [p for p in choices(settings) if p != BALANCED]
    return [BALANCED if i % 2 == 0 or not others else others[(i // 2) % len(others)] for i in range(count)]


def mock_order(teams: int, seat: int, my_name: str = "Your team", auto: bool = False) -> list[dict]:
    order = [{"id": f"cpu{i}", "name": f"Computer {i}", "auto": True} for i in range(1, teams)]
    order.insert(seat - 1, {"id": ME, "name": my_name, "auto": auto})
    return order


def give_styles(draft: dict, settings: Settings) -> None:
    computers = [t["id"] for t in draft["teams"] if t["id"] != ME]
    for team, style in zip(computers, computer_styles(settings, len(computers))):
        dr.set_strategy(draft, team, style)


def seats(teams: int, runs: int) -> list[int]:
    """Draft positions spread from first to last, so a strategy is not judged from one lucky seat."""
    if runs <= 1:
        return [(teams + 1) // 2]
    return [1 + round(i * (teams - 1) / (runs - 1)) for i in range(runs)]


def draft_with(pool: list[dict], settings: Settings, teams: int, seat: int, plan: str) -> dict:
    """A finished snake draft where every team, yours included, picks for itself; yours follows ``plan``."""
    draft = dr.new_draft(mock_order(teams, seat, auto=True), pool, settings)
    give_styles(draft, settings)
    dr.set_strategy(draft, ME, plan)
    dr.start(draft, 0.0)
    dr.advance(draft, 0.0)
    return draft


def _stamp(day: date) -> float:
    return datetime(day.year, day.month, day.day, 12, tzinfo=timezone.utc).timestamp()


def play_season(draft: dict, start: date = LAB_START, weeks: int = LAB_WEEKS) -> dict:
    """The draft played through a simulated regular season and playoffs. Your team is managed the way the computer
    teams are (best lineup each week, the same free-agent pickups and trade answers), so only the draft differs."""
    settings = practice_season.settings_of(draft)
    last_day = start + timedelta(weeks=weeks + season._rounds(settings), days=-1)
    league = practice_season.from_draft(draft, "lab", "Strategy lab", "Your team", start - timedelta(days=1),
                                        last_day, _stamp(start))
    mine = league["members"]["lab"]["team"]
    league["teams"][mine]["computer"] = True
    players = {p["id"]: p for p in draft["pool"]}

    def lines(first: date, last: date) -> list[dict]:
        rostered = {p for r in league["rosters"].values() for p in r}
        return simulate.week_lines([players[p] for p in rostered if p in players], None, first, last)

    day = start
    for _ in range(len(league["schedule"]) + season._rounds(settings) + 3):
        if league["status"] == lg.COMPLETE:
            break
        day += timedelta(days=7)
        season.tick(league, day, players, lines, _stamp(day))
    table = lg.standings(league)
    me = next(r for r in table if r["team"] == mine)
    cut = league["settings"]["playoff_teams"]
    return {"rank": me["rank"], "teams": len(table), "W": me["W"], "L": me["L"], "T": me["T"],
            "playoffs": me["rank"] <= cut, "champion": league.get("champion") == mine,
            "complete": league["status"] == lg.COMPLETE}


def run(pool: list[dict], settings: Settings, teams: int, plans: list[str], runs: int,
        progress: Callable[[float], None] | None = None) -> list[dict]:
    """Each plan drafted from the same spread of seats and played through the same simulated seasons."""
    plans = [p for p in plans if p in choices(settings)]
    spots = seats(teams, runs)
    out, total, done = [], max(1, len(plans) * len(spots)), 0
    for plan in plans:
        seasons = []
        for i, seat in enumerate(spots):
            result = play_season(draft_with(pool, settings, teams, seat, plan), LAB_START + timedelta(weeks=i))
            seasons.append({**result, "seat": seat})
            done += 1
            if progress:
                progress(done / total)
        out.append({"plan": plan, "name": STRATEGIES[plan]["name"], "seasons": seasons,
                    "finish": round(mean(s["rank"] for s in seasons), 1),
                    "playoffs": sum(s["playoffs"] for s in seasons) / len(seasons),
                    "titles": sum(s["champion"] for s in seasons),
                    "wins": round(mean(s["W"] for s in seasons), 1), "losses": round(mean(s["L"] for s in seasons), 1)})
    return sorted(out, key=lambda r: (r["finish"], -r["titles"], -r["playoffs"]))
