"""The personalised briefing. Each line states a fact from the feed or is marked as our estimate."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from companion import facts, game_story
from hoops_core import comebacks
from hoops_core import win_probability as wp
from hoops_core.season import EASTERN, eastern_today, season_phase
from hoops_core.teams import nickname

FACT, ESTIMATE = "fact", "estimate"


@dataclass
class Line:
    text: str
    kind: str = FACT


@dataclass
class Briefing:
    mode: str  # live | postgame | pregame | off_day | offseason | no_games
    headline: str
    lines: list[Line] = field(default_factory=list)
    keys: list[str] = field(default_factory=list)
    game: dict | None = None
    home_prob: float | None = None

    def add(self, text: str, kind: str = FACT) -> None:
        self.lines.append(Line(text, kind))


def plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def tip_text(game: dict) -> str:
    t = game["tip_utc"].astimezone(EASTERN)
    return f"{t:%a %b} {t.day}, {t.hour % 12 or 12}:{t:%M} {t:%p} ET"


def _record(text: str) -> tuple[int, int] | None:
    try:
        won, lost = (int(x) for x in text.split("-"))
        return won, lost
    except ValueError:
        return None


def keys_to_victory(row: dict, minimum: int = 5) -> list[str]:
    """Which battles track this team's wins most closely, from its own season record."""
    found = []
    for battle, text in (row.get("when") or {}).items():
        when = _record(text)
        if not when:
            continue
        other = (row["wins"] - when[0], row["losses"] - when[1])
        if sum(when) < minimum or sum(other) < minimum or min(other) < 0:
            continue
        gap = when[0] / sum(when) - other[0] / sum(other)
        if gap > 0:
            found.append((gap, f"{when[0]}-{when[1]} when it {battle}, {other[0]}-{other[1]} otherwise."))
    return [text for _, text in sorted(found, reverse=True)]


def pick_game(games: list[dict], team: str, now: datetime) -> tuple[str, dict | None]:
    """The game to talk about now, and how."""
    mine = [g for g in games if facts.involves(g, team) and g["type"] != "all_star"]
    live = [g for g in mine if g["status"] == "live"]
    if live:
        return "live", live[0]
    today = eastern_today(now)
    ahead = facts.upcoming(mine, team, now)
    if ahead and ahead[0]["tip_utc"] - now < timedelta(hours=14):
        return "pregame", ahead[0]
    done = [g for g in mine if g["status"] == "final" and g["date"] and today - g["date"] <= timedelta(days=1)]
    if done:
        return "postgame", max(done, key=lambda g: (g["date"], g["game_id"]))
    return ("off_day", ahead[0]) if ahead else ("no_games", None)


def merge_board(schedule: list[dict], board: list[dict]) -> list[dict]:
    """The schedule with today's scoreboard laid over it: the board is minutes fresher.

    A game the schedule copy calls live but the board does not list was live when that copy was made. Its score is
    old, so it is neither live nor final until the schedule is read again."""
    fresh = {g["game_id"]: g for g in board}
    return [{**g, **{k: v for k, v in fresh[g["game_id"]].items() if v is not None}} if g["game_id"] in fresh
            else {**g, "status": "unsettled"} if g["status"] == "live" else g for g in schedule]


def _form_lines(out: Briefing, rows: list[dict], team: str) -> None:
    f, nick = facts.form(rows), nickname(team)
    if not f["games"]:
        return
    out.add(f"The {nick} are {f['wins']}-{f['losses']} over their last {f['games']}, scoring "
            f"{f['avg_for']:.1f} and allowing {f['avg_against']:.1f}.")
    if abs(f["streak"]) >= 2:
        out.add(f"They have {'won' if f['streak'] > 0 else 'lost'} {abs(f['streak'])} in a row.")


