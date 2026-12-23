"""Draft strategy: your saved strategies and the strategy lab (Baseball's Draft Strategy page and Draft Lab).

Saved strategies are kept with the account (``fantasy_strategies``). The one marked for your next mock draft
(``fantasy_preferred_strategy``) is chosen for you when a mock draft starts. Every lab result is simulated and says so.
"""

from __future__ import annotations

from typing import Any

from fantasy import look
from fantasy import strategy as sg
from fantasy import strategy_lab as lab
from fantasy.rules import CATEGORIES, POINTS, Settings
from hoops_core.activity import milestone

SAVED = "fantasy_strategies"
PREFERRED = "fantasy_preferred_strategy"
RESULT = "lab_result"
SCORING = {CATEGORIES: "Nine categories", POINTS: "Points"}
KINDS = {"snake": "Snake", "auction": "Auction"}
LABELS = {**lab.LABELS, "FG3M": "3PM", "FG_PCT": "FG%", "FT_PCT": "FT%", "TOV": "TO"}


def saved(st: Any) -> dict:
    return dict(st.session_state.get(SAVED) or {})


def preferred(st: Any) -> str:
    return st.session_state.get(PREFERRED) or sg.BALANCED


def _store(st: Any, plans: dict) -> None:
    st.session_state[SAVED] = plans
    if preferred(st) not in sg.STRATEGIES and preferred(st) not in plans:
        st.session_state[PREFERRED] = sg.BALANCED


def draft_choice(st: Any, draft: dict, team: str, settings: Settings) -> tuple[list[str], int, dict, Any]:
    """For a strategy box in a draft: (options, index of the current one, names to show, apply(draft, choice)).
    Your saved strategies are offered; the one the draft already uses is shown under its saved name."""
    mine = saved(st)
    current = draft["strategies"].get(team, sg.BALANCED)
    base = current.split("@")[0] if current.endswith(f"@{team}") else current
    lookup = {**mine}
    if base not in sg.STRATEGIES and base not in mine:  # deleted since: still show what the draft follows
        lookup[base] = draft.get("custom_strategies", {}).get(current, sg.STRATEGIES[sg.BALANCED])
    plans = sg.choices(settings, lookup)
    plans = plans if base in plans else [base, *plans]

    def apply(d: dict, choice: str) -> None:
        from fantasy import draft as dr

        if choice in mine:
            dr.use_custom_strategy(d, team, choice, mine[choice])
        elif choice in sg.STRATEGIES:
            dr.set_strategy(d, team, choice)

    return plans, plans.index(base), lookup, apply


def render(st: Any, totals: list[dict], go: Any) -> None:
    look.section(st, "draft", "♟️", "Draft strategy",
                 "Save your own strategies, test them in the strategy lab, and draft with the one you like.")
    _mine(st, go)
    _editor(st)
    _lab(st, totals, go)


def _mine(st: Any, go: Any) -> None:
    plans, chosen = saved(st), preferred(st)
    rows = [(k, v) for k, v in sg.STRATEGIES.items()] + list(plans.items())
    look.answer_card(st, "Your next mock draft", f"You will draft with: {sg.name_of(chosen, plans)}.",
                     sg.resolve(chosen, plans)["about"], "info")
    for key, plan in rows:
        with st.container(border=True):
            a, b = st.columns([4, 2], vertical_alignment="center")
            tag = " · yours" if plan.get("custom") else ""
            a.markdown(f"**{plan['name']}**{tag}  \n{plan['about']}" + (f"  \n_{plan['notes']}_" if plan.get("notes") else ""))
            modes = " and ".join(SCORING[m].lower() for m in plan.get("modes", ()))
            a.caption(f"For {modes} leagues.")
            if key == chosen:
                b.markdown("✅ **In use for your next mock draft**")
            elif b.button("Use in my next mock draft", key=f"plan_use_{key}"):
                st.session_state[PREFERRED] = key
                st.rerun()
            if plan.get("custom"):
                x, y = b.columns(2)
                if x.button("Edit", key=f"plan_edit_{key}"):
                    st.session_state["plan_editing"] = key
                    st.rerun()
                if y.button("Delete", key=f"plan_del_{key}"):
                    plans.pop(key, None)
                    _store(st, plans)
                    st.rerun()
    look.shortcuts(st, [("🎯 Start a mock draft", lambda: go("Draft simulator"))], "strategy")


