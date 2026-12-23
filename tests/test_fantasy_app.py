"""Fantasy pages inside the real app, with recorded NBA data."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path[:0] = [str(Path(__file__).parent), str(ROOT)]
from hoops_fixtures import provider  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

from hoops_core import provider as pv  # noqa: E402


@pytest.fixture
def app(monkeypatch, tmp_path):
    import requests

    import suite_user_persistence as sup
    import suite_workspace as ws
    import suite_workspace_registry as reg

    def blocked(self, method, url, **kwargs):
        raise requests.ConnectionError(f"network is off in tests: {url}")

    monkeypatch.setattr(requests.sessions.Session, "request", blocked)
    monkeypatch.setattr(pv, "_default", provider())
    monkeypatch.setattr(sup, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ws, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ws, "_PERSISTED_FILE", tmp_path / "suite_active_workspace.json")
    monkeypatch.setattr(reg, "REGISTRY_FILE", tmp_path / "workspaces" / "_ownership_registry.json")
    monkeypatch.setattr(reg, "ACTIVE_DIR", tmp_path / "workspaces" / "_active")
    return AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)  # a first run takes about 5 s; 60 s allows for a shared test machine


def click_a_pick(at):
    next(b for b in at.button if str(b.key).startswith("mock_pick_") and b.key != "mock_pick_any").click().run()
    assert not at.exception


def test_switch_to_fantasy_and_draft_in_the_real_app(app):
    app.run()
    app.sidebar.radio(key="hoops_experience").set_value("Fantasy Basketball").run()
    assert not app.exception and any('role="heading" aria-level="1">Fantasy Basketball<' in str(m.value)
                                     for m in app.markdown)
    assert any("Your fantasy desk" in str(m.value) for m in app.markdown)  # the dashboard answers first
    app.button(key="mock_start").click().run()
    click_a_pick(app)
    picks = app.session_state["fantasy_mock_draft"]["picks"]
    assert picks[0]["team_id"] == "me" and len(picks) == 19  # the other nine teams picked twice, back to us


def test_mock_draft_from_start_to_saved(monkeypatch):
    """Same page without the rest of the app around it, so all thirteen rounds run quickly."""
    monkeypatch.setattr(pv, "_default", provider())
    app = AppTest.from_string("import streamlit as st\nfrom fantasy.ui import render_fantasy_home\nrender_fantasy_home(st)",
                              default_timeout=20)
    app.run()
    app.selectbox(key="mock_teams").select(8).run()
    app.number_input(key="mock_seat").set_value(3).run()
    app.button(key="mock_start").click().run()
    assert not app.exception
    assert len(app.session_state["fantasy_mock_draft"]["picks"]) == 2  # two computer teams went first
    app.button(key="mock_pause").click().run()
    assert app.session_state["fantasy_mock_draft"]["status"] == "paused"
    app.button(key="mock_resume").click().run()
    assert max(len(b.options) for b in app.selectbox) <= 40  # long menus freeze browsers after every pick
    app.toggle(key="mock_queue_open").set_value(True).run()
    app.text_input(key="mock_queue_search").input("sabonis").run()
    queue = next(m for m in app.multiselect if m.label == "Queue")
    assert "Sabonis" in queue.options[0]
    pool = app.session_state["fantasy_mock_draft"]["pool"]
    queue.set_value([next(p["id"] for p in pool if "Sabonis" in p["name"])]).run()
    assert len(app.session_state["fantasy_mock_draft"]["queues"]["me"]) == 1 and not app.exception
    app.text_input(key="mock_search").input("gobert").run()
    app.button(key="mock_pick_any").click().run()
    draft = app.session_state["fantasy_mock_draft"]
    names = {p["id"]: p["name"] for p in draft["pool"]}
    assert "Rudy Gobert" in [names[p["player_id"]] for p in draft["picks"] if p["team_id"] == "me"]
    assert app.session_state["mock_search"] == ""
    for _ in range(12):
        click_a_pick(app)
    draft = app.session_state["fantasy_mock_draft"]
    assert draft["status"] == "complete" and len(draft["picks"]) == 104
    assert sum(p["team_id"] == "me" and p["source"] == "manual" for p in draft["picks"]) == 13
    app.run()
    assert len(app.session_state["fantasy_saved_drafts"]) == 1  # a rerun does not save it twice


@pytest.mark.parametrize("where", ["local", "database"])
def test_friends_draft_and_play_a_season_together(monkeypatch, tmp_path, where):
    """Three managers in separate sessions share one league: invite, draft, talk, trade and matchup."""
    import os

    from fantasy import backend, rooms

    if where == "database":
        if not os.environ.get("HOOPS_LEAGUE_DB_URL", "").startswith("http://127.0.0.1:"):
            pytest.skip("no development database here")
        # Accounts come from sign-in with a real database; here each session is told who it is.
        monkeypatch.setattr(backend, "visitor", lambda st: backend.Visitor(
            f"dev:{st.query_params['dev_user']}", st.query_params["dev_user"]))
    monkeypatch.setattr(pv, "_default", provider())
    monkeypatch.setenv("HOOPS_LEAGUE_STORE", where)
    monkeypatch.setenv("HOOPS_LEAGUE_FOLDER", str(tmp_path))
    monkeypatch.setenv("HOOPS_LEAGUE_DEV_USERS", "on")
    monkeypatch.delenv("HOOPS_AI", raising=False)
    page = "import streamlit as st\nfrom fantasy.ui import render_fantasy_home\nrender_fantasy_home(st)"

    def visit(name):
        at = AppTest.from_string(page, default_timeout=25)
        at.query_params["dev_user"] = name
        at.session_state["fantasy_section"] = "Leagues"  # the user opens Leagues
        return at.run()

    def press(at, label):
        next(b for b in at.button if b.label == label).click().run()
        assert not at.exception, at.exception
        return at

    def said(at):
        return " ".join(str(x.value) for k in (at.markdown, at.success, at.error, at.info, at.caption) for x in k)

    ann = visit("ann")
    ann.text_input(key="create_team").input("Ann's *Aces*")
    next(t for t in ann.text_input if t.label == "League name").input("Friday Night")
    next(x for x in ann.selectbox if x.label == "Teams" and x.key is None).select(4)
    press(ann, "Create league")
    store = backend.store()
    key = next(g["id"] for g in store.for_member("dev:ann") if g["name"] == "Friday Night")
    code = store.load("league", key)["code"]
    assert code in said(ann)
    assert "Friday Night" not in said(visit("eve"))
    bob, cat = visit("bob"), visit("cat")
    for at, team in ((bob, "Bob Squad"), (cat, "Cat Pack")):
        next(t for t in at.text_input if t.label == "Invitation code").input(code.lower())
        at.text_input(key="join_team").input(team)
        press(at, "Join league")
        assert "Friday Night" in said(at) and code not in said(at)
    press(ann.run(), "Open the draft room")
    press(ann, "Start the draft")

    screens = {"ann": ann, "bob": bob, "cat": cat}
    members = {u.split(":")[1]: m["team"] for u, m in store.load("league", key)["members"].items()}
    from fantasy import draft as dr

    for _ in range(3):  # one full round, each manager on their own screen
        team = dr.on_clock(rooms.load(store, key))["id"]
        who = next(n for n, t in members.items() if t == team)
        others = [n for n in screens if n != who]
        screens[others[0]].run()
        assert all(b.disabled for b in screens[others[0]].button if b.label == "Draft")
        at = screens[who].run()
        next(b for b in at.button if str(b.key).startswith("room_pick_") and b.key != "room_pick_any").click().run()
        assert not at.exception
    assert len(rooms.load(store, key)["picks"]) == 3

    def rest(d):
        for t in d["teams"]:
            dr.set_auto(d, t["id"], True)

    rooms.act(store, key, rest)
    for at in screens.values():
        at.run()
        at.run()
        assert not at.exception, at.exception
    g = store.load("league", key)
    assert g["status"] == "active" and all(len(r) == 13 for r in g["rosters"].values())
    assert g["start"] == "2026-12-21"
    talk = next(t for t in bob.text_input if t.label == "Message")
    talk.input("<b>hi</b> [x](http://bad)").run()
    press(bob, "Send")
    assert r"\<b\>hi\</b\> \[x\]" in said(cat.run())
    cat.session_state["fantasy_section"] = "Ask AMI"  # Cat opens Ask AMI
    cat.run()
    ask = next(t for t in cat.text_input if t.label == "Ask AMI")
    ask.input("what are my weak categories?")
    press(cat, "Ask")
    assert "Thinnest" in said(cat)


def test_practice_mode_when_the_data_source_has_no_player_statistics(monkeypatch):
    """The free data plan has no player stats: with practice mode on, the tools work with invented players."""
    from hoops_core.provider import DataHub

    monkeypatch.setattr(pv, "_default", DataHub(provider().games, None))
    code = "import streamlit as st\nfrom fantasy.ui import render_fantasy_home\nrender_fantasy_home(st)"
    off = AppTest.from_string(code, default_timeout=30)
    monkeypatch.delenv("HOOPS_FANTASY_PRACTICE", raising=False)
    off.run()
    assert "does not include them" in str([x.value for x in off.info]) and not off.tabs
    monkeypatch.setenv("HOOPS_FANTASY_PRACTICE", "on")
    on = AppTest.from_string(code, default_timeout=60)
    on.run()
    assert not on.exception and "every player here is invented" in str([x.value for x in on.info])
    shown = " ".join(str(x.value) for x in on.markdown)
    assert "Every player here is invented (practice mode)" in shown and "real stats" not in shown
    on.button(key="mock_start").click().run()
    click_a_pick(on)
    assert on.session_state["fantasy_mock_draft"]["picks"][0]["player_id"].startswith("practice-")


PAGE = "import streamlit as st\nfrom fantasy.ui import render_fantasy_home\nrender_fantasy_home(st)"


def test_a_mock_auction_runs_on_the_page(monkeypatch):
    monkeypatch.setattr(pv, "_default", provider())
    app = AppTest.from_string(PAGE, default_timeout=30).run()
    app.radio(key="mock_kind").set_value("auction").run()
    app.selectbox(key="mock_teams").select(8).run()
    app.button(key="mock_start").click().run()
    assert not app.exception
    draft = app.session_state["fantasy_mock_draft"]
    assert draft["type"] == "auction" and draft["status"] == "live"
    app.text_input(key="mock_auction_nom_search").input("gobert").run()
    app.button(key="mock_auction_nominate").click().run()
    assert not app.exception
    lot = app.session_state["fantasy_mock_draft"]["lot"]
    assert lot and lot["nominated_by"] == "me"
    assert app.session_state["fantasy_saved_drafts"][0]["unfinished"]  # saved from the start, for recovery


def test_a_finished_mock_draft_becomes_a_practice_season(monkeypatch):
    monkeypatch.setattr(pv, "_default", provider())
    app = AppTest.from_string(PAGE, default_timeout=30).run()
    app.selectbox(key="mock_teams").select(8).run()
    app.button(key="mock_start").click().run()
    for _ in range(13):
        click_a_pick(app)
    assert app.session_state["fantasy_mock_draft"]["status"] == "complete"
    saved = app.session_state["fantasy_saved_drafts"]
    assert len(saved) == 1 and not saved[0].get("unfinished")  # the finished draft replaced its autosaved copy
    app.button(key="season_from_finish").click().run()
    assert not app.exception
    app.button(key="hk_go_season_finish_0").click().run()  # "Open my practice season"
    assert app.session_state["fantasy_section"] == "Leagues"
    season = app.session_state["fantasy_practice_season"]["league"]
    (league,) = season.values()
    assert league["status"] == "active" and len(league["teams"]) == 8
    app.run()
    assert not app.exception and app.radio(key="fantasy_league_view").value == "practice"
    shown = " ".join(str(x.value) for x in app.caption)
    assert "against the computer teams" in shown

    # dates set from the usual last day are labelled until the real calendar loads, then corrected
    from fantasy import practice_season_ui as psu

    state = app.session_state["fantasy_practice_season"]
    (key,) = state["league"]
    state["league"][key] = {**state["league"][key], "calendar_estimated": True}
    app.session_state["fantasy_practice_season"] = state
    real = psu._last_day
    monkeypatch.setattr(psu, "_last_day", lambda *a, **k: None)
    app.run()
    assert not app.exception and any("Estimated calendar" in str(x.value) for x in app.info)
    monkeypatch.setattr(psu, "_last_day", real)
    app.run()
    (league,) = app.session_state["fantasy_practice_season"]["league"].values()
    assert not app.exception and not any("Estimated calendar" in str(x.value) for x in app.info)
    assert "calendar_estimated" not in league and league["calendar_last_day"]


def test_a_practice_season_can_be_played_ahead_to_a_champion(monkeypatch):
    monkeypatch.setattr(pv, "_default", provider())
    app = AppTest.from_string(PAGE, default_timeout=60).run()
    app.selectbox(key="mock_teams").select(8).run()
    app.button(key="mock_start").click().run()
    for _ in range(13):
        click_a_pick(app)
    app.button(key="season_from_finish").click().run()
    app.button(key="hk_go_season_finish_0").click().run()
    board = next(str(m.value) for m in app.markdown if 'class="hk-lineup"' in str(m.value))
    assert board.count('class="hk-slot"') == 13  # ten starting slots and three on the bench
    assert any("lineup" in str(m.value) and "hk-answer" in str(m.value) for m in app.markdown)
    starters = next(m for m in app.multiselect if m.label.startswith("Starters for next week"))
    starters.set_value(starters.value[:-1])  # bench one starter
    app.button(key="lineup_save").click().run()
    (league,) = app.session_state["fantasy_practice_season"]["league"].values()
    mine = league["members"]["me"]["team"]
    assert not app.exception and len(league["lineups"][mine]) == 9
    assert app.button(key="season_next_week").label == "Start week 1"
    app.button(key="season_next_week").click().run()
    (league,) = app.session_state["fantasy_practice_season"]["league"].values()
    assert not app.exception and "1" in league["locked"] and league["scored"] == 0
    app.button(key="season_next_week").click().run()
    (league,) = app.session_state["fantasy_practice_season"]["league"].values()
    assert not app.exception and league["scored"] == 1 and len(league["results"]) == len(league["teams"]) // 2
    assert league["simulated_weeks"] == [1]
    assert any("Simulated" in str(x.value) for x in app.caption)
    app.button(key="season_play_out").click().run()
    (league,) = app.session_state["fantasy_practice_season"]["league"].values()
    assert not app.exception and league["status"] == "complete" and league["champion"]
    assert league["simulated_weeks"] == list(range(1, league["scored"] + 1))
    assert not any(b.key == "season_next_week" for b in app.button)
    assert any("Your schedule" in str(m.value) for m in app.markdown)
    shown = " ".join(str(m.value) for m in app.markdown)
    assert "You won the league." in shown or "You finished" in shown  # the answer card, first on the page
    assert 'class="hk-row me"' in shown  # standings mark your team


def test_a_reloaded_page_offers_the_unfinished_draft_back(monkeypatch):
    monkeypatch.setattr(pv, "_default", provider())
    app = AppTest.from_string(PAGE, default_timeout=30).run()
    app.button(key="mock_start").click().run()
    click_a_pick(app)
    del app.session_state["fantasy_mock_draft"]  # what a reload loses
    app.run()
    app.button(key="mock_recover").click().run()
    draft = app.session_state["fantasy_mock_draft"]
    assert not app.exception and draft["status"] == "paused" and any(p["team_id"] == "me" for p in draft["picks"])


def test_invite_a_manager_by_account_name(monkeypatch, tmp_path):
    monkeypatch.setattr(pv, "_default", provider())
    monkeypatch.setenv("HOOPS_LEAGUE_STORE", "local")
    monkeypatch.setenv("HOOPS_LEAGUE_FOLDER", str(tmp_path))
    monkeypatch.setenv("HOOPS_LEAGUE_DEV_USERS", "on")
    from fantasy import accounts

    accounts._registered.clear()

    def visit(name):
        at = AppTest.from_string(PAGE, default_timeout=30)
        at.query_params["dev_user"] = name
        at.session_state["fantasy_section"] = "Leagues"  # the user opens Leagues
        return at.run()

    def press(at, label):
        next(b for b in at.button if b.label == label).click().run()
        assert not at.exception, at.exception
        return at

    ann = visit("ann")
    ann.text_input(key="create_team").input("Aces")
    next(t for t in ann.text_input if t.label == "League name").input("Invite Test")
    press(ann, "Create league")
    bob = visit("bob")  # opening Leagues lists bob under his account name
    assert "Your account name is" in " ".join(str(x.value) for x in bob.caption)
    next(t for t in ann.text_input if t.label == "Invite by account name").input("BOB")
    press(ann, "Find")
    assert "Account found" in " ".join(str(x.value) for x in ann.info)
    press(ann, "Send invitation")
    assert "Invitation sent to bob" in " ".join(str(x.value) for x in ann.success)
    bob.run()
    assert "invited you to" in " ".join(str(x.value) for x in bob.markdown)
    next(t for t in bob.text_input if t.label == "Your team name" and str(t.key).startswith("accept_team_")).input("Bob's")
    press(bob, "Accept and join")
    from fantasy import backend

    (league,) = [g for g in backend.store().for_member("dev:bob")]
    assert league["name"] == "Invite Test" and len(league["teams"]) == 2
    eve = visit("eve")
    assert "invited you" not in " ".join(str(x.value) for x in eve.markdown)


def test_a_points_league_can_be_created_with_its_own_point_values(monkeypatch, tmp_path):
    monkeypatch.setattr(pv, "_default", provider())
    monkeypatch.setenv("HOOPS_LEAGUE_STORE", "local")
    monkeypatch.setenv("HOOPS_LEAGUE_FOLDER", str(tmp_path))
    monkeypatch.setenv("HOOPS_LEAGUE_DEV_USERS", "on")
    at = AppTest.from_string(PAGE, default_timeout=30)
    at.query_params["dev_user"] = "ann"
    at.session_state["fantasy_section"] = "Leagues"
    at.run()
    next(t for t in at.text_input if t.label == "League name").input("Points")
    at.text_input(key="create_team").input("Aces")
    next(s for s in at.selectbox if s.label == "Scoring" and s.key is None).set_value("points")
    for stat in ("REB", "AST", "STL", "BLK", "FG3M", "TOV"):
        at.number_input(key=f"create_w_{stat}").set_value(0.0)
    at.number_input(key="create_w_PTS").set_value(0.0)
    next(b for b in at.button if b.label == "Create league").click().run()
    assert not at.exception and "at least one statistic" in " ".join(str(x.value) for x in at.error)
    at.number_input(key="create_w_PTS").set_value(1.0)
    at.number_input(key="create_w_FG3M").set_value(0.5)
    next(b for b in at.button if b.label == "Create league").click().run()
    from fantasy import backend

    (league,) = backend.store().for_member("dev:ann")
    assert not at.exception and league["settings"]["weights"] == {"PTS": 1.0, "FG3M": 0.5}


def test_a_paused_league_draft_resumes_only_when_every_manager_is_back(monkeypatch, tmp_path):
    """Baseball's resume rule, with the commissioner's way out: let the app draft for a team that is not coming back."""
    monkeypatch.setattr(pv, "_default", provider())
    monkeypatch.setenv("HOOPS_LEAGUE_STORE", "local")
    monkeypatch.setenv("HOOPS_LEAGUE_FOLDER", str(tmp_path))
    monkeypatch.setenv("HOOPS_LEAGUE_DEV_USERS", "on")
    from fantasy import backend, rooms

    def visit(name):
        at = AppTest.from_string(PAGE, default_timeout=30)
        at.query_params["dev_user"] = name
        at.session_state["fantasy_section"] = "Leagues"  # the user opens Leagues
        return at.run()

    def press(at, label):
        next(b for b in at.button if b.label == label).click().run()
        assert not at.exception, at.exception

    ann = visit("ann")
    ann.text_input(key="create_team").input("Aces")
    next(t for t in ann.text_input if t.label == "League name").input("Resume Test")
    next(x for x in ann.selectbox if x.label == "Teams" and x.key is None).select(2)
    press(ann, "Create league")
    store = backend.store()
    (g,) = store.for_member("dev:ann")
    bob = visit("bob")
    next(t for t in bob.text_input if t.label == "Invitation code").input(g["code"])
    bob.text_input(key="join_team").input("Squad")
    press(bob, "Join league")
    press(ann.run(), "Open the draft room")
    press(ann, "Start the draft")
    press(ann, "Pause")
    assert rooms.load(store, g["id"])["status"] == "paused"
    assert ann.button(key="room_resume").disabled  # bob has never opened the room
    assert "Waiting for Squad" in " ".join(str(x.value) for x in ann.caption)
    bob.run()  # bob opens the room
    assert not bob.exception and "every manager is back" in " ".join(str(x.value) for x in bob.caption)
    ann.run()
    assert not ann.button(key="room_resume").disabled
    ann.button(key="room_resume").click().run()
    assert not ann.exception and rooms.load(store, g["id"])["status"] == "live"


def test_the_strategy_lab_compares_strategies_on_the_page(monkeypatch):
    monkeypatch.setattr(pv, "_default", provider())
    app = AppTest.from_string(PAGE, default_timeout=240)
    app.session_state["fantasy_section"] = "Draft strategy"
    app.run()
    app.multiselect(key="lab_plans").set_value(["balanced", "big_men"]).run()
    app.multiselect(key="lab_kinds").set_value(["snake", "auction"]).run()
    app.selectbox(key="lab_teams").select(8).run()
    app.selectbox(key="lab_runs").select(2).run()
    assert any("8 simulated seasons" in str(c.value) for c in app.caption)  # 2 strategies x 2 draft types x 2 seats
    app.button(key="lab_run").click().run()
    assert not app.exception
    res = app.session_state["lab_result"]
    assert res["teams"] == 8 and res["seasons"] == 8 and len(res["rows"]) == 4
    assert {(r["plan"], r["kind"]) for r in res["rows"]} == {(p, k) for p in ("balanced", "big_men")
                                                              for k in ("snake", "auction")}
    assert all(s["complete"] and s["seat"] in (1, 8) for r in res["rows"] for s in r["seasons"])
    page = " ".join(str(m.value) for m in app.markdown)
    assert "did best: average place" in page and page.count('class="hk-row') == 4
    assert "Strategy lab · simulated · 8 seasons" in page and "not a promise of real results" in page
    assert "Big men: " in page  # each strategy explained


def test_a_saved_strategy_is_used_in_the_next_mock_draft(monkeypatch):
    monkeypatch.setattr(pv, "_default", provider())
    app = AppTest.from_string(PAGE, default_timeout=60)
    app.session_state["fantasy_section"] = "Draft strategy"
    app.run()
    form = next(t for t in app.text_input if t.label == "Name")
    form.input("Punt FT%, big men")
    next(m for m in app.multiselect if m.label == "Chase these categories").set_value(["REB", "BLK"])
    next(m for m in app.multiselect if m.label.startswith("Give up these")).set_value(["FT_PCT"])
    next(b for b in app.button if b.label == "Save the strategy").click().run()
    assert not app.exception
    plans = app.session_state["fantasy_strategies"]
    (key,) = plans
    assert plans[key]["favour"] == ("REB", "BLK") and plans[key]["ignore"] == ("FT_PCT",)
    app.button(key=f"plan_use_{key}").click().run()
    assert app.session_state["fantasy_preferred_strategy"] == key
    app.button(key="hk_go_strategy_0").click().run()  # "Start a mock draft"
    assert app.session_state["fantasy_section"] == "Draft simulator"
    assert app.selectbox(key="mock_plan_start").value == key
    app.selectbox(key="mock_teams").select(8).run()
    app.button(key="mock_start").click().run()
    draft = app.session_state["fantasy_mock_draft"]
    assert not app.exception and draft["strategies"]["me"] == f"{key}@me"
    assert draft["custom_strategies"][f"{key}@me"]["name"] == "Punt FT%, big men"
    assert len({v for k, v in draft["strategies"].items() if k != "me"}) >= 3  # computers draft in different ways


def test_saved_drafts_can_be_exported_and_one_made_active_for_ami(monkeypatch):
    monkeypatch.setattr(pv, "_default", provider())
    app = AppTest.from_string(PAGE, default_timeout=60).run()
    app.selectbox(key="mock_teams").select(8).run()
    app.button(key="mock_start").click().run()
    for _ in range(13):
        click_a_pick(app)
    app.session_state["fantasy_section"] = "Saved drafts"
    app.run()
    assert not app.exception
    page = " ".join(str(m.value) for m in app.markdown)
    assert 'class="hk-tiles"' in page and "Active draft" in page
    app.button(key="mock_saved_active").click().run()
    saved = app.session_state["fantasy_saved_drafts"][0]
    assert app.session_state["fantasy_active_draft"] == saved["id"]
    app.session_state["fantasy_section"] = "Ask AMI"
    app.run()
    about = app.selectbox(key="ami_where")
    assert any(o.startswith("Active draft: ") for o in about.options) and not app.exception
