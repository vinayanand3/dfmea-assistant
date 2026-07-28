"""Tests for the deterministic bounded Test Coverage Specialist."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

os.environ["RAG_FORCE_FALLBACK_EMBEDDER"] = "1"

import pandas as pd

import orchestration.test_coverage as coverage_module
from orchestration import (
    coverage_consideration_specialist,
    run_engineering_workflow,
    select_test_coverage_consideration,
)


REPO = Path(__file__).resolve().parent.parent


def research_results(dvpr_matches):
    return {
        "dfmea": [],
        "dvpr": dvpr_matches,
        "lessons": [],
        "standards": [],
    }


def gap_rows():
    return pd.DataFrame(
        [
            {
                "Gap ID": "GAP-PROPOSED",
                "Failure Mode ID": "FM-000",
                "Failure Mode": "Already proposed",
                "Gap Status": "Proposed",
            },
            {
                "Gap ID": "GAP-001",
                "Failure Mode ID": "FM-001",
                "Failure Mode": "Open weld durability gap",
                "Gap Status": "Open",
            },
            {
                "Gap ID": "GAP-002",
                "Failure Mode ID": "FM-002",
                "Failure Mode": "Lower-ranked gap",
                "Gap Status": "Open",
            },
        ]
    )


def test_selects_first_open_gap_and_first_eligible_retrieved_test():
    evidence = research_results(
        [
            {"metadata": {"test_id": "MISSING-CHUNK"}},
            {"chunk_id": "", "metadata": {"test_id": "BLANK-CHUNK"}},
            {"chunk_id": "chunk-blank", "metadata": {"test_id": "  "}},
            {
                "chunk_id": "dvpr-chunk-1",
                "metadata": {"test_id": "AFR-TEST-002"},
            },
            {
                "chunk_id": "dvpr-chunk-2",
                "metadata": {"test_id": "AFR-TEST-003"},
            },
        ]
    )

    consideration = select_test_coverage_consideration(gap_rows(), evidence)

    assert consideration == {
        "consideration_id": "TC-REVIEW-001",
        "gap_id": "GAP-001",
        "failure_mode_id": "FM-001",
        "failure_mode": "Open weld durability gap",
        "source_test_id": "AFR-TEST-002",
        "consideration": (
            "Review whether retrieved historical DVP&R test AFR-TEST-002 "
            "is applicable to validation gap GAP-001."
        ),
        "source_chunk_ids": ["dvpr-chunk-1"],
        "review_status": "proposed",
    }


def test_abstains_without_open_gap_or_eligible_dvpr_evidence():
    no_open_gap = pd.DataFrame(
        [{"Gap ID": "GAP-001", "Gap Status": "Proposed"}]
    )
    valid_evidence = research_results(
        [{"chunk_id": "chunk-1", "metadata": {"test_id": "TEST-001"}}]
    )

    assert (
        select_test_coverage_consideration(
            no_open_gap,
            valid_evidence,
        )
        is None
    )
    assert (
        select_test_coverage_consideration(
            gap_rows(),
            research_results([]),
        )
        is None
    )


def test_node_has_one_item_budget_and_does_not_mutate_inputs():
    evidence = research_results(
        [
            {"chunk_id": "chunk-1", "metadata": {"test_id": "TEST-001"}},
            {"chunk_id": "chunk-2", "metadata": {"test_id": "TEST-002"}},
        ]
    )
    gaps = gap_rows()
    state = {
        "gaps_df": gaps,
        "research_results": evidence,
        "citation_candidates": [
            {"citation_id": "existing", "source_chunk_ids": ["existing-id"]}
        ],
    }
    original_evidence = copy.deepcopy(evidence)
    original_gaps = gaps.copy(deep=True)

    update = coverage_consideration_specialist(state)

    assert update["test_coverage_consideration"]["source_test_id"] == "TEST-001"
    assert update["citation_candidates"] == [
        {"citation_id": "existing", "source_chunk_ids": ["existing-id"]},
        {"citation_id": "TC-REVIEW-001", "source_chunk_ids": ["chunk-1"]},
    ]
    assert evidence == original_evidence
    pd.testing.assert_frame_equal(gaps, original_gaps)


def test_abstention_adds_no_citation_candidate():
    update = coverage_consideration_specialist(
        {
            "gaps_df": pd.DataFrame(),
            "research_results": research_results([]),
            "citation_candidates": [],
        }
    )

    assert update["test_coverage_consideration"] is None
    assert update["citation_candidates"] == []


class FixedResearchStore:
    def search(
        self,
        _query: str,
        top_k: int = 5,
        filters: dict[str, Any] | None = None,
    ):
        if filters == {"document_type": "Historical DVP&R"}:
            return [
                {
                    "chunk_id": "retrieved-dvpr-1",
                    "chunk_text": "Historical DVP&R test evidence.",
                    "metadata": {
                        "document_type": "Historical DVP&R",
                        "test_id": "AFR-TEST-002",
                    },
                    "similarity": 0.91,
                }
            ][:top_k]
        return []


def example_inputs() -> dict[str, str]:
    path = REPO / "examples" / "parts" / "front_rail_reinforcement.json"
    return {key: str(value) for key, value in json.loads(path.read_text()).items()}


def test_full_graph_validates_consideration_and_does_not_apply_it():
    result = run_engineering_workflow(example_inputs(), FixedResearchStore())

    consideration = result["test_coverage_consideration"]
    assert consideration is not None
    assert consideration["source_test_id"] == "AFR-TEST-002"
    validation = next(
        item
        for item in result["citation_validations"]
        if item["citation_id"] == "TC-REVIEW-001"
    )
    assert validation["status"] == "valid"
    text = consideration["consideration"]
    assert text not in result["dvp_df"].to_string()
    assert text not in result["traceability_df"].to_string()
    assert text not in result["gaps_df"].to_string()


def test_test_coverage_module_has_no_llm_or_external_dependencies():
    source = Path(coverage_module.__file__).read_text().lower()

    for forbidden in (
        "rag.",
        "vectorstore",
        "openai",
        "anthropic",
        "streamlit",
        "llm",
        "prompt",
        ".add_chunks(",
        ".upsert_document(",
        ".delete_collection(",
    ):
        assert forbidden not in source
