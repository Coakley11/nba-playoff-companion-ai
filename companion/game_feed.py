"""What just happened in a live game, from the scores seen so far (a few a minute, not every basket).

Each item is a fact read from two snapshots: a lead change, a tie, a run, a new biggest lead, the end of a period.
Snapshots can miss baskets between them, so runs are "at least" and the feed only says what the scores show.
"""

from __future__ import annotations

from companion.game_story import clock_text, elapsed, period_name

RUN = 8  # points in a row, as far as the snapshots show, before a run is mentioned


def _when(e: dict) -> str:
    return clock_text(e["period"], e["clock_seconds"])


def events(trail: list[dict], home: str, away: str) -> list[dict]:
    """Newest first. ``trail`` holds snapshots: period, clock_seconds, home, away (oldest first)."""
    out: list[dict] = []
    if len(trail) < 2:
        return out
    run_side, run_from = None, trail[0]
    best = {"home": 0, "away": 0}
    for before, now in zip(trail, trail[1:]):
        lead_before, lead_now = before["home"] - before["away"], now["home"] - now["away"]
        score = f"{away} {now['away']}, {home} {now['home']}"
        if lead_before and lead_now and (lead_before > 0) != (lead_now > 0):
            leader = home if lead_now > 0 else away
            out.append({"at": now, "kind": "lead change", "text": f"Lead change: the {leader} go in front, {score}."})
        elif lead_before and not lead_now:
            out.append({"at": now, "kind": "tie", "text": f"Tied up at {now['home']}."})
        for side, name in (("home", home), ("away", away)):
            margin = lead_now if side == "home" else -lead_now
            if margin >= 10 and margin > best[side]:
                if best[side] < 10 or margin >= best[side] + 5:
                    out.append({"at": now, "kind": "biggest lead", "text": f"Biggest lead of the game so far: the {name} by {margin}."})
                best[side] = margin
        scored = {"home": now["home"] - before["home"], "away": now["away"] - before["away"]}
        if scored["home"] and scored["away"]:
            run_side, run_from = None, now
        elif scored["home"] or scored["away"]:
            side = "home" if scored["home"] else "away"
            if side != run_side:
                run_side, run_from = side, before
            points = now[side] - run_from[side]
            if points >= RUN and (not out or out[-1].get("run_from") is not run_from or out[-1]["points"] + 4 <= points):
                name = home if side == "home" else away
                out.append({"at": now, "kind": "run", "points": points, "run_from": run_from,
                            "text": f"The {name} are on a {points}-0 run since {_when(run_from)}."})
        if now["period"] > before["period"] or (now["clock_seconds"] == 0 and before["clock_seconds"] > 0):
            ended = before["period"] if now["period"] > before["period"] else now["period"]
            label = "Halftime" if ended == 2 else f"End of {period_name(ended)}"
            out.append({"at": now, "kind": "period", "text": f"{label}: {score}."})
    seen, unique = set(), []
    for item in sorted(out, key=lambda i: elapsed(i["at"]), reverse=True):
        if item["text"] not in seen:
            seen.add(item["text"])
            unique.append({"when": _when(item["at"]), "kind": item["kind"], "text": item["text"]})
    return unique
