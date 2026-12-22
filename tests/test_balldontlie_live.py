"""BALLDONTLIE behaviour found by running against the real service on 2026-12-21. Games are from its real answer."""

import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path[:0] = [str(Path(__file__).parent), str(ROOT)]
from companion import briefing, ui  # noqa: E402
from hoops_core import provider as pv  # noqa: E402
from hoops_core.suppliers import balldontlie as bdl  # noqa: E402

REAL = json.loads((ROOT / "tests/fixtures/balldontlie_games.json").read_text())["data"]
LAKERS = next(g for g in REAL if g["home_team"]["abbreviation"] == "LAL")
DONE = next(g for g in REAL if g["status_state"] == "final")
NOON = datetime(2026, 12, 21, 17, tzinfo=timezone.utc)  # noon Eastern; the Lakers tip at 10 PM
TIP = bdl.normalize(LAKERS)["tip_utc"].timestamp()


def playing(g, period=3, clock="5:23", status="3rd Qtr", scores=(70, 64)):
    return {**g, "status_state": "in_progress", "status": status, "period": period, "time": clock,
            "home_team_score": scores[0], "visitor_team_score": scores[1]}


def hub_for(games, now):
    calls = []

    def get(url, key, params):
        calls.append(dict(params))
        if isinstance(games[0], Exception):
            raise games[0]
        return {"data": list(games), "meta": {}}

    supplier = bdl.BallDontLieSupplier("k", get=get, limiter=bdl.RateLimiter(1000))
    return pv.DataHub(supplier, None, clock=lambda: now[0]), calls


def test_the_last_minute_of_a_quarter_has_a_clock_and_an_estimate():
    """Seen live on 2026-12-21: "Q1 :49.2". It was read as no clock, so the game lost its estimate."""
    g = bdl.normalize(playing(LAKERS, 1, "Q1 :49.2", "1st Qtr", (24, 30)))
    assert g["clock_seconds"] == 49.2
    b = briefing.build("LAL", [g], [], NOON, focus=g)
    assert any(" chance the Lakers win" in line.text for line in b.lines)


def test_halftime_as_sent_live_is_halftime_with_an_estimate():
    """Seen live on 2026-12-21: status "2nd Qtr", time "Half". It was read as no clock and no estimate."""
    g = bdl.normalize({**playing(LAKERS, 2, "Half", "2nd Qtr", (65, 58)), "home_q3": 0, "visitor_q3": 0})
    assert (g["status_text"], g["clock_seconds"]) == ("Halftime", 0.0)
    b = briefing.build("LAL", [g], [], NOON, focus=g)
    assert any(" chance the Lakers win, up 7 with 24:00 left" in line.text for line in b.lines)
    assert ui._game_label(g, "LAL").endswith("(Halftime)")


def test_real_games_are_read_as_they_are():
    done, ahead = bdl.normalize(DONE), bdl.normalize(LAKERS)
    assert done["status"] == "final" and sum(done["home"]["periods"]) == done["home"]["score"]
    assert ahead["status"] == "scheduled" and ahead["home"]["score"] is None and ahead["clock_seconds"] is None
    assert briefing.tip_text(ahead) == "Mon Dec 21, 10:00 PM ET"


def test_only_the_cup_final_is_left_out_of_the_standings():
    kinds = {s: bdl.normalize({**DONE, "ist_stage": s})["type"] for s in
             (None, "East Group C", "West Quarterfinal", "East Semifinal", "Championship")}
    assert kinds.pop("Championship") == "cup_final" and set(kinds.values()) == {"regular"}


@pytest.mark.parametrize("raw,seconds", [("5:23", 323), ("Q3 5:23", 323), ("OT1 0:09", 9), ("12:00", 720), ("44.1", 44.1),
                                         ("0:04.5", 4.5), ("Q1 :49.2", 49.2), (":20.8", 20.8), ("Q4 :00.0", 0.0), ("", None), (None, None), ("Final", None), ("99:99", None)])
def test_clock_formats(raw, seconds):
    assert bdl._clock(raw) == seconds


def test_no_requests_while_nothing_can_change():
    now, day = [TIP - 7200], date(2026, 12, 21)
    games = [LAKERS]
    hub, calls = hub_for(games, now)
    for _ in range(60):  # an hour of pages refreshing every minute, long before tip-off
        hub.scoreboard(day)
        now[0] += 60
    assert len(calls) == 6
    now[0] = TIP - 30
    hub.scoreboard(day)
    now[0] = TIP + 1  # at tip-off the wait ends at once
    before = len(calls)
    games[:] = [playing(LAKERS, 1, "11:50", "1st Qtr", (2, 0))]
    assert hub.scoreboard(day).data[0]["status"] == "live" and len(calls) == before + 1
    for _ in range(10):  # ten people within the same 20 seconds share one request
        now[0] += 1.5
        hub.scoreboard(day)
    assert len(calls) == before + 1
    now[0] += 10
    hub.scoreboard(day)
    assert len(calls) == before + 2
    games[:] = [DONE]
    now[0] += 30
    hub.scoreboard(day)
    settled = len(calls)
    now[0] += 500
    hub.scoreboard(day)
    assert len(calls) == settled


