"""Finding a manager's account by its account name, and each account's list of league invitations.

Every signed-in visitor who opens Leagues is listed under their account name (the Suite username), with their
account id. An invitation records the id, so it reaches only that account; if the name later belongs to someone
else, the old account's invitations do not follow it (Baseball Explorer's rule). The list lives in the league store,
so Basketball never reads or writes the Suite's own user tables.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from fantasy.store import Conflict, Store, update

KIND = "account"
_registered: set[tuple[str, str]] = set()


def key_for(name: str) -> str:
    """The account name as typed in any case, with accents and spaces ignored. '' if nothing usable is left."""
    plain = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().strip().lower()
    if "@" in plain:  # someone typed an email; the account name is the part before @
        plain = plain.split("@", 1)[0]
    plain = re.sub(r"[^a-z0-9_-]", "", plain.replace(" ", "_").replace(".", "_")).strip("_-")
    return plain[:60]


def register(store: Store, uid: str, username: str, display: str) -> None:
    """Called when a signed-in visitor opens Leagues. Once per account per server process."""
    key = key_for(username)
    if not key or not uid or (key, uid) in _registered:
        return
    doc = store.load(KIND, key)
    if doc is None:
        try:
            store.save_if_revision(KIND, key, {"uid": uid, "name": display, "username": key, "inbox": [],
                                               "revision": 1}, None)
        except Exception:
            return
    elif doc["uid"] != uid or doc.get("name") != display:
        def change(d: dict) -> None:
            if d["uid"] != uid:  # the name now belongs to another account: start a fresh list
                d["inbox"] = []
            d["uid"], d["name"] = uid, display

        try:
            update(store, KIND, key, change)
        except (Conflict, KeyError):
            return
    _registered.add((key, uid))


def find(store: Store, name: str) -> dict | None:
    """{"uid", "name", "username"} for an account name, or None if nobody with that name has opened Leagues."""
    key = key_for(name)
    doc = store.load(KIND, key) if key else None
    return {"uid": doc["uid"], "name": doc.get("name") or key, "username": key} if doc else None


def deliver(store: Store, username: str, uid: str, league_id: str, invite_id: str) -> None:
    """Put an invitation in the account's list. Refused if the name has moved to a different account."""
    def change(d: dict) -> None:
        if d["uid"] != uid:
            raise Conflict("That account name now belongs to a different account. Nothing was sent.")
        d["inbox"] = [x for x in d["inbox"] if x["league"] != league_id][-49:] + [{"league": league_id,
                                                                                  "invite": invite_id}]

    update(store, KIND, key_for(username), change)


def inbox(store: Store, uid: str, username: str) -> list[dict[str, Any]]:
    """The account's waiting invitations, each checked against its league (the league decides, not this list)."""
    from fantasy import league as lg
    import time

    doc = store.load(KIND, key_for(username)) if key_for(username) else None
    if not doc or doc["uid"] != uid:
        return []
    out, now = [], time.time()
    for row in doc["inbox"]:
        league = store.load("league", row["league"])
        preview = lg.invite_preview(league, uid, now) if league else None
        if preview:
            out.append(preview)
    return out


def forget(store: Store, uid: str, username: str, league_id: str) -> None:
    def change(d: dict) -> None:
        if d["uid"] == uid:
            d["inbox"] = [x for x in d["inbox"] if x["league"] != league_id]

    try:
        update(store, KIND, key_for(username), change)
    except (Conflict, KeyError):
        pass
