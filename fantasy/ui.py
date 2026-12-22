"""Streamlit pages for Fantasy Basketball."""

from __future__ import annotations

import copy
import time
from datetime import datetime, timezone
from typing import Any

from companion.ui import recorded_banner
from fantasy import ami, auction, auction_ui, backend, draft_review, player_cards
from fantasy import draft as dr
from fantasy.rules import CATEGORIES, DEFAULT_SLOTS, POINTS, Settings
from fantasy.strategy import STRATEGIES, choices
from fantasy.trades import evaluate, lineup_value
from fantasy.valuation import build_pool, team_profile
from fantasy.widgets import choose_anyone, edit_queue
from hoops_core.provider import DataHub, default_provider
from hoops_core.season import eastern_today, season_for

DRAFT, SAVED = "fantasy_mock_draft", "fantasy_saved_drafts"
ME = "me"
MAX_SAVED = 20
LABELS = {"FG3M": "3PM", "FG_PCT": "FG%", "FT_PCT": "FT%"}
SCORING = {CATEGORIES: "Nine categories", POINTS: "Points"}


def _label(stat: str) -> str:
    return LABELS.get(stat, stat)


def _table_row(p: dict) -> dict:
    s = p["stats"]
    return {"Rank": p["rank"], "Player": p["name"], "Team": p["team"], "Pos": "/".join(p["positions"]) or "?",
            "Value": round(p["value"], 1), "PTS": round(s["PTS"], 1), "REB": round(s["REB"], 1),
            "AST": round(s["AST"], 1), "STL": round(s["STL"], 1), "BLK": round(s["BLK"], 1),
            "3PM": round(s["FG3M"], 1), "TOV": round(s["TOV"], 1), "GP": p["GP"]}


def compare_rows(a: dict, b: dict) -> list[dict]:
    """Two players side by side, per game, with who is ahead on each line (fewer turnovers is better)."""
    rows = []
    for key, label in (("PTS", "Points"), ("REB", "Rebounds"), ("AST", "Assists"), ("STL", "Steals"),
                       ("BLK", "Blocks"), ("FG3M", "Threes"), ("TOV", "Turnovers")):
        x, y = round(a["stats"][key], 1), round(b["stats"][key], 1)
        ahead = "" if x == y else (a["name"] if (x > y) != (key == "TOV") else b["name"])
        rows.append({"Per game": label, a["name"]: x, b["name"]: y, "Ahead": ahead})
    for key, made, label in (("FG", "FGM", "Field goal %"), ("FT", "FTM", "Free throw %")):
        att = key + "A"
        x = a["stats"][made] / a["stats"][att] if a["stats"].get(att) else None
        y = b["stats"][made] / b["stats"][att] if b["stats"].get(att) else None
        ahead = "" if x is None or y is None or round(x, 3) == round(y, 3) else (a["name"] if x > y else b["name"])
        rows.append({"Per game": label, a["name"]: f"{x:.1%}" if x is not None else "-",
                     b["name"]: f"{y:.1%}" if y is not None else "-", "Ahead": ahead})
    rows.append({"Per game": "Games played", a["name"]: a["GP"], b["name"]: b["GP"],
                 "Ahead": "" if a["GP"] == b["GP"] else (a["name"] if a["GP"] > b["GP"] else b["name"])})
    rows.append({"Per game": "Value", a["name"]: round(a["value"], 1), b["name"]: round(b["value"], 1),
                 "Ahead": a["name"] if a["value"] > b["value"] else b["name"]})
    # one type per column: the table component refuses columns that mix numbers and text
    return [{k: (v if k in ("Per game", "Ahead") else str(v)) for k, v in r.items()} for r in rows]


def _compare(st: Any, ranked: list[dict]) -> None:
    if len(ranked) < 2:
        return
    st.markdown("#### Compare two players")
    from fantasy.widgets import matching  # search first: long menus freeze browsers (no more than 40 shown)

    by_id = {p["id"]: p for p in ranked}
    x, y = st.columns(2)
    picks = []
    for col, label, key, default in ((x, "First player", "cmp_a", 0), (y, "Second player", "cmp_b", 1)):
        found = [p["id"] for p in matching(ranked, col.text_input(f"Find the {label.lower()}", key=f"{key}_find"))]
        if not found:
            col.caption("No player matches.")
            return
        picks.append(col.selectbox(label, found, index=min(default, len(found) - 1), key=key,
                                   format_func=lambda i: by_id[i]["name"]))
    a, b = picks
    if a == b:
        st.caption("Choose two different players.")
        return
    for pid in (a, b):
        st.markdown(player_cards.STYLE + player_cards.card_html(by_id[pid]), unsafe_allow_html=True)
    st.dataframe(compare_rows(by_id[a], by_id[b]), hide_index=True, width="stretch")


