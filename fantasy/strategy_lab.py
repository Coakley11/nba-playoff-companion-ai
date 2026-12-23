"""Strategy lab: draft with each strategy against computer teams, play every draft through a simulated season, and
compare how the strategies finish. Everything here is simulated from per-game averages, never real NBA results.

Each strategy drafts from the same spread of seats against the same computer teams and plays the same simulated
games, so differences come from the draft. Results carry a margin of error (two standard errors of the average
place); a difference smaller than that is reported as no clear difference.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from math import sqrt
from statistics import mean, pstdev
from typing import Callable

from fantasy import auction as au
from fantasy import draft as dr
from fantasy import league as lg
from fantasy import practice_season, season, simulate
from fantasy.rules import CATEGORIES, Settings
from fantasy.strategy import BALANCED, choices, resolve
from fantasy.valuation import build_pool, team_profile

ME = practice_season.ME
LAB_START = date(2026, 11, 2)  # a Monday; the lab's seasons are simulated, so the dates only seed the games
LAB_WEEKS = 18
COUNTING = ("PTS", "REB", "AST", "STL", "BLK", "FG3M")
LABELS = {"PTS": "points", "REB": "rebounds", "AST": "assists", "STL": "steals", "BLK": "blocks", "FG3M": "threes",
          "FG_PCT": "FG%", "FT_PCT": "FT%", "TOV": "turnovers"}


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


def follow(draft: dict, plan: str, mine: dict | None) -> None:
    if plan in (mine or {}):
        dr.use_custom_strategy(draft, ME, plan, mine[plan])
    else:
        dr.set_strategy(draft, ME, plan)


def draft_with(pool: list[dict], settings: Settings, teams: int, seat: int, plan: str, mine: dict | None = None,
               kind: str = "snake") -> dict:
    """A finished draft where every team, yours included, drafts for itself; yours follows ``plan``.
    ``kind`` is "snake" or "auction" (your seat is then your place in the nomination order)."""
    order = mock_order(teams, seat, auto=True)
    if kind == "auction":
        settings = Settings.from_state({**settings.to_state(), "draft_type": "auction"})
        draft = au.new_auction(order, pool, settings)
        give_styles(draft, settings)
        follow(draft, plan, mine)
        au.start(draft, 0.0)
        now = 0.0
        for _ in range(len(pool) * 4):
            if draft["status"] == dr.COMPLETE:
                break
            au.advance(draft, now)
            now += au.BID_SECONDS + 1
        return draft
    draft = dr.new_draft(order, pool, settings)
    give_styles(draft, settings)
    follow(draft, plan, mine)
    dr.start(draft, 0.0)
    dr.advance(draft, 0.0)
    return draft


def _stamp(day: date) -> float:
    return datetime(day.year, day.month, day.day, 12, tzinfo=timezone.utc).timestamp()


def roster_profile(draft: dict) -> dict:
    """What the draft built: position counts on your roster, and your rank among the teams in each category
    (1 is best), from the drafted rosters' per-game numbers."""
    settings = practice_season.settings_of(draft)
    rosters = {t["id"]: dr.roster(draft, t["id"]) for t in draft["teams"]}
    mine = rosters[ME]
    counts = {"G": sum(bool({"PG", "SG"} & set(p["positions"])) for p in mine),
              "F": sum(bool({"SF", "PF"} & set(p["positions"])) for p in mine),
              "C": sum("C" in p["positions"] for p in mine)}
    if settings.scoring == CATEGORIES:
        cats = settings.categories
        strength = {t: team_profile(r, cats) for t, r in rosters.items()}
    else:
        cats = COUNTING
        strength = {t: {c: sum(p["stats"].get(c, 0.0) for p in r) for c in cats} for t, r in rosters.items()}
    ranks = {c: 1 + sum(strength[t][c] > strength[ME][c] for t in rosters if t != ME) for c in cats}
    return {"positions": counts, "ranks": ranks,
            "availability": round(mean(p.get("availability", 1.0) for p in mine), 3) if mine else 0.0}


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


def _summary(plan: str, mine: dict | None, seasons: list[dict], scoring: str, kind: str) -> dict:
    places = [s["rank"] for s in seasons]
    margin = 2 * pstdev(places) / sqrt(len(places)) if len(places) > 1 else None
    cats = seasons[0]["profile"]["ranks"].keys()
    return {"plan": plan, "name": resolve(plan, mine)["name"], "custom": bool(resolve(plan, mine).get("custom")),
            "scoring": scoring, "kind": kind, "seasons": seasons, "runs": len(seasons),
            "finish": round(mean(places), 1), "margin": round(margin, 1) if margin is not None else None,
            "playoffs": sum(s["playoffs"] for s in seasons) / len(seasons),
            "titles": sum(s["champion"] for s in seasons),
            "wins": round(mean(s["W"] for s in seasons), 1), "losses": round(mean(s["L"] for s in seasons), 1),
            "ranks": {c: round(mean(s["profile"]["ranks"][c] for s in seasons), 1) for c in cats},
            "positions": {k: round(mean(s["profile"]["positions"][k] for s in seasons), 1) for k in ("G", "F", "C")},
            "availability": round(mean(s["profile"]["availability"] for s in seasons), 3)}


