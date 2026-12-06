"""Server-side client for the clan activation endpoint."""

from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlsplit

import requests


@dataclass(frozen=True)
class ActivationResult:
    status: str
    tracking_until: datetime | None = None


def activate_clan(url: str, token: str, clan_tag: str) -> ActivationResult:
    if not url or not token:
        return ActivationResult("retry")

    try:
        endpoint = urlsplit(url)
        if endpoint.scheme != "https" or not endpoint.hostname or endpoint.username is not None:
            return ActivationResult("retry")
        response = requests.post(
            url,
            json={"clan_tag": clan_tag},
            headers={"Authorization": f"Bearer {token}"},
            timeout=50,
            allow_redirects=False,
        )
        body = response.json()
    except (requests.RequestException, ValueError):
        return ActivationResult("retry")

    if isinstance(body, dict):
        status = body.get("status")
        if response.status_code == 200 and status == "active":
            expires = body.get("tracking_until")
            if isinstance(expires, str):
                try:
                    date = datetime.fromisoformat(expires)
                    if date.utcoffset() is not None:
                        return ActivationResult("active", date.astimezone(timezone.utc))
                except (OverflowError, ValueError):
                    pass
            return ActivationResult("active")
        if response.status_code == 404 and status == "not_found":
            return ActivationResult("not_found")
    return ActivationResult("retry")
