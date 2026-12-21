"""Settings from the environment or the ``[basketball]`` block of Streamlit secrets. Secrets are never logged."""

from __future__ import annotations

import os


def setting(name: str, default: str = "") -> str:
    """``HOOPS_<NAME>`` in the environment wins over ``[basketball] <name>`` in secrets."""
    value = os.environ.get(f"HOOPS_{name.upper()}", "").strip()
    if value:
        return value
    try:
        import streamlit as st

        block = st.secrets.get("basketball")
        return str((block or {}).get(name, "") or "").strip() or default
    except Exception:  # no secrets file, or not running under Streamlit
        return default
