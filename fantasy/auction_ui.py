"""The auction draft screen, shared by the mock draft and the league draft room.

``act(change)`` applies one change to the draft (directly for a mock, through the shared room's safe save for a
league) and may raise ``DraftError``.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from fantasy import auction as au
from fantasy import draft as dr
from fantasy import player_cards
from fantasy.widgets import label, matching


def _money(n: int) -> str:
    return f"\\${n}"  # escaped: Streamlit reads a pair of $ signs as mathematics


def status(st: Any, draft: dict, me: str, now: float) -> None:
    """The lot on the block, or whose turn it is to put one up."""
    names, teams = {p["id"]: p for p in draft["pool"]}, {t["id"]: t["name"] for t in draft["teams"]}
    left = au.seconds_left(draft, now)
    lot = draft["lot"]
    if draft["status"] == dr.PAUSED:
        st.metric("Draft paused", f"{int(draft['left'])}s left")
    elif lot:
        p = names[lot["player_id"]]
        lead = "you" if lot["leader"] == me else teams[lot["leader"]]
        st.metric(f"On the block: {p['name']}", f"{_money(lot['bid']).replace(chr(92), '')} to {lead}",
                  f"{int(left)}s left" if left is not None else None, delta_color="off")
    else:
        up = au.nominator(draft)
        who = "your turn to put a player up" if up and up["id"] == me else f"{up['name']} puts a player up" if up else ""
        st.metric(f"Purchase {len(draft['picks']) + 1}: {who}", f"{int(left)}s" if left is not None else "starting")


def controls(st: Any, draft: dict, me: str, act: Callable, key: str) -> None:
    """Bid buttons while a player is up; the nomination box when it is my turn."""
    if draft["status"] != dr.LIVE:
        return
    names = {p["id"]: p for p in draft["pool"]}
    budget, most, spots = draft["budgets"][me], au.max_bid(draft, me), au.spots_left(draft, me)
    st.caption(f"Your budget: {_money(budget)} for {spots} spot{'s' if spots != 1 else ''}. Highest bid you can make: "
               f"{_money(most)}. Virtual draft dollars, not real money.")
    lot = draft["lot"]

    def run(change: Callable) -> None:
        try:
            act(change)
        except dr.DraftError as exc:
            st.session_state[f"{key}_said"] = str(exc)
        # A button's callback runs before the screen redraws, so no explicit redraw is needed.

    if said := st.session_state.pop(f"{key}_said", None):
        st.warning(said)
    if lot:
        p = names[lot["player_id"]]
        worth = au.prices(draft).get(p["id"], 1)
        st.markdown(player_cards.STYLE + player_cards.card_html(p, f"Fair price about ${worth} by our board"),
                    unsafe_allow_html=True)
        if lot["leader"] == me:
            st.success("You have the top bid.")
            return
        why = au.can_bid(draft, me, lot["bid"] + 1)
        if why:
            st.caption(why)
            return
        a, b, c, d = st.columns(4, vertical_alignment="bottom")
        number = len(draft["picks"])
        a.button(f"Bid ${lot['bid'] + 1}", type="primary", key=f"{key}_b1_{number}_{lot['bid']}",
                 on_click=run, args=(lambda x, n=lot["bid"] + 1: au.bid(x, me, n, time.time()),))
        if lot["bid"] + 5 <= most:
            b.button(f"Bid ${lot['bid'] + 5}", key=f"{key}_b5_{number}_{lot['bid']}",
                     on_click=run, args=(lambda x, n=lot["bid"] + 5: au.bid(x, me, n, time.time()),))
        amount = c.number_input("Your bid", lot["bid"] + 1, max(most, lot["bid"] + 1), lot["bid"] + 1, 1,
                                key=f"{key}_amount_{number}_{lot['bid']}")
        d.button("Bid", key=f"{key}_bid_{number}_{lot['bid']}",
                 on_click=run, args=(lambda x, n=int(amount): au.bid(x, me, n, time.time()),))
        return
    up = au.nominator(draft)
    if not up or up["id"] != me:
        return
    free = dr.addable(draft, me)
    fair = au.prices(draft)
    text = st.text_input("Find a player to put up", key=f"{key}_nom_search", placeholder="Name, team or position")
    found = {p["id"]: f"{label(p)}: about ${fair.get(p['id'], 1)}" for p in matching(free, text)}
    if not found:
        st.caption("No available player matches.")
        return
    a, b, c = st.columns([3, 1, 1], vertical_alignment="bottom")
    chosen = a.selectbox("Player", list(found), format_func=found.get, key=f"{key}_nom_pick")
    opening = b.number_input("Opening bid", 1, max(1, most), 1, 1, key=f"{key}_nom_bid")
    c.button("Put up", type="primary", key=f"{key}_nominate",
             on_click=run, args=(lambda x: au.nominate(x, me, chosen, int(opening), time.time()),))


def boards(st: Any, draft: dict, me: str) -> None:
    names, teams = {p["id"]: p for p in draft["pool"]}, {t["id"]: t["name"] for t in draft["teams"]}
    st.dataframe([{"Team": t["name"] + (" (you)" if t["id"] == me else ""),
                   "Players": sum(p["team_id"] == t["id"] for p in draft["picks"]),
                   "Spent": sum(p["price"] for p in draft["picks"] if p["team_id"] == t["id"]),
                   "Left": draft["budgets"][t["id"]], "Highest bid": au.max_bid(draft, t["id"])}
                  for t in draft["teams"]], hide_index=True, width="stretch")
    if draft["picks"]:
        st.markdown("#### Latest purchases")
        st.dataframe([{"Player": names[p["player_id"]]["name"], "Team": teams[p["team_id"]], "Price": p["price"]}
                      for p in reversed(draft["picks"][-15:])], hide_index=True, width="stretch")
