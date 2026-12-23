"""Streamlit pages for the NBA Companion."""

from __future__ import annotations

import threading
from datetime import timedelta
from typing import Any

from companion import bracket, briefing, facts, game_feed, game_story, legacy, live_chat, stakes, team_report
from companion.profile import MAX_PLAYERS, SESSION_KEY, CompanionProfile, from_state
from hoops_core import ai, teams
from hoops_core import playoff_odds
from hoops_core import win_probability as wp
from hoops_core.navigation import LEGACY, LIVE, STANDINGS, TODAY
from hoops_core.provider import DataHub, default_provider
from hoops_core.config import setting
from hoops_core.season import eastern_today, season_for, season_phase
from hoops_core.sourced import Sourced

LIVE_REFRESH_SECONDS = 25
LATE_GAMES = timedelta(hours=5)  # games in the West end after midnight Eastern: until 5 AM, stay on that night's games


# --- shared pieces ------------------------------------------------------------------------------------------

def age_text(item: Sourced, now: float | None = None) -> str:
    age = item.age_seconds(now)
    if age is None:
        return "not available"
    if age < 90:
        return f"{int(age)} sec ago"
    if age < 5400:
        return f"{round(age / 60)} min ago"
    return f"{round(age / 3600)} hr ago" if age < 129600 else f"{round(age / 86400)} days ago"


def freshness(st: Any, items: dict[str, Sourced]) -> None:
    """One line saying where the numbers came from and how old each feed is."""
    shown = {name: item for name, item in items.items() if item.ok}
    if not shown:
        return
    if any(item.recorded for item in shown.values()):
        st.caption("Source: recorded NBA.com data from December 20, 2026.")
        return
    parts = [f"{name} {age_text(item)}{' (saved copy)' if item.stale else ''}" for name, item in shown.items()]
    st.caption(f"Source: {next(iter(shown.values())).source} · " + " · ".join(parts))
    if any(item.stale for item in shown.values()):
        st.warning("The data source is not answering, so some of this is the last copy we saved. Ages are shown above.")


def recorded_banner(st: Any, source: DataHub) -> None:
    if source.recorded:
        st.warning("Recorded data: real games from the evening of December 20, 2026, replayed for testing. "
                   "Nothing on this page is live.")


def _unavailable(st: Any, item: Sourced, what: str) -> None:
    if item.loading:
        st.info(f"Loading {what} for the first time. This can take a few minutes on the free data plan. "
                "The page updates by itself.")
    else:
        st.error(f"We could not load {what}, and there is no saved copy yet. Try again in a minute.")


def load_profile(st: Any) -> CompanionProfile:
    return from_state(st.session_state.get(SESSION_KEY), default_team=st.session_state.get("favorite_team"))


def save_profile(st: Any, profile: CompanionProfile) -> None:
    st.session_state[SESSION_KEY] = profile.to_state()


def _pick_team(st: Any, profile: CompanionProfile) -> None:
    order = sorted(teams.TEAMS, key=lambda t: teams.TEAMS[t]["name"])
    chosen = st.selectbox("Your team", order, index=order.index(profile.team), key="companion_team",
                          format_func=lambda t: teams.TEAMS[t]["name"])
    if chosen != profile.team:
        profile.team = chosen
        save_profile(st, profile)


def ai_block(st: Any, task: str, lines: list[str], key: str, *, question: bool = False) -> None:
    """A button for AI writing. Drawn only when AI is switched on; it never runs by itself."""
    if not ai.available() or not lines:
        return
    asked = ""
    if question:
        asked = st.text_input("Ask about this", key=f"{key}_question", max_chars=300,
                              placeholder="For example: what should I watch for?")
    if st.button("Ask" if question else "Write it for me", key=f"{key}_button"):
        try:
            st.session_state[f"{key}_answer"] = (lines, ai.writer().write(task, lines, st.session_state, asked))
        except ai.AIUnavailable as exc:
            st.session_state.pop(f"{key}_answer", None)
            st.info(str(exc))
    saved = st.session_state.get(f"{key}_answer")
    if saved and saved[0] == lines:  # do not show writing about facts that have since changed
        st.markdown(saved[1])
        st.caption("Written by AI from the facts on this page.")


_odds: dict[tuple, dict] = {}
_odds_lock = threading.Lock()


def playoff_chances(schedule: Sourced) -> dict:
    """Simulated playoff chances for this copy of the schedule, worked out once and shared by every visitor."""
    if not schedule.ok:
        return {}
    key = (schedule.fetched_at, len(schedule.data))
    with _odds_lock:
        if key not in _odds:
            _odds.clear()
            _odds[key] = playoff_odds.simulate(schedule.data)
        return _odds[key]


_swings: dict[tuple, dict] = {}


def game_swings(schedule: Sourced, game_ids: list[str]) -> dict:
    """What each of these games means for every team's playoff chances (``playoff_odds.swings``), worked out once
    per copy of the schedule and shared by every visitor."""
    if not schedule.ok or not game_ids:
        return {}
    key = (schedule.fetched_at, len(schedule.data), tuple(sorted(game_ids)))
    with _odds_lock:
        if key not in _swings:
            if len(_swings) > 8:
                _swings.clear()
            _swings[key] = playoff_odds.swings(schedule.data, sorted(game_ids))
        return _swings[key]


def _milestone(st: Any, event: str, summary: str, once: str, team: str, resume: str, status: str = "",
               page: str = TODAY) -> None:
    """A Playoff Companion milestone for the Command Center: once per thing a session, public team names only."""
    from hoops_core.activity import milestone

    milestone(st, "companion", event, summary, once=once, resume=resume, page=page,
              metrics={"team": teams.TEAMS.get(team, {}).get("name", ""), **({"status": status} if status else {})})


def _look():
    from fantasy import look

    return look


def _hero(st: Any, team: str, standings: list[dict], headline: str, chances: dict | None = None) -> None:
    """Your team's banner, in its colours: the headline, then record, place and playoff chance as chips."""
    look = _look()
    o = facts.conference_outlook(standings, team)
    items = []
    if o:
        row = o["row"]
        items += [(f"{row['wins']}-{row['losses']}", "info"), (f"No. {row['rank']} in the {row['conference']}", "info")]
    if chances:
        items.append((f"Playoffs {playoff_odds.percent(chances['playoffs'])} (estimate)", "info"))
    look.team_hero(st, team, f"Following the {teams.TEAMS[team]['name']}", headline, "", items)


def _facts(st: Any, lines: list) -> None:
    _look().facts(st, [(x.text, x.kind == briefing.ESTIMATE) if hasattr(x, "text") else (str(x), False)
                       for x in lines])


