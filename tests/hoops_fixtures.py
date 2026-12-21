"""Real NBA responses from 2026-12-20, trimmed. Lets every test run without the network."""

import json
from pathlib import Path

from hoops_core.provider import NBAProvider

_DIR = Path(__file__).parent / "fixtures"
_FILES = {
    "ScheduleLeagueV2": "schedule", "ScoreboardV3": "scoreboard", "LeagueStandingsV3": "standings",
    "LeagueDashPlayerStats": "players", "PlayerIndex": "player_index", "FranchisePlayers": "franchise_playoffs_nyk",
    "PlayByPlayV3": "pbp", "BoxScoreTraditionalV3": "box",
}


def load(name: str) -> dict:
    return json.loads((_DIR / f"{name}.json").read_text(encoding="utf-8"))


def fetch(endpoint, timeout, **params):
    return load(_FILES[endpoint])


def provider(**kwargs) -> NBAProvider:
    return NBAProvider(fetch=kwargs.pop("fetch", fetch), pause=0, **kwargs)
