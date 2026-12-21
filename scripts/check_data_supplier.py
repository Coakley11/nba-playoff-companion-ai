"""Check the BALLDONTLIE key and feed: python scripts/check_data_supplier.py [--season]

Uses the key from .streamlit/secrets.toml or HOOPS_BALLDONTLIE_KEY and never prints it. The quick check makes three
requests, well inside the free plan's five a minute. --season also loads the full schedule (about 4 minutes) and
compares the standings we work out with NBA.com's.
"""

from __future__ import annotations

import sys
import time
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hoops_core.config import setting  # noqa: E402
from hoops_core.provider import DataHub  # noqa: E402
from hoops_core.season import eastern_today, season_for  # noqa: E402
from hoops_core.suppliers.balldontlie import BallDontLieSupplier  # noqa: E402
from hoops_core.suppliers.nba_stats import NBAStatsSupplier  # noqa: E402

failed = 0


def say(ok: bool, text: str) -> None:
    global failed
    failed += not ok
    print("PASS" if ok else "FAIL", text, flush=True)


def scores(games: list[dict]) -> dict:
    return {(g["away"]["tricode"], g["home"]["tricode"]): (g["status"], g["away"]["score"], g["home"]["score"]) for g in games}


key = setting("balldontlie_key")
if not key:
    sys.exit('No key found. Put balldontlie_key = "..." under [basketball] in .streamlit/secrets.toml.')
ours, nba = BallDontLieSupplier(key), NBAStatsSupplier()
hub, check = DataHub(ours), DataHub(nba)
today = eastern_today()
for day, name in ((today, "today"), (today - timedelta(days=1), "yesterday")):
    board = hub.scoreboard(day)
    say(board.ok, f"{name}: {len(board.data or [])} games {board.error}")
    if not board.ok:
        break
    age = board.age_seconds()
    say(age is not None and age < 30, f"{name}: fetched {age:.0f}s ago, source shown as {board.source}")
    official = check.scoreboard(day)
    if official.ok:
        a, b = scores(board.data), scores(official.data)
        same = sum(a.get(k) == v for k, v in b.items())
        live = [k for k, v in b.items() if v[0] == "live"]
        say(set(a) == set(b), f"{name}: same games as NBA.com ({len(b)})")
        say(same >= len(b) - len(live), f"{name}: {same} of {len(b)} scores identical, {len(live)} live")
        for k in live:
            print("INFO live", k, "BALLDONTLIE", a.get(k), "NBA.com", b[k])
bad = DataHub(BallDontLieSupplier("not-a-real-key")).scoreboard(today)
say(not bad.ok and "401" in bad.error, f"a wrong key is reported as an error, not as no games: {bad.error}")
say(key not in bad.error, "messages never contain the key")

if "--season" in sys.argv and not failed:
    season, start = season_for(today), time.time()
    first = hub.schedule(season)
    say(first.ok or first.loading, "the page is told the season is loading, and does not wait")
    while not hub.schedule(season).ok and time.time() - start < 420:
        time.sleep(5)
    games = hub.schedule(season)
    say(games.ok, f"season loaded in {time.time() - start:.0f}s: {len(games.data or [])} games {games.error}")
    official = check.standings(season)
    if games.ok and official.ok:
        real = {r["tricode"]: (r["wins"], r["losses"]) for r in official.data}
        off = [r["tricode"] for r in hub.standings(season).data if real[r["tricode"]] != (r["wins"], r["losses"])]
        playing = sum(g["status"] == "live" for g in hub.scoreboard(today).data or [])
        say(len(off) <= 2 * playing, f"standings match NBA.com for {30 - len(off)} of 30 teams; different: {off}")
print("FAILED" if failed else "ALL PASS", failed)
sys.exit(bool(failed))
