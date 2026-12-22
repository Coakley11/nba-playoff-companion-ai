"""Shared screen pieces (adapted from Baseball's design system) never turn names into markup."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from fantasy import look  # noqa: E402


class Page:
    def __init__(self):
        self.html = []

    def markdown(self, text, unsafe_allow_html=False):
        assert unsafe_allow_html
        self.html.append(text)


def test_every_piece_escapes_what_it_is_given():
    page, evil = Page(), '<img src=x onerror="alert(1)">'
    look.page_head(page, "draft", "🏀", evil, evil)
    look.answer_card(page, evil, evil, evil, "good")
    look.tiles(page, [(evil, evil, evil)])
    look.ranked_list(page, [{"rank": 1, "title": evil, "detail": evil, "value": evil, "mine": True}])
    look.section(page, "players", "📊", evil, evil)
    look.clock(page, evil, evil, evil, urgent=True)
    look.trade_sides(page, [(evil, "draft", [evil], evil, "good"), (evil, "players", [], evil, "bad")])
    look.scoreboard(page, evil, evil, evil, evil, evil, "left")
    page.html += [look.chips([(evil, "warn")]), look.positions([evil])]
    for block in page.html:
        assert "<img" not in block and "&lt;img" in block


def test_the_ranked_list_gives_medals_to_the_top_three_and_marks_your_row():
    page = Page()
    look.ranked_list(page, [{"rank": n, "title": f"Team {n}", "mine": n == 4} for n in range(1, 6)])
    html = page.html[0]
    assert html.count('class="hk-row me"') == 1 and "#b8860b" in html and "#9a5b2f" in html
    assert html.index("Team 4") > html.index('class="hk-row me"')


def test_a_coach_card_escapes_its_reasons_and_rates_the_fit():
    from fantasy import player_cards
    from fantasy.ui import fit_stars

    evil = '<img src=x onerror="alert(1)">'
    card = player_cards.card_html({"id": "practice-X", "name": evil, "team": "NYK", "positions": ["PG", evil]},
                                  rank=3, reasons=[evil, "fills your open PG spot"], fit=4, top=True)
    assert "<img src=x" not in card and card.count("&lt;img") == 3 and "<li>fills your open PG spot</li>" in card
    assert 'aria-label="4 of 5"' in card and "hc-top" in card and '<span class="hc-rank">3</span>' in card
    advice = [{"score": 10.0}, {"score": 9.0}, {"score": 2.0}]
    assert [fit_stars(a["score"], advice) for a in advice] == [5, 5, 1]
