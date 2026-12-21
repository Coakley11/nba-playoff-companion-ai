"""Streamlit pages for the Basketball Companion."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from companion import briefing, facts, game_story, legacy
from companion.profile import INTERESTS, MAX_PLAYERS, SESSION_KEY, from_state
from hoops_core import teams, win_probability as wp
from hoops_core.provider import NBAProvider, Sourced, default_provider
from hoops_core.season import eastern_today, season_for

LIVE_REFRESH_SECONDS = 25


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
    parts = [f"{name} {age_text(item)}{' (saved copy)' if item.stale else ''}" for name, item in items.items()]
    st.caption("Source: NBA stats · " + " · ".join(parts))
    if any(item.stale for item in items.values()):
        st.warning("The NBA feed is not answering, so some of this is the last copy we saved. Ages are shown above.")


def _pick_team(st: Any, profile: Any) -> None:
    order = sorted(teams.TEAMS, key=lambda t: teams.TEAMS[t]["name"])
    chosen = st.selectbox("Your team", order, index=order.index(profile.team), key="companion_team",
                          format_func=lambda t: teams.TEAMS[t]["name"])
    if chosen != profile.team:
        profile.team = chosen


def _player_line(p: dict) -> str:
    gp = p["GP"] or 1
    shot = f", {p['FGM'] / p['FGA']:.0%} shooting" if p["FGA"] else ""
    return (f"**{p['name']}** ({p['team']}): {p['PTS'] / gp:.1f} points, {p['REB'] / gp:.1f} rebounds, "
            f"{p['AST'] / gp:.1f} assists in {p['GP']} games{shot}")


def _box_table(side: dict) -> list[dict]:
    keep = ("name", "MIN", "PTS", "REB", "AST", "STL", "BLK", "TOV", "FGM", "FGA", "FG3M", "FTM", "PLUS_MINUS")
    names = {"name": "Player", "FG3M": "3PM", "PLUS_MINUS": "+/-"}
    return [{names.get(k, k): p[k] for k in keep} for p in side["players"] if p["MIN"]]


def _render_game_detail(st: Any, source: NBAProvider, schedule: list[dict], game: dict, team: str) -> None:
    pbp, box = source.play_by_play(game["game_id"]), source.box_score(game["game_id"])
    if not pbp.ok and not box.ok:
        st.caption("The box score and play-by-play for this game are not available from the feed yet.")
        return
    if pbp.ok:
        events = pbp.data
        expected = facts.pregame_estimate(schedule, game)["expected_margin"]
        st.markdown("#### How it was decided")
        home, away = teams.nickname(game["home"]["tricode"]), teams.nickname(game["away"]["tricode"])
        high_home, high_away = game_story.largest_leads(events)
        st.markdown(f"{briefing.plural(game_story.lead_changes(events), 'lead change')}. Biggest leads: "
                    f"{home} by {high_home}, {away} by {high_away}.")
        for s in game_story.turning_points(events, expected):
            a, b = s["start"], s["end"]
            gained = home if s["swing"] > 0 else away
            st.markdown(
                f"- **{game_story.clock_text(a['period'], a['clock_seconds'])} to "
                f"{game_story.clock_text(b['period'], b['clock_seconds'])}**: {gained} moved it from "
                f"{away} {a['away']}, {home} {a['home']} to {away} {b['away']}, {home} {b['home']} "
                f"({abs(s['swing']):.0%} swing in our estimate)")
        runs = sorted(game_story.scoring_runs(events), key=lambda r: -r["points"])[:3]
        if runs:
            st.markdown("Longest unanswered runs: " + "; ".join(
                f"{home if r['side'] == 'home' else away} {r['points']}-0 "
                f"({game_story.clock_text(r['period'], r['start'])})" for r in runs) + ".")
        track = game_story.probability_track(events, expected)
        mine = game["home"]["tricode"] == team
        st.markdown(f"**{teams.nickname(team)} chance of winning through the game** ({wp.LABEL})")
        st.line_chart(
            [{"Minutes played": round((2880 - wp.seconds_remaining(e["period"], e["clock_seconds"])) / 60
                                      + max(0, e["period"] - 4) * 5, 2),
              "Chance (%)": round(100 * (e["home_prob"] if mine else 1 - e["home_prob"]), 1)} for e in track],
            x="Minutes played", y="Chance (%)", height=220)
    if box.ok:
        st.markdown("#### Box score")
        for side in (box.data["home"], box.data["away"]):
            with st.expander(teams.TEAMS[side["tricode"]]["name"], expanded=side["tricode"] == team):
                st.dataframe(_box_table(side), hide_index=True, width="stretch")


def _render_briefing(st: Any, source: NBAProvider, team: str) -> None:
    now = datetime.now(timezone.utc)
    day = eastern_today(now)
    season = season_for(day)
    schedule, standings, board = source.schedule(season), source.standings(season), source.scoreboard(day)
    if not schedule.ok:
        st.error("We could not load the NBA schedule, and there is no saved copy yet. Try again in a minute.")
        return
    games = briefing.merge_board(schedule.data, board.data or [])
    brief = briefing.build(team, games, standings.data or [], now)
    st.subheader(brief.headline)
    if brief.mode == "live" and board.stale:
        st.warning(f"This score is {age_text(board)}. It may be behind the game.")
    for line in brief.lines:
        st.markdown(f"- {line.text}")
    if brief.keys:
        st.markdown("#### What wins games for them this season")
        for key in brief.keys:
            st.markdown(f"- {key}")
    if brief.mode == "postgame" and brief.game:
        _render_game_detail(st, source, games, brief.game, team)
    if any(line.kind == briefing.ESTIMATE for line in brief.lines):
        st.caption(f"{wp.LABEL}: our own model, from this season's scoring margins, home court, score and clock. "
                   "It does not know about injuries and is not betting advice.")
    freshness(st, {"scores": board, "schedule": schedule, "standings": standings})


def render_team_today(st: Any, *, provider: NBAProvider | None = None, network: bool = True) -> None:
    st.title("My Team Today")
    if not network:
        st.info("Lite mode is on, so live data is off. Turn it off in the sidebar to load your briefing.")
        return
    source = provider or default_provider()
    profile = from_state(st.session_state.get(SESSION_KEY), default_team=st.session_state.get("favorite_team"))
    _pick_team(st, profile)

    @st.fragment(run_every=LIVE_REFRESH_SECONDS)
    def live_block() -> None:
        _render_briefing(st, source, profile.team)

    live_block()

    st.divider()
    st.subheader("Your players")
    totals = source.player_totals(season_for(eastern_today()))
    if totals.ok:
        by_id = {p["player_id"]: p for p in totals.data}
        order = sorted(by_id, key=lambda i: (by_id[i]["team"] != profile.team, -by_id[i]["PTS"]))
        profile.players = st.multiselect(
            "Follow up to five players", order, default=[p for p in profile.players if p in by_id],
            max_selections=MAX_PLAYERS, key="companion_players",
            format_func=lambda i: f"{by_id[i]['name']} ({by_id[i]['team']})")
        for pid in profile.players:
            st.markdown(f"- {_player_line(by_id[pid])}")
        freshness(st, {"player stats": totals})
    else:
        st.caption("Player stats are not available right now.")
    st.session_state[SESSION_KEY] = profile.to_state()


def render_franchise_climb(st: Any, team_name: str, *, provider: NBAProvider | None = None) -> None:
    """Official franchise totals: rank, who is next, and how far away."""
    team = teams.resolve(team_name)
    if not team:
        return
    source = provider or default_provider()
    st.markdown("### Official franchise rankings")
    left, right = st.columns(2)
    when = left.radio("Games", ("Playoffs", "Regular season"), horizontal=True, key="climb_when")
    stat = right.selectbox("Statistic", [s for s in legacy.STATS if s != "GP"], key="climb_stat",
                           format_func=lambda s: legacy.STATS[s].capitalize())
    table = source.franchise(team["id"], playoffs=when == "Playoffs")
    if not table.ok:
        st.caption("Official franchise totals are not available right now.")
        return
    board = legacy.leaderboard(table.data, stat)
    active = [r for r in board if r["active"] and r["total"]]
    if active:
        ids = [r["player_id"] for r in active]
        names = {r["player_id"]: r["name"] for r in active}
        pid = st.selectbox("Current player", ids, key=f"climb_player_{team['tricode']}", format_func=names.get)
        me = legacy.climb(table.data, pid, stat)
        c1, c2, c3 = st.columns(3)
        c1.metric("Franchise rank", f"No. {me['rank']}")
        c2.metric(legacy.STATS[stat].capitalize(), f"{me['total']:,}", f"{me['per_game']:.1f} per game",
                  delta_color="off", delta_arrow="off")
        c3.metric("Share of the record", f"{me['share_of_record']:.0%}")
        for t in me["next"]:
            away = f", about {briefing.plural(t['games_away'], 'game')} at his pace" if t["games_away"] else ""
            st.markdown(f"- {t['needed']:,} more to pass **{t['name']}** ({t['total']:,}, No. {t['rank']}){away}")
        if not me["next"]:
            st.markdown(f"- {me['name']} holds the franchise record.")
    st.dataframe([{"Rank": r["rank"], "Player": r["name"], legacy.STATS[stat].capitalize(): r["total"],
                   "Games": r["games"], "Current": "Yes" if r["active"] else ""} for r in board[:15]],
                 hide_index=True, width="stretch")
    if since := legacy.RECORDED_SINCE.get(stat):
        st.caption(f"The league began recording {legacy.STATS[stat]} in {since}, so earlier players are missing.")
    freshness(st, {"franchise totals": table})