ODDS_NOTE = ("Playoff chances: our own estimate from 4,000 simulations of the rest of the season, the play-in and the "
             "playoffs, using this season's scoring margins and home court. Tie-breaks are drawn at random. It does not "
             "know about injuries or trades.")


# --- one game -----------------------------------------------------------------------------------------------

def _box_table(side: dict) -> list[dict]:
    keep = ("name", "MIN", "PTS", "REB", "AST", "STL", "BLK", "TOV", "FGM", "FGA", "FG3M", "FTM", "PLUS_MINUS")
    names = {"name": "Player", "FG3M": "3PM", "PLUS_MINUS": "+/-"}
    return [{names.get(k, k): p[k] for k in keep} for p in side["players"] if p["MIN"]]


def standout_lines(side: dict) -> list[str]:
    """The best individual lines in a finished game, straight from the box score."""
    played = [p for p in side["players"] if p["MIN"] and p["PTS"] is not None]
    best = sorted(played, key=lambda p: -(p["PTS"] + 1.2 * p["REB"] + 1.5 * p["AST"] + 3 * (p["STL"] + p["BLK"])))[:3]
    out = []
    for p in best:
        tens = sum(p[k] >= 10 for k in ("PTS", "REB", "AST", "STL", "BLK"))
        feat = " (triple-double)" if tens >= 3 else " (double-double)" if tens == 2 else ""
        out.append(f"{p['name']}: {p['PTS']} points, {p['REB']} rebounds, {p['AST']} assists{feat}.")
    return out


def _quarters(st: Any, game: dict) -> None:
    home, away = game["home"], game["away"]
    if not home["periods"] or not away["periods"]:
        return
    n = max(1, min(game.get("period") or len(home["periods"]), len(home["periods"]), len(away["periods"])))
    st.dataframe([{"Team": teams.nickname(s["tricode"]),
                   **{game_story.period_name(i + 1): s["periods"][i] for i in range(n)}, "Total": s["score"]}
                  for s in (away, home)], hide_index=True, width="stretch")


def _scoreboard(st: Any, game: dict, team: str, home_prob: float | None = None) -> None:
    """The game as a scoreboard in the two teams' colours, your team's row highlighted."""
    away, home = game["away"], game["home"]
    if game["status"] == "scheduled":
        status, scores = (briefing.tip_text(game) if game.get("tip_utc") else game.get("status_text", "")), ("", "")
    else:
        status = "Final" if game["status"] == "final" else (
            game_story.clock_text(game["period"], game["clock_seconds"]) if game.get("clock_seconds")
            else game.get("status_text", ""))
        scores = (str(away["score"]), str(home["score"]))
    note = f"{wp.LABEL}: win chance" if home_prob is not None and game["status"] != "final" else ""
    _look().game_card(st, (away["tricode"], teams.nickname(away["tricode"]), scores[0]),
                      (home["tricode"], teams.nickname(home["tricode"]), scores[1]), status, team,
                      home_prob if game["status"] != "final" else None, note)


def _glance(trail: list[dict], game: dict, side: str) -> list[tuple[str, str]]:
    """The game at a glance, as chips: lead changes, each side's biggest lead, and a run in progress (green when it
    helps the team you are following, amber when it hurts)."""
    if len(trail) < 2:
        return []
    home, away = game["home"]["tricode"], game["away"]["tricode"]
    nick = teams.nickname
    home_lead, away_lead = game_story.largest_leads(trail)
    out = [(f"{briefing.plural(game_story.lead_changes(trail), 'lead change')}", "info")]
    if home_lead:
        out.append((f"Biggest lead: {nick(home)} {home_lead}", "good" if home == side else "info"))
    if away_lead:
        out.append((f"Biggest lead: {nick(away)} {away_lead}", "good" if away == side else "info"))
    run = game_story.active_run(trail) if game["status"] == "live" else None
    if run:
        who = home if run["side"] == "home" else away
        out.append((f"{nick(who)} on a {run['points']}-0 run", "good" if who == side else "warn"))
    return out


def _render_tonight(st: Any, schedule: Sourced, board: Sourced, team: str) -> list[str]:
    """Other games today that measurably change your team's playoff chances, and who to root for in each."""
    today = [g for g in (board.data or []) if g["status"] != "final" and not facts.involves(g, team)
             and g["home"]["tricode"] in teams.TEAMS and g["away"]["tricode"] in teams.TEAMS]
    picks = stakes.rooting_today(game_swings(schedule, [g["game_id"] for g in today]), team)
    if not picks:
        return []
    look = _look()
    look.section(st, "insights", "📣", f"Today's other games that matter to the {teams.nickname(team)}",
                 "Who to root for, and how much each result moves your team's playoff chance.")
    look.ranked_list(st, [{"rank": i, "title": f"Root for the {teams.nickname(p['root_for'])}",
                           "detail": f"over the {teams.nickname(p['against'])}",
                           "value": f"{p['gap'] * 100:+.1f} pts"} for i, p in enumerate(picks, 1)])
    look.facts(st, [(p["text"], True) for p in picks])
    st.caption(f"{stakes.LABEL}, from the same simulated seasons as the playoff chances. A game is listed only when "
               "its effect is larger than twice the simulation's margin of error.")
    return [p["text"] for p in picks]


def _chance_chart(st: Any, events: list[dict], expected: float, mine_home: bool, team: str) -> None:
    track = game_story.probability_track(events, expected)
    st.markdown(f"**{teams.nickname(team)} chance of winning through the game** ({wp.LABEL})")
    st.line_chart([{"Minutes played": round(game_story.elapsed(e) / 60, 2),
                    "Chance (%)": round(100 * (e["home_prob"] if mine_home else 1 - e["home_prob"]), 1)} for e in track],
                  x="Minutes played", y="Chance (%)", height=220)


