"""Private leagues: create, join, draft together, and play the season."""

from __future__ import annotations

import time
from datetime import date
from typing import Any

from streamlit.errors import StreamlitAPIException

from fantasy import ami, auction_ui, backend, league_admin, look, player_cards, rooms, season, weekly
from fantasy import auction as au
from fantasy import draft as dr
from fantasy import league as lg
from fantasy.lineup import assign
from fantasy.rules import CATEGORIES, DEFAULT_WEIGHTS, POINTS, ROSTER_PRESETS, Settings
from fantasy.scoring import category_value
from fantasy.store import Conflict, Store, create, leagues_for, update
from fantasy.strategy import STRATEGIES, choices
from fantasy.trades import evaluate
from fantasy.valuation import build_pool
from fantasy.widgets import choose_anyone, edit_queue
from hoops_core.activity import milestone
from hoops_core.provider import DataHub
from hoops_core.season import eastern_today, season_for

CURRENT = "fantasy_league_id"
NOTE = "fantasy_note"
SCORING = {CATEGORIES: "Nine categories", POINTS: "Points"}
WAIVERS = {"priority": "Waiver priority", "faab": "Bidding budget (FAAB)"}
SHORT = {"PTS": "PTS", "REB": "REB", "AST": "AST", "STL": "STL", "BLK": "BLK", "FG3M": "3PM", "TOV": "TO",
         "FG_PCT": "FG%", "FT_PCT": "FT%"}
_SAFE = (lg.LeagueError, dr.DraftError, Conflict)


class Screen:
    """What every league screen needs, loaded once per run."""

    def __init__(self, st: Any, source: DataHub, store: Store, visitor: backend.Visitor, totals: list[dict]) -> None:
        self.st, self.source, self.store, self.visitor, self.totals = st, source, store, visitor, totals
        self.today = eastern_today(source.now())
        self._pools: dict[str, list[dict]] = {}

    def pool(self, league: dict) -> list[dict]:
        if league["id"] not in self._pools:
            self._pools[league["id"]] = build_pool(self.totals, Settings.from_state(league["settings"]),
                                                   teams=len(league["teams"]), min_games=1)
        return self._pools[league["id"]]

    def players(self, league: dict) -> dict[str, dict]:
        return {p["id"]: p for p in self.pool(league)}

    def do(self, league_id: str, change: Any, done: str = "") -> bool:
        """Run one league change and show the outcome after the page redraws."""
        try:
            update(self.store, "league", league_id, change)
        except _SAFE as exc:
            self.st.session_state[NOTE] = ("error", str(exc))
            return False
        if done:
            self.st.session_state[NOTE] = ("success", done)
        return True

    def next_week(self, league: dict) -> tuple[int, date, date, dict]:
        """The week the next lineup is for, its dates, and games per NBA team in it (empty if no schedule)."""
        week = season.current_week(league, self.today) + 1
        start, end = season.bounds(league, week)
        schedule = self.source.schedule(season_for(start))
        return week, start, end, weekly.games_by_team(schedule.data, start, end) if schedule.ok else {}

    def now(self) -> float:
        """The clock league changes use. A practice season played ahead of the NBA calendar runs its own."""
        return time.time()

    def tick(self, league: dict, players: dict[str, dict], now: float) -> bool:
        return season.tick(league, self.today, players, self.lines, now)

    def week_so_far(self, league: dict, start: date, end: date) -> list[dict] | None:
        """Game lines for a week in progress (provisional), or None if they cannot be read."""
        item = self.source.player_games(season_for(start), start, end)
        return item.data if item.ok else None

    def simulated(self, league: dict, week: int) -> bool:
        return False

    def lines(self, start: date, end: date) -> list[dict] | None:
        """Every player's games between two days, or None if they are not complete yet."""
        item = self.source.player_games(season_for(start), start, end)
        if not item.ok:
            return None
        if not item.recorded:
            complete = time.mktime(end.timetuple()) + 36 * 3600  # late games and corrections are in by then
            if (item.fetched_at or 0) < complete:
                return None
        return item.data


def plain(text: str) -> str:
    """Show what people typed as text, never as formatting or links."""
    return "".join("\\" + ch if ch in "\\`*_{}[]()#+-.!|<>$~:" else ch for ch in str(text))


def _name(players: dict, pid: str) -> str:
    p = players.get(pid)
    return f"{p['name']} ({'/'.join(p['positions']) or '?'}, {p['team']})" if p else "Unknown player"


def _show_note(st: Any) -> None:
    kind, text = st.session_state.pop(NOTE, (None, None))
    if kind:
        getattr(st, kind)(text)


def render_leagues(st: Any, source: DataHub, totals: list[dict]) -> None:
    try:
        store = backend.store()
        visitor = backend.visitor(st)
    except backend.Closed as exc:
        st.info(str(exc))
        return
    s = Screen(st, source, store, visitor, totals)
    look.section(st, "league", "🏆", "Private leagues",
                 "Draft live with friends, then play a season of weekly matchups, waivers, trades and playoffs.")
    _show_note(st)
    league_admin.register(s)
    league_admin.inbox(s)
    try:
        mine = leagues_for(store, visitor.id)
    except Exception:  # database unreachable: say so rather than break the page
        st.error("We could not reach your leagues. Please try again in a minute.")
        return
    ids = {g["id"]: g for g in mine}
    if ids:
        if st.session_state.get(CURRENT) not in ids:
            st.session_state[CURRENT] = next(iter(ids))
        chosen = st.selectbox("League", list(ids), key=CURRENT, format_func=lambda i: ids[i]["name"])
        _league(s, ids[chosen])
        st.divider()
    with st.expander("➕ Create or join a league", expanded=not ids):
        league_admin.account_caption(s)
        _create(s)
        _join(s)


def _create(s: Screen) -> None:
    with s.st.form("league_create"):
        s.st.markdown("**Create a league**")
        s.st.caption("1 · The league")
        x, y = s.st.columns(2)
        name = x.text_input("League name", max_chars=40)
        team = y.text_input("Your team name", max_chars=40, key="create_team")
        s.st.caption("2 · Teams, scoring and roster")
        a, b, c = s.st.columns(3)
        size = a.selectbox("Teams", (2, 4, 6, 8, 10, 12), index=3)
        mode = b.selectbox("Scoring", list(SCORING), format_func=SCORING.get)
        clock = c.selectbox("Seconds per pick", (30, 60, 90, 120), index=1)
        roster = s.st.selectbox("Roster", list(ROSTER_PRESETS), index=0)
        s.st.caption("3 · Trades, waivers and the draft")
        review = s.st.checkbox("The commissioner reviews trades before they go through", value=False,
                               help=f"Agreed trades wait up to {lg.REVIEW_HOURS} hours for approval or a veto.")
        w, x = s.st.columns(2)
        waivers = w.selectbox("Waivers", ("priority", "faab"), format_func=WAIVERS.get,
                              help="FAAB: each team gets a virtual season budget and bids blind on players on waivers. "
                                   "No real money is involved.")
        budget = x.selectbox("FAAB budget", (100, 200, 500), index=0)
        kind = s.st.selectbox("Draft", ("snake", "auction"), format_func={"snake": "Snake",
                              "auction": "Auction: bid from a virtual $200 draft budget"}.get)
        with s.st.expander("Point values (points scoring only)"):
            s.st.caption("Fantasy points for each statistic. Turnovers usually count against you. Set 0 to ignore one.")
            cols, weights = s.st.columns(4), {}
            for i, stat in enumerate(league_admin._WEIGHT_STATS):
                weights[stat] = cols[i % 4].number_input(stat, -5.0, 10.0, float(DEFAULT_WEIGHTS.get(stat, 0.0)), 0.5,
                                                         key=f"create_w_{stat}")
        sent = s.st.form_submit_button("Create league")
    if not sent:
        return
    try:
        if mode == POINTS and not any(float(v) for v in weights.values()):
            raise lg.LeagueError("Give at least one statistic a point value.")
        settings = Settings(scoring=mode, pick_seconds=clock, playoff_teams=2 if size < 6 else 4, slots=ROSTER_PRESETS[roster],
                            trade_review="commissioner" if review else "none", waivers=waivers, faab_budget=budget,
                            draft_type=kind, **({"weights": {k: float(v) for k, v in weights.items() if float(v)}}
                                                if mode == POINTS else {}))
        doc = lg.create(name, s.visitor.id, s.visitor.name, team, settings, size, time.time())
        create(s.store, "league", doc["id"], doc)
    except _SAFE as exc:
        s.st.error(str(exc))
        return
    s.st.session_state.pop(CURRENT, None)
    s.st.session_state[NOTE] = ("success", f"{doc['name']} is ready. Invite managers with code {doc['code']}.")
    milestone(s.st, "fantasy", "league_created", f"Created a {size}-team fantasy league", once=doc["id"],
              metrics={"size": int(size), "scoring": mode, "draft_type": kind, "role": "commissioner"}, resume="leagues")
    s.st.rerun()


