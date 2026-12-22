"""Franchise history from game.csv, checked against well-known seasons."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import pytest  # noqa: E402

from hoops_core import history  # noqa: E402


@pytest.fixture(autouse=True)
def archive_on(monkeypatch):
    """The archive is internal only, so it is off unless switched on; these tests switch it on."""
    monkeypatch.setenv("HOOPS_HISTORY_SOURCE", "archive")
    if not (history._loaded and history._loaded["seasons"]):  # load the 20 MB archive once, not for every test
        history._loaded = None


def season(team, year):
    return next(s for s in history.franchise(team) if s.year == year)


def test_famous_seasons_come_out_right():
    bulls = season("CHI", 1995)
    # The archive has no 1995-96 playoff games, so the title is not claimed; the next two are there.
    assert (bulls.wins, bulls.losses, bulls.champion, bulls.playoffs, bulls.label) == (72, 10, False, "missing", "1995-96")
    assert season("CHI", 1996).champion and season("CHI", 1997).champion
    warriors = season("GSW", 2015)
    assert (warriors.wins, warriors.losses, warriors.playoffs) == (73, 9, "lost in the Finals")
    assert season("LAL", 1971).wins == 69 and season("LAL", 1971).champion
    assert season("DEN", 2022).champion and season("TOR", 2018).champion


def test_moves_and_renames_stay_with_the_franchise():
    okc = history.summary("OKC")
    assert "Seattle SuperSonics" in okc["names"] and "1978-79" in okc["titles"]
    assert season("BKN", 2010).name == "New Jersey Nets"


def test_gaps_are_named_not_filled():
    assert 2012 in history.missing_years("BOS") and 1975 in history.missing_years("BOS")
    assert season("BOS", 1957).playoffs == "missing"  # the file has no playoff games that year
    assert all(s.year != 2012 for s in history.franchise("BOS") if s.complete)


def test_head_to_head_is_symmetric():
    a, b = history.head_to_head("BOS", "LAL")
    assert (b, a) == history.head_to_head("LAL", "BOS") and a + b > 300


def test_a_season_with_missing_games_is_not_shown_as_complete():
    early = [s for team in history.data()["seasons"] for s in history.franchise(team) if s.year == 1950]
    assert any(not s.complete for s in early)


def test_off_unless_switched_on(monkeypatch):
    monkeypatch.delenv("HOOPS_HISTORY_SOURCE")
    monkeypatch.setattr(history, "_loaded", None)
    assert not history.available() and history.franchise("BOS") == [] and history.summary("BOS") == {}
    assert history.series_record(3, 1) is None


def test_series_leads_from_history():
    n31, w31 = history.series_record(3, 1)
    n10, w10 = history.series_record(1, 0)
    assert n31 >= 100 and w31 / n31 > 0.9  # a 3-1 lead is rarely lost
    assert n10 > n31 and 0.6 < w10 / n10 < w31 / n31
    assert history.series_record(4, 0) is None  # a finished series is not a lead