def _render_game_detail(st: Any, source: DataHub, schedule: list[dict], game: dict, team: str) -> list[str]:
    """Story and box score of a finished game. Returns its facts, for the AI writer."""
    told: list[str] = []
    pbp = source.play_by_play(game["game_id"]) if source.offers("play_by_play") else Sourced(None)
    box = source.box_score(game["game_id"]) if source.offers("box_score") else Sourced(None)
    if box.ok:
        side = box.data["home"] if box.data["home"]["tricode"] == team else box.data["away"]
        st.markdown(f"#### {teams.nickname(side['tricode'])} standouts")
        for text in standout_lines(side):
            told.append(text)
            st.markdown(f"- {text}")
    if pbp.ok:
        events = pbp.data
        expected = facts.pregame_estimate(schedule, game)["expected_margin"]
        st.markdown("#### How it was decided")
        home, away = teams.nickname(game["home"]["tricode"]), teams.nickname(game["away"]["tricode"])
        high_home, high_away = game_story.largest_leads(events)
        told.append(f"{briefing.plural(game_story.lead_changes(events), 'lead change')}. Biggest leads: "
                    f"{home} by {high_home}, {away} by {high_away}.")
        st.markdown(told[-1])
        for s in game_story.turning_points(events, expected):
            a, b = s["start"], s["end"]
            gained = home if s["swing"] > 0 else away
            when = (f"{game_story.clock_text(a['period'], a['clock_seconds'])} to "
                    f"{game_story.clock_text(b['period'], b['clock_seconds'])}")
            what = (f"{gained} moved it from {away} {a['away']}, {home} {a['home']} to {away} {b['away']}, "
                    f"{home} {b['home']} ({abs(s['swing']):.0%} swing in our estimate)")
            told.append(f"{when}: {what}")
            st.markdown(f"- **{when}**: {what}")
        runs = sorted(game_story.scoring_runs(events), key=lambda r: -r["points"])[:3]
        if runs:
            told.append("Longest unanswered runs: " + "; ".join(
                f"{home if r['side'] == 'home' else away} {r['points']}-0 "
                f"({game_story.clock_text(r['period'], r['start'])})" for r in runs) + ".")
            st.markdown(told[-1])
        _chance_chart(st, events, expected, game["home"]["tricode"] == team, team)
    if box.ok:
        st.markdown("#### Box score")
        for side in (box.data["home"], box.data["away"]):
            with st.expander(teams.TEAMS[side["tricode"]]["name"], expanded=side["tricode"] == team):
                st.dataframe(_box_table(side), hide_index=True, width="stretch")
    return told


_titles: dict[tuple, dict] = {}


def playoff_lines(schedule: Sourced, standings: Sourced, team: str) -> list[str]:
    """During the playoffs: who the fan should root for elsewhere, and the title chance (worked out once per copy)."""
    games = schedule.data or []
    if not schedule.ok or not standings.ok or not any(g["type"] == "playoffs" for g in games):
        return []
    out = bracket.rooting(games, standings.data, team)
    path = round_odds(schedule, standings).get(team)
    chance = path[3] if path else None
    if chance is not None and chance not in (0.0, 1.0):
        out.append(f"{wp.LABEL}: {playoff_odds.percent(chance)} chance the {teams.nickname(team)} win the title, "
                   "simulated from the bracket as it stands.")
    if path and 0 < path[3] < 1:
        steps = [f"{playoff_odds.percent(p)} {name}" for p, name in zip(path[:3], PATH_NAMES) if p < 1]
        if steps:
            out.append(f"{wp.LABEL}, path to the title: " + ", ".join(steps) + ".")
    return out


PATH_NAMES = ("to win the first round", "to reach the conference finals", "to reach the Finals")


def round_odds(schedule: Sourced, standings: Sourced) -> dict[str, list[float]]:
    """Every team's chance of winning each round, worked out once per copy of the schedule."""
    key = (schedule.fetched_at, len(schedule.data or []))
    with _odds_lock:
        if key not in _titles:
            _titles.clear()
            _titles[key] = bracket.round_chances(schedule.data or [], standings.data or [])
        return _titles[key]


def render_bracket(st: Any, schedule: Sourced, standings: Sourced, team: str) -> None:
    """The playoff bracket: every series by round, where it stands, and the chance for the side ahead."""
    games = schedule.data or []
    if not schedule.ok or not standings.ok or not any(g["type"] == "playoffs" for g in games):
        return
    rows = bracket.bracket_rows(games, standings.data)
    if not rows:
        return
    look = _look()
    look.section(st, "insights", "🏆", "Playoff bracket", "Every series by round; your team's series is outlined.")
    for rnd in sorted({r["round"] for r in rows}, reverse=True):
        st.markdown(f"**{bracket.ROUNDS[rnd]}**")
        look.series_cards(st, [{"teams": r["teams"], "names": tuple(teams.nickname(t) for t in r["teams"]),
                                "wins": r["wins"], "winner": r["winner"], "mine": team in r["teams"],
                                "note": r["state"] + (f" · {playoff_odds.percent(r['chance'])} chance for the "
                                                      f"{teams.nickname(r['leader'])} ({wp.LABEL.lower()})"
                                                      if r["chance"] is not None and r["wins"][0] != r["wins"][1]
                                                      else "")}
                               for r in sorted((r for r in rows if r["round"] == rnd), key=lambda r: r["conference"])])
    odds = round_odds(schedule, standings)
    alive = sorted(((v, t) for t, v in odds.items() if v[3] > 0), reverse=True) if odds else []
    if alive:
        look.section(st, "insights", "🥇", "Championship chances", f"{wp.LABEL}, simulated from the bracket as it stands.")
        look.ranked_list(st, [{"rank": i, "title": teams.TEAMS[t]["name"], "mine": t == team,
                               "detail": f"Finals {playoff_odds.percent(v[2])} · conference finals "
                                         f"{playoff_odds.percent(v[1])}",
                               "value": f"Title {playoff_odds.percent(v[3])}"} for i, (v, t) in enumerate(alive, 1)])
    with st.expander("The bracket and chances as tables"):
        st.dataframe([{"": "★" if team in r["teams"] else "", "Round": bracket.ROUNDS[r["round"]],
                       "Series": f"{teams.nickname(r['teams'][0])} vs {teams.nickname(r['teams'][1])}",
                       "Where it stands": r["state"],
                       "Chance for the side ahead": playoff_odds.percent(r["chance"]) if r["chance"] is not None else ""}
                      for r in sorted(rows, key=lambda r: (-r["round"], r["conference"]))], hide_index=True,
                     width="stretch")
        if alive:
            st.dataframe([{"": "★" if t == team else "", "Team": teams.nickname(t),
                           "Second round": playoff_odds.percent(v[0]), "Conference finals": playoff_odds.percent(v[1]),
                           "Finals": playoff_odds.percent(v[2]), "Title": playoff_odds.percent(v[3])} for v, t in alive],
                         hide_index=True, width="stretch")
    st.caption(f"{wp.LABEL}: series chances from each team's season ratings and home court in the 2-2-1-1-1 format, "
               "simulated from the bracket as it stands. Estimates, not guarantees.")
    if team and odds.get(team, [0] * 4)[3] > 0 and st.toggle("Show my rooting guide", key="companion_rooting",
                                                             help="Which results elsewhere help your title chance most."):
        _render_rooting(st, schedule, standings, team)
        _milestone(st, "rooting_guide", f"Checked the rooting guide for the {teams.nickname(team)}",
                   f"{team}:{len(games)}", team, "standings", page=STANDINGS)