def _join(s: Screen) -> None:
    with s.st.form("league_join"):
        s.st.markdown("**Join a league**")
        code = s.st.text_input("Invitation code", max_chars=12)
        team = s.st.text_input("Your team name", max_chars=40, key="join_team")
        sent = s.st.form_submit_button("Join league")
    if not sent:
        return
    code = code.strip().upper()
    found = s.store.by_code(code) if code else None
    if not found:
        s.st.error("That invitation code is not valid.")
        return
    if s.do(found["id"], lambda d: lg.join(d, s.visitor.id, s.visitor.name, team, code, time.time()),
            f"You are in {found['name']}."):
        milestone(s.st, "fantasy", "league_joined", "Joined a fantasy league", once=found["id"],
                  metrics={"role": "manager"}, resume="leagues")
        s.st.session_state.pop(CURRENT, None)
    s.st.rerun()


def _league(s: Screen, g: dict) -> None:
    from fantasy.practice_mode import LABEL, is_practice

    if is_practice(p.get("player_id", "") for p in s.totals[:1]) or is_practice(x for r in g["rosters"].values() for x in r):
        s.st.info(f"Practice league. {LABEL}")
    if g["status"] == lg.FORMING:
        _lobby(s, g)
    elif g["status"] == lg.DRAFTING:
        _draft_room(s, g)
    else:
        _season(s, _bring_up_to_date(s, g))


# --- before the season --------------------------------------------------------------------------------------

def _lobby(s: Screen, g: dict) -> None:
    st, boss = s.st, g["commissioner"] == s.visitor.id
    missing = g["size"] - len(g["teams"])
    look.answer_card(st, f"{g['name']} · before the draft",
                     "Everyone is in: the commissioner can open the draft room." if not missing else
                     f"Waiting for {missing} more team{'s' if missing != 1 else ''}.",
                     f"{SCORING[g['settings']['scoring']]}, {g['settings']['pick_seconds']} seconds a pick, "
                     f"top {g['settings']['playoff_teams']} make the playoffs.", "good" if not missing else "info")
    look.tiles(st, [("Teams", f"{len(g['teams'])} of {g['size']} teams", "joined so far"),
                    ("Scoring", SCORING[g["settings"]["scoring"]], ""),
                    ("Draft", "Auction" if g["settings"].get("draft_type") == "auction" else "Snake",
                     f"{g['settings']['pick_seconds']} s a pick"),
                    ("Playoffs", f"Top {g['settings']['playoff_teams']}", "")], "league")
    st.dataframe([{"Team": g["teams"][m["team"]]["name"], "Manager": m["name"],
                   "": "Commissioner" if u == g["commissioner"] else ""} for u, m in g["members"].items()],
                 hide_index=True, width="stretch")
    with st.expander("League settings"):
        league_admin.settings_panel(s, g)
    if not boss:
        st.caption("The commissioner opens the draft room when everyone is in.")
        a, b = st.columns(2)
        if a.button("Check for updates", key="league_refresh"):
            st.rerun()
        if b.button("Leave league", key="league_leave"):
            s.do(g["id"], lambda d: lg.remove_member(d, s.visitor.id, s.visitor.id, time.time()), "You left the league.")
            st.rerun()
        return
    st.markdown(f"Invitation code: **{g['code']}**")
    league_admin.invite_box(s, g)
    league_admin.commissioner_tools(s, g)
    a, b, c = st.columns(3)
    if a.button("Open the draft room", type="primary", key="league_open_room"):
        try:
            rooms.open_room(s.store, g["id"], s.visitor.id, s.pool(g))
        except _SAFE as exc:
            st.session_state[NOTE] = ("error", str(exc))
        st.rerun()
    if b.button("Check for new teams", key="league_refresh"):
        st.rerun()
    if c.button("New invitation code", key="league_new_code"):
        s.do(g["id"], lambda d: lg.new_code(d, s.visitor.id), "The old code no longer works.")
        st.rerun()


def _room_action(s: Screen, league_id: str, change: Any) -> None:
    try:
        rooms.act(s.store, league_id, change)
    except _SAFE as exc:
        s.st.session_state[NOTE] = ("error", str(exc))


def _maybe_finish(s: Screen, g: dict) -> None:
    schedule = s.source.schedule(season_for(s.today))
    days = [x["date"] for x in schedule.data or [] if x["type"] == "regular"]
    if not days:
        s.st.session_state[NOTE] = (
            "error", "The draft is complete, but the season calendar is not available yet. This page will try again.")
        return
    try:
        if rooms.finish(s.store, g["id"], s.today, max(days), time.time()):
            s.st.session_state[NOTE] = ("success", "The draft is complete. Good luck this season!")
    except _SAFE as exc:
        s.st.session_state[NOTE] = ("error", str(exc))


def _again(st: Any) -> None:
    """Redraw just the draft room when only it is running; otherwise the page."""
    try:
        st.rerun(scope="fragment")
    except StreamlitAPIException:
        st.rerun()


def _draft_room(s: Screen, g: dict) -> None:
    """Every second a small watcher redraws the clock and checks the room. The rest of the room (coach, menus,
    queue, chat) is drawn again only when something changes: a pick, a pause, a message, someone arriving or
    leaving. So between picks no control is being redrawn under a finger, and a tap is never lost."""
    st, team, seen = s.st, g["members"][s.visitor.id]["team"], f"room_mark_{g['id']}"
    look.section(st, "draft", "📡", f"{g['name']} draft", "Live draft room: every manager sees each pick as it happens.")

    @st.fragment(run_every=1)
    def watch() -> None:
        now = time.time()
        draft = rooms.poll(s.store, g["id"], now, viewer_team=team)
        rooms.check_in(s.store, g["id"], team, now)
        mark = room_mark(draft, s.store.load("league", g["id"]) or g, rooms.present(s.store, g["id"], now))
        if st.session_state.get(seen) != mark:
            st.session_state[seen] = mark
            if _alone():
                st.rerun()  # something changed while only the watcher was running: draw the whole room once
        if draft:
            _room_clock(s, draft, team, now)

    watch()
    milestone(st, "fantasy", "live_draft_joined", "Joined a live draft room", once=g["id"],
              metrics={"size": len(g["teams"])}, resume="leagues")
    _room(s, g)


