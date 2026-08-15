"""Embedding provider interface (§18.2, §12).

An embedding provider computes vector embeddings from audio or text for
semantic search and similarity scoring. CLAP and other audio-text models
are the intended implementations.

The server must remain functional without an embedding provider: the radio
engine falls back to metadata-based similarity when no embeddings exist.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class EmbeddingResult:
    """An embedding vector for a track or text query."""

    vector: list[float]
    model_version: str
    provider: str
    dimension: int = 0
    metadata: dict[str, Any] = None  # type: ignore[assignment]


class EmbeddingProvider(ABC):
    """Interface for audio/text embedding providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier (e.g. 'clap', 'openai-embedding')."""

    @property
    @abstractmethod
    def model_version(self) -> str:
        """Stable identifier for the embedding model."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Dimensionality of the embedding vectors."""

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the embedding model is loaded and usable."""

    @abstractmethod
    def embed_audio(self, audio_file_path: Path) -> EmbeddingResult | None:
        """Compute an embedding from an audio file. Returns None on failure."""

    @abstractmethod
    def embed_text(self, text: str) -> EmbeddingResult | None:
        """Compute an embedding from a text query. Returns None on failure."""
