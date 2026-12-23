"""Auction drafts: managers take turns putting a player up, everyone bids from a virtual draft budget, and the
highest bid when the bidding clock runs out buys the player. Virtual dollars only; nothing here is real money.

The document has the same shape as a snake draft where it can (``teams``, ``pool``, ``picks``, ``settings``,
``status``, ``revision``), so rosters, boards, saving, conversion and the shared room's safe saves all work
unchanged. Each purchase is a pick with its ``price``.

Rules (the common ones): the nominator opens at $1 or more; every bid must beat the last; a team must keep $1 for
each empty roster spot, so its highest possible bid is its budget left minus (spots left - 1); a full team neither
bids nor nominates; each bid resets a short bidding clock. Computer teams bid by proxy up to what a player is worth
to them, so two computers settle a price at once instead of trading $1 bids.
"""

from __future__ import annotations

import hashlib
import math

from fantasy import draft as dr
from fantasy.rules import Settings

WAITING, LIVE, PAUSED, COMPLETE = dr.WAITING, dr.LIVE, dr.PAUSED, dr.COMPLETE
BID_SECONDS = 12  # after each bid, everyone has at least this long to answer
DraftError = dr.DraftError


def new_auction(teams: list[dict], pool: list[dict], settings: Settings) -> dict:
    draft = dr.new_draft(teams, pool, settings)
    draft.update(type="auction", budgets={t["id"]: settings.auction_budget for t in draft["teams"]},
                 nominator=0, lot=None)
    return draft


def is_auction(draft: dict) -> bool:
    return draft.get("type") == "auction"


def spots_left(draft: dict, team_id: str) -> int:
    return len(draft["settings"]["slots"]) - sum(p["team_id"] == team_id for p in draft["picks"])


def max_bid(draft: dict, team_id: str) -> int:
    """Highest bid this team can make and still fill every other spot at $1."""
    spots = spots_left(draft, team_id)
    return draft["budgets"][team_id] - (spots - 1) if spots > 0 else 0


def _team(draft: dict, team_id: str) -> dict:
    team = next((t for t in draft["teams"] if t["id"] == team_id), None)
    if not team:
        raise DraftError("That team is not in this draft.")
    return team


def _player(draft: dict, player_id: str) -> dict:
    player = next((p for p in dr.available(draft) if p["id"] == str(player_id)), None)
    if not player:
        raise DraftError("That player is no longer available.")
    return player


def nominator(draft: dict) -> dict | None:
    """Whose turn it is to put a player up: the next team in order that still has a spot to fill."""
    n = len(draft["teams"])
    for step in range(n):
        team = draft["teams"][(draft["nominator"] + step) % n]
        if spots_left(draft, team["id"]) > 0:
            return team
    return None


def _touch(draft: dict) -> None:
    draft["revision"] += 1


def start(draft: dict, now: float, *, armed: bool = True) -> None:
    if draft["status"] != WAITING:
        raise DraftError("This draft has already started.")
    draft["status"], draft["started_at"], draft["starts_at"] = LIVE, now, None
    draft["deadline"] = now + draft["settings"]["pick_seconds"] if armed else None
    _touch(draft)


def nominate(draft: dict, team_id: str, player_id: str, bid: int, now: float, source: str = dr.MANUAL) -> None:
    if draft["status"] != LIVE:
        raise DraftError("The draft is not running.")
    if draft["lot"]:
        raise DraftError("Bidding on another player is still open.")
    up = nominator(draft)
    if not up or up["id"] != team_id:
        raise DraftError("It is not this team's turn to put a player up.")
    player = _player(draft, player_id)
    if not dr.can_add(draft, team_id, player):
        raise DraftError(f"{player['name']} does not fit an open roster spot.")
    if int(bid) != bid or not 1 <= bid <= max_bid(draft, team_id):
        raise DraftError(f"Open with a whole number from $1 to ${max_bid(draft, team_id)}.")
    draft["lot"] = {"player_id": player["id"], "bid": int(bid), "leader": team_id, "nominated_by": team_id,
                    "source": source, "opened": now}
    draft["deadline"] = now + BID_SECONDS
    _computers_respond(draft, now)
    _touch(draft)


