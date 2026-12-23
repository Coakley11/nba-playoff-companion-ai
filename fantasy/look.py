"""Shared screen pieces for Fantasy Basketball, adapted from Baseball Explorer's design system (ui_hierarchy,
feature_identity, live_draft_ux): a page head in the feature's colour, an answer card first, metric tiles, chips,
a ranked list with medal badges, and position pills.

Every piece escapes what it is given, so team and player names can never become markup.
"""

from __future__ import annotations

import html
from typing import Any, Iterable


def escape(text: object) -> str:
    """Text for inside an element: <, > and & become entities, so nothing turns into markup. Quotes stay as they
    are, so a sentence like "the Knicks' chance" reads the same in the page and in its text."""
    return html.escape(str(text), quote=False)


def attr(text: object) -> str:
    """Text for inside an attribute, quotes included."""
    return html.escape(str(text), quote=True)

# Feature colours (Baseball's families): text colour, tint, border
FAMILIES = {
    "draft": ("#b45309", "#fff7ed", "#fed7aa"),
    "league": ("#2e7d4f", "#ecfdf3", "#bbe5cb"),
    "players": ("#1f5fa8", "#eff6ff", "#bfdbfe"),
    "insights": ("#0f766e", "#f0fdfa", "#99f6e4"),
    "ami": ("#6d28d9", "#f5f3ff", "#ddd6fe"),
}
TONES = {"info": "#1f5fa8", "good": "#2e7d4f", "warn": "#b45309", "bad": "#b42318"}
POSITIONS = {"PG": "#1d4ed8", "SG": "#0e7490", "SF": "#15803d", "PF": "#a16207", "C": "#7c2d12",
             "G": "#3730a3", "F": "#4d7c0f", "UTIL": "#475569", "BN": "#64748b"}
MEDALS = {1: ("#b8860b", "#fff8db"), 2: ("#6b7280", "#f3f4f6"), 3: ("#9a5b2f", "#fbeee4")}

