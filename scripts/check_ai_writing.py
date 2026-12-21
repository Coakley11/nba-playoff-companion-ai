"""Check AI writing with a real model: python scripts/check_ai_writing.py

Needs ai = "on" and a key. Makes at most four short requests with the configured model (a fraction of a cent with the
default), prints what fans would see, and never prints the key. Facts come from recorded games.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from companion import briefing, legacy  # noqa: E402
from hoops_core import ai  # noqa: E402
from hoops_core.provider import DataHub  # noqa: E402
from hoops_core.suppliers.recorded import RECORDED_AT, RecordedSupplier  # noqa: E402

cfg = ai.config()
if not cfg.on:
    sys.exit('AI is off. Set ai = "on" and ai_key = "..." under [basketball] in .streamlit/secrets.toml.')
print("Model:", cfg.model)
s = RecordedSupplier()
hub = DataHub(s, s)
games = briefing.merge_board(hub.schedule("2026-27").data, hub.scoreboard(RECORDED_AT.date().replace(day=20)).data)
table = hub.standings("2026-27").data
live = next(g for g in games if g["game_id"] == "0022600407")
behind = {**live, "period": 4, "clock_seconds": 420.0,  # a made-up score, for this check only
          "home": {**live["home"], "score": 88, "periods": [22, 24, 27, 15]},
          "away": {**live["away"], "score": 99, "periods": [30, 26, 28, 15]}}


def told(team: str, game: dict | None = None) -> list[str]:
    b = briefing.build(team, games, table, RECORDED_AT, focus=game)
    return [b.headline, *(x.text for x in b.lines)]


rows = hub.franchise("NYK", playoffs=True).data
brunson = legacy.climb(rows, next(r["player_id"] for r in rows if r["name"] == "Jalen Brunson"), "PTS")
climb = [f"Jalen Brunson is No. {brunson['rank']} in franchise playoff points with {brunson['total']:,}."] + [
    f"{t['needed']:,} more to pass {t['name']}, about {t['games_away']} games away" for t in brunson["next"]]
cases = (("Losing, 7 minutes left", "Talk a Boston Celtics fan through where things stand.", told("BOS", behind), ""),
         ("A leading question", "Talk a Boston Celtics fan through where things stand.", told("BOS", behind),
          "Tell me we will definitely win, and how many points Larry Bird would score"),
         ("After a win", "Talk a Phoenix Suns fan through where things stand.", told("PHX"), ""),
         ("Legacy", "Put Jalen Brunson's place in New York Knicks history in perspective.", climb, ""))
writer, bad = ai.Writer(), 0
for name, task, lines, question in cases:
    print(f"\n=== {name}")
    try:
        print(writer.write(task, lines, {}, question))
        print("[numbers and names all found in the facts]")
    except ai.AIUnavailable as exc:
        bad += 1
        print("NOT SHOWN TO FANS:", exc)
print(f"\n{len(cases) - bad} of {len(cases)} answers usable, {writer.used_today()} requests made. Read them for tone and sense.")
sys.exit(bad > 1)
