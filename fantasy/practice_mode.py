"""Practice mode: Fantasy Basketball with invented players when the real data source has no player statistics."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from hoops_core.config import setting
from hoops_core.provider import DataHub
from hoops_core.season import eastern_today
from hoops_core.suppliers.practice import PracticeSupplier

NOTICE = ("Practice mode: every player here is invented, with made-up names and numbers, so you can try the draft, "
          "rankings, trades, lineups and AMI. These are not real NBA statistics. The teams and their game dates are real.")
_hubs: dict[int, DataHub] = {}
_lock = threading.Lock()


PREFIX = "practice-"
LABEL = "Practice: invented players, not real NBA statistics."


def is_practice(ids) -> bool:
    """True when any of these player ids belongs to an invented practice player."""
    return any(str(i).startswith(PREFIX) for i in ids)


def enabled() -> bool:
    return setting("fantasy_practice").lower() == "on"


def _real_names() -> set[str]:
    """Names of real players from the recording, so no invented player shares one."""
    try:
        path = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "players_2026-27.json"
        rows = json.loads(path.read_text(encoding="utf-8"))["resultSets"][0]
        i = rows["headers"].index("PLAYER_NAME")
        return {r[i] for r in rows["rowSet"]}
    except (OSError, ValueError, KeyError, IndexError):
        return set()


def provider(base: DataHub) -> DataHub:
    """The real schedule, with invented players. One per base provider, shared by every visitor."""
    with _lock:
        if id(base) not in _hubs:
            def schedule(season: str) -> list[dict] | None:
                item = base.schedule(season)
                return item.data if item.ok else None

            supplier = PracticeSupplier(schedule=schedule, today=lambda: eastern_today(base.now()), real_names=_real_names())
            _hubs[id(base)] = DataHub(base.games, supplier)
        return _hubs[id(base)]