def compact(draft: dict, saved_at: str) -> dict:
    """What a finished draft needs to be shown again, without the whole player pool."""
    from fantasy.practice_mode import is_practice

    names = {p["id"]: p for p in draft["pool"]}
    return {"id": draft.get("save_id") or f"draft-{int(time.time() * 1000)}", "saved_at": saved_at,
            "scoring": draft["settings"]["scoring"], "settings": draft["settings"],
            "practice": is_practice(p["player_id"] for p in draft["picks"]),
            "teams": [{"id": t["id"], "name": t["name"]} for t in draft["teams"]],
            "picks": [{"number": p["number"], "team_id": p["team_id"], "name": names[p["player_id"]]["name"],
                       "player_id": p["player_id"], "rank": names[p["player_id"]].get("rank"), "source": p["source"],
                       **({"price": p["price"]} if "price" in p else {})}
                      for p in draft["picks"]]}


def _setup(st: Any, totals: list[dict]) -> None:
    from fantasy.practice_mode import is_practice

    if is_practice(p["player_id"] for p in totals[:1]):
        st.markdown("Practise against computer teams. Every player here is invented (practice mode).")
    else:
        st.markdown("Practise against computer teams that draft from this season's real stats.")
    kind = st.radio("Draft type", ("snake", "auction"), horizontal=True, key="mock_kind",
                    format_func={"snake": "Snake", "auction": "Auction (virtual budget)"}.get)
    a, b, c, d = st.columns(4)
    teams = a.selectbox("Teams", (8, 10, 12), index=1, key="mock_teams")
    scoring = b.selectbox("Scoring", list(SCORING), format_func=SCORING.get, key="mock_scoring")
    seat = c.number_input("Your pick" if kind == "snake" else "Your turn to put players up", 1, teams, 1, key="mock_seat")
    clock = d.selectbox("Seconds per pick", (30, 60, 90), index=1, key="mock_clock")
    if kind == "auction":
        st.caption("Teams take turns putting a player up; the highest bid when the clock runs out buys him. Each team "
                   "has $200 of virtual draft money and must keep $1 for every empty spot.")
    if st.button("Start mock draft", type="primary", key="mock_start"):
        settings = Settings(scoring=scoring, pick_seconds=clock, draft_type=kind)
        order = [{"id": f"cpu{i}", "name": f"Computer {i}", "auto": True} for i in range(1, teams)]
        order.insert(int(seat) - 1, {"id": ME, "name": "Your team"})
        make = auction.new_auction if kind == "auction" else dr.new_draft
        try:
            draft = make(order, build_pool(totals, settings, teams=teams), settings)
        except dr.DraftError as exc:
            st.error(str(exc))
            return
        (auction.start if kind == "auction" else dr.start)(draft, time.time())
        st.session_state[DRAFT] = draft
        st.rerun()


def _recover(st: Any, totals: list[dict]) -> None:
    """After a reload or a lost connection, offer the unfinished draft back at the top of the simulator."""
    waiting = next((x for x in st.session_state.get(SAVED) or [] if x.get("unfinished")), None)
    if not waiting:
        return
    total = len(waiting["teams"]) * len(waiting["state"]["settings"]["slots"])
    with st.container(border=True):
        st.markdown(f"**You have an unfinished draft** from {waiting['saved_at'][:16].replace('T', ' ')} UTC: "
                    f"{len(waiting['picks'])} of {total} picks made. It reopens paused.")
        if st.button("Continue that draft", type="primary", key="mock_recover"):
            try:
                st.session_state[DRAFT] = resume_saved(waiting, totals)
            except dr.DraftError as exc:
                st.error(str(exc))
            else:
                st.rerun()