_rooting: dict = {}


def _render_rooting(st: Any, schedule: Sourced, standings: Sourced, team: str) -> None:
    """Every other open series, with your title chance if each side wins, most important first."""
    key = (schedule.fetched_at, len(schedule.data or []), team)
    with _odds_lock:
        if key not in _rooting:
            with st.spinner("Working out which results help you most..."):
                _rooting.clear()
                _rooting[key] = bracket.rooting_guide(schedule.data or [], standings.data or [], team)
        guide = _rooting[key]
    shown = [r for r in guide if r["swing"] >= 0.005]
    nick = teams.nickname
    if not shown:
        st.caption("No other series changes your title chance by much right now.")
        return
    st.markdown(f"**Rooting guide for the {nick(team)}**: your title chance is {playoff_odds.percent(guide[0]['now'])} now.")
    _look().ranked_list(st, [{"rank": i, "title": f"Root for the {nick(r['root_for'])}",
                              "detail": f"over the {nick(next(t for t in r['teams'] if t != r['root_for']))}",
                              "value": f"{r['swing'] * 100:+.1f} pts"} for i, r in enumerate(shown[:5], 1)])
    st.dataframe([{"Series": f"{nick(r['teams'][0])} vs {nick(r['teams'][1])}",
                   "Where it stands": "-".join(str(r["wins"].get(t, 0)) for t in r["teams"]),
                   "Root for": nick(r["root_for"]),
                   "Your title chance if they win": playoff_odds.percent(r["if"][r["root_for"]]),
                   "If they lose": playoff_odds.percent(r["if"][next(t for t in r["teams"] if t != r["root_for"])])}
                  for r in shown], hide_index=True, width="stretch")
    st.caption(f"{wp.LABEL}: the rest of the playoffs simulated with each result in turn, using the same random numbers, "
               "so the difference comes from the result. A team you would rather avoid later is usually the one to root "
               "against now.")


def series_history_line(games: list[dict], team: str) -> str:
    """How often a series lead like this one has held, from the history source (off unless one is set)."""
    from hoops_core import history

    series = facts.playoff_series(games, team)
    if not series or series[-1]["over"] or not history.available():
        return ""
    s = series[-1]
    hi, lo = max(s["wins"], s["losses"]), min(s["wins"], s["losses"])
    record = history.series_record(hi, lo) if hi != lo else None
    if not record:
        return ""
    seen, held = record
    leader = teams.nickname(team) if s["wins"] > s["losses"] else teams.nickname(s["opponent"])
    return (f"History: teams leading a best-of-seven {hi}-{lo} went on to win {held} of {seen} such series in our "
            f"history source. The {leader} lead this one.")


# --- My Team Today ------------------------------------------------------------------------------------------

def _load(source: DataHub) -> dict:
    now = source.now()
    day = eastern_today(now - LATE_GAMES)
    season = season_for(day)
    return {"now": now, "day": day, "season": season, "schedule": source.schedule(season),
            "standings": source.standings(season), "board": source.scoreboard(day)}


def _followed_lines(source: DataHub, players: list[str]) -> list[str]:
    """This fan's players, so AI writing can talk about them."""
    if not players or not source.offers("player_totals"):
        return []
    totals = source.player_totals(season_for(eastern_today(source.now())))
    return [f"A player this fan follows: {_player_line(p).replace('**', '')}." for p in totals.data or []
            if p["player_id"] in players]


def _render_briefing(st: Any, source: DataHub, team: str, players: list[str]) -> None:
    d = _load(source)
    schedule, standings, board = d["schedule"], d["standings"], d["board"]
    if not schedule.ok and not board.ok:
        _unavailable(st, schedule, "the schedule")
        return
    games = briefing.merge_board(schedule.data or [], board.data or [])
    if not schedule.ok:  # today's scores are here first on a slow plan
        games = [{**g, "date": d["day"], "postponed": g.get("postponed", False)} for g in board.data]
        _unavailable(st, schedule, "the season so far")
    last = None
    if schedule.ok and not facts.results(games, team):
        before = f"{int(d['season'][:4]) - 1}-{int(d['season'][2:4]):02d}"
        old = source.schedule(before)
        last = (before, old.data) if old.ok else None
    live = next((g for g in games if g["status"] == "live" and facts.involves(g, team)), None)
    trail = source.trail(live["game_id"]) if live else []
    brief = briefing.build(team, games, standings.data or [], d["now"], events=trail, last_season=last,
                           complete=schedule.ok)
    chances = playoff_chances(schedule).get(team) if brief.mode not in ("offseason", "live") else None
    _hero(st, team, standings.data or [], brief.headline, chances)
    if brief.mode == "live" and board.stale:
        st.warning(f"This score is from {age_text(board)}. The game has moved on since.")
    if brief.mode in ("live", "postgame") and brief.game:
        _scoreboard(st, brief.game, team, brief.home_prob)
    if brief.mode == "live":
        _quarters(st, brief.game)
    _facts(st, [*brief.lines, *(x for x in (series_history_line(games, team),) if x),
                *playoff_lines(schedule, standings, team)])
    told_rooting = []
    if brief.game and brief.mode in ("pregame", "live") and schedule.ok:
        told_rooting += _render_stakes(st, schedule, brief.game, team, standings)
    told_rooting += _render_tonight(st, schedule, d["board"], team) if schedule.ok else []
    if brief.keys:
        _look().section(st, "insights", "🔑", "What wins games for them this season")
        _facts(st, brief.keys)
    profile_lines = team_report.lines(team_report.profile(games, team), teams.nickname(team)) if schedule.ok else []
    if profile_lines:
        with st.expander("Season profile", expanded=False):
            for text in profile_lines:
                st.markdown(f"- {text}")
            st.caption("Counted from this season's finished games.")
    told = [brief.headline, *(line.text for line in brief.lines), *(f"This season: {k}" for k in brief.keys),
            *(f"This season: {x}" for x in profile_lines), *told_rooting]
    if chances:
        told.append(f"{wp.LABEL}: {playoff_odds.percent(chances['playoffs'])} chance the {teams.nickname(team)} make "
                    f"the playoffs, {playoff_odds.percent(chances['top6'])} of finishing in the top six.")
        st.markdown(f"- {told[-1]}")
    if brief.mode == "postgame" and brief.game:
        told += _render_game_detail(st, source, games, brief.game, team)
    if ai.available():
        told += _followed_lines(source, players)
    ai_block(st, f"Talk a {teams.TEAMS[team]['name']} fan through where things stand.", told, "ai_today", question=True)
    if chances or any(line.kind == briefing.ESTIMATE for line in brief.lines):
        st.caption(f"{wp.LABEL}: our own model, from this season's scoring margins, home court, score and clock. "
                   "It does not know about injuries and is not betting advice.")
    freshness(st, {"scores": board, "schedule": schedule, "standings": standings})


