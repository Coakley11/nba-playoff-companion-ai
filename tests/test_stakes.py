"""What a game means for your team, in words: only differences bigger than the simulation's noise are reported."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from companion import stakes  # noqa: E402


def swing(home="MIA", away="BOS", knicks=(0.62, 0.55), se=0.01, heat=(0.7, 0.6), celtics=(0.8, 0.9)):
    return {"home": home, "away": away, "home_share": 0.5,
            "if_home": {"NYK": knicks[0], "MIA": heat[0], "BOS": celtics[0]},
            "if_away": {"NYK": knicks[1], "MIA": heat[1], "BOS": celtics[1]},
            "se": {"NYK": se, "MIA": se, "BOS": se}}


def test_root_for_the_side_that_helps_your_team():
    m = stakes.meaning(swing(), "NYK")
    assert not m["own"] and m["root_for"] == "MIA" and m["against"] == "BOS" and abs(m["gap"] - 0.07) < 1e-9
    assert stakes.line(swing(), "NYK") == ("Root for the Heat: the chance the Knicks make the playoffs is 62% if the "
                                           "Heat win and 55% if the Celtics win (our estimate).")
    flipped = stakes.meaning(swing(knicks=(0.5, 0.58)), "NYK")
    assert flipped["root_for"] == "BOS" and flipped["if_root"] == 0.58


def test_noise_is_not_a_reason_to_root():
    small = swing(knicks=(0.60, 0.585), se=0.01)  # 1.5 points, but the margin of error is 2 points
    assert not stakes.measurable(small, "NYK") and "no measurable difference" in stakes.line(small, "NYK")
    assert stakes.rooting_today({"g1": small, "g2": swing()}, "NYK")[0]["game_id"] == "g2"
    assert len(stakes.rooting_today({"g1": small}, "NYK")) == 0


def test_your_own_game_says_what_a_win_and_a_loss_do():
    own = swing(home="NYK", away="BOS", knicks=(0.70, 0.58))
    m = stakes.meaning(own, "NYK")
    assert m["own"] and m["if_root"] == 0.70 and m["if_not"] == 0.58 and m["against"] == "BOS"
    assert "a Knicks win puts their playoff chance at 70%; a loss leaves it at 58%" in stakes.line(own, "NYK")
    away_side = stakes.meaning(swing(home="BOS", away="NYK", knicks=(0.5, 0.6)), "NYK")
    assert away_side["if_root"] == 0.6 and away_side["if_not"] == 0.5
    assert stakes.rooting_today({"own": own}, "NYK") == []  # your own game is not "another game"


def test_the_game_at_a_glance_takes_the_fans_side():
    from companion.ui import _glance

    trail = [{"home": h, "away": a, "period": 1, "clock_seconds": c}
             for h, a, c in ((0, 0, 720), (5, 0, 600), (5, 8, 500), (5, 14, 400))]
    game = {"status": "live", "home": {"tricode": "NYK"}, "away": {"tricode": "BOS"}}
    chips = _glance(trail, game, "NYK")
    assert ("1 lead change", "info") in chips
    assert ("Biggest lead: Knicks 5", "good") in chips and ("Biggest lead: Celtics 9", "info") in chips
    assert ("Celtics on a 14-0 run", "warn") in chips  # bad news for a Knicks fan
    assert ("Celtics on a 14-0 run", "good") in _glance(trail, game, "BOS")
    assert not any("run" in t for t, _ in _glance(trail, {**game, "status": "final"}, "NYK"))
    assert _glance(trail[:1], game, "NYK") == []
