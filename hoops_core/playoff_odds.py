"""Playoff chances by simulating the rest of the regular season, the play-in and the playoffs.

Our own estimate, built on the same model as the in-game estimate (hoops_core/win_probability.py): team strength
is this season's average margin, pulled toward zero early on, plus home court. Each simulated season also draws
each team's true strength around that rating, so early-season numbers stay appropriately unsure.

Ties in the standings are broken at random. The NBA uses head-to-head and division records first, so close races
can come out differently. How this was checked: docs/2027/PLAYOFF_ODDS.md.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from hoops_core import win_probability as wp
from hoops_core.teams import TEAMS

SIMULATIONS = 4000
CONFERENCES = ("East", "West")


def _ratings(games: list[dict]) -> tuple[dict[str, float], dict[str, int], dict[str, int]]:
    margins: dict[str, list[int]] = defaultdict(list)
    wins: dict[str, int] = defaultdict(int)
    for g in games:
        if g["type"] != "regular" or g["status"] != "final" or g["home"]["score"] is None:
            continue
        h, a = g["home"]["tricode"], g["away"]["tricode"]
        if h not in TEAMS or a not in TEAMS:
            continue
        m = g["home"]["score"] - g["away"]["score"]
        margins[h].append(m)
        margins[a].append(-m)
        wins[h if m > 0 else a] += 1
    return ({t: wp.rating(margins[t]) for t in TEAMS}, {t: len(margins[t]) for t in TEAMS}, dict(wins))


def _game_chance(strength: np.ndarray, home: np.ndarray, away: np.ndarray, edge: float = wp.HOME_EDGE) -> np.ndarray:
    return 0.5 * (1 + _erf((strength[..., home] - strength[..., away] + edge) / (wp.MARGIN_SD * np.sqrt(2))))


def _erf(x: np.ndarray) -> np.ndarray:
    # Abramowitz and Stegun 7.1.26: accurate to 1.5e-7, which is far finer than this model
    sign = np.sign(x)
    x = np.abs(x)
    t = 1 / (1 + 0.3275911 * x)
    y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * np.exp(-x * x)
    return sign * y


def _beats(rng: np.random.Generator, strength: np.ndarray, rows: np.ndarray, a: np.ndarray, b: np.ndarray,
           games: int) -> np.ndarray:
    """Does team a beat team b? One game at a's home, or a best-of-seven with a at home in games 1, 2, 5 and 7."""
    gap = strength[rows, a] - strength[rows, b]
    home = 0.5 * (1 + _erf((gap + wp.HOME_EDGE) / (wp.MARGIN_SD * np.sqrt(2))))
    if games == 1:
        return rng.random(len(rows)) < home
    away = 0.5 * (1 + _erf((gap - wp.HOME_EDGE) / (wp.MARGIN_SD * np.sqrt(2))))
    won = np.zeros(len(rows), dtype=int)
    for at_home in (True, True, False, False, True, False, True):
        won += rng.random(len(rows)) < (home if at_home else away)
    return won >= 4  # playing all seven games gives the same chances as stopping at four wins


def _series(rng: np.random.Generator, strength: np.ndarray, wins: np.ndarray, rows: np.ndarray, x: np.ndarray,
            y: np.ndarray) -> np.ndarray:
    """Winner of a best-of-seven. The team with more wins has home court (ties: x)."""
    a = np.where(wins[rows, x] >= wins[rows, y], x, y)
    b = np.where(a == x, y, x)
    return np.where(_beats(rng, strength, rows, a, b, 7), a, b)


def simulate(games: list[dict], *, sims: int = SIMULATIONS, seed: int = 2027, play_in: bool = True) -> dict[str, dict]:
    """Chances for every team: ``top6``, ``playoffs`` (top 6 or through the play-in), ``seed1`` and ``title``.

    ``games`` is the whole season schedule. Returns {} when no regular-season games are left to play.
    ``play_in``: False for seasons before 2020-21, when the top eight went straight to the playoffs.
    """
    run = _run(games, sims, seed, play_in)
    if run is None:
        return {}
    index, home, away = run["index"], run["home"], run["away"]
    top6, made, seed1, title = run["top6"], run["made"], run["seed1"], run["title"]
    return {t: {"top6": float(top6[:, i].mean()), "playoffs": float(made[:, i].mean()),
                "seed1": float(seed1[:, i].mean()), "title": float(title[:, i].mean()),
                "games_left": int((home == i).sum() + (away == i).sum())} for t, i in index.items()}