def _player_line(p: dict) -> str:
    gp = p["GP"] or 1
    shot = f", {p['FGM'] / p['FGA']:.0%} shooting" if p["FGA"] else ""
    return (f"**{p['name']}** ({p['team']}): {p['PTS'] / gp:.1f} points, {p['REB'] / gp:.1f} rebounds, "
            f"{p['AST'] / gp:.1f} assists in {p['GP']} games{shot}")


def _render_players(st: Any, source: DataHub, profile: CompanionProfile) -> None:
    totals = source.player_totals(season_for(eastern_today(source.now())))
    if not totals.ok:
        st.caption("Player statistics are not available right now.")
        return
    by_id = {p["player_id"]: p for p in totals.data}
    order = sorted(by_id, key=lambda i: (by_id[i]["team"] != profile.team, -by_id[i]["PTS"]))
    chosen = st.multiselect(
        "Follow up to five players", order, default=[p for p in profile.players if p in by_id],
        max_selections=MAX_PLAYERS, key="companion_players",
        format_func=lambda i: f"{by_id[i]['name']} ({by_id[i]['team']})")
    if chosen != profile.players:
        profile.players = chosen
        save_profile(st, profile)
    for pid in chosen:
        st.markdown(f"- {_player_line(by_id[pid])}")
    freshness(st, {"player stats": totals})


def _render_legacy_watch(st: Any, source: DataHub, team: str) -> None:
    calls: list[dict] = []
    for playoffs in (False, True):
        table = source.franchise(team, playoffs=playoffs)
        if table.ok:
            calls += legacy.close_calls(table.data, playoffs)
    if calls:
        _look().section(st, "insights", "👑", "Legacy watch", "Franchise records within reach.")
        _facts(st, [c["text"] for c in sorted(calls, key=lambda c: c["games"])[:5]])


POSTSEASON = ("play_in", "playoffs")


def companion_open(source: DataHub) -> tuple[bool, dict | None]:
    """(open, first postseason game if known). ``[basketball] live_season``: "all" (default, for development and
    testing with regular-season games) or "playoffs" (the customer product: only the play-in and playoffs)."""
    if setting("live_season", "all").lower() != "playoffs":
        return True, None
    d = _load(source)
    games = d["schedule"].data or []
    if season_phase(d["day"], games) in POSTSEASON:
        return True, None
    ahead = sorted((g for g in games if g["type"] in POSTSEASON and g["status"] == "scheduled" and g.get("tip_utc")),
                   key=lambda g: g["tip_utc"])
    return False, ahead[0] if ahead else None


def render_closed(st: Any, first: dict | None) -> None:
    st.subheader("The NBA Playoff Companion opens when the playoffs begin")
    st.markdown("Pick your team and follow it through every playoff game: live scores and clock, a game feed, "
                "momentum, win and comeback chances, series tracking and a companion you can ask about the game.")
    if first:
        st.markdown(f"First postseason game: {briefing.tip_text(first)}.")
    st.markdown("During the regular season, **Fantasy Basketball** is open, and the **2026 playoffs archive** is here to explore.")


_SUBS = {
    TODAY: "Where your team stands today, what tonight means and who to root for.",
    LIVE: "Follow a game live: score, win chance, the game feed and what it means for your team.",
    STANDINGS: "The conference tables and every team's playoff chances.",
    LEGACY: "Franchise records and where your team's players rank in its history.",
}
_GUIDES = {
    TODAY: ["Choose **your team**; the page follows it from then on.",
            "The banner gives the latest result or tonight's game; the list below explains it.",
            "**Today's other games that matter** says who to root for elsewhere, when it makes a measurable "
            "difference.",
            "Open **Live Game Center** while your team plays."],
    LIVE: ["Pick a game; your team's game comes first.",
           "The scoreboard shows the score and our win chance; the list explains the game so far.",
           "**What this game means** shows your team's playoff chance after each result.",
           "**Ask your companion** answers questions from this game's facts."],
    STANDINGS: ["Your team is marked ★ in its conference table.",
                "Playoff, top-six and title chances are our own estimate from simulated seasons."],
    LEGACY: ["Choose your team to see its franchise leaders.", "See who is climbing the list and how far they have to go."],
}


_PHONE = {TODAY: "Today", LIVE: "Live", STANDINGS: "Standings", LEGACY: "Legacy", "fantasy": "Fantasy"}


def _phone_nav(st: Any, title: str) -> None:
    """Baseball's section buttons for phones, where the sidebar is folded away."""
    from hoops_core import navigation as nav

    def move(choice: str) -> None:
        page = next(k for k, v in _PHONE.items() if v == choice)
        if page == "fantasy":
            st.session_state[nav.KEY] = nav.FANTASY
        else:
            st.session_state[nav.PAGE_KEY] = page

    options = [v for k, v in _PHONE.items() if k != "fantasy" or nav.FANTASY in nav.available()]
    _look().phone_nav(st, "companion_mnav", options, _PHONE.get(title, options[0]), move)


def _head(st: Any, icon: str, title: str) -> None:
    look = _look()
    look.styles(st)
    _phone_nav(st, title)
    look.page_head(st, "insights", icon, "Playoff Companion", title, _SUBS.get(title, ""))
    if title in _GUIDES:
        look.quick_guide(st, _GUIDES[title])


def render_team_today(st: Any, source: DataHub) -> None:
    _head(st, "🏀", TODAY)
    recorded_banner(st, source)
    is_open, first = companion_open(source)
    if not is_open:
        render_closed(st, first)
        return
    profile = load_profile(st)
    _pick_team(st, profile)
    _milestone(st, "team_today", f"Followed the {teams.nickname(profile.team)} on My Team Today",
               f"{profile.team}:{eastern_today(source.now())}", profile.team, "today")

    @st.fragment(run_every=LIVE_REFRESH_SECONDS)
    def live_block() -> None:
        _render_briefing(st, source, profile.team, profile.players)

    live_block()
    if source.offers("franchise"):
        _render_legacy_watch(st, source, profile.team)
    if source.offers("player_totals"):
        st.divider()
        _look().section(st, "players", "⭐", "Your players", "The players you follow, game by game.")
        _render_players(st, source, profile)
    save_profile(st, profile)


