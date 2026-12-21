"""Standings worked out from game results, for suppliers that do not offer them.

Ordered by winning percentage, then scoring margin. The NBA breaks ties by head-to-head and division records,
so tied teams can appear in a different order from the official table.
"""

from __future__ import annotations

from collections import defaultdict

from hoops_core.teams import TEAMS


def _streak(results: list[bool]) -> str:
    if not results:
        return ""
    n = 0
    for won in reversed(results):
        if won != results[-1]:
            break
        n += 1
    return f"{'W' if results[-1] else 'L'} {n}"


def from_results(games: list[dict]) -> list[dict]:
    played: dict[str, list[tuple[bool, int]]] = defaultdict(list)  # (at home, margin), oldest first
    done = [g for g in games if g["type"] == "regular" and g["status"] == "final" and g["home"]["score"] is not None
            and g["home"]["tricode"] in TEAMS and g["away"]["tricode"] in TEAMS]
    for g in sorted(done, key=lambda g: (g["date"], g["game_id"])):
        margin = g["home"]["score"] - g["away"]["score"]
        played[g["home"]["tricode"]].append((True, margin))
        played[g["away"]["tricode"]].append((False, -margin))
    if not played:
        return []

    def record(rows: list[tuple[bool, int]]) -> str:
        return f"{sum(m > 0 for _, m in rows)}-{sum(m < 0 for _, m in rows)}"

    out = []
    for conference in ("East", "West"):
        rows = []
        for t in (t for t in TEAMS.values() if t["conference"] == conference):
            r = played.get(t["tricode"], [])
            won = sum(m > 0 for _, m in r)
            rows.append({
                "tricode": t["tricode"], "conference": conference, "wins": won, "losses": len(r) - won,
                "last10": record(r[-10:]), "home": record([x for x in r if x[0]]),
                "road": record([x for x in r if not x[0]]), "streak": _streak([m > 0 for _, m in r]),
                "point_diff": round(sum(m for _, m in r) / len(r), 1) if r else 0.0, "when": {},
                "estimated_order": True,
            })
        rows.sort(key=lambda r: (-(r["wins"] / max(1, r["wins"] + r["losses"])), -r["point_diff"], r["tricode"]))
        top = rows[0]
        for i, r in enumerate(rows, 1):
            r["rank"] = i
            r["games_back"] = ((top["wins"] - r["wins"]) + (r["losses"] - top["losses"])) / 2
        out += rows
    return out
