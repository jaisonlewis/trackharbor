"""MusicBrainz REST API client.

Calls the MusicBrainz API directly via HTTP (plan section 2.1, ADR-0003).
Clients never query MusicBrainz directly — only the server does.

API docs: https://musicbrainz.org/doc/MusicBrainz_API
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from ..logging import get_logger

log = get_logger("trackharbor.metadata.musicbrainz")

MUSICBRAINZ_API_URL = "https://musicbrainz.org/ws/2"
DEFAULT_TIMEOUT = 15.0
# MusicBrainz requires a User-Agent identifying the application.
USER_AGENT = "TrackHarbor/0.1.0 (https://github.com/trackharbor/trackharbor)"


@dataclass
class MBRecording:
    """A MusicBrainz recording match."""

    recording_id: str
    title: str
    artist: str
    artist_id: str | None = None
    release_id: str | None = None
    release_title: str | None = None
    release_date: str | None = None
    track_number: int | None = None
    duration_ms: int | None = None
    score: float = 0.0  # MusicBrainz search score (0-100)
    extra: dict[str, Any] = field(default_factory=dict)


class MusicBrainzError(Exception):
    """Raised when the MusicBrainz API call fails."""


def _headers() -> dict[str, str]:
    return {"User-Agent": USER_AGENT, "Accept": "application/json"}


def search_recordings(
    query: str,
    *,
    artist: str | None = None,
    release: str | None = None,
    limit: int = 10,
    timeout: float = DEFAULT_TIMEOUT,
) -> list[MBRecording]:
    """Search MusicBrainz for recordings matching the query.

    Uses the Lucene query syntax. Returns results sorted by MusicBrainz
    search score descending.
    """
    q_parts: list[str] = [query]
    if artist:
        q_parts.append(f"artist:{artist}")
    if release:
        q_parts.append(f"release:{release}")
    q = " AND ".join(q_parts)

    params: dict[str, str | int] = {"query": q, "limit": limit, "fmt": "json"}
    try:
        resp = httpx.get(
            f"{MUSICBRAINZ_API_URL}/recording",
            params=params,
            headers=_headers(),
            timeout=timeout,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise MusicBrainzError(f"MusicBrainz search failed: {exc}") from exc

    data: dict[str, Any] = resp.json()
    results: list[MBRecording] = []
    for rec in data.get("recordings", []):
        artist_credit = rec.get("artist-credit", [])
        artist_name = artist_credit[0].get("name", "") if artist_credit else ""
        artist_id = artist_credit[0].get("artist", {}).get("id") if artist_credit else None

        releases = rec.get("releases", [])
        release_id = releases[0].get("id") if releases else None
        release_title = releases[0].get("title") if releases else None
        release_date = releases[0].get("date") if releases else None
        track_number = None
        if releases and "medium-list" in releases[0]:
            for medium in releases[0]["medium-list"]:
                for track in medium.get("track-list", []):
                    if track.get("recording", {}).get("id") == rec.get("id"):
                        track_number = int(track.get("number", 0)) or None
                        break

        results.append(
            MBRecording(
                recording_id=rec["id"],
                title=rec.get("title", ""),
                artist=artist_name,
                artist_id=artist_id,
                release_id=release_id,
                release_title=release_title,
                release_date=release_date,
                track_number=track_number,
                duration_ms=rec.get("length"),
                score=float(rec.get("score", 0)),
                extra=rec,
            )
        )

    results.sort(key=lambda r: r.score, reverse=True)
    return results


def lookup_recording(
    recording_id: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> MBRecording:
    """Look up a single MusicBrainz recording by ID."""
    params = {"fmt": "json", "inc": "artists+releases"}
    try:
        resp = httpx.get(
            f"{MUSICBRAINZ_API_URL}/recording/{recording_id}",
            params=params,
            headers=_headers(),
            timeout=timeout,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise MusicBrainzError(f"MusicBrainz lookup failed: {exc}") from exc

    data: dict[str, Any] = resp.json()
    artist_credit = data.get("artist-credit", [])
    artist_name = artist_credit[0].get("name", "") if artist_credit else ""
    artist_id = artist_credit[0].get("artist", {}).get("id") if artist_credit else None
    releases = data.get("releases", [])

    return MBRecording(
        recording_id=data["id"],
        title=data.get("title", ""),
        artist=artist_name,
        artist_id=artist_id,
        release_id=releases[0].get("id") if releases else None,
        release_title=releases[0].get("title") if releases else None,
        release_date=releases[0].get("date") if releases else None,
        duration_ms=data.get("length"),
        score=1.0,
        extra=data,
    )