def run(pool: list[dict], settings: Settings, teams: int, plans: list[str], runs: int,
        progress: Callable[[float], None] | None = None, mine: dict | None = None, kind: str = "snake",
        done_before: int = 0, total: int | None = None) -> list[dict]:
    """Each plan drafted from the same spread of seats and played through the same simulated seasons."""
    plans = [p for p in plans if p in choices(settings, mine)]
    spots = seats(teams, runs)
    out, total, done = [], total or max(1, len(plans) * len(spots)), done_before
    for plan in plans:
        seasons = []
        for i, seat in enumerate(spots):
            draft = draft_with(pool, settings, teams, seat, plan, mine, kind)
            result = play_season(draft, LAB_START + timedelta(weeks=i))
            seasons.append({**result, "seat": seat, "profile": roster_profile(draft)})
            done += 1
            if progress:
                progress(min(1.0, done / total))
        out.append(_summary(plan, mine, seasons, settings.scoring, kind))
    return sorted(out, key=lambda r: (r["finish"], -r["titles"], -r["playoffs"]))


def compare(totals: list[dict], plans: list[str], *, teams: int, runs: int, scorings: tuple[str, ...] = (CATEGORIES,),
            kinds: tuple[str, ...] = ("snake",), mine: dict | None = None,
            progress: Callable[[float], None] | None = None) -> dict:
    """Every chosen strategy under every chosen scoring format and draft type. Returns the rows and how many
    simulated seasons were played in all."""
    jobs = []
    for scoring in scorings:
        settings = Settings(scoring=scoring)
        usable = [p for p in plans if p in choices(settings, mine)]
        jobs += [(settings, kind, usable) for kind in kinds if usable]
    total = sum(len(u) * len(seats(teams, runs)) for _, _, u in jobs) or 1
    rows, done = [], 0
    for settings, kind, usable in jobs:
        pool = build_pool(totals, settings, teams=teams)
        rows += run(pool, settings, teams, usable, runs, progress, mine, kind, done, total)
        done += len(usable) * len(seats(teams, runs))
    return {"rows": rows, "seasons": sum(r["runs"] for r in rows), "teams": teams, "runs": runs,
            "scorings": list(scorings), "kinds": list(kinds)}


def why(row: dict, rows: list[dict]) -> str:
    """Why a strategy did as it did: its place against Balanced in the same format (only when the gap is bigger
    than the margin of error), its strongest and weakest categories, and how its rosters were built."""
    base = next((r for r in rows if r["plan"] == BALANCED and r["scoring"] == row["scoring"]
                 and r["kind"] == row["kind"]), None)
    teams = row["seasons"][0]["teams"]
    parts = []
    if base and base is not row:
        gap = base["finish"] - row["finish"]
        noise = (row["margin"] or 0) + (base["margin"] or 0)
        if abs(gap) > noise and abs(gap) >= 0.3:
            parts.append(f"Finished {abs(gap):.1f} places {'better' if gap > 0 else 'worse'} than Balanced on average.")
        else:
            parts.append(f"No clear difference from Balanced with {row['runs']} seasons each (within the margin "
                         "of error).")
    ranked = sorted(row["ranks"].items(), key=lambda kv: kv[1])
    strong = [f"{LABELS.get(c, c)} ({v:g})" for c, v in ranked[:2] if v <= teams / 2]
    weak = [f"{LABELS.get(c, c)} ({v:g})" for c, v in ranked[::-1][:2] if v > teams / 2]
    if strong:
        parts.append(f"Its rosters were strongest in {' and '.join(strong)}")
    if weak:
        parts[-1:] = [(parts[-1] + f", weakest in {' and '.join(weak)}") if strong else
                      f"Its rosters were weakest in {' and '.join(weak)}"]
    if strong or weak:
        parts[-1] += f" (average rank of {teams})."
    pos = row["positions"]
    if base and base is not row:
        moved = max(("G", "F", "C"), key=lambda k: abs(pos[k] - base["positions"][k]))
        diff = pos[moved] - base["positions"][moved]
        if abs(diff) >= 0.8:
            label = {"G": "guards", "F": "forwards", "C": "centers"}[moved]
            parts.append(f"It drafted {abs(diff):.1f} {'more' if diff > 0 else 'fewer'} {label} than Balanced.")
    return " ".join(parts)
