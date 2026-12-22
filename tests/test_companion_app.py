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
    at = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)  # a first run takes about 5 s; 60 s allows for a shared test machine
    return at


def page_text(at):
    return " ".join(str(x.value) for kind in (at.title, at.subheader, at.markdown, at.caption, at.info, at.warning) for x in kind)


def go(app, page):
    app.sidebar.radio(key="companion_page").set_value(page).run()
    assert not app.exception
    return page_text(app)


def test_every_page_opens_and_says_the_data_is_recorded(app):
    app.run()
    assert not app.exception and any('role="heading" aria-level="1">My Team Today<' in str(m.value)
                                     for m in app.markdown)
    first = page_text(app)
    assert "Basketball Companion" in first and "Playoff picture" in first and "Nothing on this page is live" in first
    assert "Legacy watch" in first and "Ask about this" not in str([t.label for t in app.text_input])  # AI is off
    live = go(app, "Live Game Center")
    assert "What it takes" in live or "Momentum" in live or "chance the" in live
    assert 'class="hk-game"' in live and "What this game means for the Knicks" in live  # scoreboard and stakes
    assert "Knicks" in go(app, "Standings")
    legacy = go(app, "Legacy Tracker")
    assert "Official franchise rankings" in legacy and "132 more to pass Walt Frazier" in legacy


def test_choice_of_team_is_remembered(app):
    app.run()
    app.selectbox(key="companion_team").select("BOS").run()
    assert not app.exception
    assert app.session_state["companion_profile"]["team"] == "BOS"
    shown = page_text(app)  # the recorded game: up two with four seconds left
    assert "Celtics 116, Pistons 114" in shown and "98% chance the Celtics win, up 2 with 4.0 seconds left" in shown
    assert "100% chance" not in shown
    from nba_persistent_state import build_nba_disk_state

    class St:
        session_state = app.session_state.filtered_state

    assert build_nba_disk_state(St)["companion_profile"]["team"] == "BOS"


def test_archive_and_old_command_center_links(app):
    app.query_params["suite_page"] = "🏆 Playoff Bracket"
    app.session_state["page_override"] = "🏆 Playoff Bracket"
    app.run()
    assert not app.exception
    assert app.session_state["companion_page"] == "2026 playoffs archive"
    assert app.session_state["nba_choose_page"] == "🏆 Playoff Bracket"
    assert "kept as an archive" in page_text(app)


@pytest.mark.parametrize("label,page", [("🔴 Live Game Center", "Live Game Center"), ("👑 Legacy Tracker", "Legacy Tracker"),
                                        ("🧠 Matchup Intelligence", "2026 playoffs archive"), ("My Team Today", "My Team Today")])
def test_old_labels_lead_to_the_page_that_replaced_them(label, page):
    from hoops_core import navigation as nav

    state = {"page_override": label}
    nav.follow_link(state)
    assert state[nav.PAGE_KEY] == page and state[nav.KEY] == nav.COMPANION
    assert ("page_override" in state) == (page == nav.ARCHIVE)


def test_no_invented_logs_or_standouts():
    import streamlit_app as sa

    assert sa.mvp_for_game("New York Knicks", "Miami Heat", 99, "New York Knicks") == ("", "")
    assert sa.win_prob(5, 4, True, clock="PT00M10.00S") == 99
    assert sa.win_prob(-4, 4, False, final=True) == 0
    assert sa.win_prob(5, 4, True, clock="12:00") < 85


def test_the_customer_setting_keeps_live_pages_for_the_postseason(app, monkeypatch):
    """live_season = "playoffs": in December the live pages say the companion opens with the playoffs."""
    monkeypatch.setenv("HOOPS_LIVE_SEASON", "playoffs")
    app.run()
    assert not app.exception
    text = page_text(app)
    assert "opens when the playoffs begin" in text and "Playoff picture" not in text
    assert "opens when the playoffs begin" in go(app, "Live Game Center")
    assert "opens when the playoffs begin" in go(app, "Standings")
    monkeypatch.setenv("HOOPS_LIVE_SEASON", "all")
    assert "opens when the playoffs begin" not in go(app, "My Team Today")