def _advance(st: Any, draft: dict) -> list[dict]:
    try:
        return dr.advance(draft, time.time())
    except dr.DraftError as exc:
        st.error(str(exc))
        return []


def _draft_player(st: Any, draft: dict, player_id: str, number: int) -> None:
    try:
        dr.pick(draft, ME, player_id, number, time.time())
    except dr.DraftError as exc:
        st.session_state["mock_message"] = str(exc)


def _live_auction(st: Any, draft: dict) -> None:
    """A mock auction: the computer teams bid and nominate; the screen ticks every second."""
    @st.fragment(run_every=1)
    def room() -> None:
        before = len(draft["picks"])
        auction.advance(draft, time.time())
        if draft["status"] == dr.COMPLETE:
            st.rerun()
        auction_ui.status(st, draft, ME, time.time())
        auction_ui.controls(st, draft, ME, lambda change: change(draft), "mock_auction")
        if len(draft["picks"]) != before:
            keep_for_later(st, draft)

    room()
    a, b, c = st.columns(3)
    if draft["status"] == dr.LIVE and a.button("Pause", key="mock_pause"):
        auction.pause(draft, time.time())
        st.rerun()
    if draft["status"] == dr.PAUSED and a.button("Resume", type="primary", key="mock_resume"):
        auction.resume(draft, time.time())
        st.rerun()
    if b.button("Save for later", key="mock_later", help="Keeps this draft in Saved drafts. It reopens paused."):
        keep_for_later(st, draft)
        del st.session_state[DRAFT]
        st.rerun()
    if c.button("Quit draft", key="mock_quit"):
        _forget(st, draft.get("save_id"))
        del st.session_state[DRAFT]
        st.rerun()
    auction_ui.boards(st, draft, ME)


def _live(st: Any, draft: dict, source: DataHub | None = None) -> None:
    if auction.is_auction(draft) and draft["status"] != dr.COMPLETE:
        if draft.get("autosaved") is None:
            draft["autosaved"] = 0
            keep_for_later(st, draft)
        _live_auction(st, draft)
        return
    _advance(st, draft)
    if draft["status"] == dr.COMPLETE:
        _finish(st, draft, source)
        return
    if draft.get("autosaved") != len(draft["picks"]):  # recovery: a reload or lost connection loses nothing
        draft["autosaved"] = len(draft["picks"])
        keep_for_later(st, draft)
    number = len(draft["picks"]) + 1

    @st.fragment(run_every=1)
    def clock() -> None:
        if any(p["team_id"] == ME for p in _advance(st, draft)) or draft["status"] == dr.COMPLETE:
            st.rerun()  # the clock ran out and a pick was made for the user
        left = dr.seconds_left(draft, time.time()) or 0
        st.metric(f"Round {(number - 1) // len(draft['teams']) + 1}, pick {number}: you are on the clock", f"{int(left)}s")

    a, b, c = st.columns([3, 1, 1])
    with a:
        if draft["status"] == dr.LIVE:
            clock()
        else:
            st.metric("Draft paused", f"{int(draft['left'])}s left")
    if draft["status"] == dr.LIVE and b.button("Pause", key="mock_pause"):
        dr.pause(draft, time.time())
        st.rerun()
    if draft["status"] == dr.PAUSED and b.button("Resume", type="primary", key="mock_resume"):
        dr.resume(draft, time.time())
        st.rerun()
    if c.button("Save for later", key="mock_later", help="Keeps this draft in Saved drafts. It reopens paused."):
        keep_for_later(st, draft)
        del st.session_state[DRAFT]
        st.rerun()
    if c.button("Quit draft", key="mock_quit"):
        _forget(st, draft.get("save_id"))
        del st.session_state[DRAFT]
        st.rerun()
    if message := st.session_state.pop("mock_message", None):
        st.warning(message)
    if draft["status"] == dr.PAUSED:
        return

    plans = choices(Settings.from_state(draft["settings"]))
    current = draft["strategies"].get(ME, "balanced")
    plan = st.selectbox("Your strategy", plans, index=plans.index(current), key="mock_strategy",
                        format_func=lambda k: STRATEGIES[k]["name"])
    if plan != current:
        dr.set_strategy(draft, ME, plan)
        st.rerun()
    st.caption(STRATEGIES[plan]["about"])
    st.markdown("#### Draft coach")
    for r in dr.recommend(draft, ME):
        p = r["player"]
        left_col, right_col = st.columns([5, 1])
        left_col.markdown(player_cards.STYLE + player_cards.card_html(p, "; ".join(r["reasons"])), unsafe_allow_html=True)
        right_col.button("Draft", key=f"mock_pick_{number}_{p['id']}", on_click=_draft_player,
                         args=(st, draft, p["id"], number))
    free = dr.addable(draft, ME)
    if free:
        choose_anyone(st, free, "mock", lambda pid: _draft_player(st, draft, pid, number))
        queue = edit_queue(st, free, draft["queues"][ME], "mock")
        if queue != draft["queues"][ME]:
            dr.set_queue(draft, ME, queue)
            st.rerun()
    _boards(st, draft)


