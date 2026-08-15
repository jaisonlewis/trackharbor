"""Tests for formal provider interfaces (§18.2)."""

from __future__ import annotations

import inspect
from abc import ABC

import pytest

from trackharbor.providers import (
    ArtworkProvider,
    EmbeddingProvider,
    FederationCoordinator,
    FingerprintProvider,
    LyricsProvider,
    MetadataProvider,
    ReplicationBackend,
    RipperBackend,
)
from trackharbor.providers.ai import AIProvider


@pytest.mark.parametrize(
    "provider_cls",
    [
        MetadataProvider,
        FingerprintProvider,
        ArtworkProvider,
        LyricsProvider,
        AIProvider,
        RipperBackend,
        EmbeddingProvider,
        FederationCoordinator,
        ReplicationBackend,
    ],
)
def test_provider_is_abstract(provider_cls: type):
    """Every provider interface must be an abstract class."""
    assert issubclass(provider_cls, ABC)
    assert inspect.isabstract(provider_cls)


@pytest.mark.parametrize(
    "provider_cls",
    [
        MetadataProvider,
        FingerprintProvider,
        ArtworkProvider,
        LyricsProvider,
        AIProvider,
        RipperBackend,
        EmbeddingProvider,
        FederationCoordinator,
        ReplicationBackend,
    ],
)
def test_provider_cannot_be_instantiated_directly(provider_cls: type):
    """Abstract providers cannot be instantiated without implementing methods."""
    with pytest.raises(TypeError):
        provider_cls()  # type: ignore[call-arg]


def test_metadata_provider_has_required_methods():
    """MetadataProvider must define search_by_tags, search_by_fingerprint, lookup_by_id."""
    assert hasattr(MetadataProvider, "search_by_tags")
    assert hasattr(MetadataProvider, "search_by_fingerprint")
    assert hasattr(MetadataProvider, "lookup_by_id")


def test_ripper_backend_has_state_machine():
    """RipperBackend must define the RipState enum."""
    from trackharbor.providers.ripper import RipState

    assert RipState.DISC_DETECTED.value == "disc_detected"
    assert RipState.RIPPING.value == "ripping"
    assert RipState.INDEXED.value == "indexed"
    assert RipState.READ_ERROR.value == "read_error"


def test_ai_provider_has_max_auto_confidence():
    """AIProvider must define max_auto_confidence to cap auto-apply."""
    assert hasattr(AIProvider, "max_auto_confidence")


def test_embedding_provider_has_audio_and_text_methods():
    """EmbeddingProvider must support both audio and text embeddings."""
    assert hasattr(EmbeddingProvider, "embed_audio")
    assert hasattr(EmbeddingProvider, "embed_text")