def can_bid(draft: dict, team_id: str, amount: int) -> str:
    """'' if this bid is allowed, otherwise why not (safe to show)."""
    lot = draft["lot"]
    if draft["status"] != LIVE or not lot:
        return "There is no player up for bidding."
    if lot["leader"] == team_id:
        return "You already have the top bid."
    if int(amount) != amount or amount <= lot["bid"]:
        return f"Bid more than ${lot['bid']}."
    if amount > max_bid(draft, team_id):
        return f"You can bid at most ${max_bid(draft, team_id)} and still fill your roster."
    player = next(p for p in draft["pool"] if p["id"] == lot["player_id"])
    if not dr.can_add(draft, team_id, player):
        return f"{player['name']} does not fit an open spot on your roster."
    return ""


def bid(draft: dict, team_id: str, amount: int, now: float) -> None:
    _team(draft, team_id)
    if draft["deadline"] is not None and now > draft["deadline"]:
        raise DraftError("Bidding on this player has closed.")
    why = can_bid(draft, team_id, amount)
    if why:
        raise DraftError(why)
    draft["lot"].update(bid=int(amount), leader=team_id)
    draft["deadline"] = max(draft["deadline"] or 0, now + BID_SECONDS)
    _computers_respond(draft, now)
    _touch(draft)


def _sell(draft: dict, now: float) -> dict:
    lot = draft["lot"]
    made = {"number": len(draft["picks"]) + 1, "round": None, "team_id": lot["leader"], "player_id": lot["player_id"],
            "price": lot["bid"], "source": lot["source"], "at": now}
    draft["picks"].append(made)
    draft["budgets"][lot["leader"]] -= lot["bid"]
    for queue in draft["queues"].values():
        if lot["player_id"] in queue:
            queue.remove(lot["player_id"])
    draft["lot"] = None
    draft["nominator"] = (draft["nominator"] + 1) % len(draft["teams"])
    if nominator(draft) is None:
        draft["status"], draft["deadline"] = COMPLETE, None
    else:
        draft["deadline"] = now + draft["settings"]["pick_seconds"]
    return made


# --- what players are worth, and the computer teams ---------------------------------------------------------

def prices(draft: dict) -> dict[str, int]:
    """Each player's fair auction price: $1 plus his share of the money above $1 a spot, by value over the last
    player who would be drafted. Our estimate from the same board as the snake draft."""
    teams, spots = len(draft["teams"]), len(draft["settings"]["slots"])
    ranked = sorted(draft["pool"], key=lambda p: -p["value"])
    drafted = ranked[: teams * spots]
    if not drafted:
        return {}
    floor = drafted[-1]["value"]
    surplus = {p["id"]: max(0.0, p["value"] - floor) for p in drafted}
    total = sum(surplus.values()) or 1.0
    money = teams * draft["settings"]["auction_budget"] - teams * spots
    return {p["id"]: 1 + int(round(money * surplus.get(p["id"], 0.0) / total)) for p in ranked}


def _jitter(team_id: str, player_id: str) -> float:
    """Each computer values each player a little differently (0.88 to 1.12), the same way every time."""
    h = int(hashlib.sha256(f"{team_id}|{player_id}".encode()).hexdigest()[:8], 16)
    return 0.88 + 0.24 * (h / 0xFFFFFFFF)


def willing(draft: dict, team_id: str, player_id: str) -> int:
    """The most this computer team will pay now: the fair price, its own taste, and what its budget allows."""
    player = next(p for p in draft["pool"] if p["id"] == player_id)
    if spots_left(draft, team_id) <= 0 or not dr.can_add(draft, team_id, player):
        return 0
    fair = draft.setdefault("_prices", {}).get(player_id)
    if fair is None:
        draft["_prices"] = prices(draft)
        fair = draft["_prices"].get(player_id, 1)
    # Spend faster when holding more money than spots need, slower when short.
    per_spot = draft["budgets"][team_id] / max(1, spots_left(draft, team_id))
    pace = min(1.3, max(0.7, per_spot / max(1.0, draft["settings"]["auction_budget"] / len(draft["settings"]["slots"]))))
    return max(0, min(max_bid(draft, team_id), int(math.floor(fair * _jitter(team_id, player_id) * pace
                                                              * taste(draft, team_id, player)))))