def _boards(st: Any, draft: dict) -> None:
    names, teams = {p["id"]: p for p in draft["pool"]}, {t["id"]: t["name"] for t in draft["teams"]}
    a, b = st.columns(2)
    with a:
        st.markdown("#### Your roster")
        mine = dr.roster(draft, ME)
        st.dataframe([_table_row(p) for p in mine], hide_index=True, width="stretch") if mine else st.caption("No picks yet.")
    with b:
        st.markdown("#### Latest picks")
        st.dataframe([{"Pick": p["number"], "Team": teams[p["team_id"]], "Player": names[p["player_id"]]["name"]}
                      for p in reversed(draft["picks"][-15:])], hide_index=True, width="stretch")
    if draft["picks"] and st.toggle("Show the draft board", key="mock_board_open"):
        st.dataframe(draft_review.board(draft["teams"], draft["picks"], {k: v["name"] for k, v in names.items()}),
                     hide_index=True, width="stretch")


def _forget(st: Any, save_id: str | None) -> None:
    if save_id:
        st.session_state[SAVED] = [x for x in (st.session_state.get(SAVED) or []) if x.get("id") != save_id]


def _finish(st: Any, draft: dict, source: DataHub | None = None) -> None:
    settings = Settings.from_state(draft["settings"])
    if not draft.get("saved"):
        entry = compact(draft, datetime.now(timezone.utc).isoformat(timespec="minutes"))
        others = [x for x in (st.session_state.get(SAVED) or []) if x.get("id") != entry["id"]]
        st.session_state[SAVED] = [entry, *others][:MAX_SAVED]  # replaces the autosaved unfinished copy
        draft["saved"] = True
    table = sorted(({"id": t["id"], "Team": t["name"], "Lineup value": lineup_value(dr.roster(draft, t["id"]), settings)}
                    for t in draft["teams"]), key=lambda r: -r["Lineup value"])
    place = next(i for i, r in enumerate(table, 1) if r["id"] == ME)
    from fantasy.practice_mode import is_practice

    basis = "the practice players' invented stats" if is_practice(p["player_id"] for p in draft["picks"]) else "this season's stats"
    st.success(f"Draft complete and saved. Your starting lineup ranks {place} of {len(table)} by {basis}.")
    if settings.scoring == CATEGORIES:
        profile = team_profile(dr.roster(draft, ME), settings.categories)
        order = sorted(profile, key=profile.get, reverse=True)
        st.markdown(f"Strongest: {', '.join(map(_label, order[:3]))}. Thinnest: {', '.join(map(_label, order[-3:]))}.")
    st.dataframe([{k: v for k, v in r.items() if k != "id"} for r in table], hide_index=True, width="stretch")
    if auction.is_auction(draft):
        _auction_review(st, draft)
    else:
        _grades(st, draft["picks"], {p["id"]: p["rank"] for p in draft["pool"]}, draft["teams"],
                {p["id"]: p["name"] for p in draft["pool"]})
    a, b = st.columns(2)
    if source is not None:
        from fantasy import practice_season_ui

        practice_season_ui.start_button(st, a, compact(draft, ""), source)
    if b.button("Start another draft", type="primary", key="mock_again"):
        del st.session_state[DRAFT]
        st.rerun()
    _boards(st, draft)


