"""The playoff bracket from results: every series, who meets whom next, series and title chances, and which other
results help the fan's team.

Halves come from the first round: the 1-8 and 4-5 winners meet, as do the 2-7 and 3-6 winners. A series' place is
read from the better regular-season seed in it, which works for any data supplier. Seeds tied on record can be ordered
differently from the NBA's tie-breaks; that only matters if two tied teams sit in different halves.
Chances use the same model as the in-game estimate (hoops_core/win_probability.py). They are our estimates.
"""

from __future__ import annotations

import random
from collections import defaultdict
from functools import lru_cache

from hoops_core import win_probability as wp

HOME_GAMES = (True, True, False, False, True, False, True)  # for the team with home court
HALF = {1: "a", 4: "a", 5: "a", 8: "a", 2: "b", 3: "b", 6: "b", 7: "b"}


ROUNDS = {1: "First round", 2: "Conference semifinals", 3: "Conference finals", 4: "NBA Finals"}


def bracket_rows(games: list[dict], standings: list[dict]) -> list[dict]:
    """One row per series for the bracket view: where it stands and, while it is open, each side's chance."""
    from hoops_core.teams import nickname

    rating = ratings(games)
    rows = []
    for s in series_list(games, standings):
        a, b = sorted(s["teams"], key=lambda t: (-s["wins"][t], t != s["home"]))
        wa, wb = s["wins"][a], s["wins"][b]
        if s["winner"]:
            state, chance = f"{nickname(s['winner'])} won {max(wa, wb)}-{min(wa, wb)}", None
        else:
            state = f"Tied {wa}-{wb}" if wa == wb else f"{nickname(a)} lead {wa}-{wb}"
            chance = series_chance(a, b, wa, wb, s["home"] == a, rating)
        rows.append({"round": s["round"], "conference": s["conference"], "teams": (a, b), "state": state,
                     "chance": chance, "leader": a, "wins": (wa, wb), "winner": s["winner"]})
    return rows


def ratings(games: list[dict]) -> dict[str, float]:
    margins: dict[str, list[int]] = defaultdict(list)
    for g in games:
        if g["type"] == "regular" and g["status"] == "final" and g["home"]["score"] is not None:
            m = g["home"]["score"] - g["away"]["score"]
            margins[g["home"]["tricode"]].append(m)
            margins[g["away"]["tricode"]].append(-m)
    return {t: wp.rating(ms) for t, ms in margins.items()}


def series_list(games: list[dict], standings: list[dict]) -> list[dict]:
    """Every playoff series so far, with round, conference and half."""
    seed = {r["tricode"]: r["rank"] for r in standings}
    conf = {r["tricode"]: r["conference"] for r in standings}
    by_pair: dict[tuple, list[dict]] = defaultdict(list)
    for g in sorted((g for g in games if g["type"] == "playoffs"), key=lambda g: (g["date"], g["game_id"])):
        by_pair[tuple(sorted((g["home"]["tricode"], g["away"]["tricode"])))].append(g)
    out, played = [], defaultdict(int)
    for pair, gs in sorted(by_pair.items(), key=lambda kv: kv[1][0]["date"]):
        wins = {t: 0 for t in pair}
        for g in gs:
            if g["status"] == "final" and g["home"]["score"] is not None:
                wins[g["home"]["tricode"] if g["home"]["score"] > g["away"]["score"] else g["away"]["tricode"]] += 1
        rnd = 1 + max(played[t] for t in pair)
        for t in pair:
            played[t] = rnd
        top = min(pair, key=lambda t: seed.get(t, 99))
        winner = next((t for t in pair if wins[t] >= 4), None)
        out.append({"teams": pair, "wins": wins, "round": rnd, "winner": winner, "home": top,
                    "conference": conf.get(top, "") if rnd < 4 else "Finals",
                    "half": HALF.get(seed.get(top, 0), "?") if rnd == 1 else None})
    for s in out:  # later rounds take the half of the first-round series their teams came from
        if s["round"] == 2:
            s["half"] = next((x["half"] for x in out if x["round"] == 1 and x["winner"] in s["teams"]), None)
    return out


def game_chance(a: str, b: str, a_home: bool, rating: dict[str, float]) -> float:
    """Chance ``a`` wins one game, at home or away."""
    ra, rb = rating.get(a, 0.0), rating.get(b, 0.0)
    if a_home:
        return wp.home_win_probability(wp.expected_margin(ra, rb))
    return 1 - wp.home_win_probability(wp.expected_margin(rb, ra))


def series_chance(a: str, b: str, wins_a: int, wins_b: int, a_has_home: bool, rating: dict[str, float]) -> float:
    """Chance ``a`` wins a best-of-seven from ``wins_a``-``wins_b``, with home court as in the NBA's 2-2-1-1-1."""
    home_p = game_chance(a, b, True, rating)
    away_p = game_chance(a, b, False, rating)

    @lru_cache(maxsize=None)
    def go(x: int, y: int) -> float:
        if x == 4:
            return 1.0
        if y == 4:
            return 0.0
        at_home = HOME_GAMES[x + y] == a_has_home
        p = home_p if at_home else away_p
        return p * go(x + 1, y) + (1 - p) * go(x, y + 1)

    return go(wins_a, wins_b)


