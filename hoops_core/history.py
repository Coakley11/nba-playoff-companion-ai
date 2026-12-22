"""Franchise history: every season's record, playoff runs and titles, worked out from game results.

Provider-independent: the history is built from plain game records (see ``Game``), and where they come from is a
setting. ``[basketball] history_source``: "" (default, off) or "archive", the game.csv file below, which is for
internal development only until its data rights are settled (docs/2027/HISTORY_SOURCE.md). A licensed supplier can be
added as another source that yields the same records.

The archive is a public archive of NBA results from 1946-47 to 2022-23. It is not the NBA's official record and it has
gaps: some seasons are missing, some have no playoff games, and in a few early seasons not every game is present.
A season is shown only when every one of this team's games is in the file, and a gap is said to be a gap.
Franchises are followed through moves and renames by the NBA's own team id (Seattle is part of the Thunder's history).
"""

from __future__ import annotations

import csv
import threading
from collections import defaultdict
from dataclasses import dataclass, field
from collections.abc import Iterable, Iterator
from pathlib import Path

from hoops_core.config import setting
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


@dataclass(frozen=True)
class Game:
    """One finished game, as every history source must supply it. Teams are the NBA's franchise ids."""
    year: int  # the season's first year: 1995 for 1995-96
    playoffs: bool
    date: str
    home: int
    away: int
    home_name: str
    away_name: str
    home_points: int
    away_points: int


def archive_games(path: Path = FILE) -> Iterator[Game]:
    """The game.csv archive. Internal development only (docs/2027/HISTORY_SOURCE.md)."""
    for row in csv.DictReader(open(path, encoding="utf-8")):
        kind = row["season_type"]
        if kind not in ("Regular Season", "Playoffs") or not row["pts_home"] or not row["pts_away"]:
            continue
        yield Game(int(row["season_id"][1:]), kind == "Playoffs", row["game_date"], int(row["team_id_home"]),
                   int(row["team_id_away"]), row["team_name_home"], row["team_name_away"], int(float(row["pts_home"])),
                   int(float(row["pts_away"])))


SOURCES = {"archive": (archive_games, lambda: FILE.exists())}


def _source_name() -> str:
    return setting("history_source").lower()


def _load(games: Iterable[Game] | None = None) -> dict:
    regular: dict[tuple, Season] = {}
    played: dict[int, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    meetings: dict[tuple, list] = defaultdict(list)  # (year, low id, high id) -> [(date, winner id)]
    h2h: dict[tuple, list[int]] = defaultdict(lambda: [0, 0])  # (id a, id b) -> [a wins, b wins]
    with_playoffs: set[int] = set()
    if games is None:
        games = SOURCES[_source_name()][0]()
    for game in games:
        year, home, away, hp, ap = game.year, game.home, game.away, game.home_points, game.away_points
        winner = home if hp > ap else away
        a, b = sorted((home, away))
        h2h[(a, b)][0 if winner == a else 1] += 1
        if game.playoffs:
            with_playoffs.add(year)
            meetings[(year, a, b)].append((game.date, winner))
            continue
        for team, name, us, them in ((home, game.home_name, hp, ap), (away, game.away_name, ap, hp)):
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
        order = sorted(games)
        by_year[year].append({"start": order[0][0], "teams": (a, b), "winner": a if wins * 2 > len(games) else b,
                              "score": (max(wins, len(games) - wins), min(wins, len(games) - wins)),
                              "sequence": [w for _, w in order]})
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
    series = [x for year in by_year.values() for x in year]
    return {"seasons": dict(out), "h2h": dict(h2h), "years": sorted({y for _, y in regular}), "ids": names,
            "series": series}


def data() -> dict:
    global _loaded
    with _lock:
        if _loaded is None:
            _loaded = _load() if available() else {"seasons": {}, "h2h": {}, "years": [], "ids": {}, "series": []}
        return _loaded


def series_record(leader: int, trailer: int) -> tuple[int, int] | None:
    """Best-of-seven series in which a team led ``leader``-``trailer``: (how many, how many the leader went on to win).

    None when the history has fewer than 20 such series. Only series that went to four wins count as best-of-seven.
    """
    if not 0 <= trailer < leader < 4:
        return None  # level, or already over
    seen = won = 0
    for x in data()["series"]:
        seq = x["sequence"]
        if max(seq.count(t) for t in x["teams"]) != 4:
            continue
        wins = {t: 0 for t in x["teams"]}
        for w in seq:
            wins[w] += 1
            hi = max(wins, key=wins.get)
            lo = next(t for t in wins if t != hi)
            if (wins[hi], wins[lo]) == (leader, trailer) and leader != trailer:
                seen += 1
                won += x["winner"] == hi
                break
            if leader == trailer and wins[hi] == wins[lo] == leader:
                break
    return (seen, won) if seen >= 20 else None


def available() -> bool:
    """True only when a history source is switched on and present."""
    name = _source_name()
    return name in SOURCES and SOURCES[name][1]()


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
