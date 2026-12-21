"""The real app, driven through Streamlit's test runner with recorded NBA data."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path[:0] = [str(Path(__file__).parent), str(ROOT)]
from hoops_fixtures import provider  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

from hoops_core import provider as pv  # noqa: E402


@pytest.fixture
def app(monkeypatch, tmp_path):
    import requests

    import suite_user_persistence as sup
    import suite_workspace as ws
    import suite_workspace_registry as reg

    def blocked(self, method, url, **kwargs):
        raise requests.ConnectionError(f"network is off in tests: {url}")

    monkeypatch.setattr(requests.sessions.Session, "request", blocked)
    monkeypatch.setattr(pv, "_default", provider())
    monkeypatch.setattr(sup, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ws, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ws, "_PERSISTED_FILE", tmp_path / "suite_active_workspace.json")
    monkeypatch.setattr(reg, "REGISTRY_FILE", tmp_path / "workspaces" / "_ownership_registry.json")
    monkeypatch.setattr(reg, "ACTIVE_DIR", tmp_path / "workspaces" / "_active")
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=50)
    return at


def page_text(at):
    return " ".join(str(x.value) for kind in (at.title, at.subheader, at.markdown, at.caption, at.info, at.warning) for x in kind)


def test_opens_on_my_team_today(app):
    app.run()
    assert not app.exception
    assert app.title[0].value == "My Team Today"
    assert "Playoff picture" in page_text(app) and "Source: NBA stats" in page_text(app)


def test_choice_of_team_is_remembered(app):
    app.run()
    app.selectbox(key="companion_team").select("BOS").run()
    assert not app.exception
    assert app.session_state["companion_profile"]["team"] == "BOS"
    from nba_persistent_state import build_nba_disk_state

    class St:
        session_state = app.session_state.filtered_state

    assert build_nba_disk_state(St)["companion_profile"]["team"] == "BOS"


def test_legacy_tracker_leads_with_official_totals(app):
    app.run()
    app.radio(key="nba_choose_page").set_value("👑 Legacy Tracker").run()
    assert not app.exception
    shown = page_text(app)
    assert "Official franchise rankings" in shown and "placeholders" not in shown
    assert not [m for m in app.metric if m.label == "Final legacy score (fan model · actual exit)"]


def test_no_invented_logs_or_standouts():
    import streamlit_app as sa

    assert sa.mvp_for_game("New York Knicks", "Miami Heat", 99, "New York Knicks") == ("", "")
    assert sa.win_prob(5, 4, True, clock="PT00M10.00S") == 99
    assert sa.win_prob(-4, 4, False, final=True) == 0
    assert sa.win_prob(5, 4, True, clock="12:00") < 85