# --- Live Game Center ---------------------------------------------------------------------------------------

def _game_label(g: dict, team: str) -> str:
    away, home = teams.nickname(g["away"]["tricode"]), teams.nickname(g["home"]["tricode"])
    star = "★ " if facts.involves(g, team) else ""
    if g["status"] == "scheduled":
        return f"{star}{away} at {home}, {briefing.tip_text(g) if g['tip_utc'] else g['status_text']}"
    clock = "Final" if g["status"] == "final" else (
        game_story.clock_text(g["period"], g["clock_seconds"]) if g["clock_seconds"] else g["status_text"])
    return f"{star}{away} {g['away']['score']}, {home} {g['home']['score']} ({clock})"


def _pick_label(g: dict, team: str) -> str:
    """The game picker shows only what never changes during a game: a picker that stays open keeps its first text."""
    away, home = teams.nickname(g["away"]["tricode"]), teams.nickname(g["home"]["tricode"])
    star = "★ " if facts.involves(g, team) else ""
    return f"{star}{away} at {home}" + (f", {briefing.tip_text(g)}" if g.get("tip_utc") else "")


def _render_board(st: Any, source: DataHub, team: str) -> None:
    d = _load(source)
    board, schedule = d["board"], d["schedule"]
    if not board.ok:
        _unavailable(st, board, "today's scores")
        return
    known = [g for g in board.data if g["home"]["tricode"] in teams.TEAMS and g["away"]["tricode"] in teams.TEAMS]
    if not known:
        st.info("There are no NBA games today.")
        freshness(st, {"scores": board})
        return
    order = {"live": 0, "scheduled": 1, "final": 2}
    known.sort(key=lambda g: (not facts.involves(g, team), order[g["status"]], g["game_id"]))
    by_id = {g["game_id"]: g for g in known}
    chosen = st.selectbox("Game", list(by_id), key="live_center_game", format_func=lambda i: _pick_label(by_id[i], team))
    g0 = by_id[chosen]
    _milestone(st, "live_game", f"Followed {teams.nickname(g0['away']['tricode'])} at "
               f"{teams.nickname(g0['home']['tricode'])} in the Live Game Center", chosen, team, "live",
               status=g0["status"], page=LIVE)
    if board.stale:
        st.warning(f"These scores are from {age_text(board)}. Games in progress have moved on since.")
    games = briefing.merge_board(schedule.data or [], board.data)
    game = next((g for g in games if g["game_id"] == chosen), {"date": d["day"], "postponed": False, **by_id[chosen]})
    side = team if facts.involves(game, team) else game["home"]["tricode"]
    brief = briefing.build(side, games or [game], d["standings"].data or [], d["now"],
                           events=source.trail(chosen), focus=game, complete=schedule.ok)
    look = _look()
    _scoreboard(st, game, team if facts.involves(game, team) else "", brief.home_prob)
    glance = _glance(source.trail(chosen), game, side) if game["status"] in ("live", "final") else []
    if glance:
        look.show_chips(st, glance)
    look.answer_card(st, f"For {teams.nickname(side)} fans", brief.headline, tone="info")
    _quarters(st, game)
    _facts(st, brief.lines)
    told = [brief.headline, *(line.text for line in brief.lines)]
    if game["status"] != "final":
        told += _render_stakes(st, schedule, game, team, d["standings"])
    trail = source.trail(chosen)
    feed = game_feed.events(trail, teams.nickname(game["home"]["tricode"]), teams.nickname(game["away"]["tricode"]))
    if game["status"] == "live" and feed:
        look.section(st, "insights", "📜", "Game feed", "The latest swings, newest first.")
        look.timeline(st, [(item["when"], item["text"]) for item in feed[:8]])
        told += [f"{i['when']}: {i['text']}" for i in feed[:8]]
        st.caption("From the scores seen while this game has been followed, a few times a minute, so some baskets "
                   "between updates are not shown separately.")
    if game["status"] == "live" and len(trail) >= 4:
        _chance_chart(st, trail, facts.pregame_estimate(games, game)["expected_margin"],
                      game["home"]["tricode"] == side, side)
        st.caption("Drawn from the scores we have seen while someone was watching, so parts of the game can be missing.")
    if game["status"] == "final":
        told += _render_game_detail(st, source, games, game, side)
    if game["status"] in ("live", "final"):
        _ask_companion(st, chosen, live_chat.Context(
            team=teams.nickname(side), headline=brief.headline, lines=[line.text for line in brief.lines], feed=feed,
            series=[x for x in (series_history_line(games, side),) if x]))
    ai_block(st, f"Explain this game to a {teams.TEAMS[side]['name']} fan.", told, "ai_live", question=True)
    if any(line.kind == briefing.ESTIMATE for line in brief.lines):
        st.caption(f"{wp.LABEL}: our own model. It does not know about injuries and is not betting advice.")
    freshness(st, {"scores": board, "schedule": schedule})
    with st.expander("All of today's games", expanded=False):
        for g in known:
            st.markdown(f"- {_game_label(g, team)}")


_stakes: dict = {}


def _playoff_stakes(st: Any, schedule: Sourced, standings: Sourced, team: str) -> list[str]:
    """During the playoffs: what your team's next game does to its series and title chances."""
    key = (schedule.fetched_at, len(schedule.data or []), team)
    with _odds_lock:
        if key not in _stakes:
            if len(_stakes) > 16:
                _stakes.clear()
            _stakes[key] = bracket.game_stakes(schedule.data or [], standings.data or [], team)
        stake = _stakes[key]
    if not stake:
        return []
    look, nick, opp = _look(), teams.nickname(team), teams.nickname(stake["opponent"])
    look.section(st, "insights", "🎯", f"What this game means for the {nick}",
                 f"{bracket.ROUNDS[stake['round']]} against the {opp}: series and title chances after each result.")
    pct = playoff_odds.percent
    look.tiles(st, [("Series now", "-".join(map(str, stake["now"])), f"{pct(stake['series_now'])} to win it"),
                    (f"If the {nick} win", "-".join(map(str, stake["win"]["score"])),
                     f"series {pct(stake['win']['series'])} · title {pct(stake['win']['title'])}"),
                    (f"If the {nick} lose", "-".join(map(str, stake["loss"]["score"])),
                     f"series {pct(stake['loss']['series'])} · title {pct(stake['loss']['title'])}")], "insights")
    text = bracket.stakes_line(stake, nick, opp)
    look.facts(st, [(text, True)])
    return [text]


