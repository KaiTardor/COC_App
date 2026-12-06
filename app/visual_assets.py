"""Verified clan images and neutral, licensed icons for historical attributes."""

import base64
import re
import time
from concurrent.futures import ThreadPoolExecutor, wait
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from urllib.request import HTTPRedirectHandler, build_opener

from PIL import Image


NEUTRAL_SHIELD = Path(__file__).with_name("static") / "neutral-shield.svg"
SHIELD_DATA = "data:image/svg+xml;base64," + base64.b64encode(NEUTRAL_SHIELD.read_bytes()).decode("ascii")
CLAN_BADGE = re.compile(r"https://api-assets\.clashofclans\.com/badges/[0-9]+/[A-Za-z0-9_-]+\.png")
TOWN_HALL_ICONS = dict.fromkeys(range(1, 20), ":material/castle:")
DIVISION_ICONS = dict.fromkeys(map(str, range(48000001, 48000023)), ":material/emoji_events:")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@lru_cache(maxsize=512)
def _read_clan_badge(url, _period):
    if not isinstance(url, str) or not CLAN_BADGE.fullmatch(url):
        return None
    try:
        # These are public image downloads, not calls to the game API.
        with build_opener(NoRedirect()).open(url, timeout=1.5) as response:
            data = response.read(256 * 1024 + 1)
        if len(data) <= 256 * 1024:
            with Image.open(BytesIO(data), formats=["PNG"]) as image:
                if max(image.size) > 512:
                    return None
                image.verify()
            return data
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        pass
    return None


def clan_badge_image(url):
    return _read_clan_badge(url, int(time.monotonic() // 600))


def table_badges(urls):
    """Fetch distinct CDN images in parallel, with a bounded wait and neutral fallback."""
    assets = {url: SHIELD_DATA for url in urls if isinstance(url, str)}
    if not assets:
        return assets
    pool = ThreadPoolExecutor(max_workers=8)
    tasks = {pool.submit(clan_badge_image, url): url for url in assets}
    try:
        done, _ = wait(tasks, timeout=2.5)
        for task in done:
            if data := task.result():
                assets[tasks[task]] = "data:image/png;base64," + base64.b64encode(data).decode("ascii")
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return assets
