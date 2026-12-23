"""Disk + cloud persistence for Basketball Companion."""

from __future__ import annotations

import copy
from typing import Any

from suite_user_persistence import (
    autosave_if_changed,
    sync_workspace_protocol,
)

APP_ID = "nba"

NBA_TEAM_SELECT_KEY = "favorite_team_sidebar"
NBA_PAGE_RADIO_KEY = "nba_choose_page"
_DISK_SHELL_KEY = "_nba_disk_shell_applied"
_TEAM_WIDGET_INIT_KEY = "_nba_team_widget_init"

_WORKSPACE_DEFAULT_TEAMS: dict[str, str] = {
    "daniel": "New York Knicks",
    "ariel": "Boston Celtics",
}

_PERSIST_KEYS = (
    "favorite_team_sidebar",
    "companion_profile",
    "companion_page",
    "hoops_experience",
    "page_override",
    "page_label_last",
    "USE_DEMO_BACKUP",
    "ENABLE_BRACKET_API_REFRESH",
    "dev_lab_enabled",
    "SHOW_PERF_DEBUG",
    "QA_MODE",
    "ULTRA_FAST_VALIDATION_MODE",
    "HOME_DASH_LIVE_UPDATES",
    "fantasy_saved_drafts",
    "fantasy_practice_season",
    "fantasy_strategies",
    "fantasy_preferred_strategy",
    "fantasy_active_draft",
    "manual_live_enabled",
    # Page sub-state
    "legacy_tracker_player",
    "pp_hub_player",
    "pp_hub_season",
    "pp_hub_stat",
    "_live_gc_sel_team",
    "_live_gc_gid",
    # Live Game Center manual override panel
    "manual_live_home_team",
    "manual_live_away_team",
    "manual_live_home_score",
    "manual_live_away_score",
    "manual_live_quarter",
    "manual_live_clock",
    "manual_live_status",
    "manual_live_series_score",
    "manual_live_top_performers",
    "manual_live_top_plays",
    "manual_live_injuries",
    "manual_live_notes",
)

_NBA_DYNAMIC_PREFIXES = (
    "load_matchup_intel_",
    "live_gc_last_known_",
    "live_gc_swing_",
)


def _collect_nba_dynamic_state(ss: dict[str, Any]) -> dict[str, Any]:
    dynamic: dict[str, Any] = {}
    for key in list(ss.keys()):
        sk = str(key)
        if any(sk.startswith(prefix) for prefix in _NBA_DYNAMIC_PREFIXES):
            try:
                dynamic[sk] = copy.deepcopy(ss[key])
            except Exception:
                dynamic[sk] = ss[key]
    return dynamic


def _apply_nba_dynamic_state(st: Any, dynamic: dict[str, Any]) -> None:
    for key, val in dynamic.items():
        try:
            st.session_state[key] = copy.deepcopy(val)
        except Exception:
            st.session_state[key] = val


def build_nba_disk_state(st: Any) -> dict[str, Any]:
    ss = st.session_state
    state: dict[str, Any] = {}
    for key in _PERSIST_KEYS:
        if key in ss:
            state[key] = copy.deepcopy(ss[key])
    team = ss.get("_nba_persist_team")
    if team:
        state["favorite_team"] = str(team)
    dynamic = _collect_nba_dynamic_state(ss)
    if dynamic:
        state["_nba_dynamic"] = dynamic
    return state


def clear_nba_startup_restore_flags(st: Any) -> None:
    """Reset disk shell + team widget init when workspace profile changes."""
    for key in (
        _DISK_SHELL_KEY,
        "_nba_disk_shell_had_state",
        _TEAM_WIDGET_INIT_KEY,
        "_nba_restore_team",
        "_nba_autosave_team",
        NBA_TEAM_SELECT_KEY,
    ):
        st.session_state.pop(key, None)


