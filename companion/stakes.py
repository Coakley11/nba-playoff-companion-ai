"""What a regular-season game means for your team's playoff chances, in plain words.

Built on ``playoff_odds.swings``: every team's chance if the home team wins and if the away team wins, read from the
same simulated seasons. A difference is reported only when it is larger than twice its standard error, so the page
never presents simulation noise as a reason to root for someone.
"""

from __future__ import annotations

from hoops_core.playoff_odds import percent
from hoops_core.teams import nickname

LABEL = "Our estimate"


def measurable(swing: dict, team: str) -> bool:
    gap = abs(swing["if_home"][team] - swing["if_away"][team])
    return gap > 2 * swing["se"][team] and gap >= 0.005


def meaning(swing: dict, team: str) -> dict:
    """{own, root_for, against, if_root, if_not, gap, measurable} for ``team`` and this game. ``root_for`` is the side
    whose win is better for ``team`` (``team`` itself when it plays)."""
    home, away = swing["home"], swing["away"]
    if team in (home, away):
        win, lose = (swing["if_home"][team], swing["if_away"][team]) if team == home else \
            (swing["if_away"][team], swing["if_home"][team])
        return {"own": True, "root_for": team, "against": away if team == home else home, "if_root": win,
                "if_not": lose, "gap": win - lose, "measurable": measurable(swing, team)}
    better_home = swing["if_home"][team] >= swing["if_away"][team]
    root, other = (home, away) if better_home else (away, home)
    a, b = (swing["if_home"][team], swing["if_away"][team]) if better_home else \
        (swing["if_away"][team], swing["if_home"][team])
    return {"own": False, "root_for": root, "against": other, "if_root": a, "if_not": b, "gap": a - b,
            "measurable": measurable(swing, team)}


def line(swing: dict, team: str) -> str:
    m, nick = meaning(swing, team), nickname(team)
    if m["own"]:
        if not m["measurable"]:
            return (f"{LABEL}: this game hardly moves the chance the {nick} make the playoffs "
                    f"(about {percent(m['if_root'])} either way).")
        return (f"{LABEL}: a {nick} win puts their playoff chance at {percent(m['if_root'])}; a loss leaves it at "
                f"{percent(m['if_not'])}.")
    if not m["measurable"]:
        return f"{LABEL}: this game makes no measurable difference to the {nick}' playoff chances." \
            if nick.endswith("s") else f"{LABEL}: this game makes no measurable difference to the {nick}'s playoff chances."
    return (f"Root for the {nickname(m['root_for'])}: the chance the {nick} make the playoffs is "
            f"{percent(m['if_root'])} if the {nickname(m['root_for'])} win and {percent(m['if_not'])} if the "
            f"{nickname(m['against'])} win ({LABEL.lower()}).")


def rooting_today(swings: dict[str, dict], team: str, limit: int = 3) -> list[dict]:
    """Other teams' games that measurably matter to ``team``, biggest first: [{game_id, text, gap, root_for}]."""
    out = []
    for gid, s in swings.items():
        if team in (s["home"], s["away"]):
            continue
        m = meaning(s, team)
        if m["measurable"]:
            out.append({"game_id": gid, "text": line(s, team), "gap": m["gap"], "root_for": m["root_for"],
                        "against": m["against"]})
    return sorted(out, key=lambda r: -r["gap"])[:limit]
