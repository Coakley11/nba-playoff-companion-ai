"""The draft: snake order, pick clock, queue, automatic picks and undo.

State is a plain dict so it can be saved, sent to every manager and replayed. Rules carried over from
Baseball Explorer's live draft: a pick carries the number the manager saw, so a late or repeated click cannot
draft twice; and a clock expiry only ever produces one automatic pick. Time is always passed in.
"""

from __future__ import annotations

import math
from collections.abc import Callable

from fantasy.lineup import open_slots, roster_fits
from fantasy.rules import CATEGORIES, POSITIONS, Settings
from fantasy.strategy import BALANCED, STRATEGIES, plan_value, resolve
from fantasy.valuation import team_profile

WAITING, LIVE, PAUSED, COMPLETE = "waiting", "live", "paused", "complete"
ARM_GRACE = 120.0  # an unseen first pick's clock starts anyway after this long, so an absent manager cannot stall
MANUAL, QUEUE, AUTO = "manual", "queue", "auto"


class DraftError(Exception):
    """A pick or action the rules do not allow. The message is safe to show."""


def new_draft(teams: list[dict], pool: list[dict], settings: Settings) -> dict:
    """``teams``: [{"id", "name", "auto": bool}] in draft order."""
    ids = [t["id"] for t in teams]
    if len(teams) < 2 or len(set(ids)) != len(ids):
        raise DraftError("A draft needs at least two different teams.")
    if len(pool) < len(teams) * settings.roster_size:
        raise DraftError("There are not enough players for this many teams and roster spots.")
    return {
        "status": WAITING,
        "teams": [{"id": t["id"], "name": t["name"], "auto": bool(t.get("auto"))} for t in teams],
        "settings": settings.to_state(),
        "pool": pool,
        "picks": [],
        "queues": {i: [] for i in ids},
        "strategies": {},
        "deadline": None,
        "left": None,
        "revision": 0,
    }


def _settings(draft: dict) -> Settings:
    return Settings.from_state(draft["settings"])


def total_picks(draft: dict) -> int:
    return len(draft["teams"]) * len(draft["settings"]["slots"])


def team_at(draft: dict, number: int) -> dict:
    """Who makes pick ``number`` (1-based), snaking each round."""
    n = len(draft["teams"])
    rnd, seat = divmod(number - 1, n)
    return draft["teams"][seat if rnd % 2 == 0 else n - 1 - seat]


def on_clock(draft: dict) -> dict | None:
    number = len(draft["picks"]) + 1
    return None if number > total_picks(draft) else team_at(draft, number)


def _touch(draft: dict) -> None:
    draft["revision"] += 1


def start(draft: dict, now: float, *, armed: bool = True) -> None:
    """``armed=False`` (shared rooms): the first pick's clock waits until that manager's screen shows the draft
    (``arm``), as in Baseball Explorer, so a slow first page load cannot cost anyone their pick."""
    if draft["status"] != WAITING:
        raise DraftError("This draft has already started.")
    draft["status"], draft["started_at"], draft["starts_at"] = LIVE, now, None
    draft["deadline"] = now + draft["settings"]["pick_seconds"] if armed else None
    _touch(draft)


COUNTDOWNS = (10, 30, 60, 120)  # seconds the commissioner can give everyone before the first pick


def count_down(draft: dict, now: float, seconds: int) -> None:
    """Start the draft in ``seconds``, so every manager sees it coming (Baseball Explorer's start countdown)."""
    if draft["status"] != WAITING:
        raise DraftError("This draft has already started.")
    if seconds not in COUNTDOWNS:
        raise DraftError("Choose one of the countdown lengths offered.")
    draft["starts_at"] = now + seconds
    _touch(draft)


def stop_countdown(draft: dict) -> None:
    if draft["status"] != WAITING or not draft.get("starts_at"):
        raise DraftError("There is no countdown to stop.")
    draft["starts_at"] = None
    _touch(draft)


def countdown_left(draft: dict, now: float) -> float | None:
    when = draft.get("starts_at") if draft["status"] == WAITING else None
    return max(0.0, when - now) if when else None


def countdown_due(draft: dict, now: float) -> bool:
    left = countdown_left(draft, now)
    return left is not None and left <= 0


def arm(draft: dict, now: float) -> bool:
    """Start a clock that is waiting. Returns False if there was nothing to start."""
    if draft["status"] != LIVE or draft["deadline"] is not None:
        return False
    draft["deadline"] = now + draft["settings"]["pick_seconds"]
    _touch(draft)
    return True


def should_arm(draft: dict, viewer_team: str | None, now: float) -> bool:
    """The waiting clock starts for the manager on the clock, a computer team, or after the grace period."""
    team = on_clock(draft) if draft["status"] == LIVE else None
    return bool(team) and draft["deadline"] is None and (
        team["auto"] or team["id"] == viewer_team or now - draft.get("started_at", now) >= ARM_GRACE)


