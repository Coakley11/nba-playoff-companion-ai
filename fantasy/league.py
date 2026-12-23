"""A fantasy league: members, commissioner powers, rosters, trades, waivers, schedule and standings.

The league is one plain document. Every change goes through a function here that takes the acting user's id
and checks what that user may do; pages never edit the document directly.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable

from fantasy.lineup import roster_fits
from fantasy.rules import Settings

FORMING, DRAFTING, ACTIVE, PLAYOFFS, COMPLETE = "forming", "drafting", "active", "playoffs", "complete"
_CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L
DAY = 86400


class LeagueError(Exception):
    """An action the rules do not allow. The message is safe to show."""


def _id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(6)}"


def _code() -> str:
    return "".join(secrets.choice(_CODE_LETTERS) for _ in range(8))


def _text(value: str, label: str, limit: int = 40) -> str:
    clean = " ".join(str(value or "").split())
    if not clean:
        raise LeagueError(f"{label} cannot be empty.")
    if len(clean) > limit:
        raise LeagueError(f"{label} can be at most {limit} characters.")
    return clean


def create(name: str, owner: str, owner_name: str, team_name: str, settings: Settings, size: int, now: float) -> dict:
    if not 2 <= size <= 16 or size < settings.playoff_teams:
        raise LeagueError("A league has 2 to 16 teams, and at least as many as make the playoffs.")
    league = {"id": _id("lg"), "name": _text(name, "League name"), "size": size, "status": FORMING,
              "commissioner": owner, "code": _code(), "settings": settings.to_state(), "members": {}, "teams": {},
              "rosters": {}, "waived": {}, "claims": [], "priority": [], "trades": [], "schedule": [],
              "results": [], "bracket": [], "champion": None, "start": None, "lineups": {}, "locked": {}, "scored": 0, "log": [], "messages": [], "invites": [], "created": now, "revision": 0}
    _seat(league, owner, owner_name, team_name)
    return league


def _seat(league: dict, user: str, user_name: str, team_name: str) -> str:
    clean = _text(team_name, "Team name")
    if clean.casefold() in {t["name"].casefold() for t in league["teams"].values()}:
        raise LeagueError("Another team already has that name.")
    team = _id("tm")
    league["members"][user] = {"name": _text(user_name, "Your name"), "team": team}
    league["teams"][team] = {"name": clean, "owner": user}
    league["rosters"][team] = []
    league["priority"].append(team)
    return team


def _log(league: dict, now: float, text: str, users: list[str] | None = None) -> None:
    """``users`` limits who sees the entry; None means the whole league."""
    league["log"].append({"at": now, "text": text, "users": users})


def _member_team(league: dict, user: str) -> str:
    if user not in league["members"]:
        raise LeagueError("You are not in this league.")
    return league["members"][user]["team"]


def team_of(league: dict, user: str) -> str:
    return _member_team(league, user)


def _commissioner(league: dict, user: str) -> None:
    if user != league["commissioner"]:
        raise LeagueError("Only the commissioner can do that.")


def _team_name(league: dict, team: str) -> str:
    return league["teams"][team]["name"]


# --- membership -------------------------------------------------------------------------------------------

def join(league: dict, user: str, user_name: str, team_name: str, code: str, now: float) -> str:
    if not secrets.compare_digest(str(code).strip().upper().encode(), league["code"].encode()):
        raise LeagueError("That invitation code is not valid.")
    if user in league["members"]:
        raise LeagueError("You are already in this league.")
    if league["status"] != FORMING:
        raise LeagueError("This league has already drafted.")
    if len(league["members"]) >= league["size"]:
        raise LeagueError("This league is full.")
    team = _seat(league, user, user_name, team_name)
    _log(league, now, f"{_team_name(league, team)} joined the league.")
    return team


INVITE_DAYS = 14


def _invites(league: dict) -> list[dict]:
    return league.get("invites", [])


def _waiting(i: dict, now: float) -> bool:
    return i["status"] == "pending" and now - i["at"] <= INVITE_DAYS * DAY


def invite(league: dict, actor: str, account: str, account_name: str, now: float) -> str:
    """Commissioner invites one account by its id (found from the account name the commissioner typed and
    confirmed). The invitation is for that account only: whoever later takes the same name cannot use it."""
    _commissioner(league, actor)
    if league["status"] != FORMING:
        raise LeagueError("Invitations close once the draft room opens.")
    account = str(account or "").strip()
    if not account:
        raise LeagueError("No account has that name. Nothing was sent.")
    if account == actor:
        raise LeagueError("You cannot invite your own account.")
    if account in league["members"]:
        raise LeagueError("That account is already in this league.")
    if len(league["members"]) >= league["size"]:
        raise LeagueError("This league is full.")
    if any(i["account"] == account and _waiting(i, now) for i in _invites(league)):
        raise LeagueError("That account already has an invitation waiting.")
    found = {"id": _id("iv"), "account": account, "name": _text(account_name, "Account name", 60), "status": "pending",
             "by": actor, "at": now, "answered": None}
    _expire_invites(league, now)
    league.setdefault("invites", []).append(found)
    _log(league, now, f"The commissioner invited {found['name']}.", [actor])
    return found["id"]


def _expire_invites(league: dict, now: float) -> None:
    for i in _invites(league):
        if i["status"] == "pending" and now - i["at"] > INVITE_DAYS * DAY:
            i["status"], i["answered"] = "expired", now


def _pending_invite(league: dict, user: str, invite_id: str, now: float) -> dict:
    found = next((i for i in _invites(league) if i["id"] == invite_id), None)
    if not found or found["account"] != user:
        raise LeagueError("That invitation is not for this account.")
    if found["status"] == "pending" and now - found["at"] > INVITE_DAYS * DAY:
        raise LeagueError("That invitation has expired. Ask the commissioner for a new one.")
    if found["status"] != "pending":
        raise LeagueError(f"That invitation was {found['status']}.")
    return found


def revoke_invite(league: dict, actor: str, invite_id: str, now: float) -> None:
    _commissioner(league, actor)
    found = next((i for i in _invites(league) if i["id"] == invite_id and i["status"] == "pending"), None)
    if not found:
        raise LeagueError("That invitation is no longer waiting.")
    found["status"], found["answered"] = "revoked", now


def accept_invite(league: dict, user: str, user_name: str, team_name: str, invite_id: str, now: float) -> str:
    """Accept and take a team in one step, as in Baseball Explorer."""
    found = _pending_invite(league, user, invite_id, now)
    if user in league["members"]:
        raise LeagueError("You are already in this league.")
    if league["status"] != FORMING:
        raise LeagueError("This league has already started its draft.")
    if len(league["members"]) >= league["size"]:
        raise LeagueError("This league is full.")
    team = _seat(league, user, user_name, team_name)
    found["status"], found["answered"] = "accepted", now
    _log(league, now, f"{_team_name(league, team)} joined the league.")
    return team


def decline_invite(league: dict, user: str, invite_id: str, now: float) -> None:
    found = _pending_invite(league, user, invite_id, now)
    found["status"], found["answered"] = "declined", now
    _log(league, now, f"{found['name']} declined the invitation.", [league["commissioner"]])


def invite_preview(league: dict, user: str, now: float) -> dict | None:
    """What an invited account may see before joining: nothing private, nothing about other managers' accounts."""
    found = next((i for i in _invites(league) if i["account"] == user and _waiting(i, now)), None)
    if not found or league["status"] != FORMING:
        return None
    boss = league["members"].get(league["commissioner"], {}).get("name", "The commissioner")
    return {"league": league["id"], "invite": found["id"], "name": league["name"], "commissioner": boss,
            "teams": len(league["teams"]), "size": league["size"], "scoring": league["settings"]["scoring"]}