def _editor(st: Any) -> None:
    plans = saved(st)
    editing = st.session_state.get("plan_editing")
    old = plans.get(editing) if editing in plans else None
    with st.expander("✏️ Edit your strategy" if old else "➕ Create your own strategy", expanded=bool(old)):
        with st.form("plan_form", clear_on_submit=not old):
            name = st.text_input("Name", value=old["name"] if old else "", max_chars=40,
                                 placeholder="For example: Punt FT%, big men")
            a, b = st.columns(2)
            favour = a.multiselect("Chase these categories", sg.ALL_CATEGORIES, default=list(old["favour"]) if old else [],
                                   format_func=LABELS.get)
            ignore = b.multiselect("Give up these (at most three)", sg.ALL_CATEGORIES,
                                   default=list(old["ignore"]) if old else [], format_func=LABELS.get)
            c, d = st.columns(2)
            positions = c.multiselect("Favour positions", sg.POSITIONS, default=list(old["positions"]) if old else [])
            strength = d.select_slider("How strictly to follow it", list(sg.STRENGTHS), value=old["strength"] if old else 2,
                                       format_func=sg.STRENGTHS.get)
            durable = st.checkbox("Avoid players who miss games", value=bool(old and old["durable"]))
            notes = st.text_area("Notes (only you see them)", value=old["notes"] if old else "", max_chars=300)
            st.caption("Chasing or giving up categories works in category leagues. A strategy that only favours "
                       "positions or durable players works in points leagues too.")
            sent = st.form_submit_button("Save the strategy" if not old else "Save changes", type="primary")
        if sent:
            try:
                plan = sg.custom(name, favour, ignore, positions, durable, strength, notes)
            except sg.StrategyError as exc:
                st.error(str(exc))
                return
            key = editing if old else sg.new_key(plan["name"], set(plans))
            plans[key] = plan
            _store(st, plans)
            st.session_state.pop("plan_editing", None)
            st.success(f"Saved: {plan['name']}.")
            milestone(st, "fantasy", "strategy_saved", "Saved a draft strategy", once=key + str(len(plans)),
                      metrics={"custom": True, "count": len(plans)}, resume="strategy")  # never its contents
            st.rerun()
        if old and st.button("Stop editing", key="plan_edit_cancel"):
            st.session_state.pop("plan_editing", None)
            st.rerun()


def _lab(st: Any, totals: list[dict], go: Any) -> None:
    look.section(st, "draft", "🧪", "Strategy lab",
                 "Which strategy wins most? Each one drafts against the computer teams, then plays full simulated "
                 "seasons.")
    plans = saved(st)
    every = list(sg.STRATEGIES) + list(plans)
    with st.container(border=True):
        picked = st.multiselect("Strategies to compare", every, default=list(sg.STRATEGIES)[:3] + list(plans)[:2],
                                key="lab_plans", format_func=lambda k: sg.name_of(k, plans))
        a, b, c, d = st.columns(4)
        scorings = a.multiselect("Scoring", list(SCORING), default=[CATEGORIES], key="lab_scoring",
                                 format_func=SCORING.get)
        kinds = b.multiselect("Draft type", list(KINDS), default=["snake"], key="lab_kinds", format_func=KINDS.get)
        teams = c.selectbox("Teams", (8, 10, 12), index=1, key="lab_teams")
        runs = d.selectbox("Seasons each", (2, 3, 4, 6, 8), index=1, key="lab_runs")
        jobs = sum(len([p for p in picked if p in sg.choices(Settings(scoring=s), plans)]) for s in scorings) \
            * len(kinds) * len(lab.seats(teams, runs))
        st.caption(f"This plays **{jobs} simulated seasons** (about {max(1, round(jobs * 0.6))} seconds). Strategies "
                   "that only chase or give up categories are skipped in points leagues. Your team is managed the "
                   "way the computer teams are, so only the draft differs.")
        if st.button("Run the strategy lab", key="lab_run", type="primary", disabled=not (jobs and scorings and kinds)):
            bar = st.progress(0.0, text="Drafting and playing simulated seasons…")
            result = lab.compare(totals, list(picked), teams=teams, runs=runs, scorings=tuple(scorings),
                                 kinds=tuple(kinds), mine=plans,
                                 progress=lambda f: bar.progress(f, text="Drafting and playing simulated seasons…"))
            bar.empty()
            st.session_state[RESULT] = {**result, "mine": plans}
            milestone(st, "fantasy", "lab_run", f"Ran the strategy lab: {result['seasons']} simulated seasons",
                      once=str(id(result)), metrics={"seasons": result["seasons"], "strategies": len(picked),
                                                     "formats": len(scorings), "kinds": len(kinds), "simulated": True,
                                                     "teams": teams}, resume="strategy")
    _results(st, go)


