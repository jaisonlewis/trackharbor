"""Cover Art Archive REST client.

Fetches album artwork from the Cover Art Archive, which is backed by
MusicBrainz release IDs. Direct HTTP calls, no language wrapper.

API docs: https://coverartarchive.org/
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from ..logging import get_logger

log = get_logger("trackharbor.artwork.coverart")

COVERART_URL = "https://coverartarchive.org"
DEFAULT_TIMEOUT = 15.0
USER_AGENT = "TrackHarbor/0.1.0 (https://github.com/trackharbor/trackharbor)"


@dataclass
class CoverArtImage:
    """A single cover art image from the Cover Art Archive."""

    url: str
    image_type: str  # "front", "back", "booklet", etc.
    mime: str
    size: int | None = None


class CoverArtError(Exception):
    """Raised when the Cover Art Archive request fails."""


def _headers() -> dict[str, str]:
    return {"User-Agent": USER_AGENT, "Accept": "application/json"}


def get_release_coverart(
    mb_release_id: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> list[CoverArtImage]:
    """Get cover art images for a MusicBrainz release.

    Returns a list of :class:`CoverArtImage`. Returns an empty list if no
    artwork is available (404 from the archive).
    """
    url = f"{COVERART_URL}/release/{mb_release_id}"
    try:
        resp = httpx.get(url, headers=_headers(), timeout=timeout, follow_redirects=True)
    except httpx.HTTPError as exc:
        raise CoverArtError(f"Cover Art Archive request failed: {exc}") from exc

    if resp.status_code == 404:
        return []
    resp.raise_for_status()

    data: dict[str, Any] = resp.json()
    images: list[CoverArtImage] = []
    for img in data.get("images", []):
        images.append(
            CoverArtImage(
                url=img.get("image", ""),
                image_type=img.get("types", ["front"])[0] if img.get("types") else "front",
                mime=img.get("mime", "image/jpeg"),
                size=img.get("size"),
            )
        )
    return images


def get_front_cover_url(
    mb_release_id: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> str | None:
    """Get the direct URL to the front cover image for a release.

    Returns None if no front cover is available.
    """
    images = get_release_coverart(mb_release_id, timeout=timeout)
    for img in images:
        if img.image_type == "front":
            return img.url
    return images[0].url if images else None
