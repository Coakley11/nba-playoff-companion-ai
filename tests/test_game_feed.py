"""The live game feed: facts read from score snapshots."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from companion import game_feed  # noqa: E402


def snap(period, clock, home, away):
    return {"period": period, "clock_seconds": clock, "home": home, "away": away}


def test_lead_changes_ties_runs_and_period_ends():
    trail = [snap(1, 600, 10, 12), snap(1, 560, 12, 12), snap(1, 520, 16, 12), snap(1, 480, 20, 12),
             snap(1, 0, 28, 20), snap(2, 720, 28, 20), snap(2, 600, 28, 30)]
    feed = game_feed.events(trail, "Knicks", "Celtics")
    texts = [i["text"] for i in feed]
    assert texts[0] == "Lead change: the Celtics go in front, Celtics 30, Knicks 28."  # newest first
    assert "Tied up at 12." in texts and "End of Q1: Celtics 20, Knicks 28." in texts
    assert any(t.startswith("The Knicks are on a 8-0 run since Q1 9:20") for t in texts)
    assert any(t.startswith("The Celtics are on a 10-0 run") for t in texts)
    assert len(texts) == len(set(texts))


def test_biggest_leads_are_mentioned_once_per_five_points():
    trail = [snap(3, 700 - i * 30, 60 + i * 3, 50) for i in range(8)]
    leads = [i["text"] for i in game_feed.events(trail, "Knicks", "Celtics") if i["kind"] == "biggest lead"]
    assert leads == ["Biggest lead of the game so far: the Knicks by 31.", "Biggest lead of the game so far: the Knicks by 25.",
                     "Biggest lead of the game so far: the Knicks by 19.", "Biggest lead of the game so far: the Knicks by 13."]


def test_nothing_from_a_single_snapshot_or_halftime_label():
    assert game_feed.events([snap(1, 700, 2, 0)], "A", "B") == []
    half = game_feed.events([snap(2, 30, 50, 48), snap(2, 0, 52, 48)], "Knicks", "Celtics")
    assert half[0]["text"] == "Halftime: Celtics 48, Knicks 52."
