"""Real NBA.com responses saved on 2026-12-20, replayed for development, tests and demonstrations.

Everything from here is marked ``recorded``; pages must say so and must not call it live.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path

from hoops_core.sourced import NotPublished
from hoops_core.suppliers.nba_stats import NBAStatsSupplier

FOLDER = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
RECORDED_AT = datetime(2026, 12, 21, 3, 42, tzinfo=timezone.utc)  # 10:42 pm Eastern on December 20
_DAY, _SEASON = "2026-12-20", "2026-27"


class RecordedSupplier(NBAStatsSupplier):
    name = "recorded"
    label = "Recorded NBA.com data"
    recorded = True
    pause = 0.0

    def __init__(self, folder: Path = FOLDER) -> None:
        super().__init__(fetch=self._replay)
        self._folder = folder

    def now(self) -> datetime:
        return RECORDED_AT

    def _replay(self, endpoint: str, timeout: float, **p) -> dict:
        season = p.get("season") or p.get("season_nullable") or _SEASON
        kind = "playoffs" if p.get("season_type_all_star") == "Playoffs" else "regular"
        name = {
            "ScheduleLeagueV2": f"schedule_{season}",
            "ScoreboardV3": "scoreboard" if p.get("game_date") == _DAY else "no_recording",
            "LeagueStandingsV3": f"standings_{season}",
            "LeagueDashPlayerStats": f"players_{season}",
            "PlayerIndex": f"player_index_{season}",
            "PlayerGameLogs": f"player_games_{season}",
            "FranchisePlayers": f"franchise_{kind}_{p.get('team_id')}",
            "PlayByPlayV3": f"pbp_{p.get('game_id')}",
            "BoxScoreTraditionalV3": f"box_{p.get('game_id')}",
        }[endpoint]
        try:
            return json.loads((self._folder / f"{name}.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise NotPublished("not part of the recording") from None

    def player_games(self, season: str, start: date, end: date) -> list[dict]:
        return [r for r in super().player_games(season, start, end) if start <= r["date"] <= end]