def _results(st: Any, go: Any) -> None:
    res = st.session_state.get(RESULT)
    if not res or not res.get("rows"):
        return
    rows, mine, teams = res["rows"], res.get("mine") or {}, res["teams"]
    best = min(rows, key=lambda r: (r["finish"], -r["titles"]))
    margin = f" ± {best['margin']:g}" if best.get("margin") is not None else ""
    look.answer_card(st, f"Strategy lab · simulated · {res['seasons']} seasons",
                     f"{best['name']} did best: average place {best['finish']:g}{margin} of {teams}.",
                     f"{SCORING[best['scoring']]} scoring, {KINDS[best['kind']].lower()} draft. Simulated games from "
                     "per-game averages: a guide to how strategies compare, not a promise of real results.", "good")
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        groups.setdefault((r["scoring"], r["kind"]), []).append(r)
    for (scoring, kind), group in groups.items():
        if len(groups) > 1:
            st.markdown(f"**{SCORING[scoring]} · {KINDS[kind]} draft**")
        group = sorted(group, key=lambda r: (r["finish"], -r["titles"]))
        look.ranked_list(st, [{"rank": i, "title": r["name"] + (" (yours)" if r["custom"] else ""),
                               "detail": f"Playoffs {r['playoffs']:.0%} · titles {r['titles']} of {r['runs']} · "
                                         f"record {r['wins']:g}–{r['losses']:g}",
                               "value": f"{r['finish']:g}" + (f" ± {r['margin']:g}" if r["margin"] is not None else "")}
                              for i, r in enumerate(group, 1)])
        look.facts(st, [(f"{r['name']}: {lab.why(r, rows)}", True) for r in group], "draft")
    st.caption(f"Average place, lower is better; ± is the margin of error (two standard errors) over "
               f"{res['runs']} seasons from different draft seats. Every lab game is simulated from each player's "
               "per-game averages with game-to-game variation and missed games. These are not real NBA results.")
    with st.expander("Roster construction: positions and category ranks"):
        cats = list(rows[0]["ranks"])
        st.dataframe([{"Strategy": r["name"], "Scoring": SCORING[r["scoring"]], "Draft": KINDS[r["kind"]],
                       "Guards": r["positions"]["G"], "Forwards": r["positions"]["F"], "Centers": r["positions"]["C"],
                       "Games played": f"{r['availability']:.0%}",
                       **{f"{LABELS.get(c, c)} rank": r["ranks"].get(c) for c in cats}} for r in rows],
                     hide_index=True, width="stretch")
        st.caption(f"Positions: players eligible there on your drafted roster, on average. Category rank: where your "
                   f"drafted roster stood among {teams} teams before the season (1 is best).")
    with st.expander("Every simulated season"):
        st.dataframe([{"Strategy": r["name"], "Scoring": SCORING[r["scoring"]], "Draft": KINDS[r["kind"]],
                       "Draft seat": s["seat"], "Place": s["rank"],
                       "Record": f"{s['W']}–{s['L']}" + (f"–{s['T']}" if s["T"] else ""),
                       "Playoffs": "Yes" if s["playoffs"] else "No", "Champion": "Yes" if s["champion"] else ""}
                      for r in rows for s in r["seasons"]], hide_index=True, width="stretch")
    if best["plan"] != preferred(st) and (best["plan"] in sg.STRATEGIES or best["plan"] in saved(st)):
        def use_best(plan: str = best["plan"]) -> None:
            st.session_state[PREFERRED] = plan
            go("Draft simulator")

        st.button(f"Draft with {best['name']} in my next mock draft", key="lab_use_best", on_click=use_best)