def _outlook_lines(out: Briefing, standings: list[dict], team: str) -> None:
    o = facts.conference_outlook(standings, team)
    if not o:
        return
    row, conf = o["row"], "East" if o["row"]["conference"] == "East" else "West"
    place = f"{row['wins']}-{row['losses']}, No. {row['rank']} in the {conf}"

    def games(x: float) -> str:
        return f"{abs(x):g} {'game' if abs(x) == 1 else 'games'}"

    if o["zone"] == "playoff":
        out.add(f"Playoff picture: {place}, {games(o['vs_six_line'])} clear of the play-in.")
    elif o["zone"] == "play_in":
        out.add(f"Playoff picture: {place}, in the play-in range and {games(o['vs_six_line'])} behind the "
                "last automatic spot.")
    else:
        out.add(f"Playoff picture: {place}, {games(o['vs_ten_line'])} behind the last play-in spot.")


def chance_text(p: float) -> str:
    """Never '100%' or '0%' for something that has not happened yet."""
    return "over 99%" if p > 0.99 else "under 1%" if p < 0.01 else f"{p:.0%}"


def _estimate_line(out: Briefing, team: str, home_prob: float, home: bool, detail: str) -> None:
    ours = home_prob if home else 1 - home_prob
    out.home_prob = home_prob
    out.add(f"{wp.LABEL}: {chance_text(ours)} chance the {nickname(team)} win{detail}.", ESTIMATE)


def _momentum_line(out: Briefing, team: str, home: bool, opp: str, events: list[dict]) -> None:
    swing = game_story.recent_swing(events)
    if not swing:
        return
    ours, theirs = (swing["home"], swing["away"]) if home else (swing["away"], swing["home"])
    span = f"{round(swing['seconds'] / 60)} minutes"
    nick = nickname(team)
    if ours - theirs >= 5:
        out.add(f"Momentum: the {nick} have won the last {span} of play {ours}-{theirs}.")
    elif theirs - ours >= 5:
        out.add(f"Momentum: the {opp} have won the last {span} of play {theirs}-{ours}. A stop matters here.")


def _comeback_lines(out: Briefing, team: str, opp: str, us: dict, them: dict, game: dict, chance: float,
                    counted: tuple[dict, str] | None = None) -> None:
    """For a team that is behind: how often this is overcome, said plainly."""
    done = min(3, game["period"] if game["clock_seconds"] == 0 and game["period"] <= 3 else game["period"] - 1)
    if done >= 1 and len(us["periods"]) >= done and len(them["periods"]) >= done:
        deficit = sum(them["periods"][:done]) - sum(us["periods"][:done])
        if deficit > 0 and (text := comebacks.sentence(done, deficit, counted)):
            out.add(text)
    nick = nickname(team)
    if chance >= 0.35:
        out.add(f"This is very much a game. The {nick} are one good stretch from the lead.", ESTIMATE)
    elif chance >= 0.10:
        out.add(f"The {nick} are up against it but not out of it. The next few minutes decide which.", ESTIMATE)
    else:
        out.add(f"Honestly, a {nick} win from here would be a rare comeback.", ESTIMATE)


def live_lines(out: Briefing, team: str, game: dict, expected: float, events: list[dict] | None = None,
               counted: tuple[dict, str] | None = None) -> None:
    us, them, home = facts.side_of(game, team)
    nick, opp = nickname(team), nickname(them["tricode"])
    lead = us["score"] - them["score"]
    state = "tied" if lead == 0 else f"up {lead}" if lead > 0 else f"down {-lead}"
    out.headline = f"{nick} {us['score']}, {opp} {them['score']}"
    if game["clock_seconds"] is None:  # between periods the feed sends no clock
        out.add(f"The {nick} are {state}. Status: {game['status_text']}.")
    else:
        left = wp.seconds_remaining(game["period"], game["clock_seconds"])
        chance = wp.home_win_probability(expected, lead=lead if home else -lead, seconds_left=left)
        _estimate_line(out, team, chance, home, f", {state} with {_minutes(left)} left")
        _momentum_line(out, team, home, opp, events or [])
        if lead < 0:
            _comeback_lines(out, team, opp, us, them, game, chance if home else 1 - chance, counted)
        if lead < 0 and left >= 60:
            out.add(f"What it takes: outscore the {opp} by {1 - lead} the rest of the way, about "
                    f"{(1 - lead) / (left / 60):.1f} points a minute better.")
        elif lead > 0 and left >= 60:
            out.add(f"What it takes: the {opp} need to be {(1 + lead) / (left / 60):.1f} points a minute better "
                    f"to catch up. Trading baskets favours the {nick}.")
    quarters = list(zip(us["periods"], them["periods"]))[: max(0, game["period"] - 1)]
    if quarters:
        best = max(range(len(quarters)), key=lambda i: quarters[i][0] - quarters[i][1])
        mine, theirs = quarters[best]
        if mine > theirs:
            out.add(f"Best stretch so far: the {nick} took {'Q' + str(best + 1) if best < 4 else 'overtime'} "
                    f"{mine}-{theirs}.")