def default_team_for_workspace(team_keys: list[str], workspace_id: str | None = None) -> str:
    """Profile-aware default — avoid alphabetically-first Hawks for every non-Daniel profile."""
    try:
        from suite_workspace import get_active_workspace_id, normalize_workspace_id

        ws = normalize_workspace_id(workspace_id or get_active_workspace_id())
    except Exception:
        ws = "daniel"
    preferred = _WORKSPACE_DEFAULT_TEAMS.get(ws)
    if preferred and preferred in team_keys:
        return preferred
    if "New York Knicks" in team_keys:
        return "New York Knicks"
    return team_keys[0] if team_keys else ""


def init_nba_team_selector_state(
    st: Any,
    team_keys: list[str],
    *,
    nba_restored: bool = False,
) -> None:
    """Seed sidebar team widget once per session — never overwrite user picks on reruns."""
    if st.session_state.get(_TEAM_WIDGET_INIT_KEY):
        return
    keys = [t for t in team_keys if t]
    restore_team = st.session_state.pop("_nba_restore_team", None)
    if restore_team in keys:
        picked = restore_team
    elif st.session_state.get(NBA_TEAM_SELECT_KEY) in keys:
        picked = st.session_state[NBA_TEAM_SELECT_KEY]
    else:
        saved = st.session_state.get("favorite_team") or st.session_state.get("_nba_persist_team")
        if saved in keys:
            picked = saved
        elif not nba_restored and "_nba_restore_error" not in st.session_state:
            picked = default_team_for_workspace(keys)
        else:
            picked = default_team_for_workspace(keys)
    if picked in keys:
        st.session_state[NBA_TEAM_SELECT_KEY] = picked
        st.session_state["favorite_team"] = picked
        st.session_state["_nba_persist_team"] = picked
    st.session_state[_TEAM_WIDGET_INIT_KEY] = True


def apply_nba_disk_state(st: Any, state: dict[str, Any]) -> None:
    widget_ready = bool(st.session_state.get(_TEAM_WIDGET_INIT_KEY))
    team = state.pop("favorite_team", None)
    if team and not widget_ready:
        st.session_state["_nba_restore_team"] = team
        st.session_state["favorite_team"] = team
    dynamic = state.pop("_nba_dynamic", None)
    if isinstance(dynamic, dict):
        _apply_nba_dynamic_state(st, dynamic)
    for key, val in state.items():
        if widget_ready and key in (NBA_TEAM_SELECT_KEY, "favorite_team"):
            continue
        st.session_state[key] = copy.deepcopy(val)
    if not widget_ready:
        restored_team = st.session_state.get("_nba_restore_team") or st.session_state.get("favorite_team")
        if restored_team:
            st.session_state[NBA_TEAM_SELECT_KEY] = restored_team
    page_label = st.session_state.get("page_label_last") or st.session_state.get("page_override")
    if page_label:
        st.session_state[NBA_PAGE_RADIO_KEY] = page_label


def apply_nba_session_defaults(st: Any) -> None:
    """Return session keys to app widget defaults without touching playoff caches."""
    ss = st.session_state
    for key in _PERSIST_KEYS:
        ss.pop(key, None)
    for key in ("page_override", "page_label_last", "_nba_restore_team", "_nba_persist_team", "favorite_team"):
        ss.pop(key, None)
    ss.pop(NBA_TEAM_SELECT_KEY, None)
    ss.pop(NBA_PAGE_RADIO_KEY, None)
    for key in list(ss.keys()):
        sk = str(key)
        if any(sk.startswith(prefix) for prefix in _NBA_DYNAMIC_PREFIXES):
            ss.pop(key, None)
    ss.pop("_nba_dynamic", None)


_ACCOUNT_KEY = "_hoops_account"
# Everything basketball keeps about a person in the session, besides _PERSIST_KEYS.
_PERSONAL_KEYS = ("fantasy_mock_draft", "fantasy_saved_drafts", "fantasy_practice_season", "fantasy_strategies",
                  "fantasy_preferred_strategy", "fantasy_active_draft", "_hoops_milestones", "fantasy_section", "lab_result", "plan_editing", "fantasy_league_view", "fantasy_league_id", "fantasy_note", "ami_said", "ami_where", "live_center_game",
                  "hoops_ai_used", "_suite_activity_sig")
