"""Facts about a team, computed from the schedule. No text, no opinions."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from hoops_core import win_probability as wp

COUNTED = ("regular", "playoffs", "play_in")


def side_of(game: dict, tricode: str) -> tuple[dict, dict, bool]:
    """(this team, opponent, is_home)"""
    if game["home"]["tricode"] == tricode:
        return game["home"], game["away"], True
    return game["away"], game["home"], False


def involves(game: dict, tricode: str) -> bool:
    return tricode in (game["home"]["tricode"], game["away"]["tricode"])


def results(games: list[dict], tricode: str, before: date | None = None) -> list[dict]:
    """Finished regular-season and playoff games, oldest first, from this team's point of view."""
    out = []
    for g in games:
        if g["status"] != "final" or g["type"] not in COUNTED or not involves(g, tricode):
            continue
        if before and g["date"] >= before:
            continue
        us, them, home = side_of(g, tricode)
        if us["score"] is None or them["score"] is None:
            continue
        out.append({"game_id": g["game_id"], "date": g["date"], "opponent": them["tricode"], "home": home,
                    "for": us["score"], "against": them["score"], "margin": us["score"] - them["score"]})
    return sorted(out, key=lambda r: (r["date"], r["game_id"]))


def upcoming(games: list[dict], tricode: str, now: datetime) -> list[dict]:
    """Games not yet started, soonest first. Postponed and undated games are left out."""
    todo = [g for g in games if g["status"] == "scheduled" and involves(g, tricode) and not g["postponed"]
            and g["tip_utc"] and g["tip_utc"] > now - timedelta(hours=1)]
    return sorted(todo, key=lambda g: g["tip_utc"])


def form(rows: list[dict], last: int = 10) -> dict:
    recent = rows[-last:]
    streak = 0
    for r in reversed(rows):
        won = r["margin"] > 0
        if streak and won != (streak > 0):
            break
        streak += 1 if won else -1
    n = len(recent)
    return {
        "games": n,
        "wins": sum(r["margin"] > 0 for r in recent),
        "losses": sum(r["margin"] < 0 for r in recent),
        "avg_for": sum(r["for"] for r in recent) / n if n else None,
        "avg_against": sum(r["against"] for r in recent) / n if n else None,
        "avg_margin": sum(r["margin"] for r in recent) / n if n else None,
        "streak": streak,
    }


ROUNDS = ("first round", "conference semifinals", "conference finals", "NBA Finals")


def playoff_series(games: list[dict], tricode: str) -> list[dict]:
    """This team's playoff series in order, from results. A meeting that ended short of four wins was play-in."""
    grouped: dict[str, list[dict]] = {}
    for r in results([g for g in games if g["type"] == "playoffs"], tricode):
        grouped.setdefault(r["opponent"], []).append(r)
    ahead = {side_of(g, tricode)[1]["tricode"] for g in games
             if g["type"] == "playoffs" and involves(g, tricode) and g["status"] != "final" and not g["postponed"]}
    out = []
    for opponent, rows in sorted(grouped.items(), key=lambda kv: kv[1][0]["date"]):
        won = sum(r["margin"] > 0 for r in rows)
        lost = len(rows) - won
        if max(won, lost) < 4 and opponent not in ahead and rows is not list(grouped.values())[-1]:
            continue
        out.append({"opponent": opponent, "wins": won, "losses": lost, "over": max(won, lost) >= 4,
                    "round": ROUNDS[min(len(out), 3)]})
    return out


def rest_days(rows: list[dict], day: date) -> int | None:
    """Full days off before ``day``: 0 means a back-to-back."""
    earlier = [r["date"] for r in rows if r["date"] < day]
    return (day - max(earlier)).days - 1 if earlier else None


def pregame_estimate(games: list[dict], game: dict) -> dict:
    """Our own estimate for one game, using only results from before it."""
    home, away = game["home"]["tricode"], game["away"]["tricode"]
    home_rows = results(games, home, before=game["date"])
    away_rows = results(games, away, before=game["date"])
    expected = wp.expected_margin(
        wp.rating([r["margin"] for r in home_rows]),
        wp.rating([r["margin"] for r in away_rows]),
        neutral=game.get("neutral", False),
    )
    return {"home": wp.home_win_probability(expected), "expected_margin": expected,
            "sample": min(len(home_rows), len(away_rows))}


def conference_outlook(standings: list[dict], tricode: str) -> dict | None:
    """Where a team sits against the two lines that matter: 6th (playoffs) and 10th (play-in)."""
    me = next((r for r in standings if r["tricode"] == tricode), None)
    if not me:
        return None
    table = sorted((r for r in standings if r["conference"] == me["conference"]), key=lambda r: r["rank"])

    def gap(other: dict) -> float:  # positive: we are ahead
        return ((me["wins"] - other["wins"]) + (other["losses"] - me["losses"])) / 2

    by_rank = {r["rank"]: r for r in table}
    zone = "playoff" if me["rank"] <= 6 else "play_in" if me["rank"] <= 10 else "outside"
    # Compare with the first team on the other side of each line.
    six = by_rank.get(7 if me["rank"] <= 6 else 6)
    ten = by_rank.get(11 if me["rank"] <= 10 else 10)
    return {"row": me, "zone": zone, "vs_six_line": gap(six) if six else None,
            "vs_ten_line": gap(ten) if ten else None,
            "above": by_rank.get(me["rank"] - 1), "below": by_rank.get(me["rank"] + 1)}
