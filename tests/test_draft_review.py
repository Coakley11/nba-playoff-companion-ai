"""Post-draft grades (Baseball Explorer's analysis, adapted)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from fantasy import draft_review as dv  # noqa: E402

TEAMS = [{"id": "a", "name": "Aces"}, {"id": "b", "name": "Bulls"}]


def test_value_is_how_much_later_than_the_board_place():
    picks = [{"number": 1, "team_id": "a", "player_id": "x"}, {"number": 2, "team_id": "b", "player_id": "y"},
             {"number": 3, "team_id": "b", "player_id": "z"}, {"number": 4, "team_id": "a", "player_id": "w"}]
    r = dv.review(picks, {"x": 1, "y": 5, "z": 2, "w": 9}, TEAMS)
    by = {g["player_id"]: g for g in r["picks"]}
    assert by["z"]["value"] == 1 and by["y"]["value"] == -3 and by["w"]["value"] == -5
    assert r["teams"]["b"]["best"]["player_id"] == "z" and r["teams"]["b"]["worst"]["player_id"] == "y"
    assert r["teams"]["a"]["value"] == -2.5


def test_grades_scale_with_league_size():
    assert dv.grade(1.2) == "A+" and dv.grade(0) == "B" and dv.grade(-2) == "F"
    pick = [{"number": 20, "team_id": "a", "player_id": "x"}]
    ten = [{"id": str(i), "name": str(i)} for i in range(10)] + [{"id": "a", "name": "A"}]
    assert dv.review(pick, {"x": 10}, ten)["picks"][0]["grade"] in ("A", "A+")  # ten picks of value is about a round


def test_players_without_a_board_place_are_left_out():
    r = dv.review([{"number": 1, "team_id": "a", "player_id": "gone"}], {}, TEAMS)
    assert r == {"picks": [], "teams": {}}


def test_the_board_has_a_row_per_round_and_a_column_per_team():
    from fantasy.draft_review import board

    teams = [{"id": "a", "name": "Ann"}, {"id": "b", "name": "Bob"}]
    picks = [{"number": 1, "team_id": "a", "player_id": "x"}, {"number": 2, "team_id": "b", "player_id": "y"},
             {"number": 3, "team_id": "b", "player_id": "z", "name": "Zed"}]
    rows = board(teams, picks, {"x": "Xavier", "y": "Yusuf"})
    assert rows == [{"Round": 1, "Ann": "Xavier", "Bob": "Yusuf"}, {"Round": 2, "Ann": "", "Bob": "Zed"}]
    sold = board(teams, [{"number": 1, "team_id": "a", "player_id": "x", "price": 31}], {"x": "Xavier"})
    assert sold[0]["Ann"] == "Xavier ($31)"
