"""Build data/player_photo_index.json from Wikimedia Commons: python scripts/build_photo_index.py

For every player id in the current season, looks up the Wikidata entry with that NBA.com id (property P3647), its
image (P18), and the image's licence and author from Commons, so each photo can carry its credit line. Only images
under a licence that allows reuse with credit (CC BY, CC BY-SA, CC0, public domain) are kept.

Run only after the owner decides to show real players' photos; then set [basketball] player_photos = "wikimedia".
About 10 requests to Wikidata and Commons, no key, no cost.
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
ALLOWED = re.compile(r"^(CC BY(-SA)? [0-9.]+|CC0|Public domain|PD)", re.I)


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
            licence = (ext.get("LicenseShortName") or {}).get("value", "")
            artist = re.sub(r"<[^>]+>", "", (ext.get("Artist") or {}).get("value", "")).strip()[:80]
            meta[page.get("title", "").removeprefix("File:")] = (info.get("thumburl"), licence, artist)
    for pid, f in found.items():
        url, licence, artist = meta.get(f, (None, "", ""))
        if url and ALLOWED.match(licence):
            index[pid] = {"url": url, "credit": f"{artist or 'Unknown author'}, {licence}, via Wikimedia Commons"}
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(index, indent=1), encoding="utf-8")
    print(f"{len(ids)} players, {len(found)} with a Wikidata image, {len(index)} usable with credit -> {INDEX}")


if __name__ == "__main__":
    main()