def new_code(league: dict, user: str) -> str:
    """Replace the invitation code, so old invitations stop working."""
    _commissioner(league, user)
    league["code"] = _code()
    return league["code"]


def remove_member(league: dict, actor: str, user: str, now: float) -> None:
    """Leave, or be removed by the commissioner, before the draft."""
    if actor != user:
        _commissioner(league, actor)
    team = _member_team(league, user)
    if user == league["commissioner"]:
        raise LeagueError("Hand the league to another commissioner first.")
    if league["status"] != FORMING:
        raise LeagueError("Teams cannot leave after the draft.")
    name = _team_name(league, team)
    del league["members"][user], league["teams"][team], league["rosters"][team]
    league["priority"].remove(team)
    _log(league, now, f"{name} left the league.")


def hand_over(league: dict, actor: str, user: str, now: float) -> None:
    _commissioner(league, actor)
    _member_team(league, user)
    league["commissioner"] = user
    _log(league, now, f"{league['members'][user]['name']} is now the commissioner.")


def best_lineup_for(league: dict, actor: str, team: str, players: dict, now: float) -> list[str]:
    """Commissioner, during the season: set the best lineup for a team whose manager is away (Baseball's
    commissioner acting for a team). Takes effect from the next unlocked week, like any lineup change."""
    from fantasy import season

    _commissioner(league, actor)
    _in_season(league)
    if team not in league["teams"] or league["teams"][team].get("computer"):
        raise LeagueError("Choose a team managed by a person.")
    league["lineups"][team] = []
    best = season.starters(league, team, players)
    league["lineups"][team] = best
    _log(league, now, f"The commissioner set the best lineup for {_team_name(league, team)}.")
    return best


