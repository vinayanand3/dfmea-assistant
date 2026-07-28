"""Bounded, injected rationale generation with safe abstention."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from .state import (
    CitationCandidate,
    EngineeringWorkflowState,
    ResearchGroups,
    RiskRationaleEvidence,
    RiskRationaleProposal,
    RiskRationaleRequest,
)


MAX_RATIONALE_WORDS = 50
ALLOWED_COMPONENT_FIELDS = (
    "component_name",
    "primary_function",
    "material",
    "joining_method",
    "load_cases",
)


class RationaleGenerator(Protocol):
    """Provider-neutral callable used only through dependency injection."""

    def __call__(self, request: RiskRationaleRequest) -> str:
        ...


def cited_evidence(
    research_results: ResearchGroups,
    source_chunk_ids: list[str],
) -> list[RiskRationaleEvidence]:
    """Return only the exact retrieved evidence cited by the parent proposal."""
    matches_by_id: dict[str, dict[str, Any]] = {}
    for group_name in ("dfmea", "dvpr", "lessons", "standards"):
        for match in research_results.get(group_name, []):
            chunk_id = str(match.get("chunk_id", "")).strip()
            if chunk_id and chunk_id not in matches_by_id:
                matches_by_id[chunk_id] = match

    evidence: list[RiskRationaleEvidence] = []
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


def build_rationale_request(
    state: EngineeringWorkflowState,
) -> RiskRationaleRequest | None:
    """Build a request only after the parent proposal passes citation validation."""
    proposal = state["specialist_proposal"]
    if proposal is None:
        return None
    parent_validation = next(
        (
            validation
            for validation in state["citation_validations"]
            if validation["citation_id"] == proposal["proposal_id"]
        ),
        None,
    )
    if parent_validation is None or parent_validation["status"] != "valid":
        return None
    source_chunk_ids = list(parent_validation["validated_chunk_ids"])
    evidence = cited_evidence(state["research_results"], source_chunk_ids)
    if len(evidence) != len(source_chunk_ids):
        return None
    return {
        "parent_proposal_id": proposal["proposal_id"],
        "failure_mode": proposal["failure_mode"],
        "component_context": {
            field: str(state["inputs"].get(field, ""))
            for field in ALLOWED_COMPONENT_FIELDS
        },
        "evidence": evidence,
    }


def make_risk_rationale_node(
    generator: RationaleGenerator | None,
) -> Callable[[EngineeringWorkflowState], dict[str, Any]]:
    """Create a one-call rationale node that abstains on every failure."""

    def risk_rationale_specialist(
        state: EngineeringWorkflowState,
    ) -> dict[str, Any]:
        request = build_rationale_request(state)
        if state["specialist_proposal"] is None:
            return _abstain("No evidence triage proposal")
        if request is None:
            return _abstain("Parent proposal citation is not valid")
        if generator is None:
            return _abstain("No rationale generator configured")
        try:
            raw_rationale = generator(request)
        except Exception:
            return _abstain("Rationale generator failed")
        if not isinstance(raw_rationale, str):
            return _abstain("Rationale generator returned non-text output")
        rationale = " ".join(raw_rationale.strip().split())
        if not rationale:
            return _abstain("Rationale generator returned empty text")
        if len(rationale.split()) > MAX_RATIONALE_WORDS:
            return _abstain(
                f"Rationale exceeds {MAX_RATIONALE_WORDS}-word limit"
            )

        proposal: RiskRationaleProposal = {
            "rationale_id": "RR-FM-REVIEW-001",
            "parent_proposal_id": request["parent_proposal_id"],
            "rationale": rationale,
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
                "citation_id": proposal["rationale_id"],
                "source_chunk_ids": list(proposal["source_chunk_ids"]),
            }
        )
        return {
            "risk_rationale_proposal": proposal,
            "risk_rationale_status": "generated",
            "risk_rationale_reason": "",
            "citation_candidates": citation_candidates,
            "completed_steps": ["risk_rationale_specialist"],
        }

    return risk_rationale_specialist


def _abstain(reason: str) -> dict[str, Any]:
    return {
        "risk_rationale_proposal": None,
        "risk_rationale_status": "abstained",
        "risk_rationale_reason": reason,
        "completed_steps": ["risk_rationale_specialist"],
    }
