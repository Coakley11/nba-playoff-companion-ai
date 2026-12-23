"""Command Center milestones: meaningful, once per thing, and never private content."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path[:0] = [str(Path(__file__).parent), str(ROOT)]
from hoops_core import activity  # noqa: E402


class St:
    def __init__(self):
        self.session_state = {}


@pytest.fixture
def sent(monkeypatch):
    import nba_activity

    calls = []
    monkeypatch.setenv("HOOPS_ACTIVITY", "on")
    monkeypatch.setattr(nba_activity, "_record", lambda event, **kw: calls.append((event, kw)))
    return calls


def test_a_milestone_is_sent_once_per_thing_with_safe_fields_only(sent):
    st = St()
    assert activity.milestone(st, "fantasy", "lab_run", "Ran the strategy lab: 12 simulated seasons", once="r1",
                              metrics={"seasons": 12, "notes": "my secret plan", "strategy_name": "Punt FT%",
                                       "team": "New York Knicks", "blob": {"x": 1}}, resume="strategy")
    assert not activity.milestone(st, "fantasy", "lab_run", "again", once="r1")  # a refresh sends nothing
    assert activity.milestone(st, "fantasy", "lab_run", "Ran it again", once="r2")
    (event, kw), _ = sent
    assert event == "fantasy_lab_run" and kw["resume_key"] == "basketball:fantasy:strategy"
    assert kw["metrics"] == {"seasons": 12, "team": "New York Knicks", "page": "Fantasy Basketball"}
    assert "secret" not in str(sent) and "Punt" not in str(sent)


def test_reporting_can_be_switched_off(sent, monkeypatch):
    monkeypatch.setenv("HOOPS_ACTIVITY", "off")
    assert not activity.milestone(St(), "companion", "live_game", "Followed a game", once="g1")
    assert sent == []


PAGE = "import streamlit as st\nfrom fantasy.ui import render_fantasy_home\nrender_fantasy_home(st)"


def test_the_fantasy_journey_reports_its_milestones_and_no_private_content(sent, monkeypatch):
    from hoops_fixtures import provider
    from streamlit.testing.v1 import AppTest

    from hoops_core import provider as pv

    monkeypatch.setattr(pv, "_default", provider())
    app = AppTest.from_string(PAGE, default_timeout=90)
    app.session_state["fantasy_section"] = "Draft strategy"
    app.run()
    next(t for t in app.text_input if t.label == "Name").input("My secret punt plan")
    next(t for t in app.text_area if t.label.startswith("Notes")).input("private note: target bigs late")
    next(m for m in app.multiselect if m.label == "Chase these categories").set_value(["REB"])
    next(b for b in app.button if b.label == "Save the strategy").click().run()
    (key,) = app.session_state["fantasy_strategies"]
    app.button(key=f"plan_use_{key}").click().run()
    app.session_state["fantasy_section"] = "Draft simulator"
    app.run()
    app.selectbox(key="mock_teams").select(8).run()
    app.button(key="mock_start").click().run()
    app.run()  # a refresh reports nothing new
    events = [e for e, _ in sent]
    assert events.count("fantasy_strategy_saved") == 1 and events.count("fantasy_mock_started") == 1
    assert "secret" not in str(sent).lower() and "private note" not in str(sent)
    started = next(kw for e, kw in sent if e == "fantasy_mock_started")
    assert started["metrics"]["teams"] == 8 and started["metrics"]["custom"] is True