def _render_stakes(st: Any, schedule: Sourced, game: dict, team: str, standings: Sourced | None = None) -> list[str]:
    """What this game means for your team: in the playoffs its series and title chances, in the regular season its
    playoff chances (your own game, or someone else's)."""
    if game.get("type") == "playoffs":
        if standings is not None and facts.involves(game, team):
            return _playoff_stakes(st, schedule, standings, team)
        return []
    swing = game_swings(schedule, [game["game_id"]]).get(game["game_id"])
    if not swing:
        return []
    look, nick, m = _look(), teams.nickname(team), stakes.meaning(swing, team)
    look.section(st, "insights", "🎯", f"What this game means for the {nick}",
                 "Playoff chances after each result, from the same simulated seasons.")
    if m["own"]:
        look.tiles(st, [(f"If the {nick} win", playoff_odds.percent(m["if_root"]), "playoff chance"),
                        (f"If the {nick} lose", playoff_odds.percent(m["if_not"]), "playoff chance")], "insights")
    text = stakes.line(swing, team)
    look.facts(st, [(text, True)])
    return [text]


def _ask_companion(st: Any, game_id: str, ctx: live_chat.Context) -> None:
    """Questions about this game, answered from the facts above. Answers update as the game moves."""
    _look().section(st, "ami", "💬", f"Ask your companion about the {ctx.team}",
                    "Quick questions or your own, answered from this game's facts.")
    pick = getattr(st, "pills", None)
    quick = (pick("Quick questions", live_chat.QUICK, key=f"ask_quick_{game_id}") if pick else
             st.radio("Quick questions", ["", *live_chat.QUICK], horizontal=True, key=f"ask_quick_{game_id}"))
    typed = st.text_input("Or ask your own", key=f"ask_typed_{game_id}", max_chars=200,
                          placeholder="For example: can they still win this?")
    question = (typed or quick or "").strip()
    if not question:
        return
    st.markdown(f"**{question}**")
    _look().facts(st, [(text, False) for text in live_chat.answer(question, ctx)], "ami")
    st.caption("Answered from the facts on this page, and updated as the game goes on. Estimates are ours, not guarantees.")


def render_live_center(st: Any, source: DataHub) -> None:
    _head(st, "📡", LIVE)
    recorded_banner(st, source)
    is_open, first = companion_open(source)
    if not is_open:
        render_closed(st, first)
        return
    team = load_profile(st).team

    @st.fragment(run_every=LIVE_REFRESH_SECONDS)
    def board_block() -> None:
        _render_board(st, source, team)

    board_block()


# --- Standings ----------------------------------------------------------------------------------------------

def render_standings(st: Any, source: DataHub) -> None:
    _head(st, "📊", STANDINGS)
    recorded_banner(st, source)
    is_open, first = companion_open(source)
    if not is_open:  # the customer product has no regular-season standings or predictions
        render_closed(st, first)
        return
    team = load_profile(st).team
    loaded = _load(source)
    table = loaded["standings"]
    chances = playoff_chances(loaded["schedule"])
    if not table.ok:
        _unavailable(st, table, "the standings")
        return
    render_bracket(st, loaded["schedule"], table, team)
    mine = teams.TEAMS[team]["conference"]
    outlook = facts.conference_outlook(table.data, team)
    look = _look()
    if outlook:
        r = outlook["row"]
        st.markdown(f"**{teams.TEAMS[team]['name']}**: {r['wins']}-{r['losses']}, No. {r['rank']} in the {mine}, "
                    f"{r['last10']} in the last 10, {r['road']} on the road.")
        mine_chance = chances.get(team) if chances else None
        look.tiles(st, [("Record", f"{r['wins']}-{r['losses']}", f"No. {r['rank']} in the {mine}"),
                        ("Last 10", str(r["last10"]), f"Streak {r['streak']}"),
                        *([("Playoff chance", playoff_odds.percent(mine_chance["playoffs"]), "our estimate"),
                           ("Title chance", playoff_odds.percent(mine_chance["title"]), "our estimate")]
                          if mine_chance else [])], "insights")
    for conference in (mine, "West" if mine == "East" else "East"):
        look.section(st, "insights", "🏀", f"{conference}ern Conference",
                     "Your team is marked ★." if conference == mine else "")
        st.dataframe([{"": "★" if r["tricode"] == team else "", "Seed": r["rank"],
                       "Team": teams.TEAMS[r["tricode"]]["name"], "W": r["wins"], "L": r["losses"],
                       "GB": f"{r['games_back']:g}" if r["games_back"] else "", "Last 10": r["last10"],
                       "Streak": r["streak"], "Margin": r["point_diff"],
                       **({"Playoffs": playoff_odds.percent(chances[r["tricode"]]["playoffs"]),
                           "Top 6": playoff_odds.percent(chances[r["tricode"]]["top6"]),
                           "Title": playoff_odds.percent(chances[r["tricode"]]["title"])} if chances else {})}
                      for r in table.data if r["conference"] == conference], hide_index=True, width="stretch", height=562)
    st.caption("Seeds 1 to 6 go straight to the playoffs. Seeds 7 to 10 go to the play-in.")
    if chances:
        st.caption(ODDS_NOTE)
    if table.data[0].get("estimated_order"):
        st.caption("Worked out from game results. Tied teams can be in a different order in the official table.")
    freshness(st, {"standings": table})


# --- Legacy Tracker -----------------------------------------------------------------------------------------

def render_legacy(st: Any, source: DataHub) -> None:
    _head(st, "👑", LEGACY)
    recorded_banner(st, source)
    profile = load_profile(st)
    _pick_team(st, profile)
    render_franchise_climb(st, profile.team, provider=source, standalone=False)
    render_history(st, profile.team)


def _ranges(years: list[int]) -> str:
    """[1960, 1961, 1975] -> '1960-61, 1961-62, 1975-76', shortened when long."""
    from hoops_core.history import label

    shown = [label(y) for y in years]
    return ", ".join(shown) if len(shown) <= 6 else ", ".join(shown[:5]) + f" and {len(shown) - 5} more"