CSS = """
<style>
.hk-head{display:flex;align-items:center;gap:.75rem;padding:.2rem 0 .6rem;margin-bottom:.8rem;border-bottom:2px solid var(--hk-c)}
.hk-tile{width:46px;height:46px;border-radius:12px;display:flex;align-items:center;justify-content:center;font-size:1.5rem;
 background:var(--hk-t);border:1px solid var(--hk-b);flex:none}
.hk-kicker{font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;font-weight:700;color:var(--hk-c)}
.hk-title{font-size:1.45rem;font-weight:700;color:#0b2540;line-height:1.2}
.hk-sub{color:#5a6f82;font-size:.9rem;margin-top:.1rem}
.hk-answer{border-left:4px solid var(--hk-c);background:#f8fafc;border-radius:8px;padding:.7rem .9rem;margin:.2rem 0 .8rem}
.hk-answer .hk-kicker{color:var(--hk-c)}
.hk-answer .hk-line{font-size:1.15rem;font-weight:650;color:#0b2540;margin-top:.15rem}
.hk-answer .hk-note{color:#5a6f82;font-size:.9rem;margin-top:.2rem}
.hk-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(118px,1fr));gap:.5rem;margin:.2rem 0 .8rem}
.hk-mt{border:1px solid #dfe7ef;border-top:3px solid var(--hk-c);border-radius:8px;padding:.45rem .6rem;background:#fff}
.hk-mt .l{font-size:.75rem;color:#5a6f82}.hk-mt .v{font-size:1.2rem;font-weight:700;color:#0b2540;font-variant-numeric:tabular-nums}
.hk-mt .n{font-size:.75rem;color:#5a6f82}
.hk-chips{display:flex;flex-wrap:wrap;gap:.35rem;margin:.2rem 0 .6rem}
.hk-chip{border-radius:999px;padding:.12rem .6rem;font-size:.8rem;font-weight:600;border:1px solid;background:#fff}
.hk-list{display:flex;flex-direction:column;gap:.3rem;margin:.2rem 0 .8rem}
.hk-row{display:flex;align-items:center;gap:.6rem;padding:.4rem .55rem;border:1px solid #dfe7ef;border-radius:8px;background:#fff}
.hk-row.me{background:#fffbe6;border-color:#f3d77a}
.hk-rank{width:26px;height:26px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:700;
 font-size:.8rem;flex:none;background:#eef2f6;color:#0b2540}
.hk-row .t{font-weight:650;color:#0b2540;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hk-row .d{color:#5a6f82;font-size:.85rem}
.hk-row .v{margin-left:auto;font-weight:700;font-variant-numeric:tabular-nums;color:#0b2540;white-space:nowrap}
.hk-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:.6rem;margin:.3rem 0 1rem}
.hk-card{border:1px solid #dfe7ef;border-radius:10px;padding:.7rem .8rem;background:#fff;border-top:3px solid var(--hk-c)}
.hk-card .h{font-weight:700;color:#0b2540}.hk-card .b{color:#5a6f82;font-size:.88rem;margin-top:.2rem}
@media (max-width:640px){.hk-cards{grid-template-columns:1fr 1fr;gap:.4rem}.hk-card{padding:.5rem .6rem}
 .hk-card .b{display:none}.hk-card .h{font-size:.88rem}}
.hk-board{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:.5rem;border:1px solid #dfe7ef;
 border-radius:12px;padding:.8rem;background:linear-gradient(90deg,#f0f7ff,#fff 45%,#fff 55%,#fff5f0);margin:.3rem 0 .8rem}
.hk-board .side{min-width:0}.hk-board .side.r{text-align:right}
.hk-board .nm{font-weight:700;color:#0b2540;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hk-board .sc{font-size:2rem;font-weight:800;color:#0b2540;font-variant-numeric:tabular-nums;line-height:1.1}
.hk-board .vs{color:#5a6f82;font-weight:700;font-size:.85rem;text-align:center}
.hk-board .lead{color:#2e7d4f}
.hk-vs{display:grid;grid-template-columns:4.5rem 1fr 6.5rem 1fr 4.5rem;align-items:center;gap:.4rem;font-size:.88rem;
 padding:.18rem 0;border-bottom:1px solid #eef2f6}
.hk-vs .lab{text-align:center;font-weight:650;color:#0b2540}.hk-vs .n{font-variant-numeric:tabular-nums;color:#0b2540}
.hk-vs .n.r{text-align:right}.hk-vs .bar{height:8px;border-radius:4px;background:#eef2f6;overflow:hidden}
.hk-vs .bar i{display:block;height:100%}.hk-vs .w{font-weight:800}
@media (max-width:640px){.hk-vs{grid-template-columns:3.6rem 1fr 5rem 1fr 3.6rem;font-size:.8rem}.hk-board .sc{font-size:1.6rem}}
.hk-lineup{display:grid;grid-template-columns:repeat(auto-fill,minmax(92px,1fr));gap:.6rem;margin:.3rem 0 .6rem}
.hk-slot{text-align:center;min-width:0}
.hk-face{width:64px;height:64px;margin:0 auto;border-radius:50%;position:relative;overflow:hidden;border:3px solid #bfdbfe;
 background:#f8fafc}
.hk-face.empty{border:2px dashed #f59e0b;background:#fff7ed}
.hk-face img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.hk-slot .nm{font-size:.78rem;font-weight:650;color:#0b2540;margin-top:.25rem;overflow:hidden;text-overflow:ellipsis;
 white-space:nowrap}
.hk-slot .gm{font-size:.72rem;color:#5a6f82}
.hk-bench{border-top:1px dashed #cbd5e1;padding-top:.5rem;margin-top:.3rem}
.hk-bench .t{font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;font-weight:700;color:#5a6f82}
.hk-pos{display:inline-block;border-radius:6px;padding:0 .35rem;margin-right:.2rem;font-size:.72rem;font-weight:700;color:#fff}
.hk-sec{display:flex;align-items:center;gap:.6rem;margin:.6rem 0 .5rem}
.hk-sec .hk-tile{width:36px;height:36px;font-size:1.15rem;border-radius:10px}
.hk-sec .h{font-size:1.12rem;font-weight:700;color:#0b2540;line-height:1.2}.hk-sec .s{color:#5a6f82;font-size:.86rem}
.hk-clock{display:flex;align-items:center;justify-content:space-between;gap:.8rem;border-radius:12px;padding:.7rem 1rem;
 background:linear-gradient(90deg,#fff7ed,#fff);border:1px solid #fed7aa;border-left:5px solid #b45309;margin:.2rem 0 .6rem}
.hk-clock.urgent{background:linear-gradient(90deg,#fef2f2,#fff);border-color:#fecaca;border-left-color:#b42318}
.hk-clock .l{font-weight:700;color:#0b2540}.hk-clock .n{color:#5a6f82;font-size:.85rem}
.hk-clock .v{font-size:2rem;font-weight:800;color:#b45309;font-variant-numeric:tabular-nums;line-height:1}
.hk-clock.urgent .v{color:#b42318}
.hk-sides{display:grid;grid-template-columns:1fr 1fr;gap:.6rem;margin:.3rem 0 .8rem}
@media (max-width:640px){.hk-sides{grid-template-columns:1fr}}
.hk-side{border:1px solid #dfe7ef;border-radius:10px;padding:.6rem .75rem;background:#fff;border-top:3px solid var(--hk-c)}
.hk-side .h{font-size:.75rem;letter-spacing:.08em;text-transform:uppercase;font-weight:700;color:var(--hk-c)}
.hk-side .p{font-weight:650;color:#0b2540;margin-top:.25rem}.hk-side .d{color:#5a6f82;font-size:.82rem}
.hk-side .chg{margin-top:.45rem;font-size:1.25rem;font-weight:800;font-variant-numeric:tabular-nums}
.hk-stars{color:#d97706;letter-spacing:.05em}
.hk-hero{display:flex;gap:.9rem;align-items:center;border-radius:14px;padding:.85rem 1rem;color:#fff;margin:.2rem 0 .8rem;
 background:linear-gradient(115deg,var(--m) 0%,var(--m) 62%,var(--r) 170%)}
.hk-crest{width:58px;height:58px;border-radius:50%;border:3px solid var(--r);display:flex;align-items:center;
 justify-content:center;font-weight:800;color:#fff;background:var(--m);flex:none;box-shadow:0 0 0 2px rgba(255,255,255,.7);
 letter-spacing:.03em}
.hk-hero .k{font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;opacity:.9;font-weight:700}
.hk-hero .t{font-size:1.3rem;font-weight:800;line-height:1.25}.hk-hero .l{opacity:.95;font-size:.92rem;margin-top:.15rem}
.hk-hero .hk-chips{margin:.4rem 0 0}.hk-hero .hk-chip{background:rgba(255,255,255,.14);color:#fff;border-color:rgba(255,255,255,.55)}
@media (max-width:640px){.hk-hero{padding:.7rem .75rem}.hk-crest{width:46px;height:46px;font-size:.85rem}.hk-hero .t{font-size:1.08rem}}
.hk-game{border:1px solid #dfe7ef;border-radius:14px;overflow:hidden;margin:.2rem 0 .8rem;background:#fff}
.hk-game .row{display:flex;align-items:center;gap:.6rem;padding:.5rem .8rem;border-left:6px solid var(--m)}
.hk-game .row.mine{background:#fffbe6}
.hk-game .crest{width:34px;height:34px;border-radius:50%;background:var(--m);border:2px solid var(--r);color:#fff;
 font-size:.68rem;font-weight:800;display:flex;align-items:center;justify-content:center;flex:none}
.hk-game .nm{font-weight:700;color:#0b2540;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.hk-game .sc{font-size:1.7rem;font-weight:800;color:#0b2540;font-variant-numeric:tabular-nums}
.hk-game .st{display:flex;justify-content:space-between;gap:.5rem;padding:.4rem .8rem;background:#f8fafc;color:#5a6f82;
 font-size:.84rem;font-weight:600;border-top:1px solid #eef2f6}
.hk-game .wp{display:flex;height:9px}.hk-game .wp i{display:block;height:100%}
.hk-facts{list-style:none;padding:0;margin:.2rem 0 .8rem}
.hk-facts li{position:relative;padding:.38rem .5rem .38rem 1.6rem;border-bottom:1px solid #eef2f6;color:#0b2540;font-size:.95rem}
.hk-facts li:before{content:"";position:absolute;left:.45rem;top:.82rem;width:8px;height:8px;border-radius:50%;background:var(--hk-c)}
.hk-facts li.est:before{background:#fff;border:2px solid var(--hk-c);width:6px;height:6px}
.hk-feed{border-left:3px solid #dfe7ef;margin:.2rem 0 .8rem .45rem;padding-left:.9rem}
.hk-feed .e{position:relative;padding:.3rem 0}
.hk-feed .e:before{content:"";position:absolute;left:-1.3rem;top:.62rem;width:10px;height:10px;border-radius:50%;
 background:var(--hk-c);border:2px solid #fff}
.hk-feed .w{font-size:.74rem;font-weight:700;color:#5a6f82;letter-spacing:.03em}.hk-feed .x{color:#0b2540}
.st-key-hk_nav [role="radiogroup"],.st-key-hk_mnav [role="radiogroup"]{gap:.35rem;flex-wrap:wrap}
.st-key-hk_nav [data-testid="stRadioOption"],.st-key-hk_mnav [data-testid="stRadioOption"]{border:1px solid #dfe7ef;
 border-radius:999px;padding:.22rem .8rem;background:#fff;margin:0}
.st-key-hk_nav [data-testid="stRadioOption"] > div > div > div:first-child,
.st-key-hk_mnav [data-testid="stRadioOption"] > div > div > div:first-child{display:none}
.st-key-hk_nav [data-testid="stRadioOption"] p,.st-key-hk_mnav [data-testid="stRadioOption"] p{color:#0b2540;
 font-size:.88rem}
.st-key-hk_nav [data-testid="stRadioOption"][data-selected="true"]{background:#fff7ed;border-color:#b45309}
.st-key-hk_nav [data-testid="stRadioOption"][data-selected="true"] p{color:#b45309;font-weight:700}
.st-key-hk_mnav [data-testid="stRadioOption"][data-selected="true"]{background:#f0fdfa;border-color:#0f766e}
.st-key-hk_mnav [data-testid="stRadioOption"][data-selected="true"] p{color:#0f766e;font-weight:700}
.st-key-hk_nav{border-bottom:1px solid #eef2f6;padding-bottom:.5rem;margin-bottom:.4rem}
@media (min-width:641px){.st-key-hk_mnav{display:none}}
[class*="st-key-hk_go_"] button{border-radius:999px;padding:.15rem .8rem;min-height:0;font-size:.85rem;
 border-color:#fed7aa;background:#fff7ed;color:#b45309}
.hk-series{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:.5rem;margin:.3rem 0 .8rem}
.hk-sc{border:1px solid #dfe7ef;border-radius:10px;overflow:hidden;background:#fff}
.hk-sc.mine{box-shadow:0 0 0 2px #f3d77a}
.hk-sc .tm{display:flex;align-items:center;gap:.45rem;padding:.32rem .55rem;border-left:5px solid var(--m)}
.hk-sc .tm.out{opacity:.55}
.hk-sc .crest{width:26px;height:26px;border-radius:50%;background:var(--m);border:2px solid var(--r);color:#fff;
 font-size:.58rem;font-weight:800;display:flex;align-items:center;justify-content:center;flex:none}
.hk-sc .nm{flex:1;font-weight:650;color:#0b2540;font-size:.9rem}.hk-sc .w{font-weight:800;font-size:1.1rem;color:#0b2540}
.hk-sc .ft{padding:.25rem .55rem;background:#f8fafc;color:#5a6f82;font-size:.76rem;border-top:1px solid #eef2f6}
</style>
"""


