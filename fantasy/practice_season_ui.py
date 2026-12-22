"""The practice season screen: start one from a finished mock draft, then play it with the league screens."""

from __future__ import annotations

import time
from typing import Any

from fantasy import backend
from fantasy import league as lg
from fantasy import practice_season as ps
from hoops_core.provider import DataHub
from hoops_core.season import eastern_today, season_for

YOU = backend.Visitor("me", "You", "")
VIEW = "fantasy_league_view"


def _last_day(source: DataHub, today: Any, wait: float = 10.0) -> Any:
    """The regular season's last day. The calendar loads in the background, so give it a few seconds."""
    end = time.monotonic() + wait
    while True:
        schedule = source.schedule(season_for(today))
        days = [x["date"] for x in schedule.data or [] if x["type"] == "regular"] if schedule.ok else []
        if days:
            return max(days)
        if not schedule.loading or time.monotonic() > end:
            return None
        time.sleep(0.5)


def start_button(st: Any, where: Any, entry: dict, source: DataHub, key: str = "finish") -> None:
    """'Play a season with this team', for a finished mock draft."""
    source.schedule(season_for(eastern_today(source.now())))  # start loading the calendar now, before the click
    have = ps.current(ps.SessionStore(st.session_state))
    label = "Replace my practice season with this team" if have else "Play a season with this team"
    if not where.button(label, key=f"season_from_{key}",
                        help="Your drafted team plays the computer teams week by week, on the NBA calendar, with "
                             "lineups, free agents, trades, standings and playoffs."):
        return
    today = eastern_today(source.now())
    last = _last_day(source, today, wait=4.0)
    estimated = last is None
    if estimated:  # the calendar is still loading: the regular season's usual last day is close enough to set weeks
        last = ps.usual_last_day(season_for(today))
    try:
        league = ps.from_draft(entry, YOU.id, YOU.name, "My team", today, last, time.time())
    except lg.LeagueError as exc:
        st.error(str(exc))
        return
    if estimated:
        league["calendar_estimated"] = True
    ps.begin(st.session_state, league)
    st.session_state[VIEW] = "practice"
    st.success("Your practice season is ready. Open Leagues to set your first lineup.")


def render(st: Any, source: DataHub, totals: list[dict]) -> bool:
    """Shows a choice between the practice season and private leagues when a practice season exists.
    Returns True if the practice season was drawn (and private leagues should not be, to keep widgets apart)."""
    store = ps.SessionStore(st.session_state)
    league = ps.current(store)
    if not league:
        return False
    views = {"practice": "My practice season", "leagues": "Private leagues"}
    if st.session_state.get(VIEW) not in views:
        st.session_state[VIEW] = "practice"
    view = st.radio("Show", list(views), format_func=views.get, horizontal=True, key=VIEW, label_visibility="collapsed")
    if view != "practice":
        return False
    from fantasy.league_ui import Screen, _league, _show_note

    s = Screen(st, source, store, YOU, totals)
    _show_note(st)
    st.caption("Your mock-draft team against the computer teams. Computer teams set their best lineup every week and "
               "accept a trade only when it clearly helps them.")
    _league(s, league)
    with st.expander("End this practice season"):
        sure = st.checkbox("Yes, delete this practice season", key="season_end_sure")
        if st.button("End the season", key="season_end", disabled=not sure):
            ps.end(st.session_state)
            st.session_state.pop(VIEW, None)
            st.rerun()
    return True
