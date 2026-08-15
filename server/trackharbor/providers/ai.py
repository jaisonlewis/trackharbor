"""AI provider interface (§18.2, §6).

An AI provider resolves metadata ambiguity using LLMs or other ML models.
Per the project document, AI must never be the first metadata authority:
candidates from AI providers are capped at a confidence below the
auto-apply threshold and always require human review for low-confidence
matches.

The server must remain fully functional without an AI provider configured.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from .metadata import MetadataCandidate


class AIProvider(ABC):
    """Interface for optional AI-assisted metadata resolution."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider identifier (e.g. 'openai', 'local-llm')."""

    @property
    @abstractmethod
    def max_auto_confidence(self) -> float:
        """Maximum confidence for auto-applied AI candidates.

        Must be below the deterministic auto-apply threshold (0.85).
        Default implementations should cap at 0.49.
        """

    @abstractmethod
    def resolve_ambiguity(
        self,
        candidates: list[MetadataCandidate],
        context: dict[str, Any],
    ) -> MetadataCandidate | None:
        """Given multiple conflicting candidates, return the AI's preferred pick.

        The returned candidate's confidence will be capped at
        ``max_auto_confidence``. Returns None if the AI cannot resolve.
        """

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the AI backend is configured and reachable."""