def _vars(family: str) -> str:
    c, t, b = FAMILIES.get(family, FAMILIES["league"])
    return f"--hk-c:{c};--hk-t:{t};--hk-b:{b}"


def styles(st: Any) -> None:
    """The shared styles. Call once per page, from the page's top-level render only: every call adds the whole
    stylesheet to the page again, and repeated copies slowed the draft room on phones."""
    st.markdown(CSS, unsafe_allow_html=True)


def page_head(st: Any, family: str, icon: str, kicker: str, title: str, sub: str = "") -> None:
    """Baseball's page head: the feature's icon tile, a kicker, the page title and one line on what it is for."""
    extra = f'<div class="hk-sub">{escape(sub)}</div>' if sub else ""
    st.markdown(f'<div class="hk-head" style="{_vars(family)}"><div class="hk-tile">{escape(icon)}</div><div>'
                f'<div class="hk-kicker">{escape(kicker)}</div><div class="hk-title" role="heading" aria-level="1">'
                f'{escape(title)}</div>{extra}</div></div>',
                unsafe_allow_html=True)


def quick_guide(st: Any, steps: Iterable[str]) -> None:
    """Baseball's Quick guide: a closed panel with the page's steps, for anyone new to it."""
    with st.expander("📘 Quick guide", expanded=False):
        st.markdown("\n".join(f"{i}. {step}" for i, step in enumerate(steps, 1)))