def _alone() -> bool:
    """True when this run redraws only a fragment (the watcher), not the whole page."""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        ctx = get_script_run_ctx()
        if ctx is None or not hasattr(ctx, "fragment_ids_this_run"):
            return True  # cannot tell: redraw (an extra redraw is harmless; a missed pick is not)
        return bool(ctx.fragment_ids_this_run)
    except Exception:
        return True


def room_mark(draft: dict | None, league: dict, here: set[str]) -> tuple:
    """What the room's controls depend on. When it changes, the room is drawn again."""
    if not draft:
        return ("none", league.get("status"))
    return (draft["status"], draft.get("revision"), len(draft["picks"]), league.get("status"),
            len(league.get("messages", [])), tuple(sorted(here)))


def _room_clock(s: Screen, draft: dict, team: str, now: float) -> None:
    """The parts of the room that change every second: the countdown, the pick clock, the auction lot."""
    st = s.st
    if draft["status"] == dr.WAITING:
        left = dr.countdown_left(draft, now)
        if left is not None:
            look.clock(st, "The draft starts in", f"{int(left + 0.99)}s", "Every manager's screen counts down together.")
    elif au.is_auction(draft):
        if draft["status"] != dr.COMPLETE:
            auction_ui.status(st, draft, team, now)
    elif draft["status"] == dr.PAUSED:
        look.clock(st, "Draft paused", f"{int(draft['left'])}s", "Seconds left on the clock when the draft resumes.")
    elif draft["status"] == dr.LIVE:
        on, number = dr.on_clock(draft), len(draft["picks"]) + 1
        who = "you are on the clock" if on["id"] == team else f"{on['name']} on the clock"
        left = dr.seconds_left(draft, now)
        look.clock(st, f"Round {(number - 1) // len(draft['teams']) + 1}, pick {number}: {who}",
                   f"{int(left)}s" if left is not None else "starting", status_strip(draft, team),
                   urgent=on["id"] == team and left is not None and left <= 10)
        if left is None:
            st.caption(f"The clock starts when {plain(on['name'])} opens the draft, or in two minutes at most.")


def _room(s: Screen, g: dict) -> None:
    st, boss, team = s.st, g["commissioner"] == s.visitor.id, g["members"][s.visitor.id]["team"]
    now = time.time()
    draft = rooms.load(s.store, g["id"])  # the watcher above has already brought it up to date
    if not draft:
        st.error("The draft room could not be opened. The commissioner can close it and try again.")
        if boss and st.button("Close the draft room", key="room_close_broken"):
            s.do(g["id"], lambda d: lg.cancel_drafting(d, s.visitor.id))
            st.rerun()
        return
    if draft["status"] == dr.COMPLETE:
        milestone(st, "fantasy", "live_draft_completed", "Finished a live league draft", once=g["id"],
                  metrics={"picks": len(draft["picks"])}, resume="leagues")
        _maybe_finish(s, g)
        league = s.store.load("league", g["id"])
        if league and league["status"] != lg.DRAFTING:
            st.rerun()  # the whole page moves on to the season
        _show_note(st)
        _boards(s, draft, team)
        return
    _show_note(st)
    if draft["status"] == dr.WAITING:
        league = s.store.load("league", g["id"])
        if league and league["status"] != lg.DRAFTING:
            st.rerun()  # the commissioner closed the room
        _who_is_here(s, g, draft, now)
        left = dr.countdown_left(draft, now)
        if not boss:
            if left is None:
                st.caption("Waiting for the commissioner to start.")
            return
        a, b, c, d = st.columns(4, vertical_alignment="bottom")
        if left is None:
            wait = a.selectbox("Countdown", dr.COUNTDOWNS, index=1, format_func=lambda n: f"{n} seconds",
                               key="room_countdown")
            if b.button("Start the countdown", key="room_countdown_start"):
                _room_action(s, g["id"], lambda x: dr.count_down(x, time.time(), wait))
                _again(st)
        elif a.button("Stop the countdown", key="room_stop_countdown"):
            _room_action(s, g["id"], dr.stop_countdown)
            _again(st)
        if c.button("Start the draft", type="primary", key="room_start"):
            _room_action(s, g["id"], lambda x: dr.start(x, time.time(), armed=False))
            _again(st)
        if d.button("Close the draft room", key="room_close"):
            s.do(g["id"], lambda d: lg.cancel_drafting(d, s.visitor.id), "The draft room is closed.")
            st.rerun()
        return
    if au.is_auction(draft):
        _auction_room(s, g, draft, team, boss, now)
        return
    if draft["status"] == dr.PAUSED:
        _who_is_here(s, g, draft, now)
        if not boss:
            st.caption("The commissioner resumes the draft when every manager is back.")
    if boss:
        a, b, _ = st.columns([1, 1, 3])
        if draft["status"] == dr.LIVE and a.button("Pause", key="room_pause"):
            _room_action(s, g["id"], lambda d: dr.pause(d, time.time()))
            _again(st)
        if draft["status"] == dr.PAUSED:
            _resume(s, g, draft, now, a)
        if draft["picks"] and b.button("Take back last pick", key="room_undo"):
            _room_action(s, g["id"], lambda d: dr.undo(d, time.time()))
            _again(st)
        _stand_in(s, g, draft, now)
    _my_draft(s, g, draft, team)
    _boards(s, draft, team)
    _room_chat(s, g)


def _auction_room(s: Screen, g: dict, draft: dict, team: str, boss: bool, now: float) -> None:
    st = s.st  # the lot and its clock are drawn by the watcher in _draft_room
    if draft["deadline"] is None and draft["status"] == dr.LIVE and not draft["lot"]:
        up = au.nominator(draft)
        st.caption(f"The clock starts when {plain(up['name'])} opens the draft, or in two minutes at most.")
    if boss:
        a, _ = st.columns([1, 4])
        if draft["status"] == dr.LIVE and a.button("Pause", key="room_pause"):
            _room_action(s, g["id"], lambda d: dr.pause(d, time.time()))
            _again(st)
        if draft["status"] == dr.PAUSED:
            _resume(s, g, draft, now, a)
        _stand_in(s, g, draft, now)
    auction_ui.controls(st, draft, team, lambda change: rooms.act(s.store, g["id"], change), f"room_auction_{g['id']}")
    auction_ui.boards(st, draft, team)
    _room_chat(s, g)


def away_teams(draft: dict, here: set[str]) -> list[dict]:
    """Teams whose manager drafts in person but does not have the room open."""
    return [t for t in draft["teams"] if not t["auto"] and t["id"] not in here]


def _resume(s: Screen, g: dict, draft: dict, now: float, where: Any) -> None:
    """Baseball's resume rule: a paused draft goes on only when every manager is back, so nobody misses a pick.
    The commissioner can let the app draft for a team that is not coming back."""
    away = away_teams(draft, rooms.present(s.store, g["id"], now))
    if where.button("Resume", type="primary", key="room_resume", disabled=bool(away)):
        _room_action(s, g["id"], lambda d: dr.resume(d, time.time()))
        _again(s.st)
    if away:
        s.st.caption(f"Resume opens when everyone is back. Waiting for {', '.join(plain(t['name']) for t in away)}. "
                     "If a manager cannot come back, let the app draft for that team below.")


def _stand_in(s: Screen, g: dict, draft: dict, now: float) -> None:
    """Commissioner: let the app draft for a manager whose screen is not open (Baseball's proxy for absent teams).
    The manager can switch it off again from their own screen."""
    here = rooms.present(s.store, g["id"], now)
    away = away_teams(draft, here)
    if not away:
        return
    names = {t["id"]: t["name"] for t in away}
    a, b = s.st.columns([3, 1], vertical_alignment="bottom")
    who = a.selectbox("Away from the room", list(names), format_func=names.get, key="room_standin_pick")
    if b.button("Draft for them", key="room_standin"):
        _room_action(s, g["id"], lambda d: dr.set_auto(d, who, True))
        _again(s.st)


