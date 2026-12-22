"""A team's season profile, from game results and quarter scores only, so it works on the free data plan.

Every number is counted from finished regular-season and playoff games. Nothing is estimated.
"""

from __future__ import annotations

from collections import defaultdict

from companion import facts


def _record(rows: list[dict]) -> str:
    won = sum(r["margin"] > 0 for r in rows)
    return f"{won}-{len(rows) - won}"


def profile(games: list[dict], team: str) -> dict:
    """Splits for one team. Keys are absent when there is nothing to count."""
    rows = facts.results(games, team)
    if not rows:
        return {}
    by_id = {g["game_id"]: g for g in games}
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])  # team -> [wins, games]
    for g in games:
        if g["status"] == "final" and g["type"] in facts.COUNTED and g["home"]["score"] is not None:
            won = g["home"]["score"] > g["away"]["score"]
            for side, w in ((g["home"]["tricode"], won), (g["away"]["tricode"], not won)):
                totals[side][0] += w
                totals[side][1] += 1
    winning = {t for t, (w, n) in totals.items() if n and w * 2 > n}
    out: dict = {"games": len(rows), "record": _record(rows),
                 "home": _record([r for r in rows if r["home"]]), "road": _record([r for r in rows if not r["home"]]),
                 "close": _record([r for r in rows if abs(r["margin"]) <= 5]),
                 "close_games": sum(abs(r["margin"]) <= 5 for r in rows),
                 "blowouts": _record([r for r in rows if abs(r["margin"]) >= 15]),
                 "vs_winning": _record([r for r in rows if r["opponent"] in winning]),
                 "vs_winning_games": sum(r["opponent"] in winning for r in rows)}
    rest: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        days = facts.rest_days(rows, r["date"])
        if days is not None:
            rest["back-to-back" if days == 0 else "one day off" if days == 1 else "two or more days off"].append(r)
    out["rest"] = {k: _record(v) for k, v in rest.items() if v}
    quarters = [[0, 0] for _ in range(4)]  # [points for, points against] in each quarter
    at_half = {"ahead": [], "behind": []}
    counted = 0
    for r in rows:
        g = by_id.get(r["game_id"])
        us, them, _ = facts.side_of(g, team)
        if len(us["periods"]) < 4 or len(them["periods"]) < 4:
            continue
        counted += 1
        for q in range(4):
            quarters[q][0] += us["periods"][q]
            quarters[q][1] += them["periods"][q]
        lead = sum(us["periods"][:2]) - sum(them["periods"][:2])
        if lead:
            at_half["ahead" if lead > 0 else "behind"].append(r)
    if counted:
        out["quarters"] = [round((f - a) / counted, 1) for f, a in quarters]
        out["quarter_games"] = counted
        out["ahead_at_half"] = _record(at_half["ahead"]) if at_half["ahead"] else ""
        out["behind_at_half"] = _record(at_half["behind"]) if at_half["behind"] else ""
    return out


def lines(p: dict, nick: str) -> list[str]:
    """Plain sentences for the page and for AI writing."""
    if not p:
        return []
    out = [f"Home {p['home']}, road {p['road']}.",
           f"In games decided by five points or fewer: {p['close']} ({p['close_games']} games)."]
    if p["vs_winning_games"]:
        out.append(f"Against teams with winning records: {p['vs_winning']}.")
    if "back-to-back" in p["rest"]:
        out.append(f"On the second night of a back-to-back: {p['rest']['back-to-back']}.")
    if p.get("quarters"):
        best = max(range(4), key=lambda q: p["quarters"][q])
        worst = min(range(4), key=lambda q: p["quarters"][q])
        out.append(f"By quarter, the {nick} are best in Q{best + 1} ({p['quarters'][best]:+.1f} a game) and weakest in "
                   f"Q{worst + 1} ({p['quarters'][worst]:+.1f}).")
        if p["ahead_at_half"] or p["behind_at_half"]:
            parts = [f"{p['ahead_at_half']} when ahead at halftime" if p["ahead_at_half"] else "",
                     f"{p['behind_at_half']} when behind" if p["behind_at_half"] else ""]
            out.append(" and ".join(x for x in parts if x).capitalize() + ".")
    return out
