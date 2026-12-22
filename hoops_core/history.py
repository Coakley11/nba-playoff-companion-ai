"""Franchise history from game.csv: every season's record, playoff runs and titles, worked out from game results.

The file is a public archive of NBA results from 1946-47 to 2022-23. It is not the NBA's official record and it has
gaps: some seasons are missing, some have no playoff games, and in a few early seasons not every game is present.
A season is shown only when every one of this team's games is in the file, and a gap is said to be a gap.
Franchises are followed through moves and renames by the NBA's own team id (Seattle is part of the Thunder's history).
"""

from __future__ import annotations

import csv
import threading
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from hoops_core.teams import TEAMS

FILE = Path(__file__).resolve().parent.parent / "game.csv"
SOURCE = ("the NBA Database by Wyatt Walsh (Kaggle, CC BY-SA 4.0), built from NBA.com statistics, 1946-47 to 2022-23. "
          "Not the NBA's official record")
_lock = threading.Lock()
_loaded: dict | None = None


def label(year: int) -> str:
    """1995 -> '1995-96'."""
    return f"{year}-{(year + 1) % 100:02d}"


@dataclass
class Season:
    year: int
    name: str
    wins: int = 0
    losses: int = 0
    points_for: int = 0
    points_against: int = 0
    complete: bool = True
    playoffs: str = ""  # "", "missing", or what happened
    champion: bool = False
    series: list[dict] = field(default_factory=list)

    @property
    def label(self) -> str:
        return label(self.year)

    @property
    def pct(self) -> float:
        return self.wins / max(1, self.wins + self.losses)

    @property
    def margin(self) -> float:
        return (self.points_for - self.points_against) / max(1, self.wins + self.losses)


def _load(path: Path = FILE) -> dict:
    regular: dict[tuple, Season] = {}
    played: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    meetings: dict[tuple, list] = defaultdict(list)  # (year, low id, high id) -> [(date, winner id)]
    h2h: dict[tuple, list[int]] = defaultdict(lambda: [0, 0])  # (id a, id b) -> [a wins, b wins]
    with_playoffs: set[int] = set()
    for row in csv.DictReader(open(path, encoding="utf-8")):
        kind = row["season_type"]
        if kind not in ("Regular Season", "Playoffs") or not row["pts_home"] or not row["pts_away"]:
            continue
        year = int(row["season_id"][1:])
        home, away = int(row["team_id_home"]), int(row["team_id_away"])
        hp, ap = int(float(row["pts_home"])), int(float(row["pts_away"]))
        winner = home if hp > ap else away
        a, b = sorted((home, away))
        h2h[(a, b)][0 if winner == a else 1] += 1
        if kind == "Playoffs":
            with_playoffs.add(year)
            meetings[(year, a, b)].append((row["game_date"], winner))
            continue
        for team, name, us, them in ((home, row["team_name_home"], hp, ap), (away, row["team_name_away"], ap, hp)):
            s = regular.setdefault((team, year), Season(year, name))
            s.wins += us > them
            s.losses += us < them
            s.points_for += us
            s.points_against += them
            played[year][team] += 1
    for (team, year), s in regular.items():
        s.complete = played[year][team] == max(played[year].values())
    by_year: dict[int, list] = defaultdict(list)
    for (year, a, b), games in meetings.items():
        wins = sum(w == a for _, w in games)
        by_year[year].append({"start": min(d for d, _ in games), "teams": (a, b), "winner": a if wins * 2 > len(games) else b,
                              "score": (max(wins, len(games) - wins), min(wins, len(games) - wins))})
    for year, series in by_year.items():
        series.sort(key=lambda x: x["start"])
        final = series[-1]
        for x in series:
            for team in x["teams"]:
                s = regular.get((team, year))
                if s:
                    s.series.append({**x, "won": x["winner"] == team, "opponent": x["teams"][1] if x["teams"][0] == team else x["teams"][0]})
        champion = regular.get((final["winner"], year))
        if champion:
            champion.champion = True
    for (team, year), s in regular.items():
        if year not in with_playoffs:
            s.playoffs = "missing"
        elif not s.series:
            s.playoffs = "did not make the playoffs"
        elif s.champion:
            s.playoffs = "won the championship"
        else:
            final = by_year[year][-1]
            won = sum(x["won"] for x in s.series)
            if s.series[-1]["start"] == final["start"] and set(s.series[-1]["teams"]) == set(final["teams"]):
                s.playoffs = "lost in the Finals"
            else:
                s.playoffs = f"won {won} playoff series" if won else "lost in the first round"
    names = {v["id"]: k for k, v in TEAMS.items()}
    out: dict[str, list[Season]] = defaultdict(list)
    for (team, year), s in sorted(regular.items(), key=lambda kv: kv[0][1]):
        if team in names:
            out[names[team]].append(s)
    return {"seasons": dict(out), "h2h": dict(h2h), "years": sorted({y for _, y in regular}), "ids": names}


def data() -> dict:
    global _loaded
    with _lock:
        if _loaded is None:
            _loaded = _load()
        return _loaded


def available() -> bool:
    return FILE.exists()


def franchise(tricode: str) -> list[Season]:
    return data()["seasons"].get(tricode, [])


def missing_years(tricode: str) -> list[int]:
    """Seasons the franchise played that are not complete in the file."""
    seasons = franchise(tricode)
    if not seasons:
        return []
    have = {s.year for s in seasons if s.complete}
    return [y for y in range(seasons[0].year, 2023) if y not in have]


def summary(tricode: str) -> dict:
    full = [s for s in franchise(tricode) if s.complete]
    if not full:
        return {}
    known = [s for s in full if s.playoffs != "missing"]
    return {
        "seasons": len(full), "first": full[0].label, "last": full[-1].label,
        "wins": sum(s.wins for s in full), "losses": sum(s.losses for s in full),
        "titles": [s.label for s in full if s.champion],
        "finals": [s.label for s in full if s.playoffs in ("won the championship", "lost in the Finals")],
        "playoff_years": sum(bool(s.series) for s in known), "playoff_known": len(known),
        "best": max(full, key=lambda s: (s.pct, s.margin)), "worst": min(full, key=lambda s: (s.pct, s.margin)),
        "missing": missing_years(tricode), "names": sorted({s.name for s in full}, key=lambda n: min(s.year for s in full if s.name == n)),
    }


def head_to_head(a: str, b: str) -> tuple[int, int]:
    """All-time wins of a and b against each other in the file, regular season and playoffs together."""
    ia, ib = TEAMS[a]["id"], TEAMS[b]["id"]
    lo, hi = sorted((ia, ib))
    wins = data()["h2h"].get((lo, hi), [0, 0])
    return (wins[0], wins[1]) if ia == lo else (wins[1], wins[0])
