"""Lyrics provider interface (§18.2).

A lyrics provider fetches lyrics (plain, line-synced, or word-synced) for
a given track. LRCLIB is the primary implementation.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from ..lyrics.schema import Lyrics


@dataclass
class LyricsSearchResult:
    """A single lyrics search result from a provider."""

    lyrics: Lyrics
    provider_record_id: int | str | None = None
    provenance: dict[str, Any] = field(default_factory=dict)


class LyricsProvider(ABC):
    """Interface for lyrics providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier (e.g. 'lrclib')."""

    @abstractmethod
    def search(
        self,
        artist: str,
        title: str,
        album: str | None = None,
        duration: float | None = None,
    ) -> list[LyricsSearchResult]:
        """Search for lyrics by track metadata."""

    @abstractmethod
    def get_best_match(
        self,
        artist: str,
        title: str,
        album: str | None = None,
        duration: float | None = None,
    ) -> Lyrics | None:
        """Return the best-matching lyrics, or None if no match."""
