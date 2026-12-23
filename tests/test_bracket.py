"""The playoff bracket, rebuilt from the real 2025-26 playoffs (recorded data)."""

import sys
from datetime import date
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from hoops_fixtures import provider  # noqa: E402

from companion import bracket  # noqa: E402
from hoops_core.standings import from_results  # noqa: E402

SEASON = provider().schedule("2025-26").data
TABLE = from_results(SEASON)


def upto(day):
    return [g for g in SEASON if g["date"] < day]


def test_the_whole_bracket_comes_out_right():
    s = bracket.series_list(SEASON, TABLE)
    assert [sum(x["round"] == r for x in s) for r in (1, 2, 3, 4)] == [8, 4, 2, 1]
    final = next(x for x in s if x["round"] == 4)
    assert set(final["teams"]) == {"NYK", "SAS"} and final["winner"] == "NYK"
    east_r2 = {frozenset(x["teams"]) for x in s if x["round"] == 2 and x["conference"] == "East"}
    assert east_r2 == {frozenset({"NYK", "PHI"}), frozenset({"CLE", "DET"})}
    assert {x["half"] for x in s if x["round"] == 1} == {"a", "b"}


def test_series_chances_behave():
    r = bracket.ratings(SEASON)
    assert bracket.series_chance("NYK", "ATL", 3, 0, True, r) > 0.9
    p = bracket.series_chance("NYK", "ATL", 0, 0, True, r)
    assert abs(p + bracket.series_chance("ATL", "NYK", 0, 0, False, r) - 1) < 1e-9
    assert bracket.series_chance("NYK", "ATL", 4, 2, True, r) == 1.0


def test_title_chances_follow_the_bracket():
    start = bracket.title_chances(upto(date(2026, 4, 20)), TABLE, sims=800)
    assert len(start) >= 10 and abs(sum(start.values()) - 1) < 1e-9
    finals = bracket.title_chances(upto(date(2026, 6, 3)), TABLE, sims=800)
    assert set(finals) == {"NYK", "SAS"} and abs(sum(finals.values()) - 1) < 1e-9
    assert bracket.title_chances(upto(date(2026, 4, 1)), TABLE) == {}  # no bracket yet


def test_rooting_names_the_next_opponent_and_why():
    during = bracket.rooting(upto(date(2026, 5, 9)), TABLE, "NYK")
    assert during and "Cavaliers" in during[0] and "Pistons" in during[0]
    after = bracket.rooting(upto(date(2026, 5, 19)), TABLE, "NYK")  # both East semifinals over
    assert any("Next opponent" in x and "Cavaliers" in x for x in after)
    assert bracket.rooting(SEASON, TABLE, "BOS") == []  # out in the first round


def test_round_chances_add_up_and_settle_as_rounds_finish():
    start = bracket.round_chances(upto(date(2026, 4, 20)), TABLE, sims=600)
    assert len(start) == 16
    for path in start.values():
        assert path == sorted(path, reverse=True)  # you cannot reach a round without winning the one before
    for rnd, total in enumerate((8, 4, 2, 1)):
        assert abs(sum(p[rnd] for p in start.values()) - total) < 1e-9
    assert bracket.title_chances(upto(date(2026, 4, 20)), TABLE, sims=600) == {
        t: p[3] for t, p in start.items() if p[3] > 0}
    finals = bracket.round_chances(upto(date(2026, 6, 3)), TABLE, sims=600)
    assert finals["NYK"][:3] == [1.0, 1.0, 1.0] and finals["SAS"][:3] == [1.0, 1.0, 1.0]
    assert finals["ATL"] == [0.0, 0.0, 0.0, 0.0]


def test_bracket_rows_say_where_each_series_stands():
    rows = bracket.bracket_rows(SEASON, TABLE)
    final = next(r for r in rows if r["round"] == 4)
    assert final["state"].startswith("Knicks won 4-") and final["chance"] is None
    mid = bracket.bracket_rows(upto(date(2026, 4, 24)), TABLE)
    open_ = [r for r in mid if r["chance"] is not None]
    assert open_ and all(0 < r["chance"] < 1 for r in open_)
    assert all(r["state"].startswith("Tied") or " lead " in r["state"] for r in open_)
    assert {bracket.ROUNDS[r["round"]] for r in rows} == {"First round", "Conference semifinals", "Conference finals",
                                                          "NBA Finals"}


