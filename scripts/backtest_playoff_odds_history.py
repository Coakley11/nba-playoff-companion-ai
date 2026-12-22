"""Back-test playoff chances on 17 past seasons from game.csv: python scripts/backtest_playoff_odds_history.py

From four dates in each season (a quarter, half and three quarters of the games played, and one week before the
end) it simulates the rest using only games already played, then compares with who really made the playoffs.
Seasons: 2004-05 to 2022-23, without 2012-13 (missing from the file) and 2019-20 (cut short). Before 2020-21 the top
eight went straight through; from 2020-21 there is a play-in. No requests: the file is in the repository.
"""

from __future__ import annotations

import csv
import json
import statistics
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from hoops_core import playoff_odds as po  # noqa: E402

RENAMED = {"NJN": "BKN", "NOH": "NOP", "NOK": "NOP", "SEA": "OKC"}
SKIP = {2012, 2019}


def seasons() -> dict[int, dict]:
    out: dict[int, dict] = defaultdict(lambda: {"games": [], "playoffs": set()})
    for row in csv.DictReader(open(ROOT / "game.csv", encoding="utf-8")):
        year = int(row["season_id"][1:])
        if year < 2004 or year in SKIP:  # 2003-04 had 29 teams, and New Orleans was in the East
            continue
        home, away = (RENAMED.get(row[f"team_abbreviation_{s}"], row[f"team_abbreviation_{s}"]) for s in ("home", "away"))
        if row["season_type"] == "Playoffs":
            out[year]["playoffs"] |= {home, away}
        elif row["season_type"] == "Regular Season":
            out[year]["games"].append({
                "game_id": row["game_id"], "type": "regular", "status": "final", "postponed": False,
                "date": date.fromisoformat(row["game_date"][:10]),
                "home": {"tricode": home, "score": int(float(row["pts_home"]))},
                "away": {"tricode": away, "score": int(float(row["pts_away"]))}})
    return dict(out)


def hide_after(games: list[dict], cut: date) -> list[dict]:
    return [g if g["date"] < cut else {**g, "status": "scheduled", "home": {**g["home"], "score": None},
                                       "away": {**g["away"], "score": None}} for g in games]


def main() -> None:
    rows, doubt, report = [], [], {}
    for year, s in sorted(seasons().items()):
        games = sorted(s["games"], key=lambda g: g["date"])
        if len(s["playoffs"]) < 16:
            continue
        days = [games[len(games) * k // 4]["date"] for k in (1, 2, 3)] + [games[-1]["date"] - timedelta(days=7)]
        for when, cut in zip(("quarter", "half", "three quarters", "week left"), days):
            odds = po.simulate(hide_after(games, cut), sims=2000, play_in=year >= 2020)
            for team, v in odds.items():
                rows.append((year, when, v["playoffs"], team in s["playoffs"]))
            if when == "week left":
                doubt.append(sum(0.05 < v["playoffs"] < 0.95 for v in odds.values()))
        print(year, f"{len(games)} games, {len(s['playoffs'])} in the playoffs, in doubt with a week left: {doubt[-1]}", flush=True)
    for when in ("quarter", "half", "three quarters", "week left"):
        mine = [(p, y) for _, w, p, y in rows if w == when]
        report[when] = {"brier": round(statistics.fmean((p - y) ** 2 for p, y in mine), 4), "teams": len(mine)}
    buckets = []
    for low, high in ((0, .05), (.05, .25), (.25, .5), (.5, .75), (.75, .95), (.95, 1.01)):
        mine = [(p, y) for *_, p, y in rows if low <= p < high]
        if mine:
            buckets.append({"from": low, "to": min(high, 1), "teams": len(mine),
                            "said": round(statistics.fmean(p for p, _ in mine), 3),
                            "happened": round(statistics.fmean(y for _, y in mine), 3)})
    report["calibration"] = buckets
    report["in_doubt_week_left"] = {"seasons": len(doubt), "mean": round(statistics.fmean(doubt), 2),
                                    "sd": round(statistics.stdev(doubt), 2), "max": max(doubt), "all": doubt}
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
