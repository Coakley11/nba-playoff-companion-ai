"""After a draft: a grade for every pick and each team's best and worst picks (Baseball Explorer's post-draft
analysis, adapted).

A pick's value is how much later it came than the player's place on our board: taking the No. 12 player with the
20th pick is 8 picks of value. Grades are relative to the number of teams, so a round's worth of value is the same in
an 8-team league as in a 12-team one. Everything is from the same board the draft used, so it is our estimate.
"""

from __future__ import annotations

from statistics import fmean

GRADES = ((1.0, "A+"), (0.5, "A"), (0.2, "B+"), (-0.2, "B"), (-0.5, "C"), (-1.0, "D"))


def grade(value_in_rounds: float) -> str:
    return next((g for bar, g in GRADES if value_in_rounds >= bar), "F")


def review(picks: list[dict], ranks: dict[str, int], teams: list[dict]) -> dict:
    """``picks``: [{number, team_id, player_id}], ``ranks``: player id -> board rank, ``teams``: [{id, name}].

    Returns {"picks": [{number, team_id, player_id, value, grade}], "teams": {team id: {...}}}.
    """
    n = max(1, len(teams))
    graded = []
    for p in picks:
        rank = ranks.get(p["player_id"])
        if rank is None:
            continue
        value = p["number"] - rank  # picks later than his board place: positive is good value
        graded.append({**p, "value": value, "grade": grade(value / n)})
    out = {}
    for t in teams:
        mine = [g for g in graded if g["team_id"] == t["id"]]
        if not mine:
            continue
        best, worst = max(mine, key=lambda g: (g["value"], -g["number"])), min(mine, key=lambda g: (g["value"], g["number"]))
        out[t["id"]] = {"name": t["name"], "grade": grade(fmean(g["value"] for g in mine) / n),
                        "value": round(fmean(g["value"] for g in mine), 1), "best": best, "worst": worst}
    return {"picks": graded, "teams": out}