def change_settings(league: dict, actor: str, settings: Settings, now: float, reason: str = "") -> None:
    """Commissioner only; what may change depends on how far the season is (``fantasy.league_settings``)."""
    from fantasy import league_settings

    league_settings.apply(league, actor, settings, now, reason)


# --- rosters ----------------------------------------------------------------------------------------------

def check_ready_to_draft(league: dict, actor: str) -> None:
    _commissioner(league, actor)
    if league["status"] not in (FORMING, DRAFTING):
        raise LeagueError("This league has already drafted.")
    if len(league["teams"]) < league["settings"]["playoff_teams"]:
        raise LeagueError(f"The playoffs need {league['settings']['playoff_teams']} teams. Invite more managers, or "
                          "lower the playoff size in the settings.")


def start_drafting(league: dict, actor: str) -> None:
    """No joining, leaving or settings changes while the draft room is open."""
    check_ready_to_draft(league, actor)
    league["status"] = DRAFTING


def cancel_drafting(league: dict, actor: str) -> None:
    _commissioner(league, actor)
    if league["status"] != DRAFTING:
        raise LeagueError("There is no open draft room to close.")
    league["status"] = FORMING


def finish_draft(league: dict, actor: str, rosters: dict[str, list[str]], weeks: int, now: float,
                 *, start: str | None = None) -> None:
    """``start``: the first Monday of play, as an ISO date."""
    _commissioner(league, actor)
    if league["status"] not in (FORMING, DRAFTING):
        raise LeagueError("This league has already drafted.")
    everyone = [p for r in rosters.values() for p in r]
    if set(rosters) != set(league["teams"]) or len(everyone) != len(set(everyone)):
        raise LeagueError("The draft results do not match this league's teams.")
    league["rosters"] = {t: list(r) for t, r in rosters.items()}
    league["schedule"] = round_robin(list(league["teams"]), weeks)
    league["start"] = start
    league["status"] = ACTIVE
    _log(league, now, "The draft is complete. Rosters are set.")


def owner_of(league: dict, player: str) -> str | None:
    return next((t for t, r in league["rosters"].items() if player in r), None)


def _in_season(league: dict) -> None:
    if league["status"] not in (ACTIVE, PLAYOFFS):
        raise LeagueError("Roster moves open after the draft.")


def _check_fit(league: dict, roster: list[str], players: dict[str, dict]) -> None:
    """``players`` maps ids to at least {"positions": [...]}."""
    slots = league["settings"]["slots"]
    if len(roster) > len(slots):
        raise LeagueError("That would put the roster over its limit. Drop someone too.")
    if not roster_fits([players.get(p) or {"positions": []} for p in roster], slots):
        raise LeagueError("Those players do not fit the league's roster slots.")


def _on_waivers(league: dict, player: str, now: float) -> bool:
    return league["waived"].get(player, 0) > now


def _swap(league: dict, team: str, add: str | None, drop: str | None, players: dict, now: float) -> None:
    roster = list(league["rosters"][team])
    if drop:
        if drop not in roster:
            raise LeagueError("You can only drop a player on your own team.")
        roster.remove(drop)
    if add:
        if owner_of(league, add):
            raise LeagueError("That player is already on a team.")
        roster.append(add)
        _check_fit(league, roster, players)
    league["rosters"][team] = roster
    if add:
        league["waived"].pop(add, None)
    if drop:
        league["waived"][drop] = now + league["settings"]["waiver_days"] * DAY
        for t in league["trades"]:
            if t["status"] == "open" and drop in t["give"] + t["get"]:
                t["status"] = "void"


def add_drop(league: dict, user: str, add: str | None, drop: str | None, players: dict, now: float) -> None:
    team = _member_team(league, user)
    _in_season(league)
    if not add and not drop:
        raise LeagueError("Choose a player to add or drop.")
    if add and _on_waivers(league, add, now):
        raise LeagueError("That player is on waivers. Put in a claim instead.")
    _swap(league, team, add, drop, players, now)
    names = [f"added {_player_name(players, add)}" if add else "", f"dropped {_player_name(players, drop)}" if drop else ""]
    _log(league, now, f"{_team_name(league, team)} {' and '.join(n for n in names if n)}.")


