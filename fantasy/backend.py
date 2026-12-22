"""Which store leagues use, and who the current visitor is.

``[basketball] league_store``: "off" (default), "local" (files on this machine, for development) or "database".
The database has its own address and key, separate from the Suite's, so basketball development can never write to
the Suite's production project by accident.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fantasy.store import FileStore, Store
from hoops_core.config import setting


class Closed(Exception):
    """Leagues cannot be used here. The message is safe to show."""


@dataclass(frozen=True)
class Visitor:
    id: str
    name: str
    username: str = field(default="", compare=False)  # the account name others invite; "" if unknown


_stores: dict[tuple, Store] = {}


def _suite_host() -> str:
    try:
        from suite_storage_config import get_cloud_config

        cfg = get_cloud_config()
        return urlparse(cfg.url).hostname or "" if cfg else ""
    except Exception:
        return ""


def store() -> Store:
    mode = setting("league_store", "off").lower()
    if mode == "local":
        folder = setting("league_folder") or str(Path(__file__).resolve().parent.parent / "data" / "fantasy")
        return _stores.setdefault(("local", folder), FileStore(folder))
    if mode == "database":
        url, key = setting("league_db_url"), setting("league_db_key")
        if not url or not key:
            raise Closed("Private leagues are not set up yet.")
        host = urlparse(url).hostname or ""
        if host and host == _suite_host() and setting("league_db_shared").lower() != "approved":
            raise Closed("Private leagues are not open: the league database is the Suite's own project.")
        from fantasy.rest_store import RestStore

        return _stores.setdefault(("database", url, key), RestStore(url, key))
    raise Closed("Private leagues with friends are being built and are not open yet.")


def visitor(st: Any) -> Visitor:
    """The signed-in account. Without sign-in, only local development gets an identity."""
    from suite_auth import (AUTH_USER_ID_KEY, current_auth_email, is_auth_enabled, is_authenticated,
                            resolve_auth_external_id)

    ss = st.session_state
    if is_auth_enabled():
        uid = str(ss.get(AUTH_USER_ID_KEY) or "").strip()
        if not is_authenticated(ss) or not uid:
            raise Closed("Sign in to create or join a league.")
        try:
            username = resolve_auth_external_id(ss)  # the Suite's unique account name
        except Exception:
            username = ""
        return Visitor(uid, current_auth_email(ss).split("@")[0] or "Manager", username)
    if setting("league_store").lower() != "local":
        raise Closed("Leagues need sign-in, which is turned off here.")
    if setting("league_dev_users").lower() == "on" and (name := str(st.query_params.get("dev_user") or "").strip()):
        return Visitor(f"dev:{name}", name, name)
    from suite_workspace import get_active_workspace_id

    name = str(get_active_workspace_id(st))
    return Visitor(f"local:{name}", name.replace("_", " ").title(), name)
