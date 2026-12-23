"""Player pickers that stay fast. Browsers take seconds to redraw a menu holding every player after each pick."""

from __future__ import annotations

import unicodedata
from collections.abc import Callable
from typing import Any

SHOWN = 40


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().casefold().strip()


def matching(players: list[dict], text: str) -> list[dict]:
    """The best available players whose name, team or position contains ``text``."""
    wanted = _plain(text)
    if not wanted:
        return players[:SHOWN]
    return [p for p in players if wanted in _plain(p["name"]) or wanted == p["team"].casefold()
            or wanted.upper() in p["positions"]][:SHOWN]


def label(p: dict) -> str:
    return f"{p['rank']}. {p['name']} ({'/'.join(p['positions']) or '?'})"


def choose_anyone(st: Any, free: list[dict], key: str, draft: Callable[[str], None], *, disabled: bool = False) -> None:
    """Search for any available player and draft them."""
    search = f"{key}_search"
    a, b, c = st.columns([2, 3, 1], vertical_alignment="bottom")
    text = a.text_input("Find a player", key=search, placeholder="Name, team or position")
    found = {p["id"]: label(p) for p in matching(free, text)}
    if not found:
        b.caption("No available player matches.")
        return
    chosen = b.selectbox("Available players", list(found), format_func=found.get, key=f"{key}_any")

    def go() -> None:
        st.session_state[search] = ""
        draft(chosen)

    c.button("Draft", key=f"{key}_pick_any", on_click=go, disabled=disabled)


def edit_queue(st: Any, free: list[dict], queue: list[str], key: str) -> list[str]:
    """The private queue: a short line, and an editor only while it is open. Returns the queue as edited."""
    by_id = {p["id"]: p for p in free}
    saved = [q for q in queue if q in by_id]
    st.markdown("**Your private queue** (used in order if your clock runs out): "
                + (", ".join(by_id[q]["name"] for q in saved) if saved else "empty"))
    if not st.toggle("Edit queue", key=f"{key}_queue_open"):
        return saved
    text = st.text_input("Find a player for your queue", key=f"{key}_queue_search", placeholder="Name, team or position")
    options = list(dict.fromkeys(saved + [p["id"] for p in matching(free, text)]))
    names = {i: label(by_id[i]) for i in options}
    return st.multiselect("Queue", options, default=saved, format_func=names.get, key=f"{key}_queue_{'-'.join(saved)}")


def auto_choices(st: Any, draft: dict, team: str, key: str) -> tuple[str, str]:
    """How the app picks when your clock runs out or it drafts for you: queue mode and what to take without one."""
    from fantasy import draft as dr

    mode_now = draft.get("queue_modes", {}).get(team, "fixed")
    pref_now = draft.get("auto_prefs", {}).get(team, "coach")
    with st.expander("⚙️ When the app picks for you", expanded=False):
        a, b = st.columns(2)
        mode = a.radio("From my queue, take", list(dr.QUEUE_MODES), index=list(dr.QUEUE_MODES).index(mode_now),
                       format_func=dr.QUEUE_MODES.get, key=f"{key}_qmode")
        pref = b.radio("With nobody usable queued, take", list(dr.AUTO_PREFS), index=list(dr.AUTO_PREFS).index(pref_now),
                       format_func=dr.AUTO_PREFS.get, key=f"{key}_apref")
        st.caption("Used when your clock runs out, or when the app drafts for you. Only you see these.")
    return mode, pref
