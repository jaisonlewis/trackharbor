"""Concrete Chromaprint fingerprint provider (§18.2, S10).

Wraps the existing `fpcalc` CLI integration behind the
:class:`FingerprintProvider` interface, and adds content identity
calculation for duplicate detection.

Content identity uses Chromaprint fingerprints to determine whether two
audio files contain the same recording, regardless of format, bitrate,
or metadata. This enables:

- Duplicate detection across the library.
- Cross-host content matching (federation).
- Acoustic identification (AcoustID lookup).

Plan rule: deterministic operation without an LLM.
"""

from __future__ import annotations

import base64
import struct
from pathlib import Path
from typing import Any

from ..logging import get_logger
from ..providers.fingerprint import FingerprintProvider, FingerprintResult
from .fingerprint import generate_fingerprint
from .fingerprint import is_available as fpcalc_available

log = get_logger("trackharbor.metadata.chromaprint_adapter")


class ChromaprintFingerprintProvider(FingerprintProvider):
    """Chromaprint/fpcalc fingerprint provider.

    Uses the `fpcalc` CLI tool to compute Chromaprint fingerprints.
    Falls back gracefully (``is_available() == False``) when fpcalc is
    not installed.
    """

    @property
    def name(self) -> str:
        return "chromaprint"

    def is_available(self) -> bool:
        """Return True if fpcalc is installed."""
        return fpcalc_available()

    def fingerprint(self, audio_file_path: Path) -> FingerprintResult | None:
        """Compute a Chromaprint fingerprint for an audio file."""
        fp = generate_fingerprint(audio_file_path)
        if fp is None:
            return None
        return FingerprintResult(
            fingerprint=fp.fingerprint,
            duration=fp.duration,
            algorithm="chromaprint",
        )

    def lookup(
        self,
        fingerprint: str,
        duration: float,
        api_key: str | None = None,
    ) -> list[dict[str, Any]]:
        """Look up fingerprint matches via AcoustID.

        Returns a list of match dictionaries with recording IDs,
        artists, titles, and confidence scores.
        """
        from .acoustid import lookup as acoustid_lookup

        if not api_key:
            log.warning("acoustid.no_api_key")
            return []

        try:
            results = acoustid_lookup(fingerprint, duration, api_key)
            return [
                {
                    "recording_id": r.recording_id,
                    "artist": r.artist,
                    "title": r.title,
                    "score": r.score,
                }
                for r in results
            ]
        except Exception as exc:
            log.warning("acoustid.lookup_failed", error=str(exc))
            return []


# --- Content identity calculation ---


def compute_content_identity(
    fingerprint: str,
    duration: float,
) -> str:
    """Compute a content identity hash from a Chromaprint fingerprint.

    The content identity is a deterministic hash that identifies the
    *recording* (not the file). Two files with the same recording but
    different formats/bitrates will produce the same content identity,
    because Chromaprint fingerprints are format-independent.

    The hash is computed by:

    1. Decoding the base64 fingerprint into raw Chromaprint data.
    2. Sampling the fingerprint at fixed intervals (to be robust against
       minor timing differences between encodings).
    3. Hashing the sampled data with SHA-256.

    Returns a hex string like ``"a1b2c3d4..."``.
    """
    import hashlib

    try:
        raw = base64.b64decode(fingerprint)
    except Exception:
        # If base64 decode fails, hash the raw string.
        return hashlib.sha256(fingerprint.encode()).hexdigest()

    # Chromaprint raw data is a sequence of 32-bit unsigned integers.
    # Sample at fixed intervals to be robust against minor differences.
    num_ints = len(raw) // 4
    if num_ints == 0:
        return hashlib.sha256(raw).hexdigest()

    # Sample ~32 points evenly across the fingerprint.
    sample_count = min(32, num_ints)
    step = max(1, num_ints // sample_count)
    sampled = bytearray()
    for i in range(0, num_ints, step):
        if i + 4 <= len(raw):
            val = struct.unpack(">I", raw[i : i + 4])[0]
            sampled.extend(struct.pack(">I", val))

    # Include duration (rounded to nearest second) in the hash to
    # distinguish between different versions of the same song.
    duration_rounded = round(duration)
    sampled.extend(str(duration_rounded).encode())

    return hashlib.sha256(bytes(sampled)).hexdigest()


def fingerprints_match(
    fp1: str,
    duration1: float,
    fp2: str,
    duration2: float,
    threshold: float = 0.85,
) -> bool:
    """Determine whether two fingerprints represent the same recording.

    Compares the raw Chromaprint data using a simple similarity metric
    (fraction of matching 32-bit blocks). Returns True if the similarity
    is above the threshold and durations are within 10% of each other.
    """
    # Duration check — must be within 10%.
    if duration1 > 0 and duration2 > 0:
        dur_diff = abs(duration1 - duration2) / max(duration1, duration2)
        if dur_diff > 0.10:
            return False

    try:
        raw1 = base64.b64decode(fp1)
        raw2 = base64.b64decode(fp2)
    except Exception:
        # If decode fails, compare strings directly.
        return fp1 == fp2

    # Compare as 32-bit unsigned integers.
    ints1 = [struct.unpack(">I", raw1[i : i + 4])[0] for i in range(0, len(raw1) - 3, 4)]
    ints2 = [struct.unpack(">I", raw2[i : i + 4])[0] for i in range(0, len(raw2) - 3, 4)]

    if not ints1 or not ints2:
        return False

    # Compare overlapping range.
    min_len = min(len(ints1), len(ints2))
    matches = sum(1 for i in range(min_len) if ints1[i] == ints2[i])
    similarity = matches / min_len

    return similarity >= threshold


# --- Singleton ---


_PROVIDER: ChromaprintFingerprintProvider | None = None


def get_fingerprint_provider() -> ChromaprintFingerprintProvider:
    """Return the process-wide fingerprint provider singleton."""
    global _PROVIDER
    if _PROVIDER is None:
        _PROVIDER = ChromaprintFingerprintProvider()
    return _PROVIDER


def reset_fingerprint_provider() -> None:
    """Reset the singleton (for tests)."""
    global _PROVIDER
    _PROVIDER = None