def test_the_rooting_guide_ranks_other_series_by_what_they_mean_for_your_title_chance():
    games = upto(date(2026, 4, 25))  # first round under way
    guide = bracket.rooting_guide(games, TABLE, "NYK", sims=400)
    assert guide and all("NYK" not in r["teams"] for r in guide)
    assert len(guide) <= 7 and [r["swing"] for r in guide] == sorted((r["swing"] for r in guide), reverse=True)
    for r in guide:
        other = next(t for t in r["teams"] if t != r["root_for"])
        assert r["if"][r["root_for"]] >= r["if"][other]
    assert guide == bracket.rooting_guide(games, TABLE, "NYK", sims=400)  # the same answer every time
    start = bracket.round_chances(games, TABLE, sims=400, seed=11)["NYK"][3]
    assert abs(guide[0]["now"] - start) < 1e-9
    assert bracket.rooting_guide(SEASON, TABLE, "BOS") == []  # out already


def test_the_rooting_guide_shows_under_the_bracket_when_asked():
    from streamlit.testing.v1 import AppTest

    page = '''
import sys
sys.path[:0] = [%r, %r]
from datetime import date
import streamlit as st
from hoops_fixtures import provider
from hoops_core.sourced import Sourced
from hoops_core.standings import from_results
from companion import ui
season = provider().schedule("2025-26").data
games = [g for g in season if g["date"] < date(2026, 4, 25)]
ui.render_bracket(st, Sourced(games, fetched_at=1.0), Sourced(from_results(season), fetched_at=1.0), "NYK")
''' % (str(Path(__file__).parent), str(Path(__file__).parent.parent))
    at = AppTest.from_string(page, default_timeout=60).run()
    assert not at.exception and len(at.dataframe) == 2
    at.toggle(key="companion_rooting").set_value(True).run()
    assert not at.exception and len(at.dataframe) == 3
    assert any("Rooting guide for the Knicks" in str(m.value) for m in at.markdown)


def test_what_the_next_playoff_game_means_for_the_series_and_the_title():
    games = upto(date(2026, 4, 24))  # first round under way
    stake = bracket.game_stakes(games, TABLE, "NYK", sims=600)
    assert stake and stake["round"] == 1 and stake["opponent"]
    w, o = stake["now"]
    assert stake["win"]["score"] == (w + 1, o) and stake["loss"]["score"] == (w, o + 1)
    assert stake["win"]["series"] > stake["series_now"] > stake["loss"]["series"]
    assert stake["win"]["title"] >= stake["loss"]["title"]  # the same random numbers in both cases
    line = bracket.stakes_line(stake, "Knicks", "Hawks")
    assert line.startswith("Our estimate: with a win against the Hawks") and "title" in line and "100%" not in line
    assert bracket.game_stakes(SEASON, TABLE, "NYK") is None  # no open series once the playoffs are over
    assert bracket.game_stakes(upto(date(2026, 4, 1)), TABLE, "NYK") is None  # no bracket yet


def test_a_series_winning_game_and_an_elimination_game_are_said_plainly():
    stake = {"win": {"score": (4, 2), "series": 1.0, "title": 0.31}, "loss": {"score": (3, 3), "series": 0.55,
                                                                             "title": 0.16}}
    line = bracket.stakes_line(stake, "Knicks", "Celtics")
    assert "the series is theirs (title 31%)" in line and "they are level at 3-3 and the chance drops to 55%" in line
    out = {"win": {"score": (3, 3), "series": 0.5, "title": 0.1}, "loss": {"score": (2, 4), "series": 0.0, "title": 0.0}}
    assert "they are out (title under 1%)" in bracket.stakes_line(out, "Knicks", "Celtics")
