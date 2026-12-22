"""Player cards and pictures, adapted from Baseball Explorer's player_photos.py.

Every card starts from an initials badge drawn here (an inline SVG in the team's colours: no network, no third-party
image). A real photo, when a licensed source is switched on, is layered over it by the browser; if the photo is slow
or missing the badge stays, so pictures can never hold up a draft. Nothing here fetches anything while a page draws.

``[basketball] player_photos``: "initials" (default) or "wikimedia" (Wikimedia Commons photos from a prepared index,
each with its own credit line; needs the owner's decision on showing real players' likenesses). Practice players are
invented and always get badges.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import urllib.parse
from pathlib import Path

from hoops_core.config import setting

# Main and second colour of each team (public team colours, approximate).
TEAM_COLORS = {
    "ATL": ("#C8102E", "#FDB927"), "BOS": ("#007A33", "#BA9653"), "BKN": ("#000000", "#A1A1A4"),
    "CHA": ("#1D1160", "#00788C"), "CHI": ("#CE1141", "#000000"), "CLE": ("#860038", "#FDBB30"),
    "DAL": ("#00538C", "#B8C4CA"), "DEN": ("#0E2240", "#FEC524"), "DET": ("#C8102E", "#1D42BA"),
    "GSW": ("#1D428A", "#FFC72C"), "HOU": ("#CE1141", "#C4CED4"), "IND": ("#002D62", "#FDBB30"),
    "LAC": ("#C8102E", "#1D428A"), "LAL": ("#552583", "#FDB927"), "MEM": ("#5D76A9", "#12173F"),
    "MIA": ("#98002E", "#F9A01B"), "MIL": ("#00471B", "#EEE1C6"), "MIN": ("#0C2340", "#78BE20"),
    "NOP": ("#0C2340", "#C8102E"), "NYK": ("#006BB6", "#F58426"), "OKC": ("#007AC1", "#EF3B24"),
    "ORL": ("#0077C0", "#C4CED4"), "PHI": ("#006BB6", "#ED174C"), "PHX": ("#1D1160", "#E56020"),
    "POR": ("#E03A3E", "#000000"), "SAC": ("#5A2D81", "#63727A"), "SAS": ("#000000", "#C4CED4"),
    "TOR": ("#CE1141", "#000000"), "UTA": ("#002B5C", "#F9A01B"), "WAS": ("#002B5C", "#E31837"),
}
_NEUTRAL = ("#3f4a5a", "#c4ced4")
INDEX = Path(__file__).resolve().parent / "player_photo_index.json"  # built by scripts/build_photo_index.py; ships with the app
_index: dict | None = None


def initials(name: str | None) -> str:
    parts = [p for p in re.split(r"[\s.]+", str(name or "").strip()) if p and p.lower() not in ("jr", "sr", "ii", "iii", "iv")]
    if not parts:
        return "?"
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


def badge_url(name: str | None, team: str | None = None, position: str | None = None) -> str:
    """An inline SVG: initials on the team's main colour with a ring in its second colour, position underneath.

    Players without a known team get a steady colour picked from the name, so they still look the same each time."""
    main, ring = TEAM_COLORS.get(str(team or "").upper(), _NEUTRAL)
    if str(team or "").upper() not in TEAM_COLORS:
        shade = int(hashlib.sha256(str(name or "").encode("utf-8")).hexdigest(), 16) % 6
        main = ("#1e3a5f", "#24557a", "#2f5d50", "#5b4b8a", "#7a4b2a", "#6b2f3f")[shade]
    text = html.escape(initials(name))
    pos = html.escape(str(position or "").strip().upper()[:5])
    y = "46" if pos else "50"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
           f'<circle cx="50" cy="50" r="47" fill="{main}" stroke="{ring}" stroke-width="6"/>'
           f'<text x="50" y="{y}" dy=".35em" text-anchor="middle" font-family="Helvetica,Arial,sans-serif" '
           f'font-size="34" font-weight="700" fill="#ffffff">{text}</text>'
           + (f'<text x="50" y="75" text-anchor="middle" font-family="Helvetica,Arial,sans-serif" font-size="14" '
              f'font-weight="600" fill="#ffffff" opacity=".85">{pos}</text>' if pos else "")
           + "</svg>")
    return "data:image/svg+xml;utf8," + urllib.parse.quote(svg, safe="")


def _photo_index() -> dict:
    global _index
    if _index is None:
        try:
            _index = json.loads(INDEX.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _index = {}
    return _index


def photo(player: dict) -> dict | None:
    """{"url", "credit"} for a real photo, or None. Only from a prepared index, never fetched while drawing."""
    if setting("player_photos", "initials").lower() != "wikimedia" or str(player.get("id", "")).startswith("practice-"):
        return None
    found = _photo_index().get(str(player.get("id", "")))
    if not found or not found.get("url") or not found.get("credit") or not _safe(found["url"], _IMAGE_HOSTS):
        return None
    if found.get("restrictions"):  # e.g. Commons' "personality rights" warning: initials until the owner's review
        return None
    return found


_IMAGE_HOSTS = ("upload.wikimedia.org", "thumb.wikimedia.org")
_LINK_HOSTS = ("commons.wikimedia.org", "creativecommons.org", "en.wikipedia.org")


def _safe(url: str, hosts: tuple[str, ...]) -> bool:
    from urllib.parse import urlparse

    u = urlparse(str(url or ""))
    return u.scheme == "https" and u.hostname in hosts


def _chip(label: str, value: str) -> str:
    return f'<span class="hc-chip"><b>{html.escape(value)}</b> {html.escape(label)}</span>'


STYLE = """<style>
.hc-card{display:flex;gap:.7rem;align-items:center;padding:.55rem .7rem;border:1px solid rgba(128,128,128,.25);
 border-radius:.7rem;margin:.3rem 0;max-width:100%;overflow:hidden}