def pause(draft: dict, now: float) -> None:
    if draft["status"] != LIVE:
        raise DraftError("Only a running draft can be paused.")
    left = draft["deadline"] - now if draft["deadline"] is not None else draft["settings"]["pick_seconds"]
    draft["status"], draft["left"], draft["deadline"] = PAUSED, max(1.0, left), None
    _touch(draft)


def resume(draft: dict, now: float) -> None:
    if draft["status"] != PAUSED:
        raise DraftError("This draft is not paused.")
    draft["status"], draft["deadline"], draft["left"] = LIVE, now + draft["left"], None
    _touch(draft)


def seconds_left(draft: dict, now: float) -> float | None:
    if draft["status"] == PAUSED:
        return draft["left"]
    return max(0.0, draft["deadline"] - now) if draft["deadline"] is not None else None


def available(draft: dict) -> list[dict]:
    taken = {p["player_id"] for p in draft["picks"]}
    return [p for p in draft["pool"] if p["id"] not in taken]


def roster(draft: dict, team_id: str) -> list[dict]:
    players = {p["id"]: p for p in draft["pool"]}
    return [players[p["player_id"]] for p in draft["picks"] if p["team_id"] == team_id]


def can_add(draft: dict, team_id: str, player: dict) -> bool:
    """True if this team's players, plus this one, can all be seated in the league's slots at once."""
    slots = list(draft["settings"]["slots"])
    return roster_fits(roster(draft, team_id) + [player], slots)


def addable(draft: dict, team_id: str) -> list[dict]:
    """Every available player this team could still take, best first."""
    mine, slots = roster(draft, team_id), list(draft["settings"]["slots"])
    fits: dict[tuple, bool] = {}  # players with the same positions get the same answer
    out = []
    for p in available(draft):
        kind = tuple(p["positions"])
        if kind not in fits:
            fits[kind] = roster_fits(mine + [p], slots)
        if fits[kind]:
            out.append(p)
    return out


def pick(draft: dict, team_id: str, player_id: str, number: int, now: float, source: str = MANUAL) -> dict:
    """Make pick ``number``. Raises DraftError, changing nothing, if it is not allowed."""
    if draft["status"] != LIVE:
        raise DraftError("The draft is not running.")
    if number != len(draft["picks"]) + 1:
        raise DraftError("That pick has already been made.")
    if on_clock(draft)["id"] != team_id:
        raise DraftError("It is not this team's turn.")
    if source == MANUAL and draft["deadline"] is not None and now > draft["deadline"]:
        raise DraftError("Time ran out on this pick.")
    player = next((p for p in available(draft) if p["id"] == str(player_id)), None)
    if not player:
        raise DraftError("That player is no longer available.")
    if not can_add(draft, team_id, player):
        raise DraftError(f"{player['name']} does not fit an open roster spot.")
    made = {"number": number, "round": (number - 1) // len(draft["teams"]) + 1, "team_id": team_id,
            "player_id": player["id"], "source": source, "at": now}
    draft["picks"].append(made)
    for queue in draft["queues"].values():
        if player["id"] in queue:
            queue.remove(player["id"])
    if on_clock(draft) is None:
        draft["status"], draft["deadline"] = COMPLETE, None
    else:
        draft["deadline"] = now + draft["settings"]["pick_seconds"]
    _touch(draft)
    return made


def undo(draft: dict, now: float) -> dict:
    """Commissioner only (the caller checks): take back the last pick and restart its clock."""
    if not draft["picks"]:
        raise DraftError("There is no pick to take back.")
    last = draft["picks"].pop()
    draft["status"], draft["left"] = LIVE, None
    draft["deadline"] = now + draft["settings"]["pick_seconds"]
    _touch(draft)
    return last


def set_queue(draft: dict, team_id: str, player_ids: list[str]) -> None:
    if team_id not in draft["queues"]:
        raise DraftError("That team is not in this draft.")
    free = {p["id"] for p in available(draft)}
    draft["queues"][team_id] = [p for p in dict.fromkeys(map(str, player_ids)) if p in free]
    _touch(draft)


def set_strategy(draft: dict, team_id: str, strategy: str) -> None:
    if team_id not in draft["queues"]:
        raise DraftError("That team is not in this draft.")
    if strategy not in STRATEGIES and strategy not in draft.get("custom_strategies", {}):
        raise DraftError("That is not a draft strategy.")
    draft["strategies"][team_id] = strategy
    _touch(draft)


