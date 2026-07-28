"""Default-off runtime configuration for optional orchestration providers."""

from __future__ import annotations

from rag.config import env


GEMINI_TEST_RELEVANCE_MODEL = env(
    "GEMINI_TEST_RELEVANCE_MODEL",
    "gemini-3.5-flash-lite",
).strip()


def gemini_test_relevance_enabled() -> bool:
    """Return whether an operator explicitly enabled the Gemini UI seam."""
    return env(
        "AGENTIC_TEST_RELEVANCE_GEMINI_ENABLED",
        "",
    ).strip().casefold() in {"1", "true", "yes"}
