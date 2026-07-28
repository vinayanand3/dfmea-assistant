"""Tests for the deterministic Evidence Triage Specialist."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

os.environ["RAG_FORCE_FALLBACK_EMBEDDER"] = "1"

import pandas as pd

import orchestration.specialist as specialist_module
from orchestration import (
    evidence_triage_specialist,
    run_engineering_workflow,
    select_failure_mode_review_candidate,
)


REPO = Path(__file__).resolve().parent.parent


def research_results(dfmea_matches):
    return {
        "dfmea": dfmea_matches,
        "dvpr": [],
        "lessons": [],
        "standards": [],
    }


def test_selects_first_eligible_match_and_copies_source_text_exactly():
    evidence = research_results(
        [
            {
                "chunk_id": "chunk-1",
                "metadata": {"failure_mode": "  Historical flange tear-out  "},
            },
            {
                "chunk_id": "chunk-2",
                "metadata": {"failure_mode": "Lower-ranked issue"},
            },
        ]
    )

    proposal = select_failure_mode_review_candidate(
        evidence,
        pd.DataFrame({"Potential Failure Mode": ["Existing issue"]}),
    )

    assert proposal == {
        "proposal_id": "FM-REVIEW-001",
        "failure_mode": "Historical flange tear-out",
        "rationale": "Retrieved historical failure mode not present in deterministic draft",
        "source_chunk_ids": ["chunk-1"],
        "review_status": "proposed",
    }


def test_skips_malformed_and_spacing_equivalent_duplicates():
    evidence = research_results(
        [
            {"metadata": {"failure_mode": "Missing chunk ID"}},
            {"chunk_id": "", "metadata": {"failure_mode": "Blank chunk ID"}},
            {"chunk_id": "chunk-blank", "metadata": {"failure_mode": "  "}},
            {
                "chunk_id": "chunk-duplicate",
                "metadata": {"failure_mode": "  SPOT   WELD fatigue "},
            },
            {
                "chunk_id": "chunk-new",
                "metadata": {"failure_mode": "Panel edge cracking"},
            },
        ]
    )

    proposal = select_failure_mode_review_candidate(
        evidence,
        pd.DataFrame({"Potential Failure Mode": ["Spot Weld Fatigue"]}),
    )

    assert proposal is not None
    assert proposal["failure_mode"] == "Panel edge cracking"
    assert proposal["source_chunk_ids"] == ["chunk-new"]


def test_abstains_when_no_eligible_evidence_exists():
    evidence = research_results(
        [
            {
                "chunk_id": "chunk-duplicate",
                "metadata": {"failure_mode": "Existing failure mode"},
            }
        ]
    )

    assert (
        select_failure_mode_review_candidate(
            evidence,
            pd.DataFrame(
                {"Potential Failure Mode": ["existing failure mode"]}
            ),
        )
        is None
    )


def test_node_has_one_item_budget_and_does_not_mutate_inputs():
    evidence = research_results(
        [
            {
                "chunk_id": "chunk-1",
                "metadata": {"failure_mode": "First new issue"},
            },
            {
                "chunk_id": "chunk-2",
                "metadata": {"failure_mode": "Second new issue"},
            },
        ]
    )
    dfmea_df = pd.DataFrame({"Potential Failure Mode": ["Existing issue"]})
    state = {
        "research_results": evidence,
        "dfmea_df": dfmea_df,
        "citation_candidates": [
            {"citation_id": "caller-1", "source_chunk_ids": ["caller-chunk"]}
        ],
    }
    original_evidence = copy.deepcopy(evidence)
    original_dfmea = dfmea_df.copy(deep=True)

    update = evidence_triage_specialist(state)

    assert update["specialist_proposal"]["failure_mode"] == "First new issue"
    assert update["citation_candidates"] == [
        {"citation_id": "caller-1", "source_chunk_ids": ["caller-chunk"]},
        {"citation_id": "FM-REVIEW-001", "source_chunk_ids": ["chunk-1"]},
    ]
    assert evidence == original_evidence
    pd.testing.assert_frame_equal(dfmea_df, original_dfmea)


def test_abstention_adds_no_citation_candidate():
    update = evidence_triage_specialist(
        {
            "research_results": research_results([]),
            "dfmea_df": pd.DataFrame(
                {"Potential Failure Mode": ["Existing issue"]}
            ),
            "citation_candidates": [],
        }
    )

    assert update["specialist_proposal"] is None
    assert update["citation_candidates"] == []


class FixedResearchStore:
    def search(
        self,
        _query: str,
        top_k: int = 5,
        filters: dict[str, Any] | None = None,
    ):
        if filters == {"document_type": "Historical DFMEA"}:
            return [
                {
                    "chunk_id": "retrieved-dfmea-1",
                    "chunk_text": "Historical DFMEA evidence",
                    "metadata": {
                        "document_type": "Historical DFMEA",
                        "failure_mode": "Historical flange tear-out",
                    },
                    "similarity": 0.91,
                }
            ][:top_k]
        return []


def example_inputs() -> dict[str, str]:
    path = REPO / "examples" / "parts" / "front_rail_reinforcement.json"
    return {key: str(value) for key, value in json.loads(path.read_text()).items()}


def test_full_graph_proposal_passes_independent_citation_validation():
    result = run_engineering_workflow(example_inputs(), FixedResearchStore())

    assert result["specialist_proposal"] == {
        "proposal_id": "FM-REVIEW-001",
        "failure_mode": "Historical flange tear-out",
        "rationale": "Retrieved historical failure mode not present in deterministic draft",
        "source_chunk_ids": ["retrieved-dfmea-1"],
        "review_status": "proposed",
    }
    assert result["citation_validations"] == [
        {
            "citation_id": "FM-REVIEW-001",
            "requested_chunk_ids": ["retrieved-dfmea-1"],
            "validated_chunk_ids": ["retrieved-dfmea-1"],
            "rejected_chunk_ids": [],
            "status": "valid",
        }
    ]
    assert "Historical flange tear-out" not in set(
        result["dfmea_df"]["Potential Failure Mode"]
    )


def test_specialist_has_no_llm_or_external_dependencies():
    source = Path(specialist_module.__file__).read_text()

    for forbidden in (
        "rag.",
        "VectorStore",
        "streamlit",
        "llm",
        "prompt",
        ".add_chunks(",
        ".upsert_document(",
        ".delete_collection(",
    ):
        assert forbidden not in source
