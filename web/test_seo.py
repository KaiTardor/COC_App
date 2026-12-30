import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

from .seo import EXTRA_ASSETS, NOINDEX, ORIGIN, PAGES, write_site

CONFIG = Path(__file__).parent / "cloudflare"
HTML = (Path(__file__).parent / "frontend" / "index.html").read_text()


class SEOTest(unittest.TestCase):
    def stage(self, environment):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        site = Path(temp.name)
        html = HTML.replace('<html lang="en">', f'<html lang="en" data-environment="{environment}">')
        write_site(site, html, environment, CONFIG)
        return site

    def test_only_pro_is_indexable(self):
        for env in ("dev", "local-pro", "unknown"):
            site = self.stage(env)
            self.assertIn(NOINDEX, (site / "index.html").read_text())
            self.assertIn("X-Robots-Tag: noindex", (site / "_headers").read_text())
            self.assertIn("Disallow: /", (site / "robots.txt").read_text())
            self.assertFalse(any((site / name).exists() for name in EXTRA_ASSETS))

    def test_pro_sitemap_matches_public_entries(self):
        site = self.stage("pro")
        namespace = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        urls = ET.parse(site / "sitemap.xml").findall("s:url/s:loc", namespace)
        self.assertEqual([url.text for url in urls], [ORIGIN + route for route in PAGES])
        self.assertIn(f"Sitemap: {ORIGIN}/sitemap.xml", (site / "robots.txt").read_text())
        self.assertNotIn("Disallow: /", (site / "robots.txt").read_text())
        for route in PAGES:
            html = (site / ("index.html" if route == "/" else route[1:] + ".html")).read_text()
            self.assertIn(f'rel="canonical" href="{ORIGIN}{route}"', html)
            self.assertIn('name="description"', html)
            self.assertIn("<h1>", html)
            self.assertNotIn("noindex", html)
            self.assertIn('data-environment="pro"', html)
        self.assertIn(NOINDEX, (site / "seo-fallback.html").read_text())
        headers = (site / "_headers").read_text()
        self.assertNotIn("X-Robots-Tag", headers.split("\n\n")[0])
        self.assertIn("/blobs/*\n  X-Robots-Tag: noindex", headers)
        redirects = (site / "_redirects").read_text()
        self.assertIn("/clan/:tag /seo-fallback 200", redirects)
        self.assertIn("/player/:tag /seo-fallback 200", redirects)
        self.assertIn("/cwl/grupo/:group /seo-fallback 200", redirects)
        self.assertNotIn("/rankings ", redirects)
        self.assertEqual({p.name for p in site.iterdir()}, EXTRA_ASSETS | {"index.html", "robots.txt", "_headers", "_redirects"})

    def test_google_verification_only_pro_home(self):
        tag = 'name="google-site-verification"'
        pro = self.stage("pro")
        self.assertIn(
            'content="O-M4uH8qvSTeiS7ikr209aFLuZufOJTX3zw08jlzcgc"',
            (pro / "index.html").read_text()
        )
        for path in pro.glob("*.html"):
            if path.name != "index.html":
                self.assertNotIn(tag, path.read_text())
        for env in ("dev", "local-pro"):
            self.assertNotIn(
                tag, (self.stage(env) / "index.html").read_text()
            )

    def test_deterministic_generation(self):
        first, second = self.stage("pro"), self.stage("pro")
        self.assertEqual({p.name: p.read_bytes() for p in first.iterdir()},
                         {p.name: p.read_bytes() for p in second.iterdir()})
