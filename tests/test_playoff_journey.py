"""A Knicks fan through the recorded 2026 playoffs, from the first round to the title, on the real pages."""

import sys
from datetime import date, datetime, timezone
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


class MorningOf:
    """The recorded 2025-26 season as it stood on the morning of ``day``: games from that day on have not been
    played yet, and the standings are worked out from the results so far."""

    def __init__(self, base, day: str):
        self.base, self.day = base, date.fromisoformat(day)
        self.offers = {o for o in base.offers if o not in ("standings", "scoreboard")}

    def __getattr__(self, name):
        return getattr(self.base, name)

    def now(self):  # noon Eastern on that day (the hub asks its supplier for the time)
        return datetime.combine(self.day, datetime.min.time()).replace(hour=16, tzinfo=timezone.utc)

    def schedule(self, season):
        games = self.base.schedule(season)
        if season != "2025-26":
            return games
        return [g if g["date"] < self.day else
                {**g, "status": "scheduled", "period": 0, "clock_seconds": None,
                 "home": {**g["home"], "score": None, "periods": []},
                 "away": {**g["away"], "score": None, "periods": []}} for g in games]


def at(day: str):
    base = provider()
    noon = datetime.fromisoformat(day).replace(hour=16, tzinfo=timezone.utc).timestamp()
    games = MorningOf(base.games, day)
    return DataHub(games, base.players, pause=0, clock=lambda: noon)


def page_text(app):
    """What the page says, without the shared stylesheet (whose CSS has numbers like 100% in it)."""
    import re

    text = " ".join(str(x.value) for kind in (app.markdown, app.caption, app.info, app.warning) for x in kind)
    return re.sub(r"<style>.*?</style>", "", text, flags=re.S)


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
