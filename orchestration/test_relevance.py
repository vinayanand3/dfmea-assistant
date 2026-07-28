"""Bounded, injected test-relevance generation with safe abstention."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from .rationale import ALLOWED_COMPONENT_FIELDS
from .state import (
    CitationCandidate,
    EngineeringWorkflowState,
    TestRelevanceEvidence,
    TestRelevanceProposal,
    TestRelevanceRequest,
)


MAX_TEST_RELEVANCE_WORDS = 50
FORBIDDEN_CLOSURE_PHRASES = (
    "closes the gap",
    "will close",
    "proves coverage",
    "is sufficient",
    "validated",
    "approved",
)


class TestRelevanceGenerator(Protocol):
    """Provider-neutral callable used only through dependency injection."""

    def __call__(self, request: TestRelevanceRequest) -> str:
        ...


def build_test_relevance_request(
    state: EngineeringWorkflowState,
) -> TestRelevanceRequest | None:
    """Build a request only after the parent citation passes validation."""
    consideration = state["test_coverage_consideration"]
    if consideration is None:
        return None
    parent_validation = next(
        (
            validation
            for validation in state["citation_validations"]
            if validation["citation_id"]
            == consideration["consideration_id"]
        ),
        None,
    )
    if parent_validation is None or parent_validation["status"] != "valid":
        return None

    source_chunk_ids = list(parent_validation["validated_chunk_ids"])
    evidence = _cited_dvpr_evidence(state, source_chunk_ids)
    if not source_chunk_ids or len(evidence) != len(source_chunk_ids):
        return None
    return {
        "parent_consideration_id": consideration["consideration_id"],
        "gap_id": consideration["gap_id"],
        "failure_mode_id": consideration["failure_mode_id"],
        "failure_mode": consideration["failure_mode"],
        "source_test_id": consideration["source_test_id"],
        "component_context": {
            field: str(state["inputs"].get(field, ""))
            for field in ALLOWED_COMPONENT_FIELDS
        },
        "evidence": evidence,
    }


def make_test_relevance_node(
    generator: TestRelevanceGenerator | None,
) -> Callable[[EngineeringWorkflowState], dict[str, Any]]:
    """Create a one-call relevance node that abstains on every failure."""

    def test_relevance_specialist(
        state: EngineeringWorkflowState,
    ) -> dict[str, Any]:
        request = build_test_relevance_request(state)
        if state["test_coverage_consideration"] is None:
            return _abstain("No test coverage consideration")
        if request is None:
            return _abstain("Parent consideration citation is not valid")
        if generator is None:
            return _abstain("No test relevance generator configured")
        try:
            raw_explanation = generator(request)
        except Exception:
            return _abstain("Test relevance generator failed")
        if not isinstance(raw_explanation, str):
            return _abstain("Test relevance generator returned non-text output")

        explanation = " ".join(raw_explanation.strip().split())
        if not explanation:
            return _abstain("Test relevance generator returned empty text")
        if len(explanation.split()) > MAX_TEST_RELEVANCE_WORDS:
            return _abstain(
                "Test relevance explanation exceeds "
                f"{MAX_TEST_RELEVANCE_WORDS}-word limit"
            )
        lowered = explanation.casefold()
        if any(phrase in lowered for phrase in FORBIDDEN_CLOSURE_PHRASES):
            return _abstain(
                "Test relevance explanation uses prohibited closure language"
            )

        proposal: TestRelevanceProposal = {
            "relevance_id": (
                f"TR-{request['parent_consideration_id']}"
            ),
            "parent_consideration_id": request[
                "parent_consideration_id"
            ],
            "explanation": explanation,
            "source_chunk_ids": [
                item["chunk_id"] for item in request["evidence"]
            ],
            "review_status": "proposed",
        }
        citation_candidates: list[CitationCandidate] = list(
            state["citation_candidates"]
        )
        citation_candidates.append(
            {
                "citation_id": proposal["relevance_id"],
                "source_chunk_ids": list(proposal["source_chunk_ids"]),
            }
        )
        return {
            "test_relevance_proposal": proposal,
            "test_relevance_status": "generated",
            "test_relevance_reason": "",
            "citation_candidates": citation_candidates,
            "completed_steps": ["test_relevance_specialist"],
        }

    return test_relevance_specialist


def _cited_dvpr_evidence(
    state: EngineeringWorkflowState,
    source_chunk_ids: list[str],
) -> list[TestRelevanceEvidence]:
    matches_by_id = {
        str(match.get("chunk_id", "")).strip(): match
        for match in state["research_results"].get("dvpr", [])
        if str(match.get("chunk_id", "")).strip()
    }
    evidence: list[TestRelevanceEvidence] = []
    for chunk_id in source_chunk_ids:
        match = matches_by_id.get(chunk_id)
        if match is None:
            continue
        metadata = match.get("metadata", {})
        evidence.append(
            {
                "chunk_id": chunk_id,
                "chunk_text": str(match.get("chunk_text", "")),
                "source_metadata": {
                    "file_name": str(metadata.get("file_name", "")),
                    "sheet_name": str(metadata.get("sheet_name", "")),
                    "row_number": str(metadata.get("row_number", "")),
                    "document_type": str(metadata.get("document_type", "")),
                },
            }
        )
    return evidence


def _abstain(reason: str) -> dict[str, Any]:
    return {
        "test_relevance_proposal": None,
        "test_relevance_status": "abstained",
        "test_relevance_reason": reason,
        "completed_steps": ["test_relevance_specialist"],
    }