def _minutes(seconds: float) -> str:
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}" if seconds >= 60 else f"{seconds:.1f} seconds"


def _series_line(out: Briefing, schedule: list[dict], team: str) -> bool:
    series = facts.playoff_series(schedule, team)
    if not series:
        return False
    s, nick = series[-1], nickname(team)
    opp, score = nickname(s["opponent"]), f"{max(s['wins'], s['losses'])}-{min(s['wins'], s['losses'])}"
    if s["over"]:
        out.add(f"{s['round'][0].upper() + s['round'][1:]}: the {nick} "
                f"{'beat' if s['wins'] > s['losses'] else 'lost to'} the {opp}, {score}.")
    elif s["wins"] == s["losses"]:
        out.add(f"{s['round'][0].upper() + s['round'][1:]}: the {nick} and {opp} are level at {score}.")
    else:
        lead = s["wins"] > s["losses"]
        need = 4 - max(s["wins"], s["losses"])
        out.add(f"{s['round'][0].upper() + s['round'][1:]}: the {nick if lead else opp} lead {score} and need "
                f"{need} more to go through.")
    return True


def season_review(team: str, games: list[dict], season: str) -> list[str]:
    """How a finished season went, from results."""
    regular = facts.results([g for g in games if g["type"] == "regular"], team)
    if not regular:
        return []
    nick, won = nickname(team), sum(r["margin"] > 0 for r in regular)
    best = max(regular, key=lambda r: r["margin"])
    lines = [f"The {nick} went {won}-{len(regular) - won} in {season}."]
    series = facts.playoff_series(games, team)
    for s in series:
        lines.append(f"{s['round'][0].upper() + s['round'][1:]}: {'beat' if s['wins'] > s['losses'] else 'lost to'} the "
                     f"{nickname(s['opponent'])} {max(s['wins'], s['losses'])}-{min(s['wins'], s['losses'])}.")
    if series and series[-1]["round"] == "NBA Finals" and series[-1]["wins"] == 4:
        lines[0] = f"The {nick} went {won}-{len(regular) - won} in {season} and won the NBA championship."
    if best["margin"] > 0:
        lines.append(f"Biggest win: {best['for']}-{best['against']} over the {nickname(best['opponent'])}.")
    return lines


