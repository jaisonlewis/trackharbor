"""Artwork provider interface (§18.2).

An artwork provider fetches cover art and other artwork for albums and
tracks. Cover Art Archive is the primary implementation; local artwork
and user uploads are others.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class ArtworkResult:
    """The result of an artwork fetch."""

    image_bytes: bytes
    content_type: str  # e.g. "image/jpeg"
    source: str  # e.g. "cover_art_archive", "local"
    provenance: dict[str, Any] = None  # type: ignore[assignment]


class ArtworkProvider(ABC):
    """Interface for artwork providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier (e.g. 'cover_art_archive')."""

    @abstractmethod
    def fetch_by_release_id(
        self,
        release_id: str,
        image_type: str = "front",
    ) -> ArtworkResult | None:
        """Fetch artwork by MusicBrainz release ID."""

    @abstractmethod
    def fetch_by_album(
        self,
        artist: str,
        album: str,
        **kwargs: Any,
    ) -> ArtworkResult | None:
        """Fetch artwork by artist and album name."""
