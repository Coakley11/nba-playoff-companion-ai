"""A Knicks fan through the recorded 2026 playoffs, from the first round to the title, on the real pages."""

import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from hoops_fixtures import provider  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

from hoops_core import provider as pv  # noqa: E402
from hoops_core.provider import DataHub  # noqa: E402

CODE = ("import streamlit as st\nfrom companion.ui import render_page\n"
        "st.session_state.setdefault('companion_profile', {'team': 'NYK', 'players': []})\n"
        "render_page(st, st.session_state.get('page', 'My Team Today'))")


def at(day: str):
    base = provider()
    noon = datetime.fromisoformat(day).replace(hour=16, tzinfo=timezone.utc).timestamp()
    return DataHub(base.games, base.players, pause=0, clock=lambda: noon)


def page_text(app):
    return " ".join(str(x.value) for kind in (app.markdown, app.caption, app.info, app.warning) for x in kind)


@pytest.mark.parametrize("day", ["2026-04-21", "2026-05-08", "2026-05-24", "2026-06-08"])
def test_the_fan_follows_the_knicks_round_by_round(monkeypatch, day):
    monkeypatch.setattr(pv, "_default", at(day))
    app = AppTest.from_string(CODE, default_timeout=90).run()
    assert not app.exception, app.exception
    today = page_text(app)
    assert "Following the New York Knicks" in today  # the page knows whose fan this is
    app.session_state["page"] = "Standings"
    app.run()
    assert not app.exception, app.exception
    standings = page_text(app)
    assert "Playoff bracket" in standings and 'class="hk-series"' in standings
    assert "Championship chances" in standings and "New York Knicks" in standings
    assert any(t.label == "Show my rooting guide" for t in app.toggle)  # the Knicks are still alive


def test_what_a_game_means_appears_for_the_knicks_series(monkeypatch):
    seen = []
    for day in ("2026-04-20", "2026-04-22", "2026-04-24", "2026-05-06", "2026-05-08", "2026-05-20", "2026-06-04"):
        monkeypatch.setattr(pv, "_default", at(day))
        app = AppTest.from_string(CODE, default_timeout=90).run()
        assert not app.exception, (day, app.exception)
        text = page_text(app)
        if "What this game means for the Knicks" in text:
            seen.append(day)
            assert "If the Knicks win" in text and "title" in text and "100%" not in text
    assert seen, "the series and title stakes never appeared on a Knicks game day"