def computer_pickups(league: dict, players: dict, now: float, week: int, margin: float) -> int:
    """Computer teams (practice seasons only) manage their rosters like a sensible manager: at most one move a week,
    the best free agent for their weakest player, and only when he is clearly better. Returns the moves made."""
    if league["status"] not in (ACTIVE, PLAYOFFS) or week < 1:
        return 0
    done, moves = league.setdefault("computer_moves", {}), 0
    taken = {p for r in league["rosters"].values() for p in r}
    free = sorted((p for p in players if p not in taken and not _on_waivers(league, p, now)),
                  key=lambda p: -players[p].get("value", 0))  # all of them: the best one who fits the roster
    for team in sorted(computer_teams(league)):
        if done.get(team) == week:
            continue
        done[team] = week
        roster = sorted(league["rosters"][team], key=lambda p: (players.get(p) or {}).get("value", -99))
        for drop in roster[:3]:
            low = (players.get(drop) or {}).get("value", -99)
            add = next((p for p in free if players[p].get("value", 0) - low >= margin and _fits(league, team, p, drop,
                                                                                               players)), None)
            if add:
                _swap(league, team, add, drop, players, now)
                free.remove(add)
                moves += 1
                _log(league, now, f"{_team_name(league, team)} added {_player_name(players, add)} and dropped "
                                  f"{_player_name(players, drop)}.")
                break
    return moves


def _fits(league: dict, team: str, add: str, drop: str, players: dict) -> bool:
    roster = [p for p in league["rosters"][team] if p != drop] + [add]
    try:
        _check_fit(league, roster, players)
    except LeagueError:
        return False
    return True


def _player_name(players: dict, player: str) -> str:
    return (players.get(player) or {}).get("name") or "a player"


def faab(league: dict) -> bool:
    return league["settings"].get("waivers") == "faab"


def budget_left(league: dict, team: str) -> int:
    """Virtual waiver dollars this team has left for the season (FAAB). Not real money."""
    return int(league["settings"].get("faab_budget", 100)) - int(league.get("spent", {}).get(team, 0))


def claim(league: dict, user: str, add: str, drop: str | None, now: float, bid: int = 0) -> str:
    """A waiver claim. In a FAAB league it carries a blind bid; others never see it until it is awarded."""
    team = _member_team(league, user)
    _in_season(league)
    if faab(league):
        if isinstance(bid, bool) or int(bid) != bid or not 0 <= bid <= budget_left(league, team):
            raise LeagueError(f"Bid a whole number from 0 to {budget_left(league, team)}, your budget left.")
    elif bid:
        raise LeagueError("This league uses waiver priority, not bids.")
    if not _on_waivers(league, add, now):
        raise LeagueError("That player is not on waivers.")
    if drop and drop not in league["rosters"][team]:
        raise LeagueError("You can only drop a player on your own team.")
    if any(c["team"] == team and c["add"] == add for c in league["claims"]):
        raise LeagueError("You already have a claim on that player.")
    entry = {"id": _id("wc"), "team": team, "add": add, "drop": drop, "at": now, "bid": int(bid)}
    league["claims"].append(entry)
    return entry["id"]


def cancel_claim(league: dict, user: str, claim_id: str) -> None:
    team = _member_team(league, user)
    keep = [c for c in league["claims"] if not (c["id"] == claim_id and c["team"] == team)]
    if len(keep) == len(league["claims"]):
        raise LeagueError("You have no such claim.")
    league["claims"] = keep


def process_waivers(league: dict, players: dict, now: float) -> int:
    """Award every claim whose waiting period is over, by waiver priority; winners go to the back.

    FAAB: the highest bid wins; equal bids go by waiver priority, then the earlier claim. The winner pays its own bid
    (a blind first-price auction, the usual FAAB rule) and still moves to the back of the priority order."""
    awarded, bids = 0, faab(league)
    due = {c["add"] for c in league["claims"] if not _on_waivers(league, c["add"], now)}
    while True:
        ready = [c for c in league["claims"] if c["add"] in due]
        if not ready:
            return awarded
        c = min(ready, key=lambda c: (-c.get("bid", 0) if bids else 0, league["priority"].index(c["team"]), c["at"]))
        league["claims"].remove(c)
        owner = league["teams"][c["team"]]["owner"]
        try:
            if bids and c.get("bid", 0) > budget_left(league, c["team"]):
                raise LeagueError("not enough waiver budget left.")
            _swap(league, c["team"], c["add"], c["drop"], players, now)
        except LeagueError as exc:
            _log(league, now, f"Your claim for {_player_name(players, c['add'])} did not go through: {exc}", [owner])
            continue
        awarded += 1
        league["priority"].remove(c["team"])
        league["priority"].append(c["team"])
        price = ""
        if bids:
            league.setdefault("spent", {})[c["team"]] = league.get("spent", {}).get(c["team"], 0) + c.get("bid", 0)
            price = f" for ${c.get('bid', 0)} of waiver budget"
        _log(league, now, f"{_team_name(league, c['team'])} claimed {_player_name(players, c['add'])} off waivers{price}.")