def _who_is_here(s: Screen, g: dict, draft: dict, now: float) -> None:
    """Who has the room open, so the commissioner can see everyone is ready before starting."""
    here = rooms.present(s.store, g["id"], now)
    marks = [f"{'🟢' if t['id'] in here else '⚪'} {plain(t['name'])}" for t in draft["teams"]]
    s.st.markdown("In the room: " + " · ".join(marks))
    missing = [t for t in draft["teams"] if t["id"] not in here and not t["auto"]]
    if missing:
        s.st.caption(f"{len(missing)} of {len(draft['teams'])} managers have not opened the room. Anyone away when "
                     "their pick comes is picked for automatically when the clock runs out.")


def status_strip(draft: dict, team: str) -> str:
    """Baseball's status strip under the clock: who is up next, and when you pick next."""
    number = len(draft["picks"]) + 1
    parts = []
    if number + 1 <= dr.total_picks(draft):
        nxt = dr.team_at(draft, number + 1)
        parts.append("Up next: you" if nxt["id"] == team else f"Up next: {nxt['name']}")
    mine = number if dr.on_clock(draft)["id"] == team else dr.next_turn(draft, team)
    if mine and dr.on_clock(draft)["id"] != team:
        parts.append(f"your next pick: No. {mine} ({mine - number} away)")
    return " · ".join(parts)


def _my_draft(s: Screen, g: dict, draft: dict, team: str) -> None:
    st, settings, number = s.st, Settings.from_state(draft["settings"]), len(draft["picks"]) + 1
    my_turn = draft["status"] == dr.LIVE and dr.on_clock(draft)["id"] == team

    def take(pid: str) -> None:
        _room_action(s, g["id"], lambda d: dr.pick(d, team, pid, number, time.time()))

    a, b = st.columns(2, vertical_alignment="bottom")
    from fantasy import strategy_ui
    from fantasy.strategy import name_of, resolve

    plans, at, mine, apply = strategy_ui.draft_choice(st, draft, team, settings)
    plan = a.selectbox("Your strategy (private)", plans, index=at, key="room_strategy",
                       format_func=lambda k: name_of(k, mine))
    if plan != plans[at]:
        _room_action(s, g["id"], lambda d: apply(d, plan))
        _again(st)
    away = next(t["auto"] for t in draft["teams"] if t["id"] == team)
    if b.toggle("Draft for me", value=away, key=f"room_auto_{away}") != away:
        _room_action(s, g["id"], lambda d: dr.set_auto(d, team, not away))
        _again(st)
    st.caption(resolve(plan, mine)["about"])
    from fantasy.ui import fit_stars

    look.section(st, "draft", "🧠", "Draft coach", "The best fits for your roster and plan right now, and why.")
    advice = dr.recommend(draft, team)
    for i, r in enumerate(advice):
        p = r["player"]
        x, y = st.columns([5, 1])
        x.markdown(player_cards.STYLE + player_cards.card_html(
            p, rank=p.get("rank"), reasons=r["reasons"], fit=fit_stars(r["score"], advice), top=i == 0),
            unsafe_allow_html=True)
        y.button("Draft", key=f"room_pick_{number}_{p['id']}", on_click=take, args=(p["id"],), disabled=not my_turn)
    free = dr.addable(draft, team)
    if not free:
        return
    choose_anyone(st, free, "room", take, disabled=not my_turn)
    queue = edit_queue(st, free, draft["queues"][team], "room")
    if queue != [q for q in draft["queues"][team] if q in {p["id"] for p in free}]:
        _room_action(s, g["id"], lambda d: dr.set_queue(d, team, queue))
        _again(st)
    from fantasy.widgets import auto_choices

    mode, pref = auto_choices(st, draft, team, "room")
    if mode != draft.get("queue_modes", {}).get(team, "fixed") or pref != draft.get("auto_prefs", {}).get(team, "coach"):
        _room_action(s, g["id"], lambda d: (dr.set_queue_mode(d, team, mode), dr.set_auto_pref(d, team, pref)))
        _again(st)


def _boards(s: Screen, draft: dict, team: str) -> None:
    players = {p["id"]: p for p in draft["pool"]}
    teams = {t["id"]: t["name"] for t in draft["teams"]}
    a, b = s.st.columns(2)
    a.markdown("**Your roster**")
    a.dataframe([{"Player": p["name"], "Pos": "/".join(p["positions"]), "Value": round(p["value"], 1)}
                 for p in dr.roster(draft, team)], hide_index=True, width="stretch")
    b.markdown("**Latest picks**")
    b.dataframe([{"Pick": p["number"], "Team": teams[p["team_id"]], "Player": players[p["player_id"]]["name"],
                  "How": {"manual": "", "queue": "From queue", "auto": "Automatic"}[p["source"]]}
                 for p in reversed(draft["picks"][-24:])], hide_index=True, width="stretch")
    if draft["picks"] and s.st.toggle("Show the draft board", key="room_board_open"):
        from fantasy.draft_review import board

        s.st.dataframe(board(draft["teams"], draft["picks"], {k: v["name"] for k, v in players.items()}),
                       hide_index=True, width="stretch")


# --- during the season --------------------------------------------------------------------------------------

def _bring_up_to_date(s: Screen, g: dict) -> dict:
    """Waivers, lineup locks and finished weeks, done by whoever visits first."""
    now = s.now()
    if not season.due(g, s.today, now):
        return g
    players = s.players(g)

    class Same(Exception):
        pass

    def change(d: dict) -> None:
        if not s.tick(d, players, now):
            raise Same

    try:
        doc, _ = update(s.store, "league", g["id"], change)
        return lg.view_for(doc, s.visitor.id)
    except (Same, Conflict):
        return g


def _season(s: Screen, g: dict) -> None:
    st = s.st
    if g["champion"]:
        st.success(f"{plain(g['teams'][g['champion']]['name'])} won {plain(g['name'])}.")
    if not s.source.offers("player_games"):
        st.warning("The current data source has no player game statistics, so weeks cannot be scored yet.")
    _summary(s, g)
    _trade_alerts(s, g)
    tabs = st.tabs(["Matchup", "My team", "Free agents", "Trades", "Standings", "Talk", "News", "League"])
    for tab, draw in zip(tabs, (_matchup, _my_team, _free_agents, _trades, _table, _talk, _news,
                                league_admin.settings_panel)):
        with tab:
            draw(s, g)


def _trade_alerts(s: Screen, g: dict) -> None:
    """Offers waiting for your answer, at the top of the league (Baseball's trade alerts). A new one also pops up
    once, and the commissioner hears about trades waiting for review."""
    st, team = s.st, g["members"][s.visitor.id]["team"]
    waiting = [t for t in g["trades"] if t["status"] == "open" and t["to"] == team and s.now() <= lg.expires_at(t)]
    review = [t for t in g["trades"] if t["status"] == "review" and g["commissioner"] == s.visitor.id]
    seen = set(st.session_state.get(f"tr_seen_{g['id']}", []))
    for t in waiting:
        if t["id"] not in seen:
            st.toast(f"New trade offer from {plain(g['teams'][t['from']]['name'])}.", icon="🔔")
    st.session_state[f"tr_seen_{g['id']}"] = sorted(seen | {t["id"] for t in waiting})
    if waiting:
        soonest = min(lg.expires_at(t) for t in waiting) - s.now()
        look.answer_card(st, "🔔 Trade offers",
                         f"You have {len(waiting)} trade offer{'s' if len(waiting) != 1 else ''} waiting for your answer.",
                         f"Open Trades to accept, decline or counter. The first one closes in {_left(soonest)}.", "warn")
    if review:
        look.answer_card(st, "🛡️ Commissioner", f"{len(review)} agreed trade{'s' if len(review) != 1 else ''} "
                         "waiting for your review.", "Open Trades to approve or veto.", "warn")


