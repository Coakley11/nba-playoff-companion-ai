"""Asking the companion about a live game: answers come only from the page's facts."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from companion import live_chat  # noqa: E402

CTX = live_chat.Context(
    team="Knicks", headline="Knicks 88, Celtics 95",
    lines=["Daniel AI estimate: 22% chance the Knicks win, down 7 with 6:10 left.",
           "Momentum: the Celtics have won the last 4 minutes of play 11-2. A stop matters here.",
           "Teams down 5 to 9 after three quarters came back to win 20 of 83 times in 325 games this season, through December 8.",
           "The Knicks are up against it but not out of it. The next few minutes decide which.",
           "What it takes: outscore the Celtics by 8 the rest of the way, about 1.3 points a minute better."],
    feed=[{"when": "Q4 6:10", "kind": "run", "text": "The Celtics are on a 9-0 run since Q4 8:30."},
          {"when": "Q4 8:30", "kind": "lead change", "text": "Lead change: the Celtics go in front, Celtics 86, Knicks 85."}])


def test_questions_find_their_topic():
    assert live_chat.topic("Can we still come back??") == "comeback"
    assert live_chat.topic("who's got the momentum") == "momentum"
    assert live_chat.topic("I missed the last few minutes, catch me up") == "recent"
    assert live_chat.topic("what do we need to do") == "need"
    assert live_chat.topic("hello") == "status"
    assert all(live_chat.topic(q) != "status" or q == "How are we doing?" for q in live_chat.QUICK)


def test_answers_are_only_facts_from_the_page():
    page = set(CTX.lines) | {f"{i['when']}: {i['text']}" for i in CTX.feed} | {CTX.headline + "."}
    for q in (*live_chat.QUICK, "is it over?", "what's the series like?", "tell me a joke"):
        for line in live_chat.answer(q, CTX):
            assert line in page or line == "This is not a playoff series game."
    comeback = live_chat.answer("Can we come back?", CTX)
    assert comeback[0].startswith("Daniel AI estimate: 22%") and any("came back to win 20 of 83" in x for x in comeback)
    assert live_chat.answer("momentum?", CTX)[1] == "Q4 6:10: The Celtics are on a 9-0 run since Q4 8:30."


def test_early_in_a_game_it_says_there_is_nothing_yet():
    quiet = live_chat.Context(team="Knicks", headline="Knicks 2, Celtics 0", lines=[])
    assert "Nothing notable yet" in live_chat.answer("what just happened", quiet)[0]
    assert live_chat.answer("how are we doing", quiet) == ["Knicks 2, Celtics 0."]