# --- trades -----------------------------------------------------------------------------------------------

def propose_trade(league: dict, user: str, to_team: str, give: list[str], get: list[str], now: float,
                  days: int = 3) -> str:
    team = _member_team(league, user)
    _in_season(league)
    if to_team not in league["teams"] or to_team == team:
        raise LeagueError("Choose another team to trade with.")
    if not give or not get or len(set(give)) != len(give) or len(set(get)) != len(get):
        raise LeagueError("A trade needs at least one player from each side.")
    if set(give) - set(league["rosters"][team]) or set(get) - set(league["rosters"][to_team]):
        raise LeagueError("Every player must be on the team trading them.")
    if days not in OFFER_DAYS:
        raise LeagueError("Choose how long the offer stays open: " + ", ".join(f"{d} days" for d in OFFER_DAYS) + ".")
    offer = {"id": _id("tr"), "from": team, "to": to_team, "give": list(give), "get": list(get), "status": "open",
             "at": now, "expires": now + days * 86400}
    league["trades"].append(offer)
    _log(league, now, f"{_team_name(league, team)} sent you a trade offer.", [league["teams"][to_team]["owner"]])
    return offer["id"]


TRADE_DAYS = 3  # an unanswered offer expires, as in Baseball Explorer, unless the sender chose another deadline
OFFER_DAYS = (1, 2, 3, 7)


def expires_at(offer: dict) -> float:
    """When an open offer closes: the deadline chosen when it was sent (offers from before deadlines: three days)."""
    return offer.get("expires") or offer["at"] + TRADE_DAYS * 86400
REVIEW_HOURS = 48  # an accepted trade the commissioner has not reviewed goes through after this


def expire_trades(league: dict, now: float) -> None:
    """Close offers nobody answered in time, and complete reviewed trades whose review time has run out."""
    for t in league["trades"]:
        if t["status"] == "open" and now > expires_at(t):
            t["status"] = "expired"
        elif t["status"] == "review" and now - t["accepted_at"] > REVIEW_HOURS * 3600:
            _complete_trade(league, t, now, "went through: the review time ended")


def _open_trade(league: dict, trade_id: str, now: float | None = None) -> dict:
    """The offer, if it can still be answered. Checks expiry without changing anything (expire_trades records it)."""
    offer = next((t for t in league["trades"] if t["id"] == trade_id), None)
    if not offer or offer["status"] != "open" or (now is not None and now > expires_at(offer)):
        raise LeagueError("That offer is no longer open.")
    return offer


def answer_trade(league: dict, user: str, trade_id: str, accept: bool, players: dict, now: float) -> None:
    team = _member_team(league, user)
    offer = _open_trade(league, trade_id, now)
    if team != offer["to"]:
        raise LeagueError("Only the team that received this offer can answer it.")
    sender = league["teams"][offer["from"]]["owner"]
    if not accept:
        offer["status"] = "declined"
        _log(league, now, f"{_team_name(league, team)} declined your trade offer.", [sender])
        return
    a, b = league["rosters"][offer["from"]], league["rosters"][offer["to"]]
    if set(offer["give"]) - set(a) or set(offer["get"]) - set(b):
        offer["status"] = "void"
        raise LeagueError("A player in this offer has moved, so it can no longer go through.")
    new_a = [p for p in a if p not in offer["give"]] + offer["get"]
    new_b = [p for p in b if p not in offer["get"]] + offer["give"]
    for roster in (new_a, new_b):
        _check_fit(league, roster, players)
    if league["settings"].get("trade_review") == "commissioner":
        offer["status"], offer["accepted_at"] = "review", now
        _log(league, now, f"{_team_name(league, offer['from'])} and {_team_name(league, offer['to'])} agreed a trade. "
                          f"It waits up to {REVIEW_HOURS} hours for the commissioner.", [league["commissioner"]])
        return
    _complete_trade(league, offer, now, "exchanged")