def unfinished(draft: dict, saved_at: str) -> dict:
    """An unfinished draft without its player pool, which is rebuilt from the season's numbers to continue."""
    from fantasy.practice_mode import is_practice

    draft.setdefault("save_id", f"draft-{int(time.time() * 1000)}")  # before copying, so the copy keeps it
    state = copy.deepcopy({k: v for k, v in draft.items() if k != "pool"})  # never shares lists with the live draft
    if state["status"] == dr.LIVE:  # a saved draft reopens paused, with the time that was left
        dr.pause(state, time.time())
    return {"id": draft["save_id"], "saved_at": saved_at,
            "unfinished": True, "scoring": draft["settings"]["scoring"], "teams": draft["teams"],
            "practice": is_practice(p["player_id"] for p in draft["picks"]) or is_practice(p["id"] for p in draft["pool"][:1]),
            "picks": [{"number": p["number"], "team_id": p["team_id"], "player_id": p["player_id"],
                       "name": next((q["name"] for q in draft["pool"] if q["id"] == p["player_id"]), p["player_id"])}
                      for p in draft["picks"]], "state": state}


def keep_for_later(st: Any, draft: dict) -> None:
    """Save under the draft's own identity: continuing and saving again replaces the same entry, never another one."""
    entry = unfinished(draft, datetime.now(timezone.utc).isoformat(timespec="minutes"))
    others = [s for s in (st.session_state.get(SAVED) or []) if s.get("id") != entry["id"]]
    st.session_state[SAVED] = [entry, *others][:MAX_SAVED]


def resume_saved(entry: dict, totals: list[dict]) -> dict:
    """Rebuild a saved unfinished draft with today's player pool. Drafted players keep their places."""
    state = dict(entry["state"])
    settings = Settings.from_state(state["settings"])
    state["pool"] = build_pool(totals, settings, teams=len(state["teams"]))
    have = {p["id"] for p in state["pool"]}
    missing = [p["player_id"] for p in state["picks"] if p["player_id"] not in have]
    if missing:
        raise dr.DraftError("Some drafted players are no longer in the player list, so this draft cannot continue.")
    return state


def _grades(st: Any, picks: list[dict], ranks: dict, teams: list[dict], names: dict) -> None:
    """Draft grades: every pick against its place on the board, as in Baseball Explorer's post-draft analysis."""
    r = draft_review.review(picks, ranks, teams)
    if not r["teams"]:
        return
    st.markdown("#### Draft grades")
    who = {t["id"]: t["name"] for t in teams}

    def pick_text(g: dict) -> str:
        return f"{names.get(g['player_id'], g['player_id'])} (pick {g['number']}, board No. {ranks[g['player_id']]})"

    st.dataframe([{"Team": t["name"], "Grade": t["grade"], "Picks of value, average": t["value"],
                   "Best pick": pick_text(t["best"]), "Reach": pick_text(t["worst"])}
                  for t in sorted(r["teams"].values(), key=lambda t: -t["value"])], hide_index=True, width="stretch")
    with st.expander("Your picks, graded", expanded=False):
        st.dataframe([{"Pick": g["number"], "Player": names.get(g["player_id"], g["player_id"]),
                       "Board": ranks[g["player_id"]], "Grade": g["grade"]}
                      for g in r["picks"] if who.get(g["team_id"]) == who.get(ME)], hide_index=True, width="stretch")
    st.caption("A pick's grade is how much later it came than the player's place on our board, measured in rounds. "
               "Our estimate, from the same board the draft used.")


def _auction_review(st: Any, draft: dict) -> None:
    """How each team spent: what it paid against our fair price for the same players."""
    fair, names = auction.prices(draft), {p["id"]: p["name"] for p in draft["pool"]}
    st.markdown("#### How the money was spent")
    rows = []
    for t in draft["teams"]:
        bought = [p for p in draft["picks"] if p["team_id"] == t["id"]]
        paid, worth = sum(p["price"] for p in bought), sum(fair.get(p["player_id"], 1) for p in bought)
        best = max(bought, key=lambda p: fair.get(p["player_id"], 1) - p["price"], default=None)
        rows.append({"Team": t["name"], "Paid": paid, "Fair price of players": worth, "Ahead": worth - paid,
                     "Best buy": f"{names[best['player_id']]} ({best['price']})" if best else ""})
    st.dataframe(sorted(rows, key=lambda r: -r["Ahead"]), hide_index=True, width="stretch")
    st.caption("Fair price is our estimate from the same board the draft used: each player's share of the money above "
               "one dollar a roster spot. Virtual draft dollars, not real money.")