def render_history(st: Any, team: str) -> None:
    """Every season in the archive: record, margin and how the playoffs went."""
    from hoops_core import history

    if not history.available():
        return
    s = history.summary(team)
    if not s:
        return
    look = _look()
    look.section(st, "insights", "📜", "Franchise history", "Every season in the archive.")
    nick = teams.nickname(team)
    titles = s["titles"]
    look.tiles(st, [("Seasons", str(s["seasons"]), f"{s['first']} to {s['last']}"),
                    ("Regular season", f"{s['wins']:,}-{s['losses']:,}", ""),
                    ("Championships", str(len(titles)), ", ".join(titles[-3:]) if titles else ""),
                    ("Best season", s["best"].label, f"{s['best'].wins}-{s['best'].losses}")], "insights")
    look.facts(st, [
        (f"{s['seasons']} seasons in the archive, {s['first']} to {s['last']}: {s['wins']:,}-{s['losses']:,} in the "
         "regular season.", False),
        (f"Playoffs in {s['playoff_years']} of the {s['playoff_known']} seasons whose playoff games the archive has.",
         False),
        (f"{briefing.plural(len(titles), 'championship')}" + (f": {', '.join(titles)}." if titles else "."), False),
        (f"Best season: {s['best'].label}, {s['best'].wins}-{s['best'].losses}. "
         f"Hardest: {s['worst'].label}, {s['worst'].wins}-{s['worst'].losses}.", False)])
    if len(s["names"]) > 1:
        st.caption("Also played as " + ", ".join(n for n in s["names"] if n != teams.TEAMS[team]["name"]) + ".")
    others = sorted(t for t in teams.TEAMS if t != team)
    rival = st.selectbox("All-time head-to-head with", others, key=f"history_rival_{team}",
                         format_func=lambda t: teams.TEAMS[t]["name"])
    ours, theirs = history.head_to_head(team, rival)
    if ours + theirs:
        st.markdown(f"The {nick} are {ours}-{theirs} against the {teams.nickname(rival)} in the archive, playoffs included.")
    with st.expander(f"All {s['seasons']} seasons", expanded=False):
        st.dataframe([{"Season": x.label, "Team": x.name, "W": x.wins, "L": x.losses, "Margin": round(x.margin, 1),
                       "Playoffs": "not in the archive" if x.playoffs == "missing" else x.playoffs}
                      for x in reversed(history.franchise(team)) if x.complete], hide_index=True, width="stretch")
    note = f"Worked out from {history.SOURCE}."
    if s["missing"]:
        note += f" Seasons not in it: {_ranges(s['missing'])}."
    st.caption(note)


def render_franchise_climb(st: Any, team_name: str, *, provider: DataHub | None = None,
                           standalone: bool = True) -> None:
    """Official franchise totals: rank, who is next, how far away, and a head-to-head with any past player.
    ``standalone``: drawn on a page that has not loaded the shared styles (the 2026 archive)."""
    team = teams.resolve(team_name)
    if not team:
        return
    source = provider or default_provider()
    look = _look()
    if standalone:
        look.styles(st)
    look.section(st, "insights", "👑", "Official franchise rankings",
                 "Where current players stand in franchise history, and who they pass next.")
    if not source.offers("franchise"):
        st.info("The current data source does not include franchise history.")
        return
    left, right = st.columns(2)
    when = left.radio("Games", ("Playoffs", "Regular season"), horizontal=True, key="climb_when")
    stat = right.selectbox("Statistic", [s for s in legacy.STATS if s != "GP"], key="climb_stat",
                           format_func=lambda s: legacy.STATS[s].capitalize())
    table = source.franchise(team["tricode"], playoffs=when == "Playoffs")
    if not table.ok:
        st.caption("Official franchise totals are not available for this team right now.")
        return
    board = legacy.leaderboard(table.data, stat)
    active = [r for r in board if r["active"] and r["total"]]
    if active:
        names = {r["player_id"]: r["name"] for r in active}
        pid = st.selectbox("Current player", list(names), key=f"climb_player_{team['tricode']}", format_func=names.get)
        me = legacy.climb(table.data, pid, stat)
        look.tiles(st, [("Franchise rank", f"No. {me['rank']}", f"{when.lower()} {legacy.STATS[stat]}"),
                        (legacy.STATS[stat].capitalize(), f"{me['total']:,}", f"{me['per_game']:.1f} per game"),
                        ("Share of the record", f"{me['share_of_record']:.0%}", ""),
                        ("Next to pass", me["next"][0]["name"] if me["next"] else "Record holder",
                         f"{me['next'][0]['needed']:,} to go" if me["next"] else "")], "insights")
        lines = [f"{me['name']} is No. {me['rank']} in franchise {when.lower()} {legacy.STATS[stat]} with "
                 f"{me['total']:,} in {me['games']} games."]
        for t in me["next"]:
            away = f", about {briefing.plural(t['games_away'], 'game')} at their usual pace" if t["games_away"] else ""
            lines.append(f"{t['needed']:,} more to pass {t['name']} ({t['total']:,}, No. {t['rank']}){away}")
        if not me["next"]:
            lines.append(f"{me['name']} holds the franchise record.")
        look.answer_card(st, f"Legacy · {team['name']}", lines[0], tone="info")
        look.facts(st, [(t, False) for t in lines[1:]])
        past = {r["player_id"]: r["name"] for r in legacy.leaderboard(table.data, "PTS")[:40] if r["player_id"] != pid}
        other = st.selectbox("Compare with", list(past), key=f"climb_versus_{team['tricode']}", format_func=past.get)
        rows = legacy.compare(table.data, pid, other)
        st.dataframe(rows, hide_index=True, width="stretch")
        ai_block(st, f"Put {me['name']}'s place in {team['name']} history in perspective. Say clearly that rankings "
                 "are facts and greatness is a matter of opinion.",
                 lines + ["; ".join(f"{k}: {v}" for k, v in r.items() if v is not None) for r in rows], "ai_legacy")
    look.section(st, "insights", "🏅", f"All-time {when.lower()} leaders",
                 "Current players are highlighted.")
    look.ranked_list(st, [{"rank": r["rank"], "title": r["name"], "mine": bool(r["active"]),
                           "detail": f"{r['games']} games" + (" · current player" if r["active"] else ""),
                           "value": f"{r['total']:,}"} for r in board[:10]])
    with st.expander("Top 15 as a table"):
        st.dataframe([{"Rank": r["rank"], "Player": r["name"], legacy.STATS[stat].capitalize(): r["total"],
                       "Games": r["games"], "Current": "Yes" if r["active"] else ""} for r in board[:15]],
                     hide_index=True, width="stretch")
    if since := legacy.RECORDED_SINCE.get(stat):
        st.caption(f"The league began recording {legacy.STATS[stat]} in {since}, so earlier players are missing.")
    freshness(st, {"franchise totals": table})


def render_page(st: Any, page: str, *, provider: DataHub | None = None) -> None:
    source = provider or default_provider()
    {TODAY: render_team_today, LIVE: render_live_center, STANDINGS: render_standings, LEGACY: render_legacy}[page](
        st, source)
