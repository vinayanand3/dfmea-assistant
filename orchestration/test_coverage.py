"""Deterministic pairing of one open gap with one retrieved DVP&R record."""

from __future__ import annotations

from typing import Any

import pandas as pd

from .state import (
    CitationCandidate,
    EngineeringWorkflowState,
    ResearchGroups,
    TestCoverageConsideration,
)


def select_test_coverage_consideration(
    gaps_df: pd.DataFrame,
    research_results: ResearchGroups,
) -> TestCoverageConsideration | None:
    """Select the first eligible open gap and historical test or abstain."""
    open_gap = None
    for _, gap in gaps_df.iterrows():
        gap_id = str(gap.get("Gap ID", "")).strip()
        gap_status = str(gap.get("Gap Status", "")).strip()
        if gap_id and gap_status == "Open":
            open_gap = gap
            break
    if open_gap is None:
        return None

    for match in research_results.get("dvpr", []):
        chunk_id = str(match.get("chunk_id", "")).strip()
        source_test_id = str(
            match.get("metadata", {}).get("test_id", "")
        ).strip()
        if not chunk_id or not source_test_id:
            continue
        gap_id = str(open_gap.get("Gap ID", "")).strip()
        return {
            "consideration_id": "TC-REVIEW-001",
            "gap_id": gap_id,
            "failure_mode_id": str(
                open_gap.get("Failure Mode ID", "")
            ).strip(),
            "failure_mode": str(open_gap.get("Failure Mode", "")).strip(),
            "source_test_id": source_test_id,
            "consideration": (
                "Review whether retrieved historical DVP&R test "
                f"{source_test_id} is applicable to validation gap {gap_id}."
            ),
            "source_chunk_ids": [chunk_id],
            "review_status": "proposed",
        }
    return None


def coverage_consideration_specialist(
    state: EngineeringWorkflowState,
) -> dict[str, Any]:
    """LangGraph node with a one-consideration budget and no application."""
    consideration = select_test_coverage_consideration(
        state["gaps_df"],
        state["research_results"],
    )
    citation_candidates: list[CitationCandidate] = list(
        state["citation_candidates"]
    )
    if consideration is not None:
        citation_candidates.append(
            {
                "citation_id": consideration["consideration_id"],
                "source_chunk_ids": list(
                    consideration["source_chunk_ids"]
                ),
            }
        )
    return {
        "test_coverage_consideration": consideration,
        "citation_candidates": citation_candidates,
        "completed_steps": ["test_coverage_specialist"],
    }