_PERSONAL_PREFIXES = ("companion_", "ai_", "climb_", "mock_", "room_", "lineup_", "fa_", "tr_", "trade_", "talk_",
                      "lab_", "plan_")


def start_clean_for_new_account(st: Any) -> bool:
    """When the signed-in account changes in an open tab, forget the last person's basketball state.

    Runs before saved state is restored, so one person's team, drafts or answers are never shown to, or saved
    into, another person's account.
    """
    from suite_auth import AUTH_USER_ID_KEY, is_auth_enabled

    ss = st.session_state
    now = str(ss.get(AUTH_USER_ID_KEY) or "") if is_auth_enabled() else "local"
    before = ss.get(_ACCOUNT_KEY)
    ss[_ACCOUNT_KEY] = now
    if before is None or before == now:
        return False
    apply_nba_session_defaults(st)
    clear_nba_startup_restore_flags(st)
    for key in [str(k) for k in ss.keys()]:
        if key in _PERSONAL_KEYS or key.startswith(_PERSONAL_PREFIXES):
            ss.pop(key, None)
    return True


def restore_nba_disk_shell(st: Any) -> bool:
    """Fast disk-only restore for shell widgets — once per session, no cloud round-trip."""
    if st.session_state.get(_DISK_SHELL_KEY):
        return bool(st.session_state.get("_nba_disk_shell_had_state"))
    try:
        from suite_user_persistence import _load_raw

        disk_state, _, _ = _load_raw(APP_ID)
    except Exception:
        st.session_state[_DISK_SHELL_KEY] = True
        st.session_state["_nba_disk_shell_had_state"] = False
        return False
    if disk_state:
        apply_nba_disk_state(st, disk_state)
    st.session_state[_DISK_SHELL_KEY] = True
    st.session_state["_nba_disk_shell_had_state"] = bool(disk_state)
    return bool(disk_state)


def prepare_nba_workspace(st: Any, *, cloud_first: bool = True) -> bool:
    """Authoritative workspace-scoped disk + cloud sync."""
    return sync_workspace_protocol(
        st,
        APP_ID,
        apply_state=lambda st_obj, s: apply_nba_disk_state(st_obj, s),
        cloud_first=cloud_first,
    )


def restore_nba_disk_state_once(st: Any) -> bool:
    """Backward-compatible alias — prefer ``prepare_nba_workspace()`` at startup."""
    return prepare_nba_workspace(st)


def persist_nba_team_change(st: Any, team: str) -> bool:
    """Immediately persist team selection for the active workspace profile."""
    st.session_state["_nba_persist_team"] = team
    st.session_state["favorite_team"] = team
    st.session_state["favorite_team_sidebar"] = team
    page = str(
        st.session_state.get("page_label_last")
        or st.session_state.get("page_override")
        or "NBA Companion"
    ).strip()
    try:
        from nba_activity import log_team_selected

        log_team_selected(team, page=page)
    except Exception:
        pass
    from suite_user_persistence import force_autosave

    return force_autosave(st, APP_ID, build_state=build_nba_disk_state, reason="team_change")


def autosave_nba_state(st: Any) -> None:
    autosave_if_changed(st, APP_ID, build_state=build_nba_disk_state)


def default_reset_nba_session(st: Any) -> None:
    """
    Full NBA reset: session defaults, fresh local disk, and cleared cloud ``full_session``.

    Called from sidebar Reset after ``reset_user_state`` deletes the disk file.
    """
    from suite_user_persistence import finalize_suite_reset

    apply_nba_session_defaults(st)
    fresh = build_nba_disk_state(st)
    finalize_suite_reset(st, APP_ID, fresh, summary="Reset to defaults")
