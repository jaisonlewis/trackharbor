"""Direct AcoustID REST API client.

Calls the AcoustID web service directly via HTTP (plan section 2.1,
ADR-0003). Does NOT use pyacoustid or any language wrapper.

API docs: https://acoustid.org/webservice
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import httpx

from ..logging import get_logger

log = get_logger("trackharbor.metadata.acoustid")

ACOUSTID_API_URL = "https://api.acoustid.org/v2/lookup"
DEFAULT_TIMEOUT = 15.0


@dataclass
class AcoustIDResult:
    """A single AcoustID lookup result."""

    recording_id: str | None
    musicbrainz_recording_id: str | None
    title: str | None
    artist: str | None
    score: float  # 0.0 to 1.0


class AcoustIDError(Exception):
    """Raised when the AcoustID API call fails."""


def lookup(
    fingerprint: str,
    duration: float,
    api_key: str,
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> list[AcoustIDResult]:
    """Look up a fingerprint via the AcoustID REST API.

    Returns a list of :class:`AcoustIDResult` sorted by score descending.
    The API key is required by AcoustID; without it the call will fail.
    """
    params: dict[str, str | int] = {
        "format": "json",
        "client": api_key,
        "duration": int(duration),
        "fingerprint": fingerprint,
        "meta": "recordings+releasegroups+compress",
    }
    try:
        resp = httpx.get(ACOUSTID_API_URL, params=params, timeout=timeout)
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise AcoustIDError(f"AcoustID request failed: {exc}") from exc

    data: dict[str, Any] = resp.json()
    if data.get("status") != "ok":
        raise AcoustIDError(f"AcoustID returned status: {data.get('status')}")

    results: list[AcoustIDResult] = []
    for match in data.get("results", []):
        score = float(match.get("score", 0.0))
        recordings = match.get("recordings", [])
        if not recordings:
            results.append(
                AcoustIDResult(
                    recording_id=None,
                    musicbrainz_recording_id=None,
                    title=None,
                    artist=None,
                    score=score,
                )
            )
            continue
        for rec in recordings:
            results.append(
                AcoustIDResult(
                    recording_id=str(rec.get("id", "")),
                    musicbrainz_recording_id=rec.get("musicbrainz_id"),
                    title=rec.get("title"),
                    artist=rec.get("artists", [{}])[0].get("name") if rec.get("artists") else None,
                    score=score,
                )
            )

    results.sort(key=lambda r: r.score, reverse=True)
    return results