def round_chances(games: list[dict], standings: list[dict], sims: int = 3000, seed: int = 7) -> dict[str, list[float]]:
    """Each team's chance of winning round 1, 2, 3 and the Finals (so the last number is the title), simulated from
    the bracket as it stands; a round already won counts as certain. Empty if the bracket is incomplete."""
    series = series_list(games, standings)
    if len([s for s in series if s["round"] == 1]) != 8:
        return {}
    return _simulate(series, ratings(games), standings, sims, seed)


def _simulate(series: list[dict], rating: dict, standings: list[dict], sims: int, seed: int) -> dict[str, list[float]]:
    seeds = {r["tricode"]: r["rank"] for r in standings}
    wins = {r["tricode"]: r["wins"] for r in standings}
    rng, won = random.Random(seed), defaultdict(lambda: [0, 0, 0, 0])
    first = [i for i, s in enumerate(series) if s["round"] == 1]
    for _ in range(sims):
        alive = []
        for i in first:
            s = series[i]
            alive.append(_play(s["teams"], s["wins"], s["home"], rating, rng))
        for t in alive:
            won[t][0] += 1
        for rnd in (2, 3, 4):
            meeting = _meetings(series, alive, rnd, seeds)
            nxt = []
            for a, b in meeting:
                known = next((s for s in series if s["round"] == rnd and set(s["teams"]) == {a, b}), None)
                home = a if (wins.get(a, 0), -seeds.get(a, 99)) >= (wins.get(b, 0), -seeds.get(b, 99)) else b
                nxt.append(_play((a, b), known["wins"] if known else {a: 0, b: 0}, home, rating, rng))
            alive = nxt
            for t in alive:
                won[t][rnd - 1] += 1
    teams = {t for s in series if s["round"] == 1 for t in s["teams"]}
    return {t: [n / sims for n in won[t]] for t in teams}


def rooting_guide(games: list[dict], standings: list[dict], team: str, sims: int = 1000,
                  seed: int = 11) -> list[dict]:
    """For every open series ``team`` is not in: its title chance if each side wins, biggest difference first.
    Every outcome is simulated with the same random numbers, so a difference comes from the result, not chance."""
    series = series_list(games, standings)
    if len([s for s in series if s["round"] == 1]) != 8:
        return []
    rating = ratings(games)
    base = _simulate(series, rating, standings, sims, seed).get(team, [0.0] * 4)
    if base[3] <= 0:
        return []
    out = []
    for i, s in enumerate(series):
        if s["winner"] or team in s["teams"]:
            continue
        a, b = s["teams"]
        chance = {}
        for w, other in ((a, b), (b, a)):
            forced = list(series)
            forced[i] = {**s, "wins": {w: 4, other: min(3, s["wins"].get(other, 0))}, "winner": w}
            chance[w] = _simulate(forced, rating, standings, sims, seed).get(team, [0.0] * 4)[3]
        best = a if chance[a] >= chance[b] else b
        out.append({"round": s["round"], "teams": (a, b), "wins": dict(s["wins"]), "root_for": best,
                    "if": chance, "now": base[3], "swing": abs(chance[a] - chance[b])})
    return sorted(out, key=lambda r: -r["swing"])


def title_chances(games: list[dict], standings: list[dict], sims: int = 3000, seed: int = 7) -> dict[str, float]:
    """Each team's chance of winning the title from the bracket as it stands. Empty if the bracket is incomplete."""
    return {t: r[3] for t, r in round_chances(games, standings, sims, seed).items() if r[3] > 0}


def _meetings(series: list[dict], alive: list[str], rnd: int, seeds: dict[str, int]) -> list[tuple]:
    """Pair this round's survivors by the bracket: halves in round 2, conferences in round 3, then the Finals."""
    first = [s for s in series if s["round"] == 1]
    where = {}
    for s in first:
        for t in s["teams"]:
            where[t] = (s["conference"], s["half"])
    if rnd == 2:
        keys = [(c, h) for c in ("East", "West") for h in ("a", "b")]
        return [tuple(t for t in alive if where.get(t) == k) for k in keys]
    if rnd == 3:
        return [tuple(t for t in alive if where.get(t, ("",))[0] == c) for c in ("East", "West")]
    return [tuple(alive)]


def _play(teams: tuple, wins: dict, home: str, rating: dict, rng: random.Random) -> str:
    a, b = teams
    x, y = wins.get(a, 0), wins.get(b, 0)
    draws = [rng.random() for _ in range(7)]  # always seven, so every series uses the same random numbers whatever
    k = 0                                     # happened before it (lets the rooting guide compare outcomes fairly)
    while x < 4 and y < 4:
        at_home_a = HOME_GAMES[x + y] == (home == a)
        if draws[k] < game_chance(a, b, at_home_a, rating):
            x += 1
        else:
            y += 1
        k += 1
    return a if x == 4 else b


