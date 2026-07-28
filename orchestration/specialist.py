"""Deterministic evidence triage for one review-only failure-mode proposal."""

from __future__ import annotations

from typing import Any

import pandas as pd

from .state import (
    CitationCandidate,
    EngineeringWorkflowState,
    FailureModeReviewCandidate,
    ResearchGroups,
)


def normalize_failure_mode(value: Any) -> str:
    """Normalize text only for exact duplicate comparison."""
    return " ".join(str(value or "").strip().lower().split())


def select_failure_mode_review_candidate(
    research_results: ResearchGroups,
    dfmea_df: pd.DataFrame,
) -> FailureModeReviewCandidate | None:
    """Select the first eligible retrieved failure mode or abstain."""
    existing = {
        normalize_failure_mode(value)
        for value in dfmea_df.get(
            "Potential Failure Mode",
            pd.Series(dtype=str),
        )
        if normalize_failure_mode(value)
    }
    for match in research_results.get("dfmea", []):
        chunk_id = str(match.get("chunk_id", "")).strip()
        failure_mode = str(match.get("metadata", {}).get("failure_mode", "")).strip()
        if not chunk_id or not failure_mode:
            continue
        if normalize_failure_mode(failure_mode) in existing:
            continue
        return {
            "proposal_id": "FM-REVIEW-001",
            "failure_mode": failure_mode,
            "rationale": "Retrieved historical failure mode not present in deterministic draft",
            "source_chunk_ids": [chunk_id],
            "review_status": "proposed",
        }
    return None


def evidence_triage_specialist(
    state: EngineeringWorkflowState,
) -> dict[str, Any]:
    """LangGraph node with a one-proposal budget and no output application."""
    proposal = select_failure_mode_review_candidate(
        state["research_results"],
        state["dfmea_df"],
    )
    citation_candidates: list[CitationCandidate] = list(
        state["citation_candidates"]
    )
    if proposal is not None:
        citation_candidates.append(
            {
                "citation_id": proposal["proposal_id"],
                "source_chunk_ids": list(proposal["source_chunk_ids"]),
            }
        )
    return {
        "specialist_proposal": proposal,
        "citation_candidates": citation_candidates,
        "completed_steps": ["evidence_triage_specialist"],
    }
