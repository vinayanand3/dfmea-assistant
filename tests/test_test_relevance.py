"""Tests for the bounded, injected Test Relevance Specialist."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

os.environ["RAG_FORCE_FALLBACK_EMBEDDER"] = "1"

import orchestration.test_relevance as relevance_module
from orchestration import make_test_relevance_node, run_engineering_workflow


REPO = Path(__file__).resolve().parent.parent


def valid_state():
    return {
        "inputs": {
            "component_name": "Front Rail Reinforcement",
            "primary_function": "Manage crash loads",
            "material": "DP980",
            "joining_method": "Spot weld",
            "load_cases": "Frontal impact",
            "engineer_name": "Must not reach generator",
        },
        "research_results": {
            "dfmea": [],
            "dvpr": [
                {
                    "chunk_id": "dvpr-chunk-1",
                    "chunk_text": "Historical frontal impact test record.",
                    "metadata": {
                        "file_name": "history.csv",
                        "sheet_name": "DVP&R",
                        "row_number": 12,
                        "document_type": "Historical DVP&R",
                        "test_id": "AFR-TEST-002",
                        "private_field": "Must not reach generator",
                    },
                }
            ],
            "lessons": [],
            "standards": [],
        },
        "test_coverage_consideration": {
            "consideration_id": "TC-REVIEW-001",
            "gap_id": "GAP-001",
            "failure_mode_id": "FM-001",
            "failure_mode": "Open crash-load validation gap",
            "source_test_id": "AFR-TEST-002",
            "consideration": "Must not reach generator",
            "source_chunk_ids": ["dvpr-chunk-1"],
            "review_status": "proposed",
        },
        "citation_candidates": [
            {
                "citation_id": "TC-REVIEW-001",
                "source_chunk_ids": ["dvpr-chunk-1"],
            }
        ],
        "citation_validations": [
            {
                "citation_id": "TC-REVIEW-001",
                "requested_chunk_ids": ["dvpr-chunk-1"],
                "validated_chunk_ids": ["dvpr-chunk-1"],
                "rejected_chunk_ids": [],
                "status": "valid",
            }
        ],
    }


def test_valid_parent_calls_generator_once_with_bounded_context():
    calls = []

    def fake_generator(request):
        calls.append(request)
        return (
            "The historical frontal-impact record may be relevant for "
            "engineer review of the open crash-load validation gap."
        )

    update = make_test_relevance_node(fake_generator)(valid_state())

    assert len(calls) == 1
    request = calls[0]
    assert set(request) == {
        "parent_consideration_id",
        "gap_id",
        "failure_mode_id",
        "failure_mode",
        "source_test_id",
        "component_context",
        "evidence",
    }
    assert set(request["component_context"]) == {
        "component_name",
        "primary_function",
        "material",
        "joining_method",
        "load_cases",
    }
    assert request["evidence"] == [
        {
            "chunk_id": "dvpr-chunk-1",
            "chunk_text": "Historical frontal impact test record.",
            "source_metadata": {
                "file_name": "history.csv",
                "sheet_name": "DVP&R",
                "row_number": "12",
                "document_type": "Historical DVP&R",
            },
        }
    ]
    proposal = update["test_relevance_proposal"]
    assert proposal["relevance_id"] == "TR-TC-REVIEW-001"
    assert proposal["source_chunk_ids"] == ["dvpr-chunk-1"]
    assert update["citation_candidates"][-1] == {
        "citation_id": "TR-TC-REVIEW-001",
        "source_chunk_ids": ["dvpr-chunk-1"],
    }


def test_missing_consideration_abstains_without_calling_generator():
    calls = []
    state = valid_state()
    state["test_coverage_consideration"] = None

    update = make_test_relevance_node(
        lambda request: calls.append(request) or "unused"
    )(state)

    assert calls == []
    assert update["test_relevance_status"] == "abstained"
    assert update["test_relevance_reason"] == "No test coverage consideration"


def test_invalid_parent_citation_abstains_without_calling_generator():
    calls = []
    state = valid_state()
    state["citation_validations"][0]["status"] = "invalid"

    update = make_test_relevance_node(
        lambda request: calls.append(request) or "unused"
    )(state)

    assert calls == []
    assert update["test_relevance_proposal"] is None
    assert (
        update["test_relevance_reason"]
        == "Parent consideration citation is not valid"
    )


def test_missing_cited_dvpr_evidence_abstains_without_calling_generator():
    calls = []
    state = valid_state()
    state["research_results"]["dvpr"] = []

    update = make_test_relevance_node(
        lambda request: calls.append(request) or "unused"
    )(state)

    assert calls == []
    assert (
        update["test_relevance_reason"]
        == "Parent consideration citation is not valid"
    )


def test_absent_generator_and_generator_failure_abstain_without_retry():
    absent = make_test_relevance_node(None)(valid_state())
    calls = []

    def failing_generator(request):
        calls.append(request)
        raise RuntimeError("provider unavailable")

    failed = make_test_relevance_node(failing_generator)(valid_state())

    assert absent["test_relevance_reason"] == (
        "No test relevance generator configured"
    )
    assert len(calls) == 1
    assert failed["test_relevance_reason"] == "Test relevance generator failed"


def test_non_text_blank_and_over_limit_outputs_abstain():
    non_text = make_test_relevance_node(lambda _request: None)(valid_state())
    blank = make_test_relevance_node(lambda _request: "   ")(valid_state())
    long = make_test_relevance_node(
        lambda _request: " ".join(["word"] * 51)
    )(valid_state())

    assert "non-text" in non_text["test_relevance_reason"]
    assert "empty text" in blank["test_relevance_reason"]
    assert "exceeds 50-word limit" in long["test_relevance_reason"]


@pytest.mark.parametrize(
    "unsafe_text",
    [
        "This test closes the gap.",
        "This test will close the open gap.",
        "The record proves coverage.",
        "This evidence is sufficient.",
        "The method is validated.",
        "The test is approved.",
    ],
)
def test_closure_or_certainty_language_abstains(unsafe_text):
    update = make_test_relevance_node(
        lambda _request: unsafe_text
    )(valid_state())

    assert update["test_relevance_proposal"] is None
    assert "prohibited closure language" in update["test_relevance_reason"]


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
                    "chunk_text": "Historical frontal impact test record.",
                    "metadata": {
                        "file_name": "history.csv",
                        "sheet_name": "DVP&R",
                        "row_number": 12,
                        "document_type": "Historical DVP&R",
                        "test_id": "AFR-TEST-002",
                    },
                    "similarity": 0.91,
                }
            ][:top_k]
        return []


def example_inputs() -> dict[str, str]:
    path = REPO / "examples" / "parts" / "front_rail_reinforcement.json"
    return {
        key: str(value)
        for key, value in json.loads(path.read_text()).items()
    }


def test_full_graph_validates_relevance_and_does_not_apply_it():
    explanation = (
        "The historical frontal-impact record may be relevant for engineer "
        "review of this open validation gap."
    )
    result = run_engineering_workflow(
        example_inputs(),
        FixedResearchStore(),
        test_relevance_generator=lambda _request: explanation,
    )

    assert result["test_relevance_proposal"] == {
        "relevance_id": "TR-TC-REVIEW-001",
        "parent_consideration_id": "TC-REVIEW-001",
        "explanation": explanation,
        "source_chunk_ids": ["retrieved-dvpr-1"],
        "review_status": "proposed",
    }
    parent_validation = next(
        item
        for item in result["citation_validations"]
        if item["citation_id"] == "TC-REVIEW-001"
    )
    relevance_validation = next(
        item
        for item in result["citation_validations"]
        if item["citation_id"] == "TR-TC-REVIEW-001"
    )
    assert parent_validation["status"] == "valid"
    assert relevance_validation["status"] == "valid"
    assert explanation not in result["dvp_df"].to_string()
    assert explanation not in result["traceability_df"].to_string()
    assert explanation not in result["gaps_df"].to_string()


def test_relevance_module_has_no_live_provider_or_external_dependencies():
    source = Path(relevance_module.__file__).read_text().lower()

    for forbidden in (
        "rag.llm",
        "rag.config",
        "openai",
        "anthropic",
        "streamlit",
        "requests",
        "httpx",
        ".add_chunks(",
        ".upsert_document(",
        ".delete_collection(",
    ):
        assert forbidden not in source