def rooting(games: list[dict], standings: list[dict], team: str) -> list[str]:
    """Which other result helps ``team``: who it would rather meet next, and why. Facts and labelled estimates."""
    from hoops_core.teams import nickname

    series = series_list(games, standings)
    mine = next((s for s in reversed(series) if team in s["teams"]), None)
    if not mine or (mine["winner"] and mine["winner"] != team) or mine["round"] >= 4:
        return []
    rnd, rating = mine["round"], ratings(games)
    if rnd == 1:
        here = next((s for s in series if s["round"] == 1 and s is not mine and s["conference"] == mine["conference"]
                     and s["half"] == mine["half"]), None)
    elif rnd == 2:
        here = next((s for s in series if s["round"] == 2 and s is not mine and s["conference"] == mine["conference"]), None)
    else:
        here = next((s for s in series if s["round"] == 3 and s is not mine), None)
    if not here:
        return []
    x, y = here["teams"]
    if here["winner"]:
        loser = y if here["winner"] == x else x
        w = here["wins"]
        return [f"Next opponent if the {nickname(team)} advance: the {nickname(here['winner'])}, who beat the "
                f"{nickname(loser)} {max(w.values())}-{min(w.values())}."]
    seeds = {r["tricode"]: r["rank"] for r in standings}
    chance = {}
    for opp in (x, y):
        home = team if seeds.get(team, 99) <= seeds.get(opp, 99) else opp
        chance[opp] = series_chance(team, opp, 0, 0, home == team, rating)
    better, worse = sorted((x, y), key=lambda t: -chance[t])
    state = here["wins"]
    lead = (f"the {nickname(max(state, key=state.get))} lead {max(state.values())}-{min(state.values())}"
            if len(set(state.values())) > 1 else f"level at {state[x]}-{state[y]}")
    out = [f"Next round: the winner of {nickname(x)} vs {nickname(y)} ({lead})."]
    if abs(chance[better] - chance[worse]) >= 0.03:
        out.append(f"{wp.LABEL}: the {nickname(team)} would be {chance[better]:.0%} to win a series against the "
                   f"{nickname(better)} and {chance[worse]:.0%} against the {nickname(worse)}, so a {nickname(better)} "
                   "win helps.")
    out.append("A long series helps too: every extra game is more wear for whoever comes through.")
    return out


def game_stakes(games: list[dict], standings: list[dict], team: str, sims: int = 1000, seed: int = 11) -> dict | None:
    """What ``team``'s next game in its open series means: the series score, its chance to win the series and its
    title chance after a win and after a loss, with the same random numbers in both cases (so the difference comes
    from the result). None when the team has no open series or the bracket is incomplete."""
    series = series_list(games, standings)
    if len([s for s in series if s["round"] == 1]) != 8:
        return None
    i = next((k for k, s in enumerate(series) if team in s["teams"] and not s["winner"]), None)
    if i is None:
        return None
    s = series[i]
    other = next(t for t in s["teams"] if t != team)
    w, o = s["wins"].get(team, 0), s["wins"].get(other, 0)
    rating, home = ratings(games), s["home"] == team
    out = {"round": s["round"], "opponent": other, "now": (w, o),
           "series_now": series_chance(team, other, w, o, home, rating)}
    for key, (a, b) in (("win", (w + 1, o)), ("loss", (w, o + 1))):
        forced = list(series)
        forced[i] = {**s, "wins": {team: a, other: b},
                     "winner": team if a == 4 else other if b == 4 else None}
        out[key] = {"score": (a, b), "series": series_chance(team, other, a, b, home, rating),
                    "title": _simulate(forced, rating, standings, sims, seed).get(team, [0.0] * 4)[3]}
    out["title_now"] = _simulate(series, rating, standings, sims, seed).get(team, [0.0] * 4)[3]
    return out


def stakes_line(stake: dict, nick: str, opponent: str) -> str:
    """One sentence on what the next game means, for a fan of ``nick``."""
    def score(a: int, b: int) -> str:
        return f"lead {a}-{b}" if a > b else f"trail {a}-{b}" if a < b else f"are level at {a}-{b}"

    def pct(p: float) -> str:
        return "over 99%" if p > 0.99 else "under 1%" if p < 0.01 else f"{p:.0%}"

    win, loss = stake["win"], stake["loss"]
    first = ("the series is theirs" if win["score"][0] == 4 else
             f"they {score(*win['score'])} with a {pct(win['series'])} chance to take the series")
    second = ("they are out" if loss["score"][1] == 4 else
              f"they {score(*loss['score'])} and the chance drops to {pct(loss['series'])}")
    return (f"Our estimate: with a win against the {opponent}, {first} (title {pct(win['title'])}); "
            f"with a loss, {second} (title {pct(loss['title'])}).")
