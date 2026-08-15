"""Fingerprint provider interface (§18.2).

A fingerprint provider computes an audio fingerprint from a file and
optionally looks it up against a remote identification service.
Chromaprint/AcoustID is the primary implementation.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class FingerprintResult:
    """The result of fingerprinting an audio file."""

    fingerprint: str
    duration: float  # seconds
    algorithm: str = "chromaprint"  # fingerprint algorithm name


class FingerprintProvider(ABC):
    """Interface for audio fingerprinting providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier (e.g. 'chromaprint')."""

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the fingerprinting tool is installed and usable."""

    @abstractmethod
    def fingerprint(self, audio_file_path: Path) -> FingerprintResult | None:
        """Compute a fingerprint for an audio file. Returns None on failure."""

    @abstractmethod
    def lookup(
        self,
        fingerprint: str,
        duration: float,
        api_key: str | None = None,
    ) -> list[dict[str, Any]]:
        """Look up fingerprint matches from a remote service (e.g. AcoustID)."""