def _matchup(s: Screen, g: dict) -> None:
    st, week = s.st, season.current_week(g, s.today)
    team = g["members"][s.visitor.id]["team"]
    if week == 0:
        first = date.fromisoformat(g["start"])
        st.markdown(f"Week 1 starts Monday, {first:%B} {first.day}.")
        week = 1
    pair = next((p for p in season.pairs(g, week) if team in p), None)
    if not pair:
        st.markdown("You do not have a matchup this week.")
        return
    a, b = team, pair[1] if pair[0] == team else pair[0]
    if str(week) not in g["locked"]:
        st.markdown(f"**Week {week}: {plain(g['teams'][a]['name'])} against {plain(g['teams'][b]['name'])}**")
        st.caption("The matchup starts when lineups lock on Monday.")
        return
    start, end = season.bounds(g, week)
    rows = s.week_so_far(g, start, end)
    if rows is None:
        st.caption("This week's player statistics are not available yet.")
        return
    m = season.score_pair(g, week, a, b, rows)
    lead = "left" if m["a_score"] > m["b_score"] else "right" if m["b_score"] > m["a_score"] else None
    look.scoreboard(st, g["teams"][a]["name"], f"{m['a_score']:g}", g["teams"][b]["name"], f"{m['b_score']:g}",
                    f"Week {week}" + (" · categories" if m["categories"] else " · points"), lead)
    if m["categories"]:
        def shown(totals: dict, c: str) -> str:
            v = category_value(totals, c)
            return "–" if v is None else f"{v:.3f}".lstrip("0") if c.endswith("PCT") else f"{v:g}"

        def share(c: str) -> tuple[float, float]:
            x, y = category_value(m["a_totals"], c) or 0.0, category_value(m["b_totals"], c) or 0.0
            top = max(abs(x), abs(y)) or 1.0
            return abs(x) / top, abs(y) / top

        look.versus(st, [(SHORT.get(c, c), shown(m["a_totals"], c), shown(m["b_totals"], c), *share(c),
                          m["categories"]["winners"].get(c)) for c in g["settings"]["categories"]])
        st.caption("Left: your team. Right: your opponent. The leader in each category is in colour; turnovers count "
                   "for the team with fewer.")
    else:
        st.caption(f"Points so far this week: {m['a_score']:g} to {m['b_score']:g}.")
    st.caption("Simulated week: results come from each player's per-game averages, not real NBA games. "
               "Provisional until the week is over." if s.simulated(g, week) else "Provisional until the week is over.")


def _my_team(s: Screen, g: dict) -> None:
    st, team, players = s.st, g["members"][s.visitor.id]["team"], s.players(g)
    roster = g["rosters"][team]
    now_starting = season.starters(g, team, players)
    spots = len(season.starter_slots(Settings.from_state(g["settings"])))
    week, start, end, games = s.next_week(g)
    settings = Settings.from_state(g["settings"])
    suggested = weekly.best_lineup([players[p] for p in roster if p in players], season.starter_slots(settings),
                                   games, settings) if games else []
    starter_slots = season.starter_slots(settings)
    seated = assign([players[p] for p in now_starting if p in players], starter_slots)

    def games_note(p: dict | None) -> str:
        if not p or not games:
            return ""
        n = games.get(p["team"], 0)
        return f"{n} game{'s' if n != 1 else ''}"

    total = sum(games.get(players[p]["team"], 0) for p in now_starting if p in players) if games else None
    better = bool(suggested) and set(suggested) != set(now_starting)
    gain = 0.0
    if better:
        def worth(ids: list[str]) -> float:
            return sum(weekly.outlook(players[p], games.get(players[p]["team"], 0), settings)["week_value"]
                       for p in ids if p in players)
        gain = worth(suggested) - worth(now_starting)
    look.answer_card(st, f"Week {week} lineup",
                     "A better lineup is available for the games this week." if better and gain > 0.05 else
                     "Your lineup makes the most of this week's games." if games else "Your starting lineup.",
                     (f"{total} games between your starters. " if total is not None else "") +
                     "Lineups lock on Monday; empty spots are filled from your bench.",
                     "warn" if better and gain > 0.05 else "good" if games else "info")
    look.lineup_board(st, [(slot, seated.get(i), games_note(seated.get(i))) for i, slot in enumerate(starter_slots)],
                      [(players[p], games_note(players[p])) for p in roster if p in players and p not in now_starting])
    a, b = st.columns(2)
    if better and b.button(f"Use my best lineup for week {week}", key="lineup_best", type="primary"):
        s.do(g["id"], lambda d: season.set_lineup(d, s.visitor.id, suggested, players),
             f"Lineup set for week {week}: the most expected value from the games each team plays.")
        milestone(st, "fantasy", "lineup_set", f"Set the best lineup for week {week}", once=f"{g['id']}:{week}",
                  metrics={"week": int(week)}, resume="leagues")
        st.rerun()
    with st.expander("Choose your starters"):
        chosen = st.multiselect(f"Starters for next week ({spots} spots)", roster, default=now_starting,
                                format_func=lambda p: _name(players, p), key=f"lineup_{g['id']}_{g['revision']}")
        if st.button("Save lineup", key="lineup_save"):
            s.do(g["id"], lambda d: season.set_lineup(d, s.visitor.id, chosen, players), "Lineup saved.")
            milestone(st, "fantasy", "lineup_set", "Changed the starting lineup", once=f"{g['id']}:{week}",
                      metrics={"week": int(week)}, resume="leagues")
            st.rerun()

    def row(p: str) -> dict:
        out = {"Player": _name(players, p), "Starting": "Yes" if p in now_starting else "",
               "Value": round(players[p]["value"], 1) if p in players else None}
        if games and p in players:
            o = weekly.outlook(players[p], games.get(players[p]["team"], 0), settings)
            out[f"Games, week {week}"] = o["games"]
            if "projected_points" in o:
                out["Projected points"] = o["projected_points"]
        return out

    with st.expander("Roster details"):
        st.dataframe([row(p) for p in roster], hide_index=True, width="stretch")
    if games:
        st.caption(f"Week {week} is {start:%b} {start.day} to {end:%b} {end.day}. Projected points are an estimate: points "
                   "per game so far, times games, times how often the player has played. Not a guarantee.")


