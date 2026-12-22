"""What a trade does to both teams, in numbers."""

from __future__ import annotations

from fantasy.lineup import assign, roster_fits
from fantasy.rules import CATEGORIES, Settings
from fantasy.valuation import team_profile


def lineup_value(players: list[dict], settings: Settings) -> float:
    """Total value of the best starting lineup. The bench does not count."""
    starters = [s for s in settings.slots if s != "BN"]
    return round(sum(p["value"] for p in assign(players, starters, lambda p: p["value"]).values()), 2)


def suggest_moves(mine: list[dict], free: list[dict], settings: Settings, limit: int = 5) -> list[dict]:
    """Add/drop pairs that most improve the starting lineup (Baseball Explorer's personalised waiver advice).

    Only pairs that keep the roster legal and help by a clear margin are suggested; the best drop is chosen for each
    free agent, and each roster player is suggested as a drop at most once.
    """
    slots, now = list(settings.slots), lineup_value(mine, settings)
    close = 0.5 if settings.scoring == CATEGORIES else 1.5
    found = []
    for add in sorted(free, key=lambda p: -p["value"])[:40]:
        best = None
        for drop in sorted(mine, key=lambda p: p["value"])[:4]:
            after = [p for p in mine if p is not drop] + [add]
            if not roster_fits(after, slots):
                continue
            gain = round(lineup_value(after, settings) - now, 2)
            if gain > close and (best is None or gain > best["gain"]):
                best = {"add": add, "drop": drop, "gain": gain}
        if best:
            found.append(best)
    out, dropped = [], set()
    for move in sorted(found, key=lambda m: -m["gain"]):
        if move["drop"]["id"] not in dropped:
            dropped.add(move["drop"]["id"])
            out.append(move)
    return out[:limit]


def evaluate(mine: list[dict], theirs: list[dict], give: list[str], get: list[str], settings: Settings) -> dict:
    out = [p for p in mine if p["id"] in set(give)]
    back = [p for p in theirs if p["id"] in set(get)]
    my_after = [p for p in mine if p not in out] + back
    their_after = [p for p in theirs if p not in back] + out
    slots = list(settings.slots)
    result = {
        "legal": all(len(r) <= len(slots) and roster_fits(r, slots) for r in (my_after, their_after)),
        "my_change": round(lineup_value(my_after, settings) - lineup_value(mine, settings), 2),
        "their_change": round(lineup_value(their_after, settings) - lineup_value(theirs, settings), 2),
        "categories": {},
    }
    if settings.scoring == CATEGORIES:
        a, b = team_profile(mine, settings.categories), team_profile(my_after, settings.categories)
        result["categories"] = {c: round(b[c] - a[c], 2) for c in settings.categories}
    close = 0.5 if settings.scoring == CATEGORIES else 1.5
    me, them = result["my_change"], result["their_change"]
    result["verdict"] = (
        "Not allowed: a roster would not fit its slots" if not result["legal"]
        else "Helps both lineups" if me > close and them > close
        else "Helps you" if me > close
        else "Hurts your lineup" if me < -close
        else "About even for your lineup")
    return result


def trade_ideas(mine: list[dict], others: dict[str, list[dict]], settings: Settings, limit: int = 5) -> list[dict]:
    """Baseball's trade ideas: one-for-one trades that clearly help your best lineup, with each league team.

    Only players of similar standing are paired (nobody gives a star for a bench player), and every idea keeps both
    rosters legal. ``their_gain`` says what the trade does for the other team: an idea that also helps them by a
    clear margin is one a computer team would accept, and is marked ``fair``. Fair ideas come first.
    Returns [{team, give, get, my_gain, their_gain, fair, why}], at most ``limit``, at most two per team.
    """
    close = 0.5 if settings.scoring == CATEGORIES else 1.5
    slots, mine_now = list(settings.slots), lineup_value(mine, settings)
    profile = team_profile(mine, settings.categories) if settings.scoring == CATEGORIES and mine else {}
    weak = sorted(profile, key=profile.get)[:3]
    found = []
    for team, theirs in others.items():
        theirs_now, per_team = lineup_value(theirs, settings), []
        for give in mine:
            for get in theirs:
                if abs(give["value"] - get["value"]) > 3 * close:
                    continue
                my_after = [p for p in mine if p is not give] + [get]
                their_after = [p for p in theirs if p is not get] + [give]
                if not (roster_fits(my_after, slots) and roster_fits(their_after, slots)):
                    continue
                my_gain = round(lineup_value(my_after, settings) - mine_now, 2)
                if my_gain <= close:
                    continue
                their_gain = round(lineup_value(their_after, settings) - theirs_now, 2)
                helps = [c for c in weak if get.get("z", {}).get(c, 0) - give.get("z", {}).get(c, 0) > 0.5]
                why = (f"Helps where you are thin: {', '.join(helps)}." if helps else
                       f"{get['name']} fits your starting lineup better than {give['name']}.")
                per_team.append({"team": team, "give": give, "get": get, "my_gain": my_gain,
                                 "their_gain": their_gain, "fair": their_gain > close, "why": why})
        per_team.sort(key=lambda r: (not r["fair"], -(r["my_gain"] + min(r["their_gain"], r["my_gain"]))))
        found += per_team[:2]
    found.sort(key=lambda r: (not r["fair"], -r["my_gain"]))
    return found[:limit]
