"""Practice mode: invented players, real teams and dates, clearly labelled, off by default."""

import sys
from datetime import date
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from hoops_fixtures import provider  # noqa: E402

from fantasy import practice_mode  # noqa: E402
from fantasy.rules import Settings  # noqa: E402
from fantasy.valuation import build_pool  # noqa: E402
from hoops_core.provider import DataHub  # noqa: E402
from hoops_core.suppliers.practice import PracticeSupplier  # noqa: E402


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("HOOPS_FANTASY_PRACTICE", raising=False)
    assert not practice_mode.enabled()
    monkeypatch.setenv("HOOPS_FANTASY_PRACTICE", "on")
    assert practice_mode.enabled()


def test_players_are_invented_and_never_share_a_real_name():
    real = practice_mode._real_names()
    s = PracticeSupplier(today=lambda: date(2026, 12, 20), real_names=real)
    names = {p["name"] for p in s.players}
    assert len(real) > 400 and len(names) == len(s.players) == 390 and not names & real


def test_numbers_look_like_basketball_and_repeat():
    s = PracticeSupplier(today=lambda: date(2026, 12, 20))
    totals = s.player_totals("2026-27")
    assert totals == PracticeSupplier(today=lambda: date(2026, 12, 20)).player_totals("2026-27")
    top = max(totals, key=lambda t: t["PTS"] / t["GP"])
    assert 18 < top["PTS"] / top["GP"] < 45
    for t in totals:
        assert t["FGM"] <= t["FGA"] and t["FTM"] <= t["FTA"] and t["FG3M"] <= t["FGM"]
        assert t["PTS"] == 2 * (t["FGM"] - t["FG3M"]) + 3 * t["FG3M"] + t["FTM"]
    pool = build_pool(totals, Settings())
    assert len(pool) > 300 and pool[0]["value"] > pool[-1]["value"]


def test_players_play_on_their_real_teams_game_dates_and_never_in_the_future():
    real = provider()
    s = PracticeSupplier(schedule=lambda season: real.schedule(season).data, today=lambda: date(2026, 12, 20))
    games = s.player_games("2026-27", date(2026, 12, 14), date(2026, 12, 31))
    knicks = {g["date"] for g in real.schedule("2026-27").data if g["status"] == "final" and "NYK" in
              (g["home"]["tricode"], g["away"]["tricode"]) and date(2026, 12, 14) <= g["date"] <= date(2026, 12, 20)}
    assert {g["date"] for g in games if g["team"] == "NYK"} <= knicks and max(g["date"] for g in games) <= date(2026, 12, 20)


def test_the_practice_provider_keeps_real_games_and_adds_invented_players(monkeypatch):
    base = DataHub(provider().games, None)
    hub = practice_mode.provider(base)
    assert hub.games is base.games and hub.offers("player_totals") and not base.offers("player_totals")


def test_saved_practice_drafts_stay_marked():
    from fantasy.ui import compact

    draft = {"settings": {"scoring": "points"}, "teams": [{"id": "me", "name": "You"}],
             "pool": [{"id": "practice-NYK-0", "name": "Tavi Underhill"}],
             "picks": [{"number": 1, "team_id": "me", "player_id": "practice-NYK-0", "source": "manual"}]}
    saved = compact(draft, "2026-12-21T23:00")
    assert saved["practice"] and saved["picks"][0]["player_id"] == "practice-NYK-0"
    assert practice_mode.is_practice(["practice-NYK-0"]) and not practice_mode.is_practice(["203507"])


def test_an_unfinished_draft_is_kept_and_continues_under_its_own_identity():
    """Baseball's continuation rules: saved without the pool, reopened paused, saved again in the same place."""
    from fantasy import draft as dr
    from fantasy.ui import resume_saved, unfinished

    supplier = PracticeSupplier(today=lambda: date(2026, 12, 20))
    totals = supplier.player_totals("2026-27")
    settings = Settings()
    draft = dr.new_draft([{"id": "me", "name": "You"}, {"id": "cpu1", "name": "C", "auto": True}],
                         build_pool(totals, settings, teams=2), settings)
    dr.start(draft, 0)
    dr.pick(draft, "me", draft["pool"][0]["id"], 1, 1)
    saved = unfinished(draft, "2026-12-22T10:00")
    assert saved["unfinished"] and saved["practice"] and "pool" not in saved["state"]
    assert saved["state"]["status"] == dr.PAUSED and len(saved["picks"]) == 1
    again = resume_saved(saved, totals)
    assert again["picks"] == draft["picks"] and again["status"] == dr.PAUSED and again["pool"]
    assert unfinished(again, "2026-12-22T11:00")["id"] == saved["id"]  # the same entry, not a new one
    import pytest

    with pytest.raises(dr.DraftError):  # practice picks cannot continue against a different player list
        resume_saved(saved, [t for t in totals if t["player_id"] != draft["pool"][0]["id"]])