def _free_agents(s: Screen, g: dict) -> None:
    st, team, players = s.st, g["members"][s.visitor.id]["team"], s.players(g)
    taken = {p for r in g["rosters"].values() for p in r}
    free = [p["id"] for p in s.pool(g) if p["id"] not in taken][:150]
    held = {p for p, until in g["waived"].items() if until > s.now()}
    from fantasy.trades import suggest_moves

    settings = Settings.from_state(g["settings"])
    moves = suggest_moves([players[p] for p in g["rosters"][team] if p in players],
                          [players[p] for p in free if p not in held and p in players], settings)
    look.section(st, "league", "🔄", "Free agents and waivers", "Who to pick up for your team, and why.")
    if moves:
        top = moves[0]
        look.answer_card(st, "Best move now", f"Add {top['add']['name']}, drop {top['drop']['name']}.",
                         f"Your best lineup gets stronger by {top['gain']:g}. "
                         + ("" if len(moves) == 1 else f"{len(moves) - 1} more moves below."), "good")
    else:
        look.answer_card(st, "Best move now", "Your lineup is as strong as today's free agents can make it.",
                         "Check again after the next games, or look at this week's best pickups.")
    tiles = [("Free agents", str(len(free)), "available now"), ("On waivers", str(len(held)), "claim to add"),
             ("Your claims", str(sum(1 for c in g["claims"] if c.get("team") == team)), "waiting")]
    if lg.faab(g):
        tiles.insert(0, ("Waiver budget", f"{lg.budget_left(g, team)} of {g['settings']['faab_budget']}",
                         "virtual dollars, not real money"))
    elif team in g["priority"]:
        tiles.insert(0, ("Waiver priority", f"{g['priority'].index(team) + 1} of {len(g['priority'])}", ""))
    look.tiles(st, tiles, "league")
    for i, m in enumerate(moves[:3]):
        x, y = st.columns([5, 1])
        x.markdown(player_cards.STYLE + player_cards.card_html(
            m["add"], reasons=[f"Lineup gain {m['gain']:+g}", f"Drop {m['drop']['name']}"], top=i == 0),
            unsafe_allow_html=True)
        if y.button("Make this move", key=f"fa_move_{i}_{g['revision']}"):
            s.do(g["id"], lambda d, a=m["add"]["id"], b=m["drop"]["id"]:
                 lg.add_drop(d, s.visitor.id, a, b, players, s.now()), "Done.")
            st.rerun()
    st.markdown("**Choose your own move**")
    a, b = st.columns(2)

    def add_label(p: str) -> str:
        return (_name(players, p) + (" (on waivers)" if p in held else "")) if p else "Nobody"

    add = a.selectbox("Add", ["", *free], key=f"fa_add_{g['revision']}", format_func=add_label)
    drop = b.selectbox("Drop", ["", *g["rosters"][team]], key=f"fa_drop_{g['revision']}",
                       format_func=lambda p: _name(players, p) if p else "Nobody")
    bid = 0
    if lg.faab(g):
        left = lg.budget_left(g, team)
        st.caption(f"Waiver budget left: **\\${left}** of \\${g['settings']['faab_budget']} (virtual, not real money). "
                   "Players on waivers go to the highest blind bid; ties go by waiver priority.")
        if add in held:
            bid = int(st.number_input("Your bid", 0, max(left, 0), 0, 1, key=f"fa_bid_{g['revision']}"))
    if st.button("Put in a claim" if add in held else "Make the move", key="fa_go"):
        if add in held:
            s.do(g["id"], lambda d: lg.claim(d, s.visitor.id, add, drop or None, s.now(), bid), "Claim saved.")
        else:
            s.do(g["id"], lambda d: lg.add_drop(d, s.visitor.id, add or None, drop or None, players, s.now()), "Done.")
        st.rerun()
    if moves:
        st.markdown("**Suggested moves for your team**")
        st.dataframe([{"Add": plain(m["add"]["name"]), "Drop": plain(m["drop"]["name"]),
                       "Lineup gain": m["gain"]} for m in moves], hide_index=True, width="stretch")
        st.caption("Each move makes your best starting lineup stronger by this season's numbers, and keeps every "
                   "roster spot legal. Players on waivers are left out; claim them instead.")
    week, start, end, games = s.next_week(g)
    if games:
        picks = weekly.best_pickups(s.pool(g), taken, games, settings)
        if picks:
            st.markdown(f"**Best pickups for week {week}** ({start:%b} {start.day} to {end:%b} {end.day})")
            st.dataframe([{"Player": plain(r["name"]), "Team": r["team"], "Games": r["games"],
                           **({"Projected points": r["projected_points"]} if "projected_points" in r else
                              {"Value a game": round(r["value"], 2)})} for r in picks], hide_index=True, width="stretch")
            st.caption("Ranked by value times expected games this week. An estimate, not a guarantee.")
    for c in g["claims"]:
        x, y = st.columns([4, 1])
        x.markdown(f"Claim: {_name(players, c['add'])}" + (f", dropping {_name(players, c['drop'])}" if c["drop"] else "")
                   + (f", bid \\${c.get('bid', 0)}" if lg.faab(g) else ""))
        if y.button("Cancel", key=f"claim_{c['id']}"):
            s.do(g["id"], lambda d, i=c["id"]: lg.cancel_claim(d, s.visitor.id, i))
            st.rerun()


def _trades(s: Screen, g: dict) -> None:
    st, team, players = s.st, g["members"][s.visitor.id]["team"], s.players(g)
    settings = Settings.from_state(g["settings"])

    def names(ids: list[str]) -> str:
        return ", ".join(_name(players, p) for p in ids)

    for t in [t for t in g["trades"] if t["status"] == "review" and g["commissioner"] == s.visitor.id]:
        with st.container(border=True):
            st.markdown(f"**Waiting for your review:** {plain(g['teams'][t['from']]['name'])} give {names(t['give'])}; "
                        f"{plain(g['teams'][t['to']]['name'])} give {names(t['get'])}. It goes through on its own after "
                        f"{lg.REVIEW_HOURS} hours.")
            a, b = st.columns(2)
            for col, label, yes in ((a, "Approve", True), (b, "Veto", False)):
                if col.button(label, key=f"tr_rev_{label}_{t['id']}"):
                    s.do(g["id"], lambda d, i=t["id"], y=yes: lg.review_trade(d, s.visitor.id, i, y, s.now()),
                         "Trade approved." if yes else "Trade vetoed.")
                    st.rerun()
    for t in [t for t in g["trades"] if t["status"] == "open" and s.now() <= lg.expires_at(t)]:
        sent = t["from"] == team
        with st.container(border=True):
            other_name = plain(g["teams"][t["to"] if sent else t["from"]]["name"])
            st.markdown(f"**{'Your offer to' if sent else 'Offer from'} {other_name}**")
            st.markdown(f"You give {names(t['give'] if sent else t['get'])}. "
                        f"You get {names(t['get'] if sent else t['give'])}.")
            if sent:
                if st.button("Withdraw", key=f"tr_w_{t['id']}"):
                    s.do(g["id"], lambda d, i=t["id"]: lg.withdraw_trade(d, s.visitor.id, i), "Offer withdrawn.")
                    st.rerun()
                continue
            mine_now, theirs_now = ([players[p] for p in g["rosters"][x] if p in players] for x in (team, t["from"]))
            if all(p in players for p in t["give"] + t["get"]):
                r = evaluate(mine_now, theirs_now, t["get"], t["give"], settings)
                look.trade_sides(st, [("You give", "draft", [_name(players, p) for p in t["get"]],
                                       f"You {r['my_change']:+.1f}", "good" if r["my_change"] > 0 else
                                       "bad" if r["my_change"] < 0 else "info"),
                                      (f"{other_name} gives", "players", [_name(players, p) for p in t["give"]],
                                       f"Them {r['their_change']:+.1f}", "info")])
                st.caption(f"{r['verdict']} Change in each side's best lineup value.")
            st.caption(f"This offer closes in {_left(lg.expires_at(t) - s.now())}. To counter, build a different offer "
                       "below and send it as a counter.")
            a, b = st.columns(2)
            for col, label, yes in ((a, "Accept", True), (b, "Decline", False)):
                if col.button(label, key=f"tr_{label}_{t['id']}"):
                    s.do(g["id"], lambda d, i=t["id"], y=yes: lg.answer_trade(d, s.visitor.id, i, y, players, s.now()),
                         "Trade accepted." if yes else "Offer declined.")
                    if yes:
                        milestone(st, "fantasy", "trade_accepted", "Accepted a trade", once=t["id"], resume="leagues")
                    st.rerun()
    others = [t for t in g["teams"] if t != team]
    if g["status"] in (lg.ACTIVE, lg.PLAYOFFS):
        _trade_ideas(s, g, team, players, settings, others)
    look.section(st, "players", "⚖️", "Build a trade", "Choose a team and players; both lineups are checked.")
    other = st.selectbox("Trade with", others, format_func=lambda t: g["teams"][t]["name"], key="tr_team")
    a, b = st.columns(2)
    give = a.multiselect("You give", g["rosters"][team], format_func=lambda p: _name(players, p),
                         key=f"tr_give_{g['revision']}")
    get = b.multiselect("You get", g["rosters"][other], format_func=lambda p: _name(players, p),
                        key=f"tr_get_{other}_{g['revision']}")
    if give and get:
        mine, theirs = ([players[p] for p in g["rosters"][t] if p in players] for t in (team, other))
        r = evaluate(mine, theirs, give, get, settings)
        st.markdown(f"{r['verdict']}. Your best lineup {r['my_change']:+.1f}, theirs {r['their_change']:+.1f}.")
        days = _deadline(st, "tr_days")
        if st.button("Send offer", key="tr_send", disabled=not r["legal"]):
            if s.do(g["id"], lambda d: lg.propose_trade(d, s.visitor.id, other, give, get, s.now(), days), "Offer sent."):
                milestone(st, "fantasy", "trade_offered", "Sent a trade offer", once=f"{g['id']}:{g['revision']}",
                          metrics={"count": len(give) + len(get)}, resume="leagues")
            st.rerun()
        received = next((t for t in g["trades"] if t["status"] == "open" and t["to"] == team and t["from"] == other), None)
        if received and st.button("Send as a counter to their offer", key="tr_counter", disabled=not r["legal"]):
            s.do(g["id"], lambda d: lg.counter_trade(d, s.visitor.id, received["id"], give, get, s.now(), days),
                 "Counter-offer sent. Their offer is closed.")
            st.rerun()