def _complete_trade(league: dict, offer: dict, now: float, how: str) -> None:
    """Swap the players, if both teams still have them. Rosters may have changed while a trade waited for review."""
    a, b = league["rosters"][offer["from"]], league["rosters"][offer["to"]]
    if set(offer["give"]) - set(a) or set(offer["get"]) - set(b):
        offer["status"] = "void"
        return
    league["rosters"][offer["from"]] = [p for p in a if p not in offer["give"]] + offer["get"]
    league["rosters"][offer["to"]] = [p for p in b if p not in offer["get"]] + offer["give"]
    offer["status"] = "accepted"
    moved = set(offer["give"]) | set(offer["get"])
    for t in league["trades"]:
        if t["status"] in ("open", "review") and t is not offer and moved & set(t["give"] + t["get"]):
            t["status"] = "void"
    _log(league, now, f"Trade: {_team_name(league, offer['from'])} and {_team_name(league, offer['to'])} {how} "
                      f"{len(offer['give'])} for {len(offer['get'])}." if how == "exchanged" else
                      f"Trade between {_team_name(league, offer['from'])} and {_team_name(league, offer['to'])} {how}.")


def computer_teams(league: dict) -> set[str]:
    """Teams nobody manages (a practice season's opponents). Their best lineup is set for them every week."""
    return {t for t, v in league["teams"].items() if v.get("computer")}


def answer_for_computers(league: dict, players: dict, now: float, judge: Callable[[list, list], float]) -> int:
    """Computer teams answer offers made to them: yes only when ``judge(before, after)`` (their lineup value
    gain) is clearly positive, so a practice season cannot be won by offering them poor trades."""
    computers, answered = computer_teams(league), 0
    for offer in league["trades"]:
        if offer["status"] != "open" or offer["to"] not in computers:
            continue
        a, b = league["rosters"][offer["from"]], league["rosters"][offer["to"]]
        sender = league["teams"][offer["from"]]["owner"]
        answered += 1
        if set(offer["give"]) - set(a) or set(offer["get"]) - set(b):
            offer["status"] = "void"
            continue
        new_b = [p for p in b if p not in offer["get"]] + offer["give"]
        new_a = [p for p in a if p not in offer["give"]] + offer["get"]
        try:
            _check_fit(league, new_a, players)
            _check_fit(league, new_b, players)
            fits = True
        except LeagueError:
            fits = False
        if fits and judge([players[p] for p in b if p in players], [players[p] for p in new_b if p in players]) > 0:
            _complete_trade(league, offer, now, "exchanged")
        else:
            offer["status"] = "declined"
            _log(league, now, f"{_team_name(league, offer['to'])} declined your trade offer.", [sender])
    return answered


def computer_offers(league: dict, players: dict, now: float, week: int, value: Callable[[list], float],
                    margin: float) -> int:
    """Once a week, a computer team may offer each manager a one-for-one trade, as rivals do in a real league.
    It is offered only when it clearly helps the computer team (more than ``margin`` of lineup value) and costs
    the manager less than ``margin``, so offers look like real negotiation, not gifts or robbery. The manager
    answers it like any other offer; an open computer offer is never joined by a second one."""
    done = league.setdefault("computer_offers", {})
    computers = sorted(computer_teams(league))
    humans = [t for t, v in league["teams"].items() if not v.get("computer") and v.get("owner")]
    if week < 1 or str(week) in done or not computers or not humans or league["status"] != ACTIVE:
        return 0
    made = 0

    def worth(ids: list[str]) -> float:
        return value([players[p] for p in ids if p in players])

    def fits(roster: list[str]) -> bool:
        try:
            _check_fit(league, roster, players)
        except LeagueError:
            return False
        return True

    for i, human in enumerate(humans):
        if any(o["status"] == "open" and o["to"] == human and o["from"] in computers for o in league["trades"]):
            continue
        cpu = computers[(week + i) % len(computers)]
        mine, theirs = league["rosters"][human], league["rosters"][cpu]
        before_h, before_c, best = worth(mine), worth(theirs), None
        for give in theirs:
            for get in mine:
                a, b = players.get(give), players.get(get)
                if not a or not b or abs(a["value"] - b["value"]) > 3 * margin:
                    continue  # only players of similar standing: nobody offers a star for a bench player
                new_c, new_h = [p for p in theirs if p != give] + [get], [p for p in mine if p != get] + [give]
                if not (fits(new_c) and fits(new_h)):
                    continue
                gain_c, gain_h = worth(new_c) - before_c, worth(new_h) - before_h
                if gain_c > margin and gain_h > -margin and (best is None or gain_c + gain_h > best[0]):
                    best = (gain_c + gain_h, give, get)
        if best:
            offer = {"id": _id("tr"), "from": cpu, "to": human, "give": [best[1]], "get": [best[2]],
                     "status": "open", "at": now, "computer": True}
            league["trades"].append(offer)
            _log(league, now, f"{_team_name(league, cpu)} sent you a trade offer.", [league["teams"][human]["owner"]])
            made += 1
    done[str(week)] = made
    return made