def test_season_is_refreshed_with_one_request_and_reread_daily():
    calls = []

    def get(url, key, params):
        p = dict(params)
        calls.append(p)
        return {"data": [playing(LAKERS)] if "start_date" in p else [DONE, LAKERS, {**DONE, "id": 1, "date": "2026-10-25"}],
                "meta": {}}

    s = bdl.BallDontLieSupplier("k", get=get, limiter=bdl.RateLimiter(1000))
    read = datetime(2026, 12, 21, 12, tzinfo=timezone.utc).timestamp()
    clock = [read]
    real, bdl.time = bdl.time, type("T", (), {"time": staticmethod(lambda: clock[0]), "monotonic": time.monotonic,
                                             "sleep": time.sleep})
    try:
        whole = s.schedule("2026-27")
        clock[0] += 1800
        later = s.refresh_schedule("2026-27", whole, read)
        assert calls[-1]["start_date"] == "2026-12-19" and "seasons[]" not in calls[-1]
        assert {g["game_id"]: g["status"] for g in later} == {"bdl-1": "final", f"bdl-{LAKERS['id']}": "live"}
        clock[0] = read + 90000
        s.refresh_schedule("2026-27", later, clock[0] - 1800)
        assert "seasons[]" in calls[-1]  # moved or cancelled games are picked up once a day
    finally:
        bdl.time = real


def test_season_load_finishes_and_live_scores_never_wait():
    now = [0.0]
    r = bdl.RateLimiter(5, clock=lambda: now[0], sleep=lambda s: now.__setitem__(0, now[0] + s))
    sent, background = [], 0
    for tick in range(0, 900, 20):  # someone is watching a live game the whole time
        now[0] = float(tick)
        r.wait()
        assert now[0] == tick
        sent.append(tick)
        behind = sum(b for _, b in r._times)
        if behind < 2:
            r.wait(background=True)
            background += 1
            sent.append(tick)
    assert background >= 13
    assert all(sum(t <= s < t + 60 for s in sent) <= 5 for t in sent)


def test_too_many_requests_does_not_lose_a_season_load():
    answers = [bdl.RateLimited("429"), {"data": [DONE], "meta": {}}]

    def get(url, key, params):
        a = answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a

    s = bdl.BallDontLieSupplier("k", get=get, limiter=bdl.RateLimiter(1000, sleep=lambda x: None))
    assert len(s.schedule("2026-27")) == 1
    answers[:] = [bdl.RateLimited("429")]
    with pytest.raises(bdl.RateLimited):  # a page is not made to wait: it shows the last copy
        s.scoreboard(date(2026, 12, 21))


def test_errors_never_contain_the_key(monkeypatch):
    import requests

    class Answer:
        status_code, text = 401, "secret-key-123"

    monkeypatch.setattr(requests, "get", lambda *a, **k: Answer())
    out = pv.DataHub(bdl.BallDontLieSupplier("secret-key-123")).scoreboard(date(2026, 12, 21))
    assert not out.ok and "401" in out.error and "secret-key-123" not in repr(out)


def test_while_the_season_loads_nothing_is_said_about_the_season():
    today = [bdl.normalize(LAKERS)]
    b = briefing.build("LAL", today, [], NOON, complete=False)
    assert b.headline == "Game day: Lakers vs the Pacers, Mon Dec 21, 10:00 PM ET"
    assert "opener" not in b.headline and not any("Opening night" in line.text for line in b.lines)
    assert briefing.build("BOS", today, [], NOON, complete=False).headline == "The Celtics do not play today"
    live = briefing.build("LAL", [bdl.normalize(playing(LAKERS))], [], NOON, complete=False)
    assert live.headline == "Lakers 70, Pacers 64" and any("still loading" in line.text for line in live.lines)


def test_an_old_copy_is_never_shown_as_live():
    old = [{**bdl.normalize(playing(LAKERS)), "date": date(2026, 12, 19)}]
    assert briefing.merge_board(old, [])[0]["status"] == "unsettled"
    assert briefing.build("LAL", briefing.merge_board(old, []), [], NOON).mode != "live"
    assert briefing.merge_board(old, old)[0]["status"] == "live"


def test_a_late_game_stays_on_screen_after_midnight_eastern():
    asked = []

    class Source:
        def now(self):
            return datetime(2026, 12, 22, 5, 30, tzinfo=timezone.utc)  # 12:30 AM Eastern

        def schedule(self, season):
            return None

        standings = schedule

        def scoreboard(self, day):
            asked.append(day)

    ui._load(Source())
    assert asked == [date(2026, 12, 21)] and ui.LATE_GAMES == timedelta(hours=5)


def test_the_game_picker_text_does_not_change_during_a_game():
    early, later = bdl.normalize(playing(LAKERS, 1, "9:00", "1st Qtr", (10, 8))), bdl.normalize(playing(LAKERS))
    assert ui._pick_label(early, "LAL") == ui._pick_label(later, "LAL") == "★ Pacers at Lakers, Mon Dec 21, 10:00 PM ET"
    assert "70" in ui._game_label(later, "LAL")  # the list of today's games still shows the score