def _deadline(st: Any, key: str) -> int:
    """How long the other team has to answer (Baseball's offer deadlines)."""
    return st.selectbox("Offer open for", lg.OFFER_DAYS, index=lg.OFFER_DAYS.index(lg.TRADE_DAYS), key=key,
                        format_func=lambda d: f"{d} day{'s' if d != 1 else ''}")


def _left(seconds: float) -> str:
    hours = max(0, int(seconds // 3600))
    return f"{hours // 24} days {hours % 24} hours" if hours >= 24 else f"{hours} hours" if hours else "under an hour"


def _trade_ideas(s: Screen, g: dict, team: str, players: dict, settings: Settings, others: list[str]) -> None:
    """Baseball's trade ideas, with a button to send each one."""
    from fantasy.trades import trade_ideas

    st = s.st
    key = f"trade_ideas_{g['id']}_{team}"
    cached = st.session_state.get(key)
    if cached and cached[0] == g["revision"]:  # worked out again only when the league changes
        ideas = cached[1]
    else:
        roster = {t: [players[p] for p in g["rosters"][t] if p in players] for t in [team, *others]}
        ideas = trade_ideas(roster[team], {t: roster[t] for t in others}, settings, limit=3)
        st.session_state[key] = (g["revision"], ideas)
    look.section(st, "players", "💡", "Trade ideas", "One-for-one trades that make your best lineup stronger.")
    if not ideas:
        st.caption("No one-for-one trade clearly improves your lineup right now.")
        return
    computers = lg.computer_teams(g)
    for i, idea in enumerate(ideas):
        name = g["teams"][idea["team"]]["name"]
        look.trade_sides(st, [("You give", "draft", [idea["give"]["name"]], f"You {idea['my_gain']:+.1f}", "good"),
                              (f"{name} gives", "players", [idea["get"]["name"]],
                               f"Them {idea['their_gain']:+.1f}", "good" if idea["their_gain"] > 0 else "info")])
        likely = ("They would likely accept: it helps them too." if idea["fair"] else
                  "They may say no: it does not clearly help them.")
        if idea["team"] in computers:
            likely = ("The computer team would accept: it clearly helps them too." if idea["fair"] else
                      "The computer team would decline: it does not clearly help them.")
        st.caption(f"{idea['why']} {likely}")
        if st.button("Propose this trade", key=f"tr_idea_{i}_{g['revision']}"):
            s.do(g["id"], lambda d, x=idea: lg.propose_trade(d, s.visitor.id, x["team"], [x["give"]["id"]],
                                                             [x["get"]["id"]], s.now()), "Offer sent.")
            st.rerun()


def _record(row: dict) -> str:
    return f"{row['W']}–{row['L']}" + (f"–{row['T']}" if row["T"] else "")


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _summary(s: Screen, g: dict) -> None:
    """Where your team stands, answer first (Baseball's home card): place, the gap, this week's opponent."""
    st, team = s.st, g["members"][s.visitor.id]["team"]
    table = lg.standings(g)
    me = next(r for r in table if r["team"] == team)
    week = max(1, season.current_week(g, s.today))
    pair = next((p for p in season.pairs(g, week) if team in p), None)
    other = (pair[1] if pair[0] == team else pair[0]) if pair else None
    stage = ("Season over" if g["status"] == lg.COMPLETE else "Playoffs" if g["status"] == lg.PLAYOFFS
             else f"Week {week} of {len(g['schedule'])}")
    played = me["W"] + me["L"] + me["T"]
    cut = g["settings"]["playoff_teams"]
    if g["status"] == lg.COMPLETE:
        won = g["champion"] == team
        line, tone = ("You won the league." if won else f"You finished {_ordinal(me['rank'])} of {len(table)}."), \
            ("good" if won else "info")
    elif not played:
        line, tone = f"Week {week}: your first matchup is against {g['teams'][other]['name']}." if other else \
            "Your season has not started yet.", "info"
    else:
        lead = table[0]
        back = ((lead["W"] - me["W"]) + (me["L"] - lead["L"])) / 2
        gap = "in first place" if me["rank"] == 1 else f"{back:g} game{'s' if back != 1 else ''} back"
        line = f"You're {_ordinal(me['rank'])} of {len(table)}, {gap}."
        tone = "good" if me["rank"] <= cut else "warn"
        race = lg.playoff_race(g).get(team)
        if race == "clinched":
            line, tone = line[:-1] + ", and you have clinched a playoff spot.", "good"
        elif race == "eliminated":
            line, tone = line[:-1] + ". You can no longer reach the playoffs.", "bad"
    note = (f"This week: against {g['teams'][other]['name']}." if other and g["status"] != lg.COMPLETE and played
            else f"Top {cut} make the playoffs." if g["status"] == lg.ACTIVE else "")
    look.answer_card(st, g["name"], line, note, tone)
    if g["status"] == lg.COMPLETE and g.get("champion"):
        third = ("Champion", g["teams"][g["champion"]]["name"], "Season over")
    else:
        third = (stage, g["teams"][other]["name"] if other else "No matchup", "This week's opponent" if other else "")
    scored = ("Points for" if g["settings"]["scoring"] == POINTS else "Categories won")
    look.tiles(st, [("Record", _record(me) if played else "0–0", ""), ("Place", f"{me['rank']} of {len(table)}", ""),
                    third, (scored, f"{me['for']:g}", f"{me['against']:g} against")], "league")


def _results_for(g: dict, team: str) -> dict[int, dict]:
    return {r["week"]: r for r in g["results"] if team in (r["a"], r["b"])}


def _schedule_table(s: Screen, g: dict) -> None:
    team = g["members"][s.visitor.id]["team"]
    done, now = _results_for(g, team), season.current_week(g, s.today)
    rows = []
    for w, games in enumerate(g["schedule"], 1):
        pair = next((p for p in games if team in p), None)
        other = (pair[1] if pair[0] == team else pair[0]) if pair else None
        r = done.get(w)
        if r:
            us, them = (r["a_score"], r["b_score"]) if r["a"] == team else (r["b_score"], r["a_score"])
            result = f"{'Won' if r['winner'] == team else 'Tied' if r['winner'] is None else 'Lost'} {us:g}–{them:g}"
        else:
            result = "In progress" if w == now else "Upcoming" if w > now else "Waiting for statistics"
        start, _ = season.bounds(g, w)
        row = {"Week": w, "Starts": f"{start:%b} {start.day}", "Opponent": g["teams"][other]["name"] if other else "Off",
               "Result": result}
        if s.simulated(g, w) and (r or w <= now):
            row["Result"] += " (simulated)"
        rows.append(row)
    s.st.dataframe(rows, hide_index=True, width="stretch")


def _scoreboard(s: Screen, g: dict) -> None:
    weeks = sorted({r["week"] for r in g["results"]})
    if not weeks:
        return
    week = s.st.selectbox("Week", weeks, index=len(weeks) - 1, key=f"scoreboard_{g['id']}",
                          format_func=lambda w: f"Week {w}" + (" (simulated)" if s.simulated(g, w) else ""))
    s.st.dataframe([{"Team": g["teams"][r["a"]]["name"], "Score": f"{r['a_score']:g}–{r['b_score']:g}",
                     "Opponent": g["teams"][r["b"]]["name"],
                     "Winner": g["teams"][r["winner"]]["name"] if r["winner"] else "Tie"}
                    for r in g["results"] if r["week"] == week], hide_index=True, width="stretch")


def _table(s: Screen, g: dict) -> None:
    team, cut = g["members"][s.visitor.id]["team"], g["settings"]["playoff_teams"]
    race = lg.playoff_race(g)
    tags = {"clinched": " · clinched a playoff spot", "eliminated": " · eliminated"}

    def tag(r: dict) -> str:
        if r["team"] in race:
            return tags[race[r["team"]]]
        return " · playoff spot" if r["rank"] <= cut and g["status"] == lg.ACTIVE else ""

    look.ranked_list(s.st, [{"rank": r["rank"], "title": r["name"], "mine": r["team"] == team,
                             "detail": f"For {round(r['for'], 1):g} · against {round(r['against'], 1):g}" + tag(r),
                             "value": _record(r)} for r in lg.standings(g)])
    s.st.caption(f"Ranked by winning percentage (a tie counts as half a win), then points scored. Top {cut} make the "
                 "playoffs.")
    with s.st.expander("Full table"):
        _full_table(s, g)
    _bracket_and_schedule(s, g)


def _full_table(s: Screen, g: dict) -> None:
    s.st.dataframe([{"Place": r["rank"], "Team": r["name"], "W": r["W"], "L": r["L"], "T": r["T"],
                     "For": round(r["for"], 1), "Against": round(r["against"], 1),
                     **({"FAAB left": lg.budget_left(g, r["team"])} if lg.faab(g) else {})} for r in lg.standings(g)],
                   hide_index=True, width="stretch")


def _bracket_and_schedule(s: Screen, g: dict) -> None:
    for i, rnd in enumerate(g["bracket"], 1):
        s.st.markdown(f"**Playoff round {i}**")
        for m in rnd:
            won = f", won by {plain(g['teams'][m['winner']]['name'])}" if m["winner"] else ""
            s.st.markdown(f"- {plain(g['teams'][m['a']]['name'])} against {plain(g['teams'][m['b']]['name'])}{won}")
    s.st.markdown("**Your schedule**")
    _schedule_table(s, g)
    if g["results"]:
        s.st.markdown("**Scores by week**")
        _scoreboard(s, g)


def _room_chat(s: Screen, g: dict) -> None:
    """The league's talk, inside the draft room. Messages live in the league, picks in the draft, so a message can
    never hold up or undo a pick (Baseball's lesson: chat must not touch the board's revision)."""
    st = s.st
    league = lg.view_for(s.store.load("league", g["id"]) or g, s.visitor.id)  # private messages: only yours
    with st.expander("Draft chat", expanded=True):
        for m in league["messages"][-8:]:
            st.markdown(_said(m, s.visitor.id))
        key = f"room_talk_{g['id']}_{len(league['messages'])}"
        a, c, b = st.columns([4, 2, 1], vertical_alignment="bottom")
        body = a.text_input("Message", max_chars=300, key=key, placeholder="Say something to the league")
        to = _recipient(c, g, s.visitor.id, "room_talk_to")
        if b.button("Send", key="room_talk_send") and body.strip():
            s.do(g["id"], lambda d: lg.post(d, s.visitor.id, body, s.now(), to))


def _said(m: dict, me: str) -> str:
    """One chat line; a private one says who it is between."""
    if m.get("to"):
        other = m["to_name"] if m["user"] == me else "you"
        return f"🔒 **{plain(m['name'])}** to {plain(other)}: {plain(m['body'])}"
    return f"**{plain(m['name'])}**: {plain(m['body'])}"


def _recipient(where: Any, g: dict, me: str, key: str) -> str | None:
    """Everyone, or one manager privately."""
    people = {u: m["name"] for u, m in g["members"].items() if u != me}
    pick = where.selectbox("To", ["", *people], key=key, format_func=lambda u: "Everyone" if not u else
                           f"{people[u]} (private)")
    return pick or None


def _talk(s: Screen, g: dict) -> None:
    st = s.st
    # The box is named after the number of messages saved, so it empties only once a message is really stored.
    key = f"talk_{g['id']}_{len(g['messages'])}"
    a, b = st.columns([4, 2], vertical_alignment="bottom")
    body = a.text_input("Message", max_chars=1000, key=key)
    to = _recipient(b, g, s.visitor.id, "talk_to")
    if st.button("Send", key="talk_send"):
        s.do(g["id"], lambda d: lg.post(d, s.visitor.id, body, s.now(), to))
        st.rerun()
    st.caption("A private message is seen only by the two of you; the commissioner cannot read it.")
    for m in reversed(g["messages"][-50:]):
        a, b = st.columns([6, 1])
        a.markdown(_said(m, s.visitor.id))
        can = (m["user"],) if m.get("to") else (m["user"], g["commissioner"])
        if s.visitor.id in can and b.button("Delete", key=f"ms_{m['id']}"):
            s.do(g["id"], lambda d, i=m["id"]: lg.delete_message(d, s.visitor.id, i))
            st.rerun()


def _news(s: Screen, g: dict) -> None:
    for e in reversed(g["log"][-40:]):
        s.st.markdown(f"- {plain(e['text'])}")
    if not g["log"]:
        s.st.caption("Nothing has happened yet.")


def ami_context(s: Screen, g: dict) -> ami.Context:
    team, players, settings = g["members"][s.visitor.id]["team"], s.players(g), Settings.from_state(g["settings"])
    draft = rooms.load(s.store, g["id"]) if g["status"] == lg.DRAFTING else None
    if draft:
        return ami.Context(settings, draft["pool"], dr.roster(draft, team), draft=draft, team_id=team)
    rosters = {g["teams"][t]["name"]: [players[p] for p in r if p in players] for t, r in g["rosters"].items() if t != team}
    return ami.Context(settings, s.pool(g), [players[p] for p in g["rosters"][team] if p in players], rosters)
