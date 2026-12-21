"""Fantasy pages inside the real app, with recorded NBA data."""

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
    return AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=50)


def click_a_pick(at):
    next(b for b in at.button if str(b.key).startswith("mock_pick_") and b.key != "mock_pick_any").click().run()
    assert not at.exception


def test_switch_to_fantasy_and_draft_in_the_real_app(app):
    app.run()
    app.sidebar.radio(key="hoops_experience").set_value("Fantasy Basketball").run()
    assert not app.exception and app.title[0].value == "Fantasy Basketball"
    app.button(key="mock_start").click().run()
    click_a_pick(app)
    picks = app.session_state["fantasy_mock_draft"]["picks"]
    assert picks[0]["team_id"] == "me" and len(picks) == 19  # the other nine teams picked twice, back to us


def test_mock_draft_from_start_to_saved(monkeypatch):
    """Same page without the rest of the app around it, so all thirteen rounds run quickly."""
    monkeypatch.setattr(pv, "_default", provider())
    app = AppTest.from_string("import streamlit as st\nfrom fantasy.ui import render_fantasy_home\nrender_fantasy_home(st)",
                              default_timeout=20)
    app.run()
    app.selectbox(key="mock_teams").select(8).run()
    app.number_input(key="mock_seat").set_value(3).run()
    app.button(key="mock_start").click().run()
    assert not app.exception
    assert len(app.session_state["fantasy_mock_draft"]["picks"]) == 2  # two computer teams went first
    app.button(key="mock_pause").click().run()
    assert app.session_state["fantasy_mock_draft"]["status"] == "paused"
    app.button(key="mock_resume").click().run()
    for _ in range(13):
        click_a_pick(app)
    draft = app.session_state["fantasy_mock_draft"]
    assert draft["status"] == "complete" and len(draft["picks"]) == 104
    assert sum(p["team_id"] == "me" and p["source"] == "manual" for p in draft["picks"]) == 13
    app.run()
    assert len(app.session_state["fantasy_saved_drafts"]) == 1  # a rerun does not save it twice
