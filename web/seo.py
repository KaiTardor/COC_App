"""Deterministic SEO assets for the public Cloudflare release.

Only the canonical landing pages are indexed initially; dynamic profiles,
groups and aliases continue to use the SPA, without adding one asset per entity.
"""
import re
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET

ORIGIN = "https://app.clanreport.workers.dev"
PAGES = {
    "/": ("Clash of Clans Stats & War History", "Explora estadísticas de Clash of Clans, guerras de clanes, jugadores, ligas CWL y rankings históricos."),
    "/clanes": ("Clash of Clans Clan Stats", "Busca clanes de Clash of Clans por nombre o etiqueta y consulta su historial de guerras y rendimiento."),
    "/jugadores": ("Clash of Clans Player Stats", "Busca jugadores de Clash of Clans y consulta sus estadísticas históricas de ataques, defensas y guerras."),
    "/cwl": ("Clan War League (CWL) Stats", "Consulta las ligas CWL de Clash of Clans, sus grupos, divisiones y resultados registrados."),
    "/rankings": ("Clash of Clans CWL & War Rankings", "Explora rankings de rendimiento de clanes y jugadores de Clash of Clans en guerras y CWL."),
    "/estadisticas": ("Clash of Clans Data Coverage", "Consulta la cobertura de datos históricos de guerras y ligas de ClanReport."),
    "/proyecto": ("About ClanReport", "Conoce la metodología, las fuentes y las limitaciones de las estadísticas de Clash of Clans de ClanReport."),
}
EXTRA_ASSETS = {"sitemap.xml", "seo-fallback.html", *(route[1:] + ".html" for route in PAGES if route != "/")}
NOINDEX = '<meta name="robots" content="noindex,nofollow,noarchive">'
ROOT = re.compile(r'<div id="root">.*?</div>', re.S)


def seo_html(html, route=None):
    if route is None:
        return html.replace("<head>", f"<head>\n    {NOINDEX}", 1)
    title, description = PAGES[route]
    head = (f'<title>{escape(title)} | ClanReport</title>\n'
            f'    <meta name="description" content="{escape(description, quote=True)}">\n'
            f'    <link rel="canonical" href="{ORIGIN}{route}">')
    if route == "/":
        head += '\n    <meta name="google-site-verification" content="O-M4uH8qvSTeiS7ikr209aFLuZufOJTX3zw08jlzcgc" />'
    if len(re.findall(r"<title>.*?</title>", html, re.S)) != 1 or len(ROOT.findall(html)) != 1:
        raise ValueError("Unexpected SEO entry HTML")
    html = re.sub(r"<title>.*?</title>", lambda _: head, html, count=1, flags=re.S)
    links = "".join(f'<li><a href="{path}">{escape(label)}</a></li>'
                    for path, (label, _) in PAGES.items() if path != route)
    content = (f'<div id="root"><main><h1>{escape(title)}</h1><p>{escape(description)}</p>'
               f'<nav aria-label="ClanReport"><ul>{links}</ul></nav>'
               '<p>ClanReport es un proyecto independiente y no oficial.</p></main></div>')
    return ROOT.sub(lambda _: content, html, count=1).replace('<html lang="en"', '<html lang="es"', 1)


def write_site(site, html, environment, config_dir):
    """Write environment-specific entry HTML, crawler rules and redirects."""
    headers = (config_dir / "_headers").read_text()
    redirects = (config_dir / "_redirects").read_text()
    if environment != "pro":
        (site / "index.html").write_text(seo_html(html), encoding="utf-8")
        (site / "robots.txt").write_bytes((config_dir / "robots.txt").read_bytes())
    else:
        for route in PAGES:
            name = "index.html" if route == "/" else route[1:] + ".html"
            (site / name).write_text(seo_html(html, route), encoding="utf-8")
        (site / "seo-fallback.html").write_text(seo_html(html), encoding="utf-8")
        # No global X-Robots-Tag in PRO. Keep technical payloads out of search
        # while allowing Google to fetch them for React rendering.
        headers = headers.replace("  X-Robots-Tag: noindex, nofollow, noarchive\n", "", 1)
        for path in ("/current.json", "/versions/*", "/frontend-assets.json", "/blobs/*",
                     "/assets/*"):
            headers = headers.replace(f"\n{path}\n", f"\n{path}\n  X-Robots-Tag: noindex\n", 1)
        # Rewrites only for dynamic/legacy URLs, preserving client-side routing.
        redirects = "".join(line.split()[0] + " /seo-fallback 200\n"
                            for line in redirects.splitlines()
                            if line.split() and line.split()[0].rstrip("/") not in PAGES)
        (site / "robots.txt").write_text(
            f"User-agent: *\nAllow: /\nSitemap: {ORIGIN}/sitemap.xml\n", encoding="utf-8")
        root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
        for route in PAGES:
            ET.SubElement(ET.SubElement(root, "url"), "loc").text = ORIGIN + route
        (site / "sitemap.xml").write_bytes(ET.tostring(root, encoding="utf-8", xml_declaration=True))
    (site / "_headers").write_text(headers, encoding="utf-8")
    (site / "_redirects").write_text(redirects, encoding="utf-8")