def use_custom_strategy(draft: dict, team_id: str, key: str, plan: dict) -> None:
    """Bring one of the manager's saved strategies into this draft and follow it."""
    from fantasy.strategy import CUSTOM_PREFIX, custom

    if not key.startswith(CUSTOM_PREFIX):
        raise DraftError("That is not a saved strategy.")
    checked = custom(plan["name"], plan.get("favour", ()), plan.get("ignore", ()), plan.get("positions", ()),
                     plan.get("durable", False), plan.get("strength", 2), "")  # notes stay with the manager
    own = f"{key.split('@')[0]}@{team_id}"  # per team, so two managers' strategies never overwrite each other
    draft.setdefault("custom_strategies", {})[own] = checked
    set_strategy(draft, team_id, own)


def set_auto(draft: dict, team_id: str, on: bool) -> None:
    """Let the app draft for a manager who has to step away."""
    team = next((t for t in draft["teams"] if t["id"] == team_id), None)
    if not team:
        raise DraftError("That team is not in this draft.")
    team["auto"] = bool(on)
    _touch(draft)


def next_turn(draft: dict, team_id: str) -> int | None:
    """This team's next pick number after the one now on the clock, or None if it has no more."""
    now = len(draft["picks"]) + 1
    return next((n for n in range(now + 1, total_picks(draft) + 1) if team_at(draft, n)["id"] == team_id), None)


def scarcity(draft: dict) -> dict[str, float]:
    """For each position: teams still needing a starter there, over good players left there (Baseball's rule).

    "Good" means at least as valuable as the player one team-count deep at that position. Above 1, there are fewer
    good players left than teams that still need one.
    """
    teams, starters = len(draft["teams"]), [s for s in _settings(draft).slots if s != "BN"]
    left = available(draft)
    gaps = [open_slots(roster(draft, t["id"]), starters) for t in draft["teams"]]  # once per team, not per position
    out = {}
    for pos in POSITIONS:
        here = sorted((p["value"] for p in left if pos in p["positions"]), reverse=True)
        if not here:
            out[pos] = 2.0
            continue
        bar = here[min(len(here), teams) - 1]
        need = sum(pos in g for g in gaps)
        out[pos] = round(max(need, 1) / max(1, sum(v >= bar for v in here)), 3)
    return out


SURVIVAL_LABELS = ((0.72, "likely still there at your next pick"), (0.50, "may still be there, some risk"),
                   (0.30, "a coin flip to last until your next pick"), (0.15, "unlikely to last until your next pick"),
                   (0.0, "very unlikely to last: take him now if you want him"))


def survival(expected: int, nxt: int | None, teams: int, tight: float = 0.0) -> float | None:
    """Chance a player is still there at this team's next pick: a logistic on the pick he is expected to go at
    against that next pick, as in Baseball Explorer, less a little when his positions are scarce. An estimate.

    ``expected`` is the current pick number plus his place among players still available (by our board rank, which
    stands in for draft-position data the free plan lacks). Baseball's version has the sign the other way round, so
    its best players look the most likely to last; this follows the intended meaning.
    """
    if nxt is None:
        return None
    scale = max(10.0, teams * 0.92)
    lasts = 1 / (1 + math.exp((nxt - expected) / scale))
    return round(min(0.99, max(0.02, lasts - 0.10 * min(1.0, tight / 2))), 2)


def survival_label(p: float) -> str:
    return next(text for bar, text in SURVIVAL_LABELS if p >= bar)