def taste(draft: dict, team_id: str, player: dict) -> float:
    """How much more (or less) this team's draft strategy makes it want a player: 0.5 to 1.5 times the fair
    price. Balanced teams, and drafts without strategies, pay the fair price."""
    from fantasy.strategy import BALANCED, plan_value

    plan = draft.get("strategies", {}).get(team_id, BALANCED)
    if plan == BALANCED:
        return 1.0
    settings = Settings.from_state(draft["settings"])
    shift = plan_value(player, plan, settings, draft.get("custom_strategies")) - player["value"]
    return min(1.5, max(0.5, 1 + shift / max(2.0, abs(player["value"]))))


def _computers_respond(draft: dict, now: float) -> None:
    """Proxy bidding for computer teams, settled at once.

    If a computer leads, it keeps the lead unless another computer will pay more; either way the leader pays one
    more than the best rival's limit, never more than its own. If a person leads, the keenest computer whose limit
    beats the bid takes the lead at one more than the bid (or than the next computer's limit, if higher)."""
    lot = draft["lot"]
    if not lot:
        return
    b, leader = lot["bid"], lot["leader"]
    limits = {t["id"]: willing(draft, t["id"], lot["player_id"]) for t in draft["teams"] if t["auto"]}
    rivals = sorted(((w, c) for c, w in limits.items() if c != leader and w > b), reverse=True)
    if not rivals:
        return
    best, keen = rivals[0]
    if leader in limits:  # a computer leads
        mine = limits[leader]
        if best > mine:
            lot["bid"], lot["leader"] = min(best, mine + 1), keen
        else:
            lot["bid"] = max(b, min(mine, best + 1))
    else:
        second = rivals[1][0] if len(rivals) > 1 else b
        lot["bid"], lot["leader"] = min(best, max(b, second) + 1), keen
    draft["deadline"] = max(draft["deadline"] or 0, now + BID_SECONDS)


def _computer_nominates(draft: dict, team_id: str, now: float) -> None:
    """Put up the best player this team can still use, at $1."""
    fair = prices(draft)
    options = sorted(dr.addable(draft, team_id), key=lambda p: -fair.get(p["id"], 0))
    if options:
        nominate(draft, team_id, options[0]["id"], 1, now, source=dr.AUTO)


def advance(draft: dict, now: float) -> list[dict]:
    """Do whatever is due: sell a player whose clock ran out, and nominate for a team whose turn has passed or that
    the app runs. Returns the purchases made."""
    made = []
    for _ in range(len(draft["pool"]) + 1):
        if draft["status"] != LIVE:
            break
        if draft["lot"]:
            if draft["deadline"] is None or now < draft["deadline"]:
                break
            made.append(_sell(draft, now))
            _touch(draft)
            continue
        up = nominator(draft)
        if up is None:
            break
        if not up["auto"] and (draft["deadline"] is None or now < draft["deadline"]):
            break
        _computer_nominates(draft, up["id"], now)
        if not draft["lot"]:  # nobody it can use: skip its turn
            draft["nominator"] = (draft["nominator"] + 1) % len(draft["teams"])
    return made


def should_arm(draft: dict, viewer_team: str | None, now: float) -> bool:
    """The first nomination clock waits for that manager's screen, a computer team, or the grace period."""
    team = nominator(draft) if draft["status"] == LIVE and not draft["lot"] else None
    return bool(team) and draft["deadline"] is None and (
        team["auto"] or team["id"] == viewer_team or now - draft.get("started_at", now) >= dr.ARM_GRACE)


def due(draft: dict, now: float) -> bool:
    """Is there anything for ``advance`` to do now?"""
    if draft["status"] != LIVE:
        return False
    if draft["lot"]:
        return draft["deadline"] is not None and now >= draft["deadline"]
    up = nominator(draft)
    return bool(up) and (up["auto"] or (draft["deadline"] is not None and now >= draft["deadline"]))


def pause(draft: dict, now: float) -> None:
    dr.pause(draft, now)


def resume(draft: dict, now: float) -> None:
    dr.resume(draft, now)


def seconds_left(draft: dict, now: float) -> float | None:
    return dr.seconds_left(draft, now)