def build(team: str, schedule: list[dict], standings: list[dict], now: datetime, *,
          events: list[dict] | None = None, last_season: tuple[str, list[dict]] | None = None,
          focus: dict | None = None, complete: bool = True) -> Briefing:
    """``events``: live scores so far, for momentum. ``last_season``: (name, games), used between seasons.
    ``focus``: talk about this game rather than the most timely one. ``complete``: False while ``schedule`` holds
    only today's games, when nothing may be said about the season."""
    if focus:
        mode, game = {"live": "live", "final": "postgame"}.get(focus["status"], "pregame"), focus
    else:
        mode, game = pick_game(schedule, team, now)
    nick = nickname(team)
    out = Briefing(mode, f"No {nick} games are on the schedule right now", game=game)
    rows = facts.results(schedule, team)
    row = next((r for r in standings if r["tricode"] == team), None)

    if game:
        us, them, home = facts.side_of(game, team)
        opp = nickname(them["tricode"])
        where = "vs" if home or game.get("neutral") else "at"
        counted = game["type"] in facts.COUNTED
        estimate = facts.pregame_estimate(schedule, game) if counted else None
        if mode == "live":
            live_lines(out, team, game, estimate["expected_margin"] if estimate else 0.0, events,
                       comebacks.count(schedule))
        elif mode == "postgame":
            margin = us["score"] - them["score"]
            out.headline = f"{nick} {'win' if margin > 0 else 'fall'}, {us['score']}-{them['score']} {where} the {opp}"
            if estimate:
                chance = estimate["home"] if home else 1 - estimate["home"]
                if margin > 0 and chance < 0.4:
                    out.add(f"An upset by our numbers: we gave the {nick} {chance:.0%} before tip-off.", ESTIMATE)
                elif margin < 0 and chance > 0.6:
                    out.add(f"One that got away: we gave the {nick} {chance:.0%} before tip-off.", ESTIMATE)
        else:
            soon = mode == "pregame"
            out.headline = f"{'Game day' if soon else 'Next up'}: {nick} {where} the {opp}, {tip_text(game)}"
            if estimate and estimate["sample"] >= 5:
                _estimate_line(out, team, estimate["home"], home, "")
            theirs = facts.form(facts.results(schedule, them["tricode"]))
            if theirs["games"]:
                out.add(f"The {opp} are {theirs['wins']}-{theirs['losses']} over their last {theirs['games']}, with an "
                        f"average margin of {theirs['avg_margin']:+.1f}.")
            met = [r for r in rows if r["opponent"] == them["tricode"]]
            if met and game["type"] != "playoffs":
                won = sum(r["margin"] > 0 for r in met)
                out.add(f"Season series: the {nick} {'lead' if won * 2 > len(met) else 'trail' if won * 2 < len(met) else 'are level'}"
                        f" {max(won, len(met) - won)}-{min(won, len(met) - won)}.")
            rest = facts.rest_days(rows, game["date"])
            if rest == 0:
                out.add(f"It is the second night of a back-to-back for the {nick}.")
            elif rest is not None and rest <= 7:
                out.add(f"The {nick} have {plural(rest, 'day')} off beforehand.")
        if row and mode in ("pregame", "off_day", "live"):
            out.keys = keys_to_victory(row)

    if not complete:
        if mode == "live":
            out.add("The season is still loading, so our estimate treats the two teams as equal for now.", ESTIMATE)
        if mode == "no_games":
            out.headline = f"The {nick} do not play today"
        return out
    phase = season_phase(eastern_today(now), schedule)
    if (not rows and mode != "live") or (mode == "no_games" and phase in ("offseason", "playoffs", "regular_complete")):
        _offseason(out, team, schedule, rows, now, last_season)
        return out
    if mode != "live":
        _form_lines(out, rows, team)
    in_playoffs = _series_line(out, schedule, team)
    if standings and not in_playoffs:
        _outlook_lines(out, standings, team)
    if mode == "postgame":
        ahead = facts.upcoming(schedule, team, now)
        if ahead:
            _, them, home = facts.side_of(ahead[0], team)
            out.add(f"Next: {'vs' if home else 'at'} the {nickname(them['tricode'])}, {tip_text(ahead[0])}.")
    return out


def _offseason(out: Briefing, team: str, schedule: list[dict], rows: list[dict], now: datetime,
               last_season: tuple[str, list[dict]] | None) -> None:
    """Between seasons, or after this team's last game: look back at what happened and ahead to what is known."""
    nick = nickname(team)
    if rows:
        out.mode, out.headline = "offseason", f"The {nick} season is over"
        year = min(g["date"] for g in schedule if g["type"] == "regular").year
        for text in season_review(team, schedule, f"{year}-{(year + 1) % 100:02d}"):
            out.add(text)
        return
    ahead = facts.upcoming([g for g in schedule if g["type"] == "regular"], team, now)
    if ahead:
        _, them, home = facts.side_of(ahead[0], team)
        days = (ahead[0]["date"] - eastern_today(now)).days
        out.mode = "offseason"
        out.headline = f"{plural(days, 'day')} until the {nick} season opener"
        out.add(f"Opening night: {'vs' if home else 'at'} the {nickname(them['tricode'])}, {tip_text(ahead[0])}.")
    if last_season:
        out.mode = "offseason"
        if not ahead:
            out.headline = f"{nick} offseason"
        for text in season_review(team, last_season[1], last_season[0]):
            out.add(text)
