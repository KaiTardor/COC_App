import unittest
from io import BytesIO
from unittest.mock import patch

from PIL import Image

from app.visual_assets import SHIELD_DATA, _read_clan_badge, table_badges


URL = "https://api-assets.clashofclans.com/badges/200/A-realistic-path.png"


class ClanBadgeTests(unittest.TestCase):
    def setUp(self):
        _read_clan_badge.cache_clear()
        self.addCleanup(_read_clan_badge.cache_clear)

    def test_badge_uses_source_png_and_caches_duplicates(self):
        buffer = BytesIO()
        Image.new("RGB", (4, 4), "orange").save(buffer, "PNG")
        png = buffer.getvalue()
        with patch("app.visual_assets.build_opener") as build:
            build.return_value.open.return_value = BytesIO(png)
            self.assertTrue(table_badges([URL, URL])[URL].startswith("data:image/png;base64,"))
            self.assertTrue(table_badges([URL])[URL].startswith("data:image/png;base64,"))
            build.return_value.open.assert_called_once_with(URL, timeout=1.5)

    def test_badge_falls_back_on_failure_and_ignores_unknown_urls(self):
        unknown = "https://example.org/badge.png"
        with patch("app.visual_assets.build_opener") as build:
            build.return_value.open.side_effect = OSError("CDN unavailable")
            self.assertEqual(table_badges([URL, unknown]), {URL: SHIELD_DATA, unknown: SHIELD_DATA})
            build.return_value.open.assert_called_once_with(URL, timeout=1.5)