def answer_card(st: Any, kicker: str, line: str, note: str = "", tone: str = "info") -> None:
    """The page's answer first, as Baseball does: one line that says where you stand."""
    colour = TONES.get(tone, TONES["info"])
    extra = f'<div class="hk-note">{escape(note)}</div>' if note else ""
    st.markdown(f'<div class="hk-answer" style="--hk-c:{colour}"><div class="hk-kicker">{escape(kicker)}</div>'
                f'<div class="hk-line">{escape(line)}</div>{extra}</div>', unsafe_allow_html=True)


def tiles(st: Any, items: Iterable[tuple[str, str, str]], family: str = "league") -> None:
    """(label, value, note) tiles in a grid that wraps on a phone."""
    cells = "".join(f'<div class="hk-mt"><div class="l">{escape(a)}</div><div class="v">{escape(b)}</div>'
                    + (f'<div class="n">{escape(c)}</div>' if c else "") + "</div>" for a, b, c in items)
    st.markdown(f'<div class="hk-tiles" style="{_vars(family)}">{cells}</div>', unsafe_allow_html=True)


def chips(items: Iterable[tuple[str, str]]) -> str:
    """(text, tone) pills, as HTML to place with st.markdown(..., unsafe_allow_html=True)."""
    out = "".join(f'<span class="hk-chip" style="color:{TONES.get(t, TONES["info"])};border-color:'
                  f'{TONES.get(t, TONES["info"])}">{escape(x)}</span>' for x, t in items)
    return f'<div class="hk-chips">{out}</div>'