def _saved(st: Any, totals: list[dict], source: DataHub | None = None) -> None:
    saved = st.session_state.get(SAVED) or []
    if not saved:
        st.caption("Finished mock drafts are saved here.")
        return
    from fantasy.practice_mode import LABEL, is_practice

    def practice(i: int) -> bool:
        return bool(saved[i].get("practice")) or is_practice(p.get("player_id", "") for p in saved[i]["picks"])

    i = st.selectbox("Saved draft", range(len(saved)), key="mock_saved_pick",
                     format_func=lambda i: (f"{saved[i]['name']}: " if saved[i].get("name") else "")
                                           + f"{saved[i]['saved_at'][:10]}, {len(saved[i]['teams'])} teams, "
                                           f"{SCORING.get(saved[i]['scoring'], saved[i]['scoring'])}"
                                           + (" (practice)" if practice(i) else ""))
    if practice(i):
        st.info(LABEL)
    if saved[i].get("unfinished"):
        total = len(saved[i]["teams"]) * len(saved[i]["state"]["settings"]["slots"])
        st.markdown(f"**Unfinished:** {len(saved[i]['picks'])} of {total} picks made.")
        if st.button("Continue this draft", type="primary", key="mock_saved_continue"):
            try:
                st.session_state[DRAFT] = resume_saved(saved[i], totals)
            except dr.DraftError as exc:
                st.error(str(exc))
            else:
                st.rerun()
    teams = {t["id"]: t["name"] for t in saved[i]["teams"]}
    if st.toggle("Show the draft board", key="mock_saved_board"):
        st.dataframe(draft_review.board(saved[i]["teams"], saved[i]["picks"], {}), hide_index=True, width="stretch")
    if not saved[i].get("unfinished") and source is not None:
        from fantasy import practice_season_ui

        practice_season_ui.start_button(st, st, saved[i], source, key="saved")
    st.dataframe([{"Pick": p["number"], "Team": teams[p["team_id"]], "Player": p["name"]} for p in saved[i]["picks"]],
                 hide_index=True, width="stretch")
    ranks = {p["player_id"]: p["rank"] for p in saved[i]["picks"] if p.get("rank") and p.get("player_id")}
    if ranks and (saved[i].get("settings") or {}).get("draft_type") != "auction":  # drafts saved before grades existed have no ranks
        _grades(st, saved[i]["picks"], ranks, saved[i]["teams"], {p["player_id"]: p["name"] for p in saved[i]["picks"]})
    new_name = st.text_input("Name this draft", value=saved[i].get("name", ""), max_chars=40, key=f"mock_saved_name_{i}")
    if new_name != saved[i].get("name", "") and st.button("Save the name", key="mock_saved_rename"):
        saved[i]["name"] = new_name.strip()
        st.session_state[SAVED] = saved
        st.rerun()
    if st.button("Delete this draft", key="mock_saved_delete"):
        st.session_state[SAVED] = saved[:i] + saved[i + 1:]
        st.rerun()


def _trade(st: Any) -> None:
    draft = st.session_state.get(DRAFT)
    if not draft or draft["status"] != dr.COMPLETE:
        st.caption("Finish a mock draft to try trades between its teams.")
        return
    settings = Settings.from_state(draft["settings"])
    others = [t for t in draft["teams"] if t["id"] != ME]
    pick = st.selectbox("Trade with", others, format_func=lambda t: t["name"], key="trade_team")
    mine, theirs = dr.roster(draft, ME), dr.roster(draft, pick["id"])
    a, b = st.columns(2)
    give = a.multiselect("You give", [p["id"] for p in mine], key="trade_give",
                         format_func={p["id"]: p["name"] for p in mine}.get)
    get = b.multiselect("You get", [p["id"] for p in theirs], key=f"trade_get_{pick['id']}",
                        format_func={p["id"]: p["name"] for p in theirs}.get)
    if not give or not get:
        return
    r = evaluate(mine, theirs, give, get, settings)
    st.subheader(r["verdict"])
    x, y = st.columns(2)
    x.metric("Your best lineup", f"{r['my_change']:+.1f}")
    y.metric("Their best lineup", f"{r['their_change']:+.1f}")
    if r["categories"]:
        st.dataframe([{"Category": _label(c), "Change in your average": v} for c, v in r["categories"].items()],
                     hide_index=True, width="stretch")


