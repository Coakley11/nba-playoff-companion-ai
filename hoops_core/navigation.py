"""The two primary experiences. A build only offers the ones it contains."""

from __future__ import annotations

from importlib.util import find_spec
from typing import Any

COMPANION = "Basketball Companion"
FANTASY = "Fantasy Basketball"
KEY = "hoops_experience"


def available() -> list[str]:
    return [COMPANION] + ([FANTASY] if find_spec("fantasy") else [])


def choose(st: Any) -> str:
    """Sidebar switch between the experiences; hidden when there is only one."""
    options = available()
    if len(options) == 1:
        return COMPANION
    if st.session_state.get(KEY) not in options:
        st.session_state[KEY] = COMPANION
    return st.sidebar.radio("Experience", options, key=KEY)
