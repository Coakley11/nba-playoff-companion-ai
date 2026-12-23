"""The practice season screen: start one from a finished mock draft, then play it with the league screens."""

from __future__ import annotations

import time
from datetime import date, timedelta
from typing import Any

from fantasy import backend
from fantasy import league as lg
from fantasy import practice_season as ps
from fantasy import season, simulate
from fantasy.league_ui import Screen
from fantasy.rules import Settings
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
    league["calendar_last_day"] = last.isoformat()
    if estimated:
        league["calendar_estimated"] = True
    ps.begin(st.session_state, league)
    from hoops_core.activity import milestone

    milestone(st, "fantasy", "practice_started", "Started a practice season against computer teams",
              once=league["id"], metrics={"teams": len(league["teams"])}, resume="practice")
    st.session_state[VIEW] = "practice"
    st.success("Your practice season is ready. Open Leagues to set your first lineup."
               + (" Its dates are estimated until the NBA calendar loads." if estimated else ""))
    from fantasy import look
    from fantasy.ui import go

    look.shortcuts(where, [("🏆 Open my practice season", lambda: go(st, "Leagues"))], f"season_{key}")


def _calendar(st: Any, store: ps.SessionStore, league: dict, source: DataHub) -> dict:
    """Label estimated dates, and correct them as soon as the real calendar is available."""
    if not league.get("calendar_estimated"):
        return league
    last = _last_day(source, eastern_today(source.now()), wait=0)
    if last is None:
        day = league.get("calendar_last_day", "")
        when = f" ({_day(day)})" if day else ""
        st.info("**Estimated calendar.** The NBA calendar has not loaded yet, so this season assumes the regular season "
                f"ends on its usual last day{when}. Week dates and the number of weeks are estimates, and will be "
                "corrected automatically once the calendar loads.", icon=":material/event_upcoming:")
        return league
    note = ps.correct_calendar(league, last)
    if store.save_if_revision("league", league["id"], {**league, "revision": league["revision"] + 1}, league["revision"]):
        league = ps.current(store) or league
    if note:
        st.success(note)
    return league


def _day(iso: str) -> str:
    from datetime import date

    d = date.fromisoformat(iso)
    return f"{d:%A}, {d:%B} {d.day}, {d.year}"


