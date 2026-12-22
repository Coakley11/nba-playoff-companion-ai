"""Trade ideas: one-for-one trades that clearly help you; "fair" ones are trades a computer team accepts."""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from fantasy import draft as dr  # noqa: E402
from fantasy import league as lg  # noqa: E402
from fantasy import practice_season as ps  # noqa: E402
from fantasy import season  # noqa: E402
from fantasy import strategy_lab as lab  # noqa: E402
from fantasy.lineup import roster_fits  # noqa: E402
from fantasy.rules import Settings  # noqa: E402
from fantasy.trades import lineup_value, trade_ideas  # noqa: E402
from fantasy.valuation import build_pool  # noqa: E402
from hoops_core.suppliers.practice import PracticeSupplier  # noqa: E402

S = Settings()
POOL = build_pool(PracticeSupplier(today=lambda: date(2026, 12, 22)).player_totals("2026-27"), S, teams=8)


def ideas_for(draft, plan_limit=5):
    others = {t["id"]: dr.roster(draft, t["id"]) for t in draft["teams"] if t["id"] != lab.ME}
    return dr.roster(draft, lab.ME), others, trade_ideas(dr.roster(draft, lab.ME), others, S, plan_limit)


def test_every_idea_clearly_helps_you_and_keeps_both_rosters_legal():
    seen = 0
    for seat in (1, 4, 8):
        mine, others, ideas = ideas_for(lab.draft_with(POOL, S, 8, seat, "guards"))
        assert len(ideas) <= 5
        for idea in ideas:
            seen += 1
            theirs = others[idea["team"]]
            after_me = [p for p in mine if p is not idea["give"]] + [idea["get"]]
            after_them = [p for p in theirs if p is not idea["get"]] + [idea["give"]]
            assert roster_fits(after_me, S.slots) and roster_fits(after_them, S.slots)
            assert idea["my_gain"] > 0.5
            assert abs(lineup_value(after_me, S) - lineup_value(mine, S) - idea["my_gain"]) < 0.01
            assert abs(idea["give"]["value"] - idea["get"]["value"]) <= 1.5
            assert idea["fair"] == (idea["their_gain"] > 0.5) and idea["why"]
        assert all(sum(i["team"] == t for i in ideas) <= 2 for t in others)
        fair = [i["fair"] for i in ideas]
        assert fair == sorted(fair, reverse=True)  # fair ideas first
    assert seen > 0


def test_a_fair_idea_is_accepted_by_a_computer_team():
    draft = lab.draft_with(POOL, S, 8, 4, "big_men")
    league = ps.from_draft(draft, "me", "You", "My team", date(2026, 11, 1), date(2027, 4, 11), 0)
    players = {p["id"]: p for p in POOL}
    mine = league["members"]["me"]["team"]
    roster = {t: [players[p] for p in r] for t, r in league["rosters"].items()}
    ideas = trade_ideas(roster[mine], {t: r for t, r in roster.items() if t != mine}, S, 10)
    fair = [i for i in ideas if i["fair"]]
    unfair = [i for i in ideas if not i["fair"]]
    for idea, accepted in [(x, False) for x in unfair[:1]] + [(x, True) for x in fair[:1]]:
        offer = lg.propose_trade(league, "me", idea["team"], [idea["give"]["id"]], [idea["get"]["id"]], 1)
        lg.answer_for_computers(league, players, 2, season._computer_gain(league))
        status = next(o["status"] for o in league["trades"] if o["id"] == offer)
        assert status == ("accepted" if accepted else "declined"), (idea["their_gain"], status)
        if accepted:
            assert idea["get"]["id"] in league["rosters"][mine]
    assert fair, "no fair idea: the acceptance path was not exercised"
