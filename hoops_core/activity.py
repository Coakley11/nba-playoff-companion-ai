"""Basketball Companion's milestones for the Daniel AI Suite Command Center.

Reuses the existing reporting path (``nba_activity._record`` -> ``suite_activity_client.record_activity``).
Only meaningful milestones are sent, each at most once per session for the same thing (never on a refresh), and
only safe fields: counts, formats and public team names. Never the contents of a strategy, notes, messages,
questions, league names or anything about other accounts. ``HOOPS_ACTIVITY=off`` turns reporting off.
"""

from __future__ import annotations

import os
from typing import Any

SEEN = "_hoops_milestones"
SAFE = {"draft_type", "teams", "scoring", "seasons", "strategies", "formats", "kinds", "custom", "picks", "week",
        "place", "champion", "team", "round", "status", "topic", "size", "role", "count", "simulated", "page"}
PAGES = {"fantasy": "Fantasy Basketball", "companion": "NBA Companion"}


def enabled() -> bool:
    return os.environ.get("HOOPS_ACTIVITY", "on").lower() not in ("off", "0", "false", "no")


def milestone(st: Any, area: str, event: str, summary: str, *, once: str | None = None,
              metrics: dict | None = None, resume: str = "", resume_title: str = "", page: str = "") -> bool:
    """Report one milestone. ``area`` is "fantasy" or "companion"; ``once`` names the thing it is about, so the
    same milestone for the same thing is reported once a session. Returns True if it was sent."""
    if not enabled():
        return False
    key = f"{area}:{event}:{once or ''}"
    try:
        seen = st.session_state.setdefault(SEEN, [])
    except Exception:
        seen = []
    if key in seen:
        return False
    safe = {k: v for k, v in (metrics or {}).items() if k in SAFE and isinstance(v, (str, int, float, bool))}
    where = page or PAGES.get(area, "Basketball Companion")
    try:
        from nba_activity import _record

        _record(f"{area}_{event}", page=where, metrics={**safe, "page": where}, summary=summary[:120],
                resume_key=f"basketball:{area}:{resume or event}", resume_title=resume_title or summary[:80],
                resume_subtitle=where)
    except Exception:
        return False
    seen.append(key)
    try:
        st.session_state[SEEN] = seen[-200:]
    except Exception:
        pass
    return True
