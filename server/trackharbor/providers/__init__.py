"""Formal provider adapter interfaces (Project Document v0.3 §18.2).

This package defines the abstract base classes for every pluggable provider
in TrackHarbor. Existing concrete implementations (MusicBrainz, AcoustID,
Cover Art Archive, LRCLIB, Cyanrip, FFmpeg, etc.) should be adapted to
implement these interfaces so they can be swapped via configuration.

Interfaces defined here:
- ``MetadataProvider`` — MusicBrainz and other metadata sources.
- ``FingerprintProvider`` — Chromaprint/AcoustID and other fingerprinters.
- ``ArtworkProvider`` — Cover Art Archive and local artwork sources.
- ``LyricsProvider`` — LRCLIB and other lyrics sources.
- ``AIProvider`` — optional LLM/ML provider for ambiguity resolution.
- ``RipperBackend`` — Cyanrip and other CD ripping backends.
- ``EmbeddingProvider`` — audio/text embedding providers for semantic search.
- ``FederationCoordinator`` — multi-host federation coordination.
- ``ReplicationBackend`` — file transfer backends for replicated hosts.

Already formalised elsewhere:
- ``AudioAnalysisProvider`` — ``trackharbor.analysis.analysis_provider``
- ``ConnectivityProvider`` — ``trackharbor.connectivity``
- ``StreamingBackend`` — ``trackharbor.streaming.backend``
"""

from .artwork import ArtworkProvider
from .embedding import EmbeddingProvider
from .federation_coordinator import FederationCoordinator
from .fingerprint import FingerprintProvider
from .lyrics import LyricsProvider
from .metadata import MetadataProvider
from .replication import ReplicationBackend
from .ripper import RipperBackend

__all__ = [
    "ArtworkProvider",
    "EmbeddingProvider",
    "FederationCoordinator",
    "FingerprintProvider",
    "LyricsProvider",
    "MetadataProvider",
    "ReplicationBackend",
    "RipperBackend",
]