def review_trade(league: dict, actor: str, trade_id: str, approve: bool, now: float) -> None:
    """Commissioner: approve or veto a trade waiting for review."""
    _commissioner(league, actor)
    offer = next((t for t in league["trades"] if t["id"] == trade_id and t["status"] == "review"), None)
    if not offer:
        raise LeagueError("That trade is not waiting for review.")
    if approve:
        _complete_trade(league, offer, now, "was approved by the commissioner")
    else:
        offer["status"] = "vetoed"
        owners = [league["teams"][offer["from"]]["owner"], league["teams"][offer["to"]]["owner"]]
        _log(league, now, "The commissioner vetoed your trade.", owners)


def counter_trade(league: dict, user: str, trade_id: str, give: list[str], get: list[str], now: float,
                  days: int = 3) -> str:
    """Answer an offer with a different one. The original closes as countered."""
    team = _member_team(league, user)
    offer = _open_trade(league, trade_id, now)
    if team != offer["to"]:
        raise LeagueError("Only the team that received this offer can counter it.")
    new_id = propose_trade(league, user, offer["from"], give, get, now, days)
    offer["status"] = "countered"
    next(t for t in league["trades"] if t["id"] == new_id)["counter_of"] = offer["id"]
    return new_id


def withdraw_trade(league: dict, user: str, trade_id: str) -> None:
    offer = _open_trade(league, trade_id)
    if _member_team(league, user) != offer["from"]:
        raise LeagueError("Only the team that made this offer can withdraw it.")
    offer["status"] = "withdrawn"


# --- season -----------------------------------------------------------------------------------------------

def round_robin(teams: list[str], weeks: int) -> list[list[tuple[str, str]]]:
    """Everyone meets everyone before anyone meets twice. With an odd count, one team is off each week."""
    ring: list[str | None] = list(teams) + ([None] if len(teams) % 2 else [])
    half, out = len(ring) // 2, []
    for w in range(weeks):
        turn = w % (len(ring) - 1)
        rest = ring[1:]
        rest = rest[-turn:] + rest[:-turn] if turn else rest
        row = [ring[0], *rest]
        pairs = [(row[i], row[-1 - i]) for i in range(half)]
        out.append([(a, b) for a, b in pairs if a and b])
    return out


def record_week(league: dict, scorer: Callable[[str, str], dict], now: float) -> list[dict]:
    """Score the next unscored week. ``scorer(team_a, team_b)`` returns ``scoring.matchup`` output."""
    if league["status"] != ACTIVE:
        raise LeagueError("There is no regular-season week to score.")
    week = max((r["week"] for r in league["results"]), default=0) + 1
    if week > len(league["schedule"]):
        raise LeagueError("The regular season is over.")
    rows = []
    for a, b in league["schedule"][week - 1]:
        m = scorer(a, b)
        rows.append({"week": week, "a": a, "b": b, "a_score": m["a_score"], "b_score": m["b_score"],
                     "winner": {"a": a, "b": b}.get(m["winner"])})
    league["results"] += rows
    _log(league, now, f"Week {week} is final.")
    if week == len(league["schedule"]):
        _start_playoffs(league, now)
    return rows


def standings(league: dict) -> list[dict]:
    """By win percentage (a tie is half a win), then score for, then name."""
    table = {t: {"team": t, "name": v["name"], "W": 0, "L": 0, "T": 0, "for": 0.0, "against": 0.0}
             for t, v in league["teams"].items()}
    for r in league["results"]:
        for me, us, them in ((r["a"], r["a_score"], r["b_score"]), (r["b"], r["b_score"], r["a_score"])):
            row = table[me]
            row["for"] += us
            row["against"] += them
            row["T" if r["winner"] is None else "W" if r["winner"] == me else "L"] += 1
    for row in table.values():
        games = row["W"] + row["L"] + row["T"]
        row["pct"] = (row["W"] + row["T"] / 2) / games if games else 0.0
    ordered = sorted(table.values(), key=lambda r: (-r["pct"], -r["for"], r["name"].casefold()))
    return [{**r, "rank": i} for i, r in enumerate(ordered, 1)]


