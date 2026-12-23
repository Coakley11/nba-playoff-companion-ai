"""AMI, the fantasy assistant: answers questions from the numbers on hand.

Every answer is a list of facts worked out here. If AI writing is switched on the page may have them reworded; the
facts themselves never come from a language model.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from fantasy import draft as dr
from fantasy.rules import CATEGORIES, Settings
from fantasy.strategy import STRATEGIES
from fantasy.trades import evaluate, lineup_value
from fantasy.valuation import team_profile

LABELS = {"PTS": "points", "REB": "rebounds", "AST": "assists", "STL": "steals", "BLK": "blocks", "FG3M": "threes",
          "FG_PCT": "FG%", "FT_PCT": "FT%", "TOV": "turnovers"}
EXAMPLES = ("Who should I draft?", "What are my weak categories?", "Compare two players by name",
            "Who should I pick up?", "Should I trade one player for another?", "Which draft strategy works best?")


@dataclass
class Context:
    settings: Settings
    pool: list[dict]  # every valued player, best first
    mine: list[dict] = field(default_factory=list)
    rosters: dict[str, list[dict]] = field(default_factory=dict)  # other teams, by name
    draft: dict | None = None
    team_id: str = ""
    lab: dict | None = None  # your last strategy lab result (simulated)
    plans: dict = field(default_factory=dict)  # your saved strategies
    preferred: str = ""  # the strategy your next mock draft uses


def _strategy_answer(ctx: Context) -> list[str]:
    """From your own strategy lab runs and saved strategies. Simulated results are always called simulated."""
    from fantasy.strategy import name_of
    from fantasy.strategy_lab import why

    out = []
    if ctx.preferred:
        out.append(f"Your next mock draft uses: {name_of(ctx.preferred, ctx.plans)}.")
    rows = (ctx.lab or {}).get("rows") or []
    if not rows:
        return out + ["You have not run the strategy lab yet. Open Draft strategy and run it to compare strategies "
                      "over simulated seasons."]
    best = min(rows, key=lambda r: (r["finish"], -r["titles"]))
    margin = f" ± {best['margin']:g}" if best.get("margin") is not None else ""
    out.append(f"In your last strategy lab run ({ctx.lab['seasons']} simulated seasons), {best['name']} did best: "
               f"average place {best['finish']:g}{margin} of {ctx.lab['teams']}, playoffs {best['playoffs']:.0%}.")
    out.append(f"Why: {why(best, rows)}")
    out.append("These are simulated seasons from per-game averages: a guide to how strategies compare, not a promise.")
    return out


def _plain(text: str) -> str:
    flat = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", "", flat.replace("-", " "))


def find_players(question: str, pool: list[dict]) -> list[dict]:
    """Players named in the question, in the order named. A shared last name goes to the better player."""
    asked = f" {_plain(question)} "
    found: dict[int, dict] = {}
    for p in pool:  # best first
        name = _plain(p["name"])
        at = asked.find(f" {name} ")
        if at < 0:
            last = name.split()[-1]
            at = asked.find(f" {last} ") if len(last) > 3 else -1
            if at >= 0 and any(_plain(o["name"]).endswith(last) for o in found.values()):
                continue
        if at >= 0 and at not in found:
            found[at] = p
    return [found[k] for k in sorted(found)]


def describe(p: dict) -> str:
    s = p["stats"]
    return (f"{p['name']} ({p['team']}, {'/'.join(p['positions']) or 'position unknown'}) is No. {p['rank']} on the "
            f"board: {s['PTS']:.1f} points, {s['REB']:.1f} rebounds, {s['AST']:.1f} assists, {s['STL']:.1f} steals and "
            f"{s['BLK']:.1f} blocks a game over {p['GP']} games.")


def _strengths(players: list[dict], settings: Settings) -> tuple[list[str], list[str]]:
    profile = team_profile(players, settings.categories)
    order = sorted(profile, key=profile.get, reverse=True)
    return order[:3], order[-3:]


def _compare(a: dict, b: dict, ctx: Context) -> list[str]:
    better, other = (a, b) if a["value"] >= b["value"] else (b, a)
    out = [describe(a), describe(b)]
    if ctx.settings.scoring == CATEGORIES:
        wins = [LABELS[c] for c in ctx.settings.categories if better["z"][c] > other["z"][c]]
        out.append(f"{better['name']} rates higher overall and is better in {len(wins)} of "
                   f"{len(ctx.settings.categories)} categories: {', '.join(wins)}.")
    else:
        out.append(f"{better['name']} averages {better['points']:.1f} fantasy points to {other['points']:.1f} "
                   f"for {other['name']}.")
    return out


def answer(question: str, ctx: Context) -> list[str]:
    q, named = _plain(question), find_players(question, ctx.pool)
    mine_ids = {p["id"] for p in ctx.mine}

    if re.search(r"\b(strateg\w*|lab|punt\w*)\b", q):
        return _strategy_answer(ctx)

    if re.search(r"\btrade\b", q):
        give = [p for p in named if p["id"] in mine_ids]
        get = [p for p in named if p["id"] not in mine_ids]
        if not give or not get:
            return ["Name at least one player on your team and one on another team, and I will compare the two sides."]
        for owner, roster in ctx.rosters.items():
            if {p["id"] for p in get} <= {p["id"] for p in roster}:
                r = evaluate(ctx.mine, roster, [p["id"] for p in give], [p["id"] for p in get], ctx.settings)
                out = [f"{r['verdict']}.", f"Your best lineup would change by {r['my_change']:+.1f} in value, and "
                                           f"{owner}'s by {r['their_change']:+.1f}."]
                moved = sorted(r["categories"].items(), key=lambda kv: kv[1])
                if moved and moved[-1][1] > 0:
                    out.append(f"You gain most in {LABELS[moved[-1][0]]}.")
                if moved and moved[0][1] < 0:
                    out.append(f"You lose most in {LABELS[moved[0][0]]}.")
                return out
        return ["Those players are not all on one other team, so that trade is not possible."]

    if len(named) >= 2:
        return _compare(named[0], named[1], ctx)

    if re.search(r"\b(draft|pick next|take next|next pick|on the clock)\b", q) and ctx.draft:
        if ctx.draft["status"] == dr.COMPLETE:
            return ["The draft is over. Ask about pickups, trades or your weak categories."]
        from fantasy.strategy import resolve

        plan = resolve(ctx.draft.get("strategies", {}).get(ctx.team_id, "balanced"), ctx.draft.get("custom_strategies"))
        recs = dr.recommend(ctx.draft, ctx.team_id, 3)
        return [f"For your {plan['name'].lower()} plan I would take {recs[0]['player']['name']}: "
                f"{'; '.join(recs[0]['reasons'])}.",
                *(f"Next best is {r['player']['name']}: {'; '.join(r['reasons'])}." for r in recs[1:])] if recs else [
                "No available player fits your open roster spots."]

    if re.search(r"\b(weak|weakness|weaknesses|strong|strengths?|need|needs|categories|category)\b", q):
        if not ctx.mine:
            return ["You do not have any players yet."]
        if ctx.settings.scoring != CATEGORIES:
            return [f"This is a points league, so categories do not matter. Your best lineup is worth "
                    f"{lineup_value(ctx.mine, ctx.settings):.1f} fantasy points a game day."]
        strong, weak = _strengths(ctx.mine, ctx.settings)
        return [f"Strongest: {', '.join(LABELS[c] for c in strong)}.", f"Thinnest: {', '.join(LABELS[c] for c in weak)}."]

    if re.search(r"\b(pick up|pickup|pickups|add|waiver|waivers|free agents?|drop|stream)\b", q):
        taken = mine_ids | {p["id"] for r in ctx.rosters.values() for p in r}
        free = [p for p in ctx.pool if p["id"] not in taken]
        if not ctx.mine or not free:
            return ["There is nobody to suggest until your league has rosters."]
        worst = min(ctx.mine, key=lambda p: p["value"])
        better = [p for p in free if p["value"] > worst["value"]][:3]
        if not better:
            return [f"No free agent rates above {worst['name']}, your lowest-rated player. I would keep your roster as it is."]
        out = [f"The best available player is {better[0]['name']}, No. {better[0]['rank']} on the board. "
               f"Your lowest-rated player is {worst['name']}, No. {worst['rank']}."]
        if ctx.settings.scoring == CATEGORIES:
            for c in _strengths(ctx.mine, ctx.settings)[1]:
                p = max(free[:60], key=lambda p: p["z"][c])
                out.append(f"For {LABELS[c]}, look at {p['name']}.")
        return out

    if named:
        p = named[0]
        out = [describe(p)]
        if ctx.settings.scoring == CATEGORIES:
            best = sorted(ctx.settings.categories, key=lambda c: -p["z"][c])
            out.append(f"Best categories: {', '.join(LABELS[c] for c in best[:3])}. Weakest: {LABELS[best[-1]]}.")
        return out
    return ["I can help with these: " + " ".join(EXAMPLES)]
