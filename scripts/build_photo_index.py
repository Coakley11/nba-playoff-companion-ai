"""Build fantasy/player_photo_index.json from Wikimedia Commons: python scripts/build_photo_index.py

For every player id in the current season, looks up the Wikidata entry with that NBA.com id (property P3647), its
image (P18), and the image's licence, author and file page from Commons, so each photo carries a full credit.

Kept only when the image's own licence allows commercial reuse and its conditions can be met: CC BY or CC BY-SA
(any version or port; credit the author, name and link the licence, link the source, note the crop), CC0 or public
domain. Left out: non-commercial or no-derivatives licences, GFDL-only images (the full licence text would have to
travel with the image), fair-use files, and any CC BY / BY-SA image without a named author, whose credit could not be
given. Commons' own restriction flags (for example "personality" rights) are kept with each entry for review before
any public commercial release (owner decision, 2026-12-22).

Turn photos on with [basketball] player_photos = "wikimedia". About 15 requests to Wikidata and Commons, no key,
no cost; nothing is fetched while pages draw.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from fantasy.player_cards import INDEX  # noqa: E402

AGENT = {"User-Agent": "BasketballCompanion/0.1 (photo index; contact via repository)"}
ATTRIBUTION = re.compile(r"^CC BY(-SA)? [0-9.]+", re.I)  # commercial use allowed with credit
FREE = re.compile(r"^(CC0|Public domain|PD\b)", re.I)  # no conditions


def _get(url: str) -> dict:
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=90) as r:
        return json.load(r)


def player_ids() -> list[str]:
    from hoops_core.provider import default_provider
    from hoops_core.season import eastern_today, season_for

    totals = default_provider().player_totals(season_for(eastern_today())).data or []
    if not totals:  # no player statistics on this data plan: fall back to the recording
        rows = json.loads((ROOT / "tests/fixtures/players_2026-27.json").read_text())["resultSets"][0]
        return [str(r[rows["headers"].index("PLAYER_ID")]) for r in rows["rowSet"]]
    return [str(p["player_id"]) for p in totals]


def main() -> None:
    ids, found = player_ids(), {}
    for i in range(0, len(ids), 200):
        q = ("SELECT ?nbaId ?img WHERE { VALUES ?nbaId { %s } ?p wdt:P3647 ?nbaId . ?p wdt:P18 ?img }"
             % " ".join(f'"{x}"' for x in ids[i:i + 200]))
        for b in _get("https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": q, "format": "json"}))["results"]["bindings"]:
            found.setdefault(b["nbaId"]["value"], urllib.parse.unquote(b["img"]["value"].rsplit("/", 1)[-1]))
    files, index = list(set(found.values())), {}
    meta = {}
    for i in range(0, len(files), 50):
        titles = "|".join("File:" + f for f in files[i:i + 50])
        pages = _get("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "query", "titles": titles, "prop": "imageinfo", "iiprop": "url|extmetadata",
             "iiurlwidth": 160, "format": "json"}))["query"]["pages"]
        for page in pages.values():
            info = (page.get("imageinfo") or [{}])[0]
            ext = info.get("extmetadata") or {}

            def field(name: str) -> str:
                return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str((ext.get(name) or {}).get("value", "")))).strip()

            meta[page.get("title", "").removeprefix("File:")] = {
                "url": info.get("thumburl"), "licence": field("LicenseShortName"), "licence_url": field("LicenseUrl"),
                "author": field("Artist")[:80], "source": info.get("descriptionurl"),
                "restrictions": field("Restrictions"), "nonfree": field("NonFree").lower() == "true"}
    skipped = {"licence": 0, "author": 0}
    for pid, f in found.items():
        m = meta.get(f)
        if not m or not m["url"] or m["nonfree"]:
            skipped["licence"] += 1
            continue
        if FREE.match(m["licence"]):
            author = m["author"] or "Unknown author"
        elif ATTRIBUTION.match(m["licence"]) and m["author"] and m["author"].lower() not in ("unknown", "unknown author"):
            author = m["author"]
        else:
            skipped["author" if ATTRIBUTION.match(m["licence"]) else "licence"] += 1
            continue
        index[pid] = {"url": m["url"].split("?", 1)[0],  # without Commons' tracking parameters "author": author, "licence": m["licence"], "licence_url": m["licence_url"],
                      "source": m["source"], "restrictions": m["restrictions"],
                      "credit": f"{author}, {m['licence']}, via Wikimedia Commons"}
    INDEX.write_text(json.dumps(index, indent=1, sort_keys=True), encoding="utf-8")
    flagged = sum(bool(v["restrictions"]) for v in index.values())
    print(f"{len(ids)} players, {len(found)} with a Wikidata image, {len(index)} usable with full credit "
          f"(left out: {skipped['licence']} licence, {skipped['author']} no named author; {flagged} carry a Commons "
          f"restriction flag) -> {INDEX}")


if __name__ == "__main__":
    main()