def show_chips(st: Any, items: Iterable[tuple[str, str]]) -> None:
    st.markdown(chips(items), unsafe_allow_html=True)


def ranked_list(st: Any, rows: Iterable[dict]) -> None:
    """Rows of {rank, title, detail, value, mine}; places 1 to 3 get medal badges, your row is highlighted."""
    out = []
    for r in rows:
        ink, bg = MEDALS.get(r["rank"], ("#0b2540", "#eef2f6"))
        out.append(f'<div class="hk-row{" me" if r.get("mine") else ""}"><div class="hk-rank" style="color:{ink};'
                   f'background:{bg}">{int(r["rank"])}</div><div style="min-width:0"><div class="t">'
                   f'{escape(str(r["title"]))}</div><div class="d">{escape(str(r.get("detail", "")))}</div></div>'
                   f'<div class="v">{escape(str(r.get("value", "")))}</div></div>')
    st.markdown(f'<div class="hk-list">{"".join(out)}</div>', unsafe_allow_html=True)


def positions(slots: Iterable[str]) -> str:
    """Position pills in each position's colour, as HTML."""
    return "".join(f'<span class="hk-pos" style="background:{POSITIONS.get(p, "#475569")}">{escape(p)}</span>'
                   for p in slots)


def info_cards(st: Any, cards: Iterable[tuple[str, str, str, str]]) -> None:
    """(family, icon, heading, body) cards in a grid that wraps on a phone."""
    cells = "".join(f'<div class="hk-card" style="{_vars(f)}"><div class="h">{escape(i)} {escape(h)}</div>'
                    f'<div class="b">{escape(b)}</div></div>' for f, i, h, b in cards)
    st.markdown(f'<div class="hk-cards">{cells}</div>', unsafe_allow_html=True)