.hc-pic{position:relative;width:56px;height:56px;flex:0 0 56px}
.hc-pic img{position:absolute;inset:0;width:56px;height:56px;border-radius:50%;object-fit:cover}
.hc-name{font-weight:700;line-height:1.2}.hc-sub{opacity:.75;font-size:.85rem}
.hc-chips{display:flex;flex-wrap:wrap;gap:.25rem .4rem;margin-top:.2rem;font-size:.8rem}
.hc-chip{background:rgba(128,128,128,.12);border-radius:.4rem;padding:.05rem .35rem;white-space:nowrap}
.hc-tag{font-size:.7rem;font-weight:700;letter-spacing:.04em;background:#f3d36b;color:#3a2a00;border-radius:.3rem;padding:0 .3rem;margin-left:.35rem}
.hc-credit{font-size:.7rem;opacity:.6}
</style>"""

_LINE = (("PTS", "pts"), ("REB", "reb"), ("AST", "ast"), ("STL", "stl"), ("BLK", "blk"), ("FG3M", "3pm"))


def _link(text: str, url: str | None) -> str:
    if url and _safe(url, _LINK_HOSTS):
        return f'<a href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">{html.escape(text)}</a>'
    return html.escape(text)


def _credit(real: dict) -> str:
    """Author, licence and source, as CC BY and BY-SA require: 'Photo: Author, CC BY-SA 4.0, via Wikimedia Commons'.
    Older index entries that only have a credit line show it as it is."""
    if real.get("author") and real.get("licence"):
        text = (f'{_link(real["author"], real.get("source"))}, {_link(real["licence"], real.get("licence_url"))}, '
                "via Wikimedia Commons, cropped")
    else:
        text = html.escape(real["credit"])
    return f'<div class="hc-credit">Photo: {text}</div>'


def card_html(player: dict, note: str = "") -> str:
    """One player card. Every value is escaped: names come from data feeds."""
    pos = "/".join(player.get("positions") or []) or ""
    badge = badge_url(player.get("name"), player.get("team"), (player.get("positions") or [""])[0])
    real = photo(player)
    pic = f'<img src="{badge}" alt="">'
    if real:  # the photo sits over the badge; on any error it removes itself and the badge shows
        pic += (f'<img src="{html.escape(real["url"])}" alt="" width="56" height="56" loading="lazy" '
                'decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">')
    stats = player.get("stats") or {}
    chips = "".join(_chip(label, f"{stats[k]:.1f}") for k, label in _LINE if k in stats)
    if "FGA" in stats and stats.get("FGA"):
        chips += _chip("fg", f"{stats['FGM'] / stats['FGA']:.0%}")
    tag = '<span class="hc-tag">PRACTICE</span>' if str(player.get("id", "")).startswith("practice-") else ""
    credit = _credit(real) if real else ""
    sub = " · ".join(html.escape(str(x)) for x in (player.get("team", ""), pos, note) if x)
    return (f'<div class="hc-card"><div class="hc-pic">{pic}</div><div>'
            f'<div class="hc-name">{html.escape(str(player.get("name", "")))}{tag}</div>'
            f'<div class="hc-sub">{sub}</div><div class="hc-chips">{chips}</div>{credit}</div></div>')