class PracticeScreen(Screen):
    """The league screens for a practice season, which may be played ahead of the NBA calendar. Weeks the NBA has
    finished are scored from real games; weeks it has not played yet are simulated, and labelled as simulated."""

    LAG = timedelta(days=2)  # real game lines for a week are complete about a day and a half after it ends

    def __init__(self, st: Any, source: DataHub, store: Any, visitor: backend.Visitor, totals: list[dict],
                 league: dict) -> None:
        super().__init__(st, source, store, visitor, totals)
        self.real_today = self.today
        clock = league.get("clock")
        if clock and date.fromisoformat(clock) > self.today:
            self.today = date.fromisoformat(clock)
        self._ahead = (self.today - self.real_today).days * 86400

    def now(self) -> float:
        return time.time() + self._ahead

    def _simulate(self, end: date) -> bool:
        return self._ahead > 0 and end + self.LAG > self.real_today

    def _fake(self, league: dict, start: date, end: date) -> list[dict]:
        schedule = self.source.schedule(season_for(start))
        return simulate.week_lines(self.pool(league), schedule.data if schedule.ok else None, start, end)

    def tick(self, league: dict, players: dict[str, dict], now: float) -> bool:
        played: set[int] = set()

        def lines(start: date, end: date) -> list[dict] | None:
            if not self._simulate(end):
                return self.lines(start, end)
            played.add((start - date.fromisoformat(league["start"])).days // 7 + 1)
            return self._fake(league, start, end)

        changed = season.tick(league, self.today, players, lines, now)
        if played:
            league["simulated_weeks"] = sorted(set(league.get("simulated_weeks", [])) | played)
        return changed

    def week_so_far(self, league: dict, start: date, end: date) -> list[dict] | None:
        if not self._simulate(end):
            return super().week_so_far(league, start, end)
        return self._fake(league, start, min(end, self.today - timedelta(days=1)))

    def simulated(self, league: dict, week: int) -> bool:
        return week in league.get("simulated_weeks", []) or self._simulate(season.bounds(league, week)[1])


def _play_ahead(st: Any, store: ps.SessionStore, league: dict, s: PracticeScreen) -> None:
    """Move the season's own clock forward: finish this week and start the next, or play to the end."""
    if league["status"] not in (lg.ACTIVE, lg.PLAYOFFS):
        return
    week = season.current_week(league, s.today)
    total = len(league["schedule"]) + season._rounds(Settings.from_state(league["settings"]))
    from fantasy import look

    with st.container(border=True):
        look.section(st, "league", "⏩", "Play ahead of the NBA calendar",
                     "Finish a week, or play the whole season to a champion. Unplayed weeks are simulated.")
        st.caption("Weeks the NBA has already played are scored from real games. To play the rest of your season "
                   "now, play ahead: weeks the NBA has not played yet are **simulated** from each player's per-game "
                   "averages, with game-to-game variation and missed games, and are labelled as simulated. Set your "
                   "lineup in My team before each week.")
        a, b = st.columns(2)
        label = "Start week 1" if week == 0 else f"Finish week {week} and start week {week + 1}"
        if a.button(label, key="season_next_week", type="primary"):
            _move(st, store, league, date.fromisoformat(league["start"]) + timedelta(weeks=week))
        if b.button("Play the rest of the season", key="season_play_out",
                    help="Every remaining week, regular season and playoffs, with your current lineup."):
            _move(st, store, league, date.fromisoformat(league["start"]) + timedelta(weeks=total + 1))
        done = league.get("simulated_weeks") or []
        if done:
            st.caption(f"Simulated so far: week{'s' if len(done) > 1 else ''} {_spans(done)}.")


def _ord(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _season_tiles(st: Any, league: dict, s: "PracticeScreen") -> None:
    """Where the season stands, keeping real and simulated weeks apart."""
    from fantasy import look

    if not league.get("start"):
        return
    simulated = len(league.get("simulated_weeks") or [])
    scored = league.get("scored", 0)
    regular = len(league["schedule"])
    look.tiles(st, [("Season date", _day(s.today.isoformat()), "played ahead" if s.today > s.real_today else "today"),
                    ("Weeks from real games", str(max(0, scored - simulated)), "NBA statistics"),
                    ("Weeks simulated", str(simulated), "not real NBA results"),
                    ("Regular season", f"{min(scored, regular)} of {regular} weeks", "then the playoffs")], "league")


def _move(st: Any, store: ps.SessionStore, league: dict, day: date) -> None:
    now = store.load("league", league["id"]) or league
    clock = max(day, date.fromisoformat(now.get("clock") or day.isoformat()))
    store.save_if_revision("league", now["id"], {**now, "clock": clock.isoformat(), "revision": now["revision"] + 1},
                           now["revision"])
    st.rerun()


def _spans(weeks: list[int]) -> str:
    """[1, 2, 3, 5] -> '1-3 and 5'."""
    runs: list[list[int]] = []
    for w in sorted(weeks):
        if runs and w == runs[-1][-1] + 1:
            runs[-1].append(w)
        else:
            runs.append([w])
    parts = [f"{r[0]}–{r[-1]}" if len(r) > 1 else str(r[0]) for r in runs]
    return ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1]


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
    from fantasy.league_ui import _bring_up_to_date, _league, _show_note

    from fantasy import look
    look.section(st, "league", "🏟️", "Practice season",
                 "Your mock-draft team against the computer teams, through a full season and playoffs.")
    _show_note(st)
    st.caption("Your mock-draft team against the computer teams. Computer teams set their best lineup every week, "
               "pick up free agents, offer you trades now and then, and accept a trade only when it clearly helps them.")
    league = _calendar(st, store, league, source)
    s = PracticeScreen(st, source, store, YOU, totals, league)
    if league["status"] in (lg.ACTIVE, lg.PLAYOFFS):
        league = _bring_up_to_date(s, league)  # before the controls, so they show the season as it now stands
    if s.today > s.real_today:
        st.caption(f"Season date: {_day(s.today.isoformat())} (played ahead of the NBA calendar).")
    if league["status"] == lg.COMPLETE and league.get("champion"):
        from hoops_core.activity import milestone

        mine = league["members"][YOU.id]["team"]
        place = next(r["rank"] for r in lg.standings(league) if r["team"] == mine)
        won = league["champion"] == mine
        milestone(st, "fantasy", "practice_completed",
                  "Won a practice season" if won else f"Finished a practice season ({_ord(place)})",
                  once=league["id"], metrics={"champion": won, "place": place,
                                              "simulated": bool(league.get("simulated_weeks"))}, resume="practice")
    _season_tiles(st, league, s)
    _play_ahead(st, store, league, s)
    _league(s, league)
    with st.expander("End this practice season"):
        sure = st.checkbox("Yes, delete this practice season", key="season_end_sure")
        if st.button("End the season", key="season_end", disabled=not sure):
            ps.end(st.session_state)
            st.session_state.pop(VIEW, None)
            st.rerun()
    return True