def scoreboard(st: Any, left: str, left_score: str, right: str, right_score: str, middle: str = "vs",
               leader: str | None = None) -> None:
    """Two teams side by side with their scores; ``leader`` is "left" or "right"."""
    def side(name: str, score: str, cls: str, lead: bool) -> str:
        return (f'<div class="side {cls}"><div class="nm">{escape(name)}</div>'
                f'<div class="sc{" lead" if lead else ""}">{escape(score)}</div></div>')

    st.markdown(f'<div class="hk-board">{side(left, left_score, "", leader == "left")}<div class="vs">'
                f'{escape(middle)}</div>{side(right, right_score, "r", leader == "right")}</div>',
                unsafe_allow_html=True)


def versus(st: Any, rows: Iterable[tuple[str, str, str, float, float, str | None]]) -> None:
    """Category rows: (label, my value, their value, my share 0-1, their share 0-1, "a"/"b"/None for the leader).
    Bars grow from the middle, so a phone shows who is ahead at a glance."""
    out = []
    for label, mine, theirs, a, b, ahead in rows:
        ca = "#2e7d4f" if ahead == "a" else "#94a3b8"
        cb = "#b42318" if ahead == "b" else "#94a3b8"
        out.append(f'<div class="hk-vs"><div class="n{" w" if ahead == "a" else ""}">{escape(mine)}</div>'
                   f'<div class="bar" style="direction:rtl"><i style="width:{max(0.0, min(1.0, a)) * 100:.0f}%;'
                   f'background:{ca}"></i></div><div class="lab">{escape(label)}</div><div class="bar"><i style="width:'
                   f'{max(0.0, min(1.0, b)) * 100:.0f}%;background:{cb}"></i></div>'
                   f'<div class="n r{" w" if ahead == "b" else ""}">{escape(theirs)}</div></div>')
    st.markdown("".join(out), unsafe_allow_html=True)


def lineup_board(st: Any, seats: Iterable[tuple[str, dict | None, str]], bench: Iterable[tuple[dict, str]]) -> None:
    """Baseball's lineup board, for basketball: one circle per starting slot with the player's photo or initials,
    the slot's position pill, and a line under each (games this week). Empty slots are dashed amber."""
    from fantasy import player_cards

    def face(p: dict | None) -> str:
        if not p:
            return '<div class="hk-face empty"></div>'
        pic = f'<img src="{player_cards.badge_url(p.get("name"), p.get("team"), "")}" alt="">'
        real = player_cards.photo(p)
        if real:
            pic += (f'<img src="{attr(real["url"])}" alt="" loading="lazy" decoding="async" '
                    'referrerpolicy="no-referrer" onerror="this.remove()">')
        return f'<div class="hk-face">{pic}</div>'

    def seat(slot: str, p: dict | None, note: str) -> str:
        name = p["name"] if p else "Open"
        return (f'<div class="hk-slot">{face(p)}<div>{positions([slot])}</div><div class="nm">{escape(name)}</div>'
                f'<div class="gm">{escape(note)}</div></div>')

    top = "".join(seat(slot, p, note) for slot, p, note in seats)
    low = "".join(seat("BN", p, note) for p, note in bench)
    st.markdown(f'<div class="hk-lineup">{top}</div>' + (f'<div class="hk-bench"><div class="t">Bench</div>'
                f'<div class="hk-lineup">{low}</div></div>' if low else ""), unsafe_allow_html=True)


