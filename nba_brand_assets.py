"""Basketball Companion approved logo: presentation only, local assets, no network requests.

Every helper falls back to the previous emoji/text presentation when an asset is missing.
"""
from __future__ import annotations

import base64
import html
from pathlib import Path

BRAND_DIR = Path(__file__).resolve().parent / "static" / "branding"
APP_LOGO_ALT = "Basketball Companion logo"
FALLBACK_ICON = "🏀"

_cache: dict[tuple[str, int, int], str] = {}


def nba_logo_path(size: int = 256) -> Path:
    return BRAND_DIR / f"nba_emblem_{96 if size <= 96 else 256}.png"


def nba_page_icon() -> str:
    """Browser-tab icon: the emblem path, or the previous emoji."""
    path = nba_logo_path(96)
    return str(path) if path.is_file() else FALLBACK_ICON


def nba_logo_data_uri(size: int = 256) -> str:
    path = nba_logo_path(size)
    try:
        stat = path.stat()
        key = (str(path), stat.st_mtime_ns, stat.st_size)
        if key not in _cache:
            _cache[key] = "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
        return _cache[key]
    except OSError:
        return ""


def render_nba_sidebar_logo(st) -> None:
    """Sidebar / collapsed-header logo, the same way the other suite apps place theirs."""
    big, small = nba_logo_path(256), nba_logo_path(96)
    if hasattr(st, "logo") and big.is_file() and small.is_file():
        st.logo(str(big), size="large", icon_image=str(small))


def nba_hero_logo_html(css_class: str = "pp-nba-hero-logo") -> str:
    uri = nba_logo_data_uri(256)
    if not uri:
        return ""
    return f'<img class="{html.escape(css_class, quote=True)}" src="{uri}" alt="{APP_LOGO_ALT}">'
