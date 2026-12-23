"""League screens for invitations by account name and the commissioner's settings, with their history.

Drawn by ``fantasy.league_ui``; every change still goes through ``fantasy.league`` with the acting account's id.
"""

from __future__ import annotations

import time
from typing import Any

from fantasy import accounts
from fantasy import league as lg
from fantasy import league_settings as ls
from fantasy.rules import CATEGORIES, DEFAULT_WEIGHTS, POINTS, ROSTER_PRESETS, Settings

_FOUND = "fantasy_invite_found"
_PENDING = "fantasy_settings_pending"
_WEIGHT_STATS = ("PTS", "REB", "AST", "STL", "BLK", "FG3M", "TOV")


def _ui():
    from fantasy import league_ui

    return league_ui


# --- invitations -------------------------------------------------------------------------------------------

def register(s: Any) -> None:
    """List this account under its account name, so commissioners can invite it. Never blocks the page."""
    try:
        accounts.register(s.store, s.visitor.id, s.visitor.username, s.visitor.username or s.visitor.name)
    except Exception:
        pass


def inbox(s: Any) -> None:
    """Invitations waiting for this account: accept with a team name, or decline."""
    ui = _ui()
    try:
        waiting = accounts.inbox(s.store, s.visitor.id, s.visitor.username) if s.visitor.username else []
    except Exception:
        s.st.warning("Your invitations could not be checked just now.")
        return
    for row in waiting:
        with s.st.container(border=True):
            s.st.markdown(f"**{ui.plain(row['commissioner'])}** invited you to **{ui.plain(row['name'])}** "
                          f"({row['teams']} of {row['size']} teams, {ui.SCORING[row['scoring']].lower()}).")
            with s.st.form(f"accept_{row['invite']}"):
                team = s.st.text_input("Your team name", max_chars=40, key=f"accept_team_{row['invite']}")
                a, b = s.st.columns(2)
                yes = a.form_submit_button("Accept and join", type="primary")
                no = b.form_submit_button("Decline")
            if yes:
                if s.do(row["league"], lambda d, r=row: lg.accept_invite(d, s.visitor.id, s.visitor.name, team,
                                                                         r["invite"], time.time()),
                        f"You are in {row['name']}."):
                    accounts.forget(s.store, s.visitor.id, s.visitor.username, row["league"])
                    s.st.session_state[ui.CURRENT] = row["league"]
                s.st.rerun()
            if no:
                s.do(row["league"], lambda d, r=row: lg.decline_invite(d, s.visitor.id, r["invite"], time.time()),
                     "Invitation declined.")
                accounts.forget(s.store, s.visitor.id, s.visitor.username, row["league"])
                s.st.rerun()


def account_caption(s: Any) -> None:
    if s.visitor.username:
        s.st.caption(f"Your account name is **{_ui().plain(s.visitor.username)}**. A commissioner can invite you "
                     "with it.")


def invite_box(s: Any, g: dict) -> None:
    """Commissioner: find an account by name, confirm it, then send (Baseball's preview-then-confirm rule)."""
    ui, st = _ui(), s.st
    with st.form(f"invite_find_{g['id']}"):
        a, b = st.columns([3, 1], vertical_alignment="bottom")
        name = a.text_input("Invite by account name", max_chars=60, placeholder="Their account name")
        look = b.form_submit_button("Find")
    if look:
        try:
            found = accounts.find(s.store, name)
        except Exception:
            st.error("Couldn't check that account name right now. Nothing was sent; try again in a moment.")
            return
        if not found:
            st.session_state.pop(_FOUND, None)
            st.error(f"No one has opened Fantasy Basketball with the account name '{ui.plain(name.strip())}'. Ask them "
                     "for the account name shown under Create or join a league. Nothing was sent.")
        else:
            st.session_state[_FOUND] = {**found, "league": g["id"]}
    found = st.session_state.get(_FOUND)
    if found and found["league"] == g["id"]:
        st.info(f"Account found: **{ui.plain(found['username'])}**. Send the invitation?")
        a, b = st.columns(2)
        if a.button("Send invitation", type="primary", key="invite_send"):
            _send(s, g, found)
        if b.button("Cancel", key="invite_cancel"):
            st.session_state.pop(_FOUND, None)
            st.rerun()
    waiting = [i for i in g.get("invites", []) if i["status"] == "pending"]
    for i in waiting:
        a, b = st.columns([4, 1])
        a.markdown(f"Invitation waiting: **{ui.plain(i['name'])}**")
        if b.button("Withdraw", key=f"invite_revoke_{i['id']}"):
            s.do(g["id"], lambda d, x=i["id"]: lg.revoke_invite(d, s.visitor.id, x, time.time()),
                 "Invitation withdrawn.")
            st.rerun()