def section(st: Any, family: str, icon: str, title: str, sub: str = "") -> None:
    """A section head inside a page: the feature's icon tile, a title and one line on what it is for."""
    extra = f'<div class="s">{escape(sub)}</div>' if sub else ""
    st.markdown(f'<div class="hk-sec" style="{_vars(family)}"><div class="hk-tile">{escape(icon)}</div><div>'
                f'<div class="h" role="heading" aria-level="2">{escape(title)}</div>{extra}</div></div>',
                unsafe_allow_html=True)


def clock(st: Any, label: str, value: str, note: str = "", urgent: bool = False) -> None:
    """The draft clock: who is picking and the seconds left, amber, red when time is short."""
    extra = f'<div class="n">{escape(note)}</div>' if note else ""
    st.markdown(f'<div class="hk-clock{" urgent" if urgent else ""}"><div><div class="l">{escape(label)}</div>{extra}'
                f'</div><div class="v">{escape(value)}</div></div>', unsafe_allow_html=True)


def stars(count: int, out_of: int = 5) -> str:
    """Filled and empty stars as HTML, for how well a pick fits."""
    count = max(0, min(out_of, int(count)))
    return (f'<span class="hk-stars" aria-label="{count} of {out_of}">{"★" * count}'
            f'<span style="opacity:.3">{"★" * (out_of - count)}</span></span>')


def trade_sides(st: Any, sides: Iterable[tuple[str, str, list[str], str, str]]) -> None:
    """Baseball's two-sided trade card: (heading, family, players, change, tone) for each side."""
    cells = []
    for heading, family, names, change, tone in sides:
        who = "".join(f'<div class="p">{escape(n)}</div>' for n in names) or '<div class="d">Nobody</div>'
        cells.append(f'<div class="hk-side" style="{_vars(family)}"><div class="h">{escape(heading)}</div>{who}'
                     f'<div class="chg" style="color:{TONES.get(tone, TONES["info"])}">{escape(change)}</div></div>')
    st.markdown(f'<div class="hk-sides">{"".join(cells)}</div>', unsafe_allow_html=True)


def team_colors(tricode: str) -> tuple[str, str]:
    from fantasy.player_cards import _NEUTRAL, TEAM_COLORS

    return TEAM_COLORS.get(str(tricode).upper(), _NEUTRAL)


def _team_vars(tricode: str) -> str:
    main, ring = team_colors(tricode)
    return f"--m:{main};--r:{ring}"


def team_hero(st: Any, tricode: str, kicker: str, title: str, line: str = "",
              chip_items: Iterable[tuple[str, str]] = ()) -> None:
    """The favourite team's banner in its own colours: crest, a kicker, the one line that matters now, chips."""
    extra = f'<div class="l">{escape(line)}</div>' if line else ""
    items = "".join(f'<span class="hk-chip">{escape(x)}</span>' for x, _ in chip_items)
    tags = f'<div class="hk-chips">{items}</div>' if items else ""  # white on the team colour, not the tone colours
    st.markdown(f'<div class="hk-hero" style="{_team_vars(tricode)}"><div class="hk-crest">{escape(tricode)}</div>'
                f'<div style="min-width:0"><div class="k">{escape(kicker)}</div><div class="t">{escape(title)}</div>'
                f'{extra}{tags}</div></div>', unsafe_allow_html=True)


