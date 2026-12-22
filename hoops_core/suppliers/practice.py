"""Practice players for trying Fantasy Basketball without a player-statistics subscription.

Every player here is invented, with an invented name, and the numbers come from simple basketball profiles (guards
pass and shoot threes, centers rebound and block), not from any real player. Pages must say so. Players are placed on
real NBA teams so the weekly schedule tools work: when a schedule is supplied, a practice player "plays" on the dates
his real team played, and only up to today.

Turn on with ``[basketball] fantasy_practice = "on"``. It is used only by Fantasy, and only when the real data source
has no player statistics.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from datetime import date, timedelta

from hoops_core.teams import TEAMS

_FIRST = ("Avery Bram Cael Dorian Emeka Fynn Gage Hollis Idris Jory Kellan Lazar Mateo Niko Orrin Pax Quill Rafe "
          "Soren Tavi Ulric Vance Wes Xan Yuri Zev Arlo Bodhi Cyrus Dax Ezra Flint Gideon Hawke Ike Jett Kai Lyle "
          "Marek Nash Odell Pryce Rowan Silas Thane Vito Wynn Zane").split()
_LAST = ("Ashgrove Brannock Calloway Draxler Ellery Fairbanks Galloway Hartwell Ingram-Vale Jessup Kincaid Larkspur "
         "Mercado Northcutt Okonjo Pembrook Quarles Redfern Stroud Tolliver Underhill Vossberg Whitlock Yardley "
         "Zabrowski Abernethy Blackwood Corrigan Delacroix Eastwood Fenwick Greaves Holloway Iverly Jaspers Kestrel "
         "Lockridge Marlowe Nettleton Oakes Penhallow Rookwood Sallow Thornbury Upshaw Valecourt Wexley").split()
SEASON_START = date(2026, 10, 20)

# per-36-minute rates: points, rebounds, assists, steals, blocks, turnovers, threes; then FG% and FT%
_PROFILES = {
    "G": (19.0, 4.5, 6.5, 1.3, 0.3, 2.6, 2.6, 0.445, 0.84),
    "F": (18.0, 7.5, 3.2, 1.1, 0.7, 2.0, 1.6, 0.470, 0.78),
    "C": (16.5, 11.5, 2.4, 0.8, 1.7, 2.0, 0.4, 0.560, 0.68),
}


def _name(rng: random.Random, taken: set[str], real: set[str]) -> str:
    while True:
        name = f"{rng.choice(_FIRST)} {rng.choice(_LAST)}"
        if name not in taken and name.lower() not in real:
            taken.add(name)
            return name


class PracticeSupplier:
    name = "practice"
    label = "Practice players (invented)"
    offers = frozenset({"player_totals", "player_games"})
    background: frozenset = frozenset()
    recorded = False
    practice = True
    pause = 0.0

    def __init__(self, schedule: Callable[[str], list[dict] | None] | None = None, today: Callable[[], date] = date.today,
                 real_names: set[str] | None = None, seed: int = 2027) -> None:
        self._schedule, self._today = schedule, today
        rng = random.Random(seed)
        taken: set[str] = set()
        real = {n.lower() for n in (real_names or set())}
        self.players: list[dict] = []
        for team in sorted(TEAMS):
            for slot in range(13):
                position = "GGFFC"[slot % 5] if slot < 10 else rng.choice("GFC")
                minutes = max(6.0, 36.0 - slot * 2.6 + rng.gauss(0, 2.5))
                skill = rng.lognormvariate(0, 0.18) * (1.25 if slot < 2 else 1.0)
                self.players.append({"player_id": f"practice-{team}-{slot}", "name": _name(rng, taken, real), "team": team,
                                     "position": position, "minutes": round(minutes, 1), "skill": skill,
                                     "availability": min(1.0, max(0.55, rng.gauss(0.9, 0.12)))})

    # --- what each player does in one game --------------------------------------------------------------------

    @staticmethod
    def _game(p: dict, rng: random.Random) -> dict:
        pts, reb, ast, stl, blk, tov, threes, fg_pct, ft_pct = _PROFILES[p["position"]]
        scale = p["minutes"] / 36 * p["skill"] * rng.lognormvariate(0, 0.28)

        def draw(rate: float) -> int:
            return max(0, round(rng.gauss(rate * scale, (rate * scale) ** 0.5 * 0.6 + 0.2)))

        fg3m = draw(threes)
        ftm = draw(pts * 0.17)
        fta = ftm + max(0, round(ftm * (1 - ft_pct) / ft_pct + rng.gauss(0, 0.6)))
        twos = max(0, round((draw(pts) - ftm - 3 * fg3m) / 2))
        fgm = twos + fg3m
        fga = fgm + max(0, round(fgm * (1 - fg_pct) / fg_pct + rng.gauss(0, 1.0)))
        return {"FGM": fgm, "FGA": fga, "FG3M": fg3m, "FTM": ftm, "FTA": fta, "REB": draw(reb), "AST": draw(ast),
                "STL": draw(stl), "BLK": draw(blk), "TOV": draw(tov), "PTS": 2 * twos + 3 * fg3m + ftm}

    def _dates(self, season: str, team: str, start: date, end: date) -> list[date]:
        end = min(end, self._today())
        games = self._schedule(season) if self._schedule else None
        if games:
            return sorted({g["date"] for g in games if g.get("status") == "final" and g.get("type") == "regular"
                           and team in (g["home"]["tricode"], g["away"]["tricode"]) and start <= g["date"] <= end})
        offset = sorted(TEAMS).index(team) % 2  # no schedule: every other day
        return [start + timedelta(days=i) for i in range((end - start).days + 1)
                if (start - SEASON_START).days + i >= 0 and ((start - SEASON_START).days + i + offset) % 2 == 0]

    def player_games(self, season: str, start: date, end: date) -> list[dict]:
        out = []
        for p in self.players:
            for day in self._dates(season, p["team"], start, end):
                rng = random.Random(f"{p['player_id']}|{day.isoformat()}")
                if rng.random() > p["availability"]:
                    continue  # sat this one out
                out.append({"player_id": p["player_id"], "name": p["name"], "team": p["team"],
                            "game_id": f"practice-{p['team']}-{day.isoformat()}", "date": day, "stats": self._game(p, rng)})
        return out

    def player_totals(self, season: str) -> list[dict]:
        totals: dict[str, dict] = {}
        for line in self.player_games(season, SEASON_START, self._today()):
            t = totals.setdefault(line["player_id"], {"GP": 0, "MIN": 0.0, **{k: 0 for k in line["stats"]}})
            t["GP"] += 1
            for k, v in line["stats"].items():
                t[k] += v
        by_id = {p["player_id"]: p for p in self.players}
        return [{"player_id": pid, "name": by_id[pid]["name"], "team": by_id[pid]["team"],
                 "position": by_id[pid]["position"], **{**t, "MIN": round(by_id[pid]["minutes"] * t["GP"], 1)}}
                for pid, t in totals.items()]