def _send(s: Any, g: dict, found: dict) -> None:
    ui, st = _ui(), s.st
    st.session_state.pop(_FOUND, None)
    try:
        now = accounts.find(s.store, found["username"])
    except Exception:
        now = None
    if not now or now["uid"] != found["uid"]:
        st.session_state[ui.NOTE] = ("error", "That account name now belongs to a different account than the one "
                                              "confirmed. Nothing was sent.")
        st.rerun()
    holder: dict = {}

    def change(d: dict) -> None:
        holder["id"] = lg.invite(d, s.visitor.id, found["uid"], found["username"], time.time())

    if s.do(g["id"], change):
        try:
            accounts.deliver(s.store, found["username"], found["uid"], g["id"], holder["id"])
            st.session_state[ui.NOTE] = ("success", f"Invitation sent to {found['username']}.")
        except Exception as exc:
            s.do(g["id"], lambda d: lg.revoke_invite(d, s.visitor.id, holder["id"], time.time()))
            st.session_state[ui.NOTE] = ("error", str(exc) if isinstance(exc, ui.Conflict) else
                                         "The invitation could not be delivered. Nothing was sent; try again.")
    st.rerun()


# --- commissioner tools ------------------------------------------------------------------------------------

def commissioner_tools(s: Any, g: dict) -> None:
    """The commissioner's own panel (Baseball's commissioner panel): members before the draft, and acting for an
    absent manager during the season. Everything is logged in League news."""
    from fantasy import look

    ui, st = _ui(), s.st
    if g["commissioner"] != s.visitor.id:
        return
    look.section(st, "ami", "🛡️", "Commissioner tools", "Only you see this panel. Every action appears in League news.")
    others = [u for u in g["members"] if u != s.visitor.id]
    if g["status"] == lg.FORMING and others:
        with st.container(border=True):
            for u in others:
                m = g["members"][u]
                a, b, c = st.columns([3, 1, 1], vertical_alignment="center")
                a.markdown(f"**{ui.plain(g['teams'][m['team']]['name'])}** · {ui.plain(m['name'])}")
                if b.button("Remove", key=f"comm_remove_{u}"):
                    s.do(g["id"], lambda d, x=u: lg.remove_member(d, s.visitor.id, x, time.time()),
                         f"{m['name']} was removed from the league.")
                    st.rerun()
                if c.button("Make commissioner", key=f"comm_hand_{u}"):
                    s.do(g["id"], lambda d, x=u: lg.hand_over(d, s.visitor.id, x, time.time()),
                         f"{m['name']} is now the commissioner.")
                    st.rerun()
    if g["status"] in (lg.ACTIVE, lg.PLAYOFFS):
        people = [t for t, v in g["teams"].items() if v.get("owner") and not v.get("computer")]
        with st.container(border=True):
            a, b = st.columns([3, 2], vertical_alignment="bottom")
            team = a.selectbox("Act for a team", people, key="comm_team", format_func=lambda t: g["teams"][t]["name"])
            if b.button("Set its best lineup", key="comm_lineup"):
                s.do(g["id"], lambda d: lg.best_lineup_for(d, s.visitor.id, team, s.players(g), time.time()),
                     f"Best lineup set for {g['teams'][team]['name']}.")
                st.rerun()
            st.caption("For a manager who is away: their best lineup from the next unlocked week. They can change it "
                       "again whenever they are back.")
            if others:
                x, y = st.columns([3, 2], vertical_alignment="bottom")
                who = x.selectbox("Hand the league to", others, key="comm_next",
                                  format_func=lambda u: g["members"][u]["name"])
                if y.button("Make commissioner", key="comm_hand_season"):
                    s.do(g["id"], lambda d: lg.hand_over(d, s.visitor.id, who, time.time()),
                         f"{g['members'][who]['name']} is now the commissioner.")
                    st.rerun()


# --- settings ----------------------------------------------------------------------------------------------

def settings_panel(s: Any, g: dict) -> None:
    """Everyone sees the settings and their history; the commissioner may change what is not locked."""
    ui, st = _ui(), s.st
    if g["status"] != lg.FORMING:
        commissioner_tools(s, g)
    current, blocked = Settings.from_state(g["settings"]), ls.locks(g)
    rows = [{"Setting": ls.LABELS[k], "Now": ls.describe(k, v),
             "Can change": "No: " + blocked[k] if k in blocked else "Yes"}
            for k, v in g["settings"].items() if k in ls.LABELS and not _unused(g["settings"], k)]
    st.dataframe(rows, hide_index=True, width="stretch")
    if g["commissioner"] == s.visitor.id and g["status"] != lg.COMPLETE:
        _editor(s, g, current, blocked)
    st.markdown("**Settings history**")
    for h in ls.history(g):
        when = time.strftime("%b %d", time.localtime(h["at"]))
        week = f", from week {h['from_week']}" if h["from_week"] else ""
        reason = f" Reason: {ui.plain(h['reason'])}" if h["reason"] else ""
        st.markdown(f"- {when}, {ui.plain(h['by_name'])}{week}: " + "; ".join(ui.plain(x) for x in h["lines"]) + reason)
    if not g.get("settings_history"):
        st.caption("No changes since the league was created.")


