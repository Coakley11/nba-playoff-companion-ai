"""Season profile: splits counted from results and quarter scores."""

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from hoops_fixtures import provider  # noqa: E402

from companion import team_report  # noqa: E402


def game(i, home, away, hs, as_, day, hq=None, aq=None):
    return {"game_id": f"g{i}", "type": "regular", "status": "final", "postponed": False, "date": day,
            "home": {"tricode": home, "score": hs, "periods": hq or []},
            "away": {"tricode": away, "score": as_, "periods": aq or []}}


def test_splits_add_up_on_the_recorded_season():
    games = provider().schedule("2026-27").data
    p = team_report.profile(games, "NYK")
    won, lost = map(int, p["record"].split("-"))
    hw, hl = map(int, p["home"].split("-"))
    rw, rl = map(int, p["road"].split("-"))
    assert (hw + rw, hl + rl) == (won, lost) and won + lost == p["games"]
    assert sum(sum(map(int, v.split("-"))) for v in p["rest"].values()) == p["games"] - 1  # the first game has no rest count


def test_quarters_halftime_and_back_to_backs():
    d = date(2026, 11, 1)
    games = [game(1, "NYK", "BOS", 100, 98, d, [30, 20, 25, 25], [20, 20, 30, 28]),          # ahead at half, won by 2
             game(2, "BOS", "NYK", 110, 90, d + timedelta(days=1), [30, 30, 25, 25], [20, 25, 25, 20]),  # back-to-back, lost
             game(3, "NYK", "MIA", 120, 100, d + timedelta(days=4), [30, 30, 30, 30], [25, 25, 25, 25])]
    p = team_report.profile(games, "NYK")
    assert p["close"] == "1-0" and p["rest"]["back-to-back"] == "0-1" and p["ahead_at_half"] == "2-0"
    assert p["behind_at_half"] == "0-1" and p["quarters"][0] == round((30 + 20 + 30 - 20 - 30 - 25) / 3, 1)
    text = " ".join(team_report.lines(p, "Knicks"))
    assert "second night of a back-to-back: 0-1" in text and "2-0 when ahead at halftime and 0-1 when behind" in text


def test_nothing_to_say_without_games():
    assert team_report.profile([], "NYK") == {} and team_report.lines({}, "Knicks") == []
