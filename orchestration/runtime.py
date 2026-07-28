"""Explicit runtime wiring for optional, default-off provider adapters."""

from __future__ import annotations

from .gemini_test_relevance import GeminiTestRelevanceGenerator
from .provider_config import (
    GEMINI_TEST_RELEVANCE_MODEL,
    gemini_test_relevance_enabled,
)
from .test_relevance import TestRelevanceGenerator


def make_session_gemini_test_relevance_generator(
    api_key: str,
) -> TestRelevanceGenerator | None:
    """Create an in-memory generator only after both opt-in gates pass."""
    if not gemini_test_relevance_enabled():
        return None
    if not api_key.strip():
        return None
    return GeminiTestRelevanceGenerator(
        api_key=api_key,
        model=GEMINI_TEST_RELEVANCE_MODEL,
    )
