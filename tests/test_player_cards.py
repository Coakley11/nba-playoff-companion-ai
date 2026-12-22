"""Player cards: badges always, real photos only from a prepared index, never a network call while drawing."""

import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from fantasy import player_cards as pc  # noqa: E402


def test_badges_use_team_colours_and_need_no_network():
    knicks = urllib.parse.unquote(pc.badge_url("Jalen Brunson", "NYK", "PG"))
    assert knicks.startswith("data:image/svg+xml") and "#006BB6" in knicks and "#F58426" in knicks and ">JB<" in knicks
    assert pc.initials("Jaren Jackson Jr.") == "JJ" and pc.initials("") == "?"
    unknown = pc.badge_url("Someone", "XYZ")
    assert unknown == pc.badge_url("Someone", "XYZ")  # the same player always looks the same


def test_names_are_escaped_and_practice_players_are_tagged():
    card = pc.card_html({"id": "practice-NYK-0", "name": "<b>Tavi</b>", "team": "NYK", "positions": ["PG"],
                         "stats": {"PTS": 20.0, "FGM": 8, "FGA": 16}}, note="fills <your> PG spot")
    assert "<b>Tavi</b>" not in card and "&lt;b&gt;Tavi&lt;/b&gt;" in card and "&lt;your&gt;" in card
    assert "PRACTICE" in card and "50%" in card and "20.0" in card


def test_photos_are_off_by_default_and_never_for_practice(monkeypatch, tmp_path):
    monkeypatch.delenv("HOOPS_PLAYER_PHOTOS", raising=False)
    real = {"id": "203507", "name": "Giannis Antetokounmpo", "team": "MIL", "positions": ["PF"]}
    assert pc.photo(real) is None and "Photo:" not in pc.card_html(real)
    monkeypatch.setenv("HOOPS_PLAYER_PHOTOS", "wikimedia")
    monkeypatch.setattr(pc, "_index", {"203507": {"url": "https://upload.wikimedia.org/x.jpg", "credit": "A. Author, CC BY 2.0, via Wikimedia Commons"},
                                       "1": {"url": "https://x"}})
    card = pc.card_html(real)
    assert 'onerror="this.remove()"' in card and "Photo: A. Author, CC BY 2.0" in card and card.index("data:image") < card.index("upload.wikimedia")
    assert pc.photo({"id": "1"}) is None  # no credit line: not shown
    assert pc.photo({"id": "practice-MIL-0"}) is None


def test_full_credit_links_author_licence_and_source_and_only_trusted_hosts(monkeypatch):
    monkeypatch.setenv("HOOPS_PLAYER_PHOTOS", "wikimedia")
    entry = {"url": "https://thumb.wikimedia.org/a/b/250px-x.jpg", "author": "Jo <Snapper>", "licence": "CC BY-SA 2.0",
             "licence_url": "https://creativecommons.org/licenses/by-sa/2.0", "credit": "Jo, CC BY-SA 2.0",
             "source": "https://commons.wikimedia.org/wiki/File:X.jpg", "restrictions": ""}
    monkeypatch.setattr(pc, "_index", {"1": entry, "2": {**entry, "restrictions": "personality"},
                                       "3": {**entry, "url": "https://evil.example/x.jpg"},
                                       "4": {**entry, "source": "javascript:alert(1)"}})
    card = pc.card_html({"id": "1", "name": "A", "team": "NYK", "positions": ["PG"]})
    assert 'href="https://commons.wikimedia.org/wiki/File:X.jpg"' in card and "Jo &lt;Snapper&gt;" in card
    assert 'href="https://creativecommons.org/licenses/by-sa/2.0"' in card and "cropped" in card
    assert 'width="56"' in card and 'loading="lazy"' in card
    assert pc.photo({"id": "2"}) is None  # Commons' personality-rights flag: initials until reviewed
    assert pc.photo({"id": "3"}) is None  # an image host we do not trust
    assert "javascript:" not in pc.card_html({"id": "4", "name": "B", "team": "NYK"})


def test_the_shipped_index_is_credited_and_never_names_a_practice_player():
    import json

    index = json.loads(pc.INDEX.read_text(encoding="utf-8"))
    assert len(index) > 300
    for pid, v in index.items():
        assert not pid.startswith("practice-") and v["author"] and v["licence"] and v["source"].startswith("https://")
        assert v["url"].startswith(("https://upload.wikimedia.org/", "https://thumb.wikimedia.org/")) and "?" not in v["url"]
        assert v["licence"].startswith(("CC BY", "CC0", "Public domain")) and "NC" not in v["licence"]
