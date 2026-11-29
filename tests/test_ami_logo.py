"""The approved AMI emblem marks this app's assistant; text heading when the asset is missing."""
from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

import suite_ami_brand as brand

ROOT = Path(__file__).resolve().parents[1]


class AmiLogoTests(unittest.TestCase):
    def test_asset_is_a_small_square_png(self) -> None:
        from PIL import Image

        raw = brand.AMI_LOGO_PATH.read_bytes()
        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
        with Image.open(brand.AMI_LOGO_PATH) as im:
            self.assertEqual(im.size, (96, 96))
        self.assertLess(len(raw), 40_000)

    def test_heading_has_logo_alt_and_escaped_title(self) -> None:
        out = brand.ami_heading_html("Ask <AMI>")
        self.assertIn('alt="AMI logo"', out)
        self.assertIn("Ask &lt;AMI&gt;", out)
        self.assertIn('role="heading"', out)

    def test_missing_asset_falls_back_to_text_heading(self) -> None:
        target = mock.Mock()
        with mock.patch.object(brand, "AMI_LOGO_PATH", ROOT / "static" / "branding" / "missing.png"):
            self.assertEqual(brand.ami_logo_data_uri(), "")
            brand.render_ami_heading(target, "Ask AMI")
        target.markdown.assert_called_once_with("### Ask AMI")


class BasketballWiringTests(unittest.TestCase):
    def test_insight_sidebar_uses_ami_heading(self) -> None:
        src = (ROOT / "suite_analytical_question.py").read_text(encoding="utf-8")
        self.assertIn('render_ami_heading(st.sidebar, "Get Basketball Insight")', src)

    def test_app_logo_assets_and_fallbacks(self) -> None:
        import nba_brand_assets as nba

        self.assertTrue(nba.nba_page_icon().endswith("nba_emblem_96.png"))
        self.assertIn('alt="Basketball Companion logo"', nba.nba_hero_logo_html())
        with mock.patch.object(nba, "BRAND_DIR", ROOT / "missing"):
            self.assertEqual(nba.nba_page_icon(), "🏀")
            self.assertEqual(nba.nba_hero_logo_html(), "")
            st = mock.Mock()
            nba.render_nba_sidebar_logo(st)
            st.logo.assert_not_called()

    def test_suite_header_keeps_title_and_shows_logo(self) -> None:
        import portfolio_polish as pp

        st = mock.Mock()
        pp.render_nba_suite_header(st, workspace_label="Daniel")
        out = st.markdown.call_args[0][0]
        self.assertIn('alt="Basketball Companion logo"', out)
        self.assertIn("Daniel Cohen NBA Playoff Companion AI", out)
        self.assertIn("Active profile: Daniel", out)
