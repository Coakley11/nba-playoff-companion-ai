"""Reading a game's play-by-play: runs, lead changes, turning points. Every number comes from the feed."""

from __future__ import annotations

from hoops_core import win_probability as wp


def _lead(event: dict) -> int:
    return event["home"] - event["away"]


def lead_changes(events: list[dict]) -> int:
    changes, leader = 0, 0
    for e in events:
        now = (_lead(e) > 0) - (_lead(e) < 0)
        if now and leader and now != leader:
            changes += 1
        leader = now or leader
    return changes


def largest_leads(events: list[dict]) -> tuple[int, int]:
    """(home's biggest lead, away's biggest lead)"""
    leads = [_lead(e) for e in events] or [0]
    return max(0, max(leads)), max(0, -min(leads))


def scoring_runs(events: list[dict], minimum: int = 8) -> list[dict]:
    """Unanswered runs of at least ``minimum`` points, in game order."""
    runs, current, prev = [], None, {"home": 0, "away": 0}
    for e in events:
        gained = {"home": e["home"] - prev["home"], "away": e["away"] - prev["away"]}
        prev = e
        side = "home" if gained["home"] > 0 else "away"
        if gained[side] <= 0:
            continue
        if current and current["side"] == side:
            current["points"] += gained[side]
        else:
            if current and current["points"] >= minimum:
                runs.append(current)
            current = {"side": side, "points": gained[side], "period": e["period"], "start": e["clock_seconds"]}
        current["end_period"], current["end"] = e["period"], e["clock_seconds"]
    if current and current["points"] >= minimum:
        runs.append(current)
    return runs


def active_run(events: list[dict], minimum: int = 6) -> dict | None:
    """The run in progress right now, if any."""
    if not events:
        return None
    runs = scoring_runs(events, minimum)
    last = events[-1]
    if runs and (runs[-1]["end_period"], runs[-1]["end"]) == (last["period"], last["clock_seconds"]):
        return runs[-1]
    return None


def elapsed(event: dict) -> float:
    """Seconds of game time played."""
    p = event["period"]
    return (min(p, 5) - 1) * 720 + max(0, p - 5) * 300 + (720 if p <= 4 else 300) - event["clock_seconds"]


def recent_swing(events: list[dict], minutes: float = 4.0) -> dict | None:
    """Points each side scored over about the last ``minutes`` of game time.

    Works on play-by-play or on scores seen a few times a minute. None until at least two minutes are covered.
    """
    if len(events) < 2:
        return None
    end = elapsed(events[-1])
    start = max((e for e in events[:-1] if end - elapsed(e) >= minutes * 60), key=elapsed, default=events[0])
    span = end - elapsed(start)
    if span < 120 or span > minutes * 60 * 2:
        return None
    return {"home": events[-1]["home"] - start["home"], "away": events[-1]["away"] - start["away"], "seconds": span}


def probability_track(events: list[dict], expected_margin: float) -> list[dict]:
    """Our estimate of the home team's chance after every score."""
    return [
        {**e, "home_prob": wp.home_win_probability(
            expected_margin, lead=_lead(e), seconds_left=wp.seconds_remaining(e["period"], e["clock_seconds"]))}
        for e in events
    ]


def turning_points(events: list[dict], expected_margin: float, limit: int = 3, window: int = 5) -> list[dict]:
    """The stretches of ``window`` scores that moved our estimate most, without overlaps."""
    track = probability_track(events, expected_margin)
    swings = [
        {"start": track[i - window], "end": track[i], "swing": track[i]["home_prob"] - track[i - window]["home_prob"],
         "at": i}
        for i in range(window, len(track))
    ]
    chosen: list[dict] = []
    for s in sorted(swings, key=lambda s: -abs(s["swing"])):
        if all(abs(s["at"] - c["at"]) >= window for c in chosen):
            chosen.append(s)
        if len(chosen) == limit:
            break
    return sorted(chosen, key=lambda s: s["at"])


def period_name(period: int) -> str:
    return f"Q{period}" if period <= 4 else "OT" if period == 5 else f"OT{period - 4}"


def clock_text(period: int, seconds: float) -> str:
    if seconds < 60:
        return f"{period_name(period)} {seconds:.1f}s"
    return f"{period_name(period)} {int(seconds // 60)}:{int(seconds % 60):02d}"