def playoff_race(league: dict) -> dict[str, str]:
    """During the regular season: "clinched" for teams sure of a playoff spot whatever happens in the weeks left,
    "eliminated" for teams that cannot reach one. A tie counts against the team being checked, since the
    tie-break (points scored) is still open."""
    if league["status"] != ACTIVE or not league.get("schedule"):
        return {}
    left = len(league["schedule"]) - len({r["week"] for r in league["results"]})
    cut = league["settings"]["playoff_teams"]
    rows = standings(league)
    now = {r["team"]: r["W"] + r["T"] / 2 for r in rows}
    best = {t: p + left for t, p in now.items()}
    out = {}
    for t in now:
        others = [o for o in now if o != t]
        if sum(best[o] >= now[t] for o in others) < cut:
            out[t] = "clinched"
        elif sum(now[o] > best[t] for o in others) >= cut:
            out[t] = "eliminated"
    return out


def _start_playoffs(league: dict, now: float) -> None:
    seeds = [r["team"] for r in standings(league)][: league["settings"]["playoff_teams"]]
    league["bracket"] = [[{"a": seeds[i], "b": seeds[-1 - i], "winner": None} for i in range(len(seeds) // 2)]]
    league["seeds"] = seeds
    league["status"] = PLAYOFFS
    _log(league, now, "The playoffs are set.")


def record_playoff_round(league: dict, scorer: Callable[[str, str], dict], now: float) -> None:
    """Score the current round. A tie goes to the higher seed; survivors are re-paired best against worst."""
    if league["status"] != PLAYOFFS:
        raise LeagueError("The playoffs are not running.")
    seed = {t: i for i, t in enumerate(league["seeds"])}
    for game in league["bracket"][-1]:
        m = scorer(game["a"], game["b"])
        game.update(a_score=m["a_score"], b_score=m["b_score"],
                    winner={"a": game["a"], "b": game["b"]}.get(m["winner"]) or min(game["a"], game["b"], key=seed.get))
    left = sorted((g["winner"] for g in league["bracket"][-1]), key=seed.get)
    if len(left) == 1:
        league["champion"], league["status"] = left[0], COMPLETE
        _log(league, now, f"{_team_name(league, left[0])} won the league.")
    else:
        league["bracket"].append([{"a": left[i], "b": left[-1 - i], "winner": None} for i in range(len(left) // 2)])


# --- talk and visibility ------------------------------------------------------------------------------------

def post(league: dict, user: str, body: str, now: float, to: str | None = None) -> None:
    """A message to the whole league, or (``to``) privately to one manager. Only the two of them see a private
    message; the commissioner does not."""
    _member_team(league, user)
    if to is not None and (to not in league["members"] or to == user):
        raise LeagueError("Choose another manager in this league.")
    message = {"id": _id("ms"), "user": user, "name": league["members"][user]["name"],
               "body": _text(body, "Message", 1000), "at": now}
    if to is not None:
        message["to"], message["to_name"] = to, league["members"][to]["name"]
    league["messages"].append(message)
    league["messages"] = league["messages"][-500:]


def delete_message(league: dict, user: str, message_id: str) -> None:
    found = next((m for m in league["messages"] if m["id"] == message_id), None)
    allowed = (found["user"],) if found and found.get("to") else (found["user"], league["commissioner"]) if found else ()
    if not found or user not in allowed:  # the commissioner moderates league talk, not private messages
        raise LeagueError("You cannot delete that message.")
    league["messages"].remove(found)


def view_for(league: dict, user: str) -> dict:
    """What this member may see: others' waiver claims, open offers and private notices are left out."""
    team = _member_team(league, user)
    shown = dict(league)
    shown["claims"] = [c for c in league["claims"] if c["team"] == team]
    shown["trades"] = [t for t in league["trades"] if t["status"] == "accepted" or team in (t["from"], t["to"])
                       or (t["status"] == "review" and user == league["commissioner"])]
    shown["log"] = [e for e in league["log"] if e["users"] is None or user in e["users"]]
    shown["messages"] = [m for m in league["messages"] if not m.get("to") or user in (m["user"], m["to"])]
    shown["lineups"] = {t: v for t, v in league["lineups"].items() if t == team}  # others see it once the week starts
    if user != league["commissioner"]:
        shown.pop("code")
        shown["invites"] = []
    else:
        shown["invites"] = [i for i in league.get("invites", []) if i["status"] == "pending"]
    return shown
