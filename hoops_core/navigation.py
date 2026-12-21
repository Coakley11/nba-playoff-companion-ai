"""The two primary experiences and the NBA Companion's pages.

The 2026 playoff pages are kept as an archive. Links from Command Center that name one of the old pages still work.
"""

from __future__ import annotations

from importlib.util import find_spec
from typing import Any

COMPANION = "NBA Companion"
FANTASY = "Fantasy Basketball"
KEY = "hoops_experience"
PAGE_KEY = "companion_page"

TODAY, LIVE, STANDINGS, LEGACY, ARCHIVE = (
    "My Team Today", "Live Game Center", "Standings", "Legacy Tracker", "2026 playoffs archive")
PAGES = (TODAY, LIVE, STANDINGS, LEGACY, ARCHIVE)


def available() -> list[str]:
    return [COMPANION] + ([FANTASY] if find_spec("fantasy") else [])


def follow_link(state: Any) -> None:
    """Turn an old page label left by a Command Center link into the page that replaced it."""
    asked = str(state.get("page_override") or "")
    if not asked:
        return
    state[KEY] = FANTASY if FANTASY in asked and FANTASY in available() else COMPANION
    page = next((p for p in (TODAY, LIVE, STANDINGS, LEGACY) if p in asked), None)
    if FANTASY in asked:
        state.pop("page_override", None)
    elif page:
        state[PAGE_KEY] = page
        state.pop("page_override", None)
    else:
        state[PAGE_KEY] = ARCHIVE  # the archive reads page_override itself


def _follow_team(st: Any) -> None:
    """A Command Center link can name the team it was about."""
    from companion.profile import SESSION_KEY, from_state
    from hoops_core.teams import resolve

    try:
        team = resolve(st.query_params.get("suite_team"))
    except Exception:
        return
    if team:
        profile = from_state(st.session_state.get(SESSION_KEY))
        profile.team = team["tricode"]
        st.session_state[SESSION_KEY] = profile.to_state()


def choose(st: Any) -> tuple[str, str]:
    """Draw the sidebar navigation. Returns (experience, page)."""
    linked = bool(st.session_state.get("page_override"))
    follow_link(st.session_state)
    if linked:
        _follow_team(st)
    options = available()
    if st.session_state.get(KEY) not in options:
        st.session_state[KEY] = COMPANION
    if st.session_state.get(PAGE_KEY) not in PAGES:
        st.session_state[PAGE_KEY] = TODAY
    experience = st.sidebar.radio("Experience", options, key=KEY) if len(options) > 1 else COMPANION
    if experience == FANTASY:
        return experience, FANTASY
    return experience, st.sidebar.radio("Page", PAGES, key=PAGE_KEY)


def in_archive(state: Any) -> bool:
    return state.get(KEY, COMPANION) == COMPANION and state.get(PAGE_KEY) == ARCHIVE
