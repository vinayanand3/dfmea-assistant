"""Pure provenance validation for citations proposed by future nodes."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .state import (
    CitationCandidate,
    CitationValidation,
    EngineeringWorkflowState,
    ResearchGroups,
)


def known_research_chunk_ids(research_results: ResearchGroups) -> set[str]:
    """Collect non-empty chunk IDs from the four raw Research result groups."""
    known: set[str] = set()
    for group_name in ("dfmea", "dvpr", "lessons", "standards"):
        for match in research_results.get(group_name, []):
            chunk_id = str(match.get("chunk_id", "")).strip()
            if chunk_id:
                known.add(chunk_id)
    return known


def validate_citation_candidates(
    candidates: list[CitationCandidate],
    research_results: ResearchGroups,
) -> list[CitationValidation]:
    """Validate citation membership without changing candidates or evidence."""
    known_chunk_ids = known_research_chunk_ids(research_results)
    validations: list[CitationValidation] = []
    for candidate in candidates:
        requested = list(candidate["source_chunk_ids"])
        validated = [chunk_id for chunk_id in requested if chunk_id in known_chunk_ids]
        rejected = [chunk_id for chunk_id in requested if chunk_id not in known_chunk_ids]
        status = "uncited" if not requested else "invalid" if rejected else "valid"
        validations.append(
            {
                "citation_id": candidate["citation_id"],
                "requested_chunk_ids": requested,
                "validated_chunk_ids": validated,
                "rejected_chunk_ids": rejected,
                "status": status,
            }
        )
    return validations


def validate_citations(state: EngineeringWorkflowState) -> dict[str, Any]:
    """LangGraph node that records an independent provenance audit."""
    return {
        "citation_validations": validate_citation_candidates(
            state["citation_candidates"],
            state["research_results"],
        ),
        "completed_steps": ["validate_citations"],
    }


def make_citation_validation_node(
    step_name: str,
) -> Callable[[EngineeringWorkflowState], dict[str, Any]]:
    """Create a named graph step using the same deterministic validator."""

    def named_validation(state: EngineeringWorkflowState) -> dict[str, Any]:
        update = validate_citations(state)
        update["completed_steps"] = [step_name]
        return update

    return named_validation