def swings(games: list[dict], game_ids: list[str], *, sims: int = SIMULATIONS, seed: int = 2027,
           play_in: bool = True) -> dict[str, dict]:
    """What each of these unplayed games means: every team's playoff and title chances if the home team wins and
    if the away team wins, read from the same simulated seasons as ``simulate`` (so no extra simulation, and the
    two cases average back to today's chance). ``se`` is each team's standard error of the playoff-chance
    difference between the two cases; only a difference larger than twice it is worth reporting."""
    run = _run(games, sims, seed, play_in)
    if run is None:
        return {}
    wanted, out = set(game_ids), {}
    for j, g in enumerate(run["left"]):
        if g.get("game_id") not in wanted:
            continue
        hw = run["home_won"][:, j]
        n_home, n_away = int(hw.sum()), int((~hw).sum())
        if not n_home or not n_away:
            continue
        made, title = run["made"], run["title"]
        p_home, p_away = made[hw].mean(axis=0), made[~hw].mean(axis=0)
        se = np.sqrt(p_home * (1 - p_home) / n_home + p_away * (1 - p_away) / n_away)
        t_home, t_away = title[hw].mean(axis=0), title[~hw].mean(axis=0)
        out[g["game_id"]] = {
            "home": g["home"]["tricode"], "away": g["away"]["tricode"], "home_share": n_home / sims,
            "if_home": {t: float(p_home[i]) for t, i in run["index"].items()},
            "if_away": {t: float(p_away[i]) for t, i in run["index"].items()},
            "se": {t: float(se[i]) for t, i in run["index"].items()},
            "title_if_home": {t: float(t_home[i]) for t, i in run["index"].items()},
            "title_if_away": {t: float(t_away[i]) for t, i in run["index"].items()}}
    return out


def _run(games: list[dict], sims: int, seed: int, play_in: bool) -> dict | None:
    rating, played, wins_now = _ratings(games)
    left = [g for g in games if g["type"] == "regular" and g["status"] != "final" and not g.get("postponed")
            and g["home"]["tricode"] in TEAMS and g["away"]["tricode"] in TEAMS]
    if not left or not any(played.values()):
        return None
    names = sorted(TEAMS)
    index = {t: i for i, t in enumerate(names)}
    rng = np.random.default_rng(seed)
    base = np.array([rating[t] for t in names])
    spread = np.array([wp.MARGIN_SD / np.sqrt(played[t] + wp.SHRINK_GAMES) for t in names])
    strength = base + rng.standard_normal((sims, len(names))) * spread
    home = np.array([index[g["home"]["tricode"]] for g in left])
    away = np.array([index[g["away"]["tricode"]] for g in left])
    home_won = rng.random((sims, len(left))) < _game_chance(strength, home, away)
    wins = np.tile(np.array([wins_now.get(t, 0) for t in names], dtype=float), (sims, 1))
    np.add.at(wins.T, home, home_won.T)
    np.add.at(wins.T, away, ~home_won.T)
    order_key = wins + rng.random(wins.shape) * 0.5  # random tie-breaks

    rows = np.arange(sims)
    top6 = np.zeros((sims, len(names)), bool)
    made = np.zeros((sims, len(names)), bool)
    seed1 = np.zeros((sims, len(names)), bool)
    title = np.zeros((sims, len(names)), bool)
    champions = []
    for conference in CONFERENCES:
        members = np.array([index[t] for t in names if TEAMS[t]["conference"] == conference])
        ranked = members[np.argsort(-order_key[:, members], axis=1)]  # [sims, 15], best first
        s = [ranked[:, k] for k in range(10)]
        for k in range(6):
            top6[rows, s[k]] = True
            made[rows, s[k]] = True
        seed1[rows, s[0]] = True
        # Play-in: 7 hosts 8 for the 7th seed; 9 hosts 10; the 7-8 loser hosts that winner for the 8th seed.
        if play_in:
            w78 = _beats(rng, strength, rows, s[6], s[7], 1)
            seven, loser78 = np.where(w78, s[6], s[7]), np.where(w78, s[7], s[6])
            w910 = np.where(_beats(rng, strength, rows, s[8], s[9], 1), s[8], s[9])
            eight = np.where(_beats(rng, strength, rows, loser78, w910, 1), loser78, w910)
        else:
            seven, eight = s[6], s[7]
        made[rows, seven] = True
        made[rows, eight] = True
        seeds = [s[0], s[1], s[2], s[3], s[4], s[5], seven, eight]
        # 1-8 and 4-5 meet in the second round, as do 2-7 and 3-6.
        first = [_series(rng, strength, wins, rows, seeds[i], seeds[j]) for i, j in ((0, 7), (3, 4), (1, 6), (2, 5))]
        second = [_series(rng, strength, wins, rows, first[0], first[1]), _series(rng, strength, wins, rows, first[2], first[3])]
        champions.append(_series(rng, strength, wins, rows, second[0], second[1]))
    title[rows, _series(rng, strength, wins, rows, champions[0], champions[1])] = True
    return {"index": index, "left": left, "home": home, "away": away, "home_won": home_won,
            "top6": top6, "made": made, "seed1": seed1, "title": title}


def percent(p: float) -> str:
    """Never "100%" or "0%" for something that has not happened yet."""
    return "over 99%" if p > 0.99 else "under 1%" if p < 0.01 else f"{p:.0%}"