def _ask(st: Any, source: DataHub, totals: list[dict]) -> None:
    """The AMI tab: about one of your leagues, your mock draft, or players in general."""
    from companion.ui import ai_block
    from fantasy import league_ui
    from fantasy.store import leagues_for

    contexts: dict[str, ami.Context] = {}
    try:
        screen = league_ui.Screen(st, source, backend.store(), backend.visitor(st), totals)
        for g in leagues_for(screen.store, screen.visitor.id):
            contexts[g["name"]] = league_ui.ami_context(screen, g)
    except Exception:  # leagues closed or unreachable: the assistant still works without them
        pass
    draft = st.session_state.get(DRAFT)
    if draft:
        others = {t["name"]: dr.roster(draft, t["id"]) for t in draft["teams"] if t["id"] != ME}
        contexts["Mock draft"] = ami.Context(Settings.from_state(draft["settings"]), draft["pool"],
                                             dr.roster(draft, ME), others, draft, ME)
    contexts["All players"] = ami.Context(Settings(), build_pool(totals, Settings()))
    where = st.selectbox("About", list(contexts), key="ami_where")
    with st.form("ami_form"):
        question = st.text_input("Ask AMI", placeholder=ami.EXAMPLES[0], max_chars=300)
        sent = st.form_submit_button("Ask")
    if sent and question.strip():
        st.session_state["ami_said"] = (question, ami.answer(question, contexts[where]))
    if said := st.session_state.get("ami_said"):
        st.markdown(f"**{league_ui.plain(said[0])}**")
        for text in said[1]:
            st.markdown(f"- {text}")
        ai_block(st, "Answer this fantasy basketball question for the manager.", said[1], "ai_ami")
    from fantasy.practice_mode import is_practice

    basis = "the practice players' invented statistics" if is_practice(p["player_id"] for p in totals[:1]) else "this season's statistics"
    st.caption(f"AMI works from {basis} and your rosters. It does not know about injuries.")


def render_fantasy_home(st: Any, *, provider: DataHub | None = None) -> None:
    st.title("Fantasy Basketball")
    source = provider or default_provider()
    recorded_banner(st, source)
    if not source.offers("player_totals"):
        from fantasy import practice_mode

        if not practice_mode.enabled():
            st.info("Fantasy needs player statistics, and the current data source does not include them.")
            return
        source = practice_mode.provider(source)
        st.info(practice_mode.NOTICE)
    totals = source.player_totals(season_for(eastern_today(source.now())))
    if not totals.ok:
        st.error("We could not load this season's player stats, and there is no saved copy yet. Try again in a minute.")
        return
    if totals.stale:
        st.warning("The NBA feed is not answering, so these are the last player stats we saved.")
    draft_tab, league_tab, ami_tab, ranks_tab, trade_tab, saved_tab = st.tabs(
        ["Draft simulator", "Leagues", "Ask AMI", "Player rankings", "Trade analyzer", "Saved drafts"])
    with draft_tab:
        current = st.session_state.get(DRAFT)
        if current:
            _live(st, current, source)
        else:
            _recover(st, totals.data)
            _setup(st, totals.data)
    with ranks_tab:
        scoring = st.radio("Scoring", list(SCORING), format_func=SCORING.get, horizontal=True, key="rank_scoring")
        ranked = build_pool(totals.data, Settings(scoring=scoring))
        st.dataframe([_table_row(p) for p in ranked[:200]], hide_index=True, width="stretch")
        _compare(st, ranked[:300])
        st.caption("Per-game averages so far this season, for players with at least five games. "
                   "The NBA lists only guard, forward and center, so guards count at both guard spots and forwards at both forward spots.")
    with trade_tab:
        _trade(st)
    with saved_tab:
        _saved(st, totals.data, source)
    with league_tab:
        from fantasy import practice_season_ui
        from fantasy.league_ui import render_leagues

        if not practice_season_ui.render(st, source, totals.data):
            render_leagues(st, source, totals.data)
    with ami_tab:
        _ask(st, source, totals.data)
