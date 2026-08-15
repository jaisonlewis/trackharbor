"""Tests for S10 providers: CLAP embeddings, Chromaprint fingerprint, content identity."""

from __future__ import annotations

import base64
import struct
from pathlib import Path
from unittest.mock import patch

from trackharbor.metadata.chromaprint_adapter import (
    ChromaprintFingerprintProvider,
    compute_content_identity,
    fingerprints_match,
)
from trackharbor.analysis.clap_embedding import ClapEmbeddingProvider


# --- CLAP Embedding Provider ---


class TestClapEmbeddingProvider:
    """Tests for the CLAP embedding provider (fallback mode)."""

    def test_provider_is_always_available(self) -> None:
        provider = ClapEmbeddingProvider()
        assert provider.is_available() is True

    def test_provider_name(self) -> None:
        provider = ClapEmbeddingProvider()
        assert provider.name == "clap"

    def test_fallback_model_version(self) -> None:
        provider = ClapEmbeddingProvider()
        # CLAP is not installed in test env, so fallback is used.
        assert "trackharbor" in provider.model_version or "laion" in provider.model_version

    def test_fallback_dimension(self) -> None:
        provider = ClapEmbeddingProvider()
        dim = provider.dimension
        assert dim > 0
        assert dim in (64, 512)

    def test_text_embedding_fallback(self) -> None:
        provider = ClapEmbeddingProvider()
        result = provider.embed_text("dark atmospheric music with guitars")
        assert result is not None
        assert len(result.vector) == result.dimension
        assert result.dimension > 0
        # Vector should be L2-normalized.
        import math
        norm = math.sqrt(sum(v * v for v in result.vector))
        assert abs(norm - 1.0) < 0.01

    def test_text_embedding_different_queries_differ(self) -> None:
        provider = ClapEmbeddingProvider()
        r1 = provider.embed_text("dark atmospheric music")
        r2 = provider.embed_text("happy upbeat dance party")
        assert r1 is not None and r2 is not None
        # Different queries should produce different vectors.
        assert r1.vector != r2.vector

    def test_text_embedding_same_query_is_deterministic(self) -> None:
        provider = ClapEmbeddingProvider()
        r1 = provider.embed_text("energetic rock")
        r2 = provider.embed_text("energetic rock")
        assert r1 is not None and r2 is not None
        assert r1.vector == r2.vector

    def test_embed_audio_nonexistent_file(self) -> None:
        provider = ClapEmbeddingProvider()
        result = provider.embed_audio(Path("/nonexistent/file.flac"))
        assert result is None


# --- Chromaprint Fingerprint Provider ---


class TestChromaprintFingerprintProvider:
    """Tests for the Chromaprint fingerprint provider."""

    def test_provider_name(self) -> None:
        provider = ChromaprintFingerprintProvider()
        assert provider.name == "chromaprint"

    def test_is_available_when_fpcalc_missing(self) -> None:
        provider = ChromaprintFingerprintProvider()
        with patch("trackharbor.metadata.fingerprint.is_available", return_value=False):
            assert provider.is_available() is False

    def test_fingerprint_returns_none_when_unavailable(self) -> None:
        provider = ChromaprintFingerprintProvider()
        with patch("trackharbor.metadata.fingerprint.is_available", return_value=False):
            result = provider.fingerprint(Path("/fake/path.flac"))
            assert result is None

    def test_lookup_returns_empty_without_api_key(self) -> None:
        provider = ChromaprintFingerprintProvider()
        results = provider.lookup("fake_fp", 180.0, api_key=None)
        assert results == []


# --- Content Identity ---


class TestContentIdentity:
    """Tests for content identity calculation."""

    def _make_fingerprint(self, data: list[int]) -> str:
        """Create a base64 Chromaprint fingerprint from int data."""
        raw = b"".join(struct.pack(">I", v) for v in data)
        return base64.b64encode(raw).decode()

    def test_compute_content_identity_is_deterministic(self) -> None:
        fp = self._make_fingerprint([1, 2, 3, 4, 5, 6, 7, 8])
        id1 = compute_content_identity(fp, 180.0)
        id2 = compute_content_identity(fp, 180.0)
        assert id1 == id2
        assert len(id1) == 64  # SHA-256 hex

    def test_different_fingerprints_different_identity(self) -> None:
        fp1 = self._make_fingerprint([1, 2, 3, 4, 5, 6, 7, 8])
        fp2 = self._make_fingerprint([10, 20, 30, 40, 50, 60, 70, 80])
        id1 = compute_content_identity(fp1, 180.0)
        id2 = compute_content_identity(fp2, 180.0)
        assert id1 != id2

    def test_different_duration_different_identity(self) -> None:
        fp = self._make_fingerprint([1, 2, 3, 4, 5, 6, 7, 8])
        id1 = compute_content_identity(fp, 180.0)
        id2 = compute_content_identity(fp, 200.0)
        assert id1 != id2

    def test_fingerprints_match_identical(self) -> None:
        fp = self._make_fingerprint([1, 2, 3, 4, 5, 6, 7, 8] * 10)
        assert fingerprints_match(fp, 180.0, fp, 180.0) is True

    def test_fingerprints_match_different_duration(self) -> None:
        fp = self._make_fingerprint([1, 2, 3, 4, 5, 6, 7, 8] * 10)
        # 50% duration difference should not match.
        assert fingerprints_match(fp, 100.0, fp, 200.0) is False

    def test_fingerprints_match_completely_different(self) -> None:
        fp1 = self._make_fingerprint([1, 2, 3, 4] * 20)
        fp2 = self._make_fingerprint([100, 200, 300, 400] * 20)
        assert fingerprints_match(fp1, 180.0, fp2, 180.0) is False