def _unused(state: dict, k: str) -> bool:
    return (k == "weights" and state["scoring"] == CATEGORIES) or (k == "categories" and state["scoring"] == POINTS)


def _editor(s: Any, g: dict, current: Settings, blocked: dict) -> None:
    ui, st = _ui(), s.st
    if not st.toggle("Change settings", key=f"settings_open_{g['id']}"):  # a toggle: this may sit inside an expander
        return
    with st.container(border=True):
        with st.form(f"settings_{g['id']}"):
            scoring = st.selectbox("Scoring", list(ui.SCORING), format_func=ui.SCORING.get,
                                   index=list(ui.SCORING).index(current.scoring), disabled="scoring" in blocked)
            weights = dict(current.weights)
            if current.scoring == POINTS:
                cols = st.columns(len(_WEIGHT_STATS))
                for col, stat in zip(cols, _WEIGHT_STATS):
                    weights[stat] = col.number_input(stat, -5.0, 10.0, float(current.weights.get(stat, 0.0)), 0.5,
                                                     disabled="weights" in blocked, key=f"w_{g['id']}_{stat}")
            a, b, c = st.columns(3)
            sizes = [n for n in (2, 4, 8) if n <= len(g["teams"]) or g["status"] == lg.FORMING and n <= g["size"]]
            playoffs = a.selectbox("Playoff teams", sizes, index=sizes.index(current.playoff_teams)
                                   if current.playoff_teams in sizes else 0, disabled="playoff_teams" in blocked)
            waiver = b.selectbox("Waiver days", (0, 1, 2, 3), index=(0, 1, 2, 3).index(current.waiver_days)
                                 if current.waiver_days in (0, 1, 2, 3) else 1, disabled="waiver_days" in blocked)
            clock = c.selectbox("Seconds a pick", (30, 60, 90, 120), index=(30, 60, 90, 120).index(current.pick_seconds)
                                if current.pick_seconds in (30, 60, 90, 120) else 1, disabled="pick_seconds" in blocked)
            presets = list(ROSTER_PRESETS)
            preset = next((n for n, v in ROSTER_PRESETS.items() if tuple(v) == current.slots), None)
            roster = st.selectbox("Roster", presets + ([] if preset else ["As now"]),
                                  index=presets.index(preset) if preset else len(presets), disabled="slots" in blocked)
            review = st.checkbox("The commissioner reviews trades before they go through",
                                 value=current.trade_review == "commissioner", disabled="trade_review" in blocked)
            w, x = st.columns(2)
            waivers = w.selectbox("Waivers", ("priority", "faab"), index=("priority", "faab").index(current.waivers),
                                  format_func=lambda v: ls.describe("waivers", v), disabled="waivers" in blocked)
            kind = x.selectbox("Draft", ("snake", "auction"), index=("snake", "auction").index(current.draft_type),
                               format_func=lambda v: ls.describe("draft_type", v), disabled="draft_type" in blocked)
            reason = st.text_input("Reason (optional, shown in the history)", max_chars=ls.REASON_LIMIT)
            look = st.form_submit_button("Review changes")
        if look:
            state = {**current.to_state(), "scoring": scoring, "playoff_teams": playoffs, "waiver_days": waiver,
                     "pick_seconds": clock, "trade_review": "commissioner" if review else "none",
                     "waivers": waivers, "draft_type": kind}
            if current.scoring == POINTS:
                state["weights"] = {k: float(v) for k, v in weights.items() if float(v)}
            if scoring == POINTS and current.scoring != POINTS and not current.weights:
                state["weights"] = dict(DEFAULT_WEIGHTS)
            if roster in ROSTER_PRESETS:
                state["slots"] = list(ROSTER_PRESETS[roster])
            try:
                new = Settings.from_state(state)
                ls.check(g, new)
                st.session_state[_PENDING] = {"league": g["id"], "state": new.to_state(), "reason": reason}
            except (ValueError, lg.LeagueError) as exc:
                st.session_state.pop(_PENDING, None)
                st.error(str(exc))
        pending = st.session_state.get(_PENDING)
        if pending and pending["league"] == g["id"]:
            new = Settings.from_state(pending["state"])
            changes = ls.diff(g["settings"], new.to_state())
            st.markdown("**These settings will change:**")
            for k, (b4, after) in changes.items():
                st.markdown(f"- {ls.LABELS[k]}: {ui.plain(ls.describe(k, b4))} → {ui.plain(ls.describe(k, after))}")
            for line in ls.consequences(g, changes):
                st.caption(line)
            a, b = st.columns(2)
            if a.button("Confirm changes", type="primary", key="settings_confirm"):
                st.session_state.pop(_PENDING, None)
                s.do(g["id"], lambda d: lg.change_settings(d, s.visitor.id, new, time.time(), pending["reason"]),
                     "Settings changed. Every manager sees the change in the history.")
                st.rerun()
            if b.button("Cancel", key="settings_cancel"):
                st.session_state.pop(_PENDING, None)
                st.rerun()