def recommend(draft: dict, team_id: str, limit: int = 5) -> list[dict]:
    """Best players for this roster and strategy now, each with the reasons behind the score."""
    settings, mine = _settings(draft), roster(draft, team_id)
    starters = [s for s in settings.slots if s != "BN"]
    open_now = open_slots(mine, starters)
    categories = settings.scoring == CATEGORIES
    profile = team_profile(mine, settings.categories) if categories and mine else {}
    own = draft.get("custom_strategies", {})
    plan = draft.get("strategies", {}).get(team_id, BALANCED)
    given_up = resolve(plan, own)["ignore"]
    weak = [c for c in sorted(profile, key=profile.get) if c not in given_up][:3]  # never chase what the plan gives up
    ranked = sorted(addable(draft, team_id), key=lambda p: (-plan_value(p, plan, settings, own), p["rank"]))
    candidates = ranked[: max(40, limit * 8)]
    tight, now, nxt = scarcity(draft), len(draft["picks"]) + 1, next_turn(draft, team_id)
    place = {q["id"]: i for i, q in enumerate(sorted(available(draft), key=lambda q: q["rank"]))}
    spread = abs(candidates[0]["value"]) if candidates else 1.0
    out, after = [], {}
    for p in candidates:
        score, reasons = plan_value(p, plan, settings, own), [f"No. {p['rank']} on the board"]
        if score > p["value"] + 0.75:
            chosen = resolve(plan, own)
            reasons.append(f"suits your {chosen['name'] if chosen.get('custom') else chosen['name'].lower()} plan")
        key = tuple(p["positions"])
        if key not in after:  # depends only on his positions, so work it out once per set of positions
            after[key] = len(open_slots(mine + [p], starters))
        fills = [s for s in open_now if after[key] < len(open_now) and s not in ("UTIL",)]
        natural = next((s for s in fills if s in p["positions"]), None)
        if natural:
            score += 0.5 if categories else 1.5
            reasons.append(f"fills your open {natural} spot")
        elif after[key] == len(open_now) and open_now:
            score -= 1.0 if categories else 3.0
            reasons.append("would start on your bench")
        helps = [c for c in weak if p.get("z", {}).get(c, 0) > 0.75]
        if helps and len(mine) >= 3:
            score += 0.3 * len(helps)
            reasons.append("helps where you are thin: " + ", ".join(helps))
        scarce = max((tight.get(x, 0.0) for x in p["positions"]), default=0.0)
        if scarce > 1 and natural:
            score += 0.05 * spread
            reasons.append(f"few good {natural}s left")
        lasts = survival(now + place.get(p["id"], 0), nxt, len(draft["teams"]), scarce)
        if lasts is not None:
            score += (1 - lasts) * 0.05 * spread  # Baseball's small urgency term
            reasons.append(f"{survival_label(lasts)} ({lasts:.0%}, estimate)")
        out.append({"player": p, "score": round(score, 2), "reasons": reasons, "survival": lasts})
    return sorted(out, key=lambda r: (-r["score"], r["player"]["rank"]))[:limit]


QUEUE_MODES = {"fixed": "In my order", "adaptive": "The best fit in my queue right now"}
AUTO_PREFS = {"coach": "The draft coach's pick", "board": "The best player left on the board"}


def set_queue_mode(draft: dict, team_id: str, mode: str) -> None:
    if team_id not in draft["queues"] or mode not in QUEUE_MODES:
        raise DraftError("That is not a queue mode.")
    draft.setdefault("queue_modes", {})[team_id] = mode
    _touch(draft)


def set_auto_pref(draft: dict, team_id: str, pref: str) -> None:
    if team_id not in draft["queues"] or pref not in AUTO_PREFS:
        raise DraftError("That is not an automatic pick choice.")
    draft.setdefault("auto_prefs", {})[team_id] = pref
    _touch(draft)


def auto_choice(draft: dict, team_id: str) -> tuple[str, str]:
    """(player id, source) when the app picks for a team (Baseball's queue modes and auto-pick preference).

    Queue, "fixed" (the default): the first queued player who fits. "adaptive": of the queued players who fit, the
    one the coach rates best now. Nobody usable queued: the coach's pick, or with "board" the best player left on
    the board who fits."""
    free = {p["id"]: p for p in available(draft)}
    queued = [pid for pid in draft["queues"].get(team_id, []) if pid in free and can_add(draft, team_id, free[pid])]
    if queued:
        if draft.get("queue_modes", {}).get(team_id) == "adaptive" and len(queued) > 1:
            plan, own = draft.get("strategies", {}).get(team_id, BALANCED), draft.get("custom_strategies", {})
            settings = _settings(draft)
            rated = {r["player"]["id"]: r["score"] for r in recommend(draft, team_id, limit=60)}
            return max(queued, key=lambda pid: (rated.get(pid, plan_value(free[pid], plan, settings, own)),
                                                -free[pid]["rank"])), QUEUE
        return queued[0], QUEUE
    if draft.get("auto_prefs", {}).get(team_id) == "board":
        fits = sorted(addable(draft, team_id), key=lambda p: p["rank"])
        if fits:
            return fits[0]["id"], AUTO
    best = recommend(draft, team_id, 1)
    if not best:
        raise DraftError("No remaining player fits this roster. The commissioner needs to undo a pick.")
    return best[0]["player"]["id"], AUTO


def advance(draft: dict, now: float, on_pick: Callable[[dict], None] | None = None) -> list[dict]:
    """Make every pick that is due: computer teams at once, managers whose clock has run out.

    Safe to call from any number of screens at once as long as the result is saved with a revision check.
    An overdue manager gets one automatic pick, then the next manager gets a full clock from ``now``.
    """
    made = []
    while draft["status"] == LIVE:
        team = on_clock(draft)
        if draft["deadline"] is None:
            if not (team["auto"] or now - draft.get("started_at", now) >= ARM_GRACE):
                break  # waiting for this manager to see the board
            arm(draft, now)
        if not team["auto"] and now <= draft["deadline"]:
            break
        pid, source = auto_choice(draft, team["id"])
        made.append(pick(draft, team["id"], pid, len(draft["picks"]) + 1, now, source))
        if on_pick:
            on_pick(made[-1])
    return made