def game_card(st: Any, away: tuple[str, str, str], home: tuple[str, str, str], status: str, mine: str | None = None,
              home_chance: float | None = None, note: str = "") -> None:
    """A scoreboard: (tricode, name, score) for each side, your team's row highlighted, and the win chance as a bar
    in the two teams' colours (away on the left)."""
    def row(side: tuple[str, str, str]) -> str:
        tri, name, score = side
        return (f'<div class="row{" mine" if mine == tri else ""}" style="{_team_vars(tri)}"><div class="crest">'
                f'{escape(tri)}</div><div class="nm">{escape(name)}</div><div class="sc">{escape(score)}</div></div>')

    bar = ""
    if home_chance is not None:
        h = max(0.0, min(1.0, home_chance))
        label = attr(f"win chance: {away[1]} {1 - h:.0%}, {home[1]} {h:.0%}")
        bar = (f'<div class="wp" role="img" aria-label="{label}"><i style="width:{(1 - h) * 100:.1f}%;background:{team_colors(away[0])[0]}"></i>'
               f'<i style="width:{h * 100:.1f}%;background:{team_colors(home[0])[0]}"></i></div>')
    st.markdown(f'<div class="hk-game">{row(away)}{row(home)}{bar}<div class="st"><span>{escape(status)}</span>'
                f'<span>{escape(note)}</span></div></div>', unsafe_allow_html=True)


def facts(st: Any, lines: Iterable[tuple[str, bool]], family: str = "insights") -> None:
    """A page's statements as one list: (text, is_estimate). Estimates get a hollow marker."""
    items = "".join(f'<li class="{"est" if est else ""}">{escape(t)}</li>' for t, est in lines)
    if items:
        st.markdown(f'<ul class="hk-facts" style="{_vars(family)}">{items}</ul>', unsafe_allow_html=True)


def timeline(st: Any, items: Iterable[tuple[str, str]], family: str = "insights") -> None:
    """A game feed, newest first: (when, what happened)."""
    rows = "".join(f'<div class="e"><div class="w">{escape(w)}</div><div class="x">{escape(x)}</div></div>'
                   for w, x in items)
    if rows:
        st.markdown(f'<div class="hk-feed" style="{_vars(family)}">{rows}</div>', unsafe_allow_html=True)


def section_nav(st: Any, key: str, options: list[str], label: str = "Section") -> str:
    """Baseball's section buttons: one row of pills, on every screen size, that shows one section at a time."""
    with st.container(key="hk_nav"):
        if st.session_state.get(key) not in options:
            st.session_state[key] = options[0]
        return st.radio(label, options, horizontal=True, key=key, label_visibility="collapsed")


def phone_nav(st: Any, key: str, options: list[str], current: str, on_pick: Any) -> None:
    """Section buttons shown only on phones, where the sidebar is folded away. ``on_pick(choice)`` moves there."""
    def picked() -> None:
        on_pick(st.session_state[key])

    with st.container(key="hk_mnav"):
        want = current if current in options else options[0]
        if st.session_state.get(key) != want:  # only when it changes: setting it on every refresh redraws it
            st.session_state[key] = want
        st.radio("Go to", options, horizontal=True, key=key, on_change=picked, label_visibility="collapsed")


def shortcuts(st: Any, items: Iterable[tuple[str, Any]], prefix: str) -> None:
    """Baseball's "other tools" chips: small buttons that jump to a related page. (label, on_click)."""
    items = list(items)
    if not items:
        return
    cols = st.columns(len(items))
    for i, (text, action) in enumerate(items):
        with cols[i]:
            st.button(text, key=f"hk_go_{prefix}_{i}", on_click=action)


def series_cards(st: Any, cards: Iterable[dict]) -> None:
    """Playoff series as small cards: {teams: (a, b), names: (..), wins: (wa, wb), winner, note, mine}."""
    out = []
    for c in cards:
        rows = ""
        for tri, name, w in zip(c["teams"], c["names"], c["wins"]):
            gone = c.get("winner") and c["winner"] != tri
            rows += (f'<div class="tm{" out" if gone else ""}" style="{_team_vars(tri)}"><div class="crest">'
                     f'{escape(tri)}</div><div class="nm">{escape(name)}</div><div class="w">{int(w)}</div></div>')
        out.append(f'<div class="hk-sc{" mine" if c.get("mine") else ""}">{rows}<div class="ft">{escape(c["note"])}'
                   '</div></div>')
    if out:
        st.markdown(f'<div class="hk-series">{"".join(out)}</div>', unsafe_allow_html=True)
