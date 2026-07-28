"""Tests for the bounded, injected Risk Rationale Specialist."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

os.environ["RAG_FORCE_FALLBACK_EMBEDDER"] = "1"

import orchestration.rationale as rationale_module
from orchestration import make_risk_rationale_node, run_engineering_workflow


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
            "dfmea": [
                {
                    "chunk_id": "chunk-1",
                    "chunk_text": "Historical flange tear-out at spot welds.",
                    "metadata": {
                        "file_name": "history.csv",
                        "sheet_name": "DFMEA",
                        "row_number": 7,
                        "document_type": "Historical DFMEA",
                        "failure_mode": "Historical flange tear-out",
                        "private_field": "Must not reach generator",
                    },
                }
            ],
            "dvpr": [],
            "lessons": [],
            "standards": [],
        },
        "specialist_proposal": {
            "proposal_id": "FM-REVIEW-001",
            "failure_mode": "Historical flange tear-out",
            "rationale": "Retrieved historical failure mode not present in deterministic draft",
            "source_chunk_ids": ["chunk-1"],
            "review_status": "proposed",
        },
        "citation_candidates": [
            {
                "citation_id": "FM-REVIEW-001",
                "source_chunk_ids": ["chunk-1"],
            }
        ],
        "citation_validations": [
            {
                "citation_id": "FM-REVIEW-001",
                "requested_chunk_ids": ["chunk-1"],
                "validated_chunk_ids": ["chunk-1"],
                "rejected_chunk_ids": [],
                "status": "valid",
            }
        ],
    }


def test_valid_parent_calls_generator_once_with_bounded_context():
    calls = []

    def fake_generator(request):
        calls.append(request)
        return "This historical flange issue may be relevant because both cases use spot-welded high-strength material in crash loading."

    update = make_risk_rationale_node(fake_generator)(valid_state())

    assert len(calls) == 1
    request = calls[0]
    assert set(request["component_context"]) == {
        "component_name",
        "primary_function",
        "material",
        "joining_method",
        "load_cases",
    }
    assert request["evidence"] == [
        {
            "chunk_id": "chunk-1",
            "chunk_text": "Historical flange tear-out at spot welds.",
            "source_metadata": {
                "file_name": "history.csv",
                "sheet_name": "DFMEA",
                "row_number": "7",
                "document_type": "Historical DFMEA",
            },
        }
    ]
    assert update["risk_rationale_status"] == "generated"
    assert update["risk_rationale_proposal"]["source_chunk_ids"] == ["chunk-1"]
    assert update["citation_candidates"][-1] == {
        "citation_id": "RR-FM-REVIEW-001",
        "source_chunk_ids": ["chunk-1"],
    }


def test_missing_proposal_abstains_without_calling_generator():
    calls = []
    state = valid_state()
    state["specialist_proposal"] = None

    update = make_risk_rationale_node(
        lambda request: calls.append(request) or "unused"
    )(state)

    assert calls == []
    assert update["risk_rationale_status"] == "abstained"
    assert update["risk_rationale_reason"] == "No evidence triage proposal"


def test_invalid_parent_citation_abstains_without_calling_generator():
    calls = []
    state = valid_state()
    state["citation_validations"][0]["status"] = "invalid"

    update = make_risk_rationale_node(
        lambda request: calls.append(request) or "unused"
    )(state)

    assert calls == []
    assert update["risk_rationale_status"] == "abstained"
    assert update["risk_rationale_reason"] == "Parent proposal citation is not valid"


def test_absent_generator_abstains():
    update = make_risk_rationale_node(None)(valid_state())

    assert update["risk_rationale_proposal"] is None
    assert update["risk_rationale_reason"] == "No rationale generator configured"


def test_generator_failure_abstains_without_retry():
    calls = []

    def failing_generator(request):
        calls.append(request)
        raise RuntimeError("provider unavailable")

    update = make_risk_rationale_node(failing_generator)(valid_state())

    assert len(calls) == 1
    assert update["risk_rationale_proposal"] is None
    assert update["risk_rationale_reason"] == "Rationale generator failed"


def test_blank_and_over_limit_outputs_abstain():
    blank = make_risk_rationale_node(lambda _request: "   ")(valid_state())
    long = make_risk_rationale_node(
        lambda _request: " ".join(["word"] * 51)
    )(valid_state())

    assert blank["risk_rationale_reason"] == "Rationale generator returned empty text"
    assert long["risk_rationale_reason"] == "Rationale exceeds 50-word limit"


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
                    "chunk_text": "Historical flange tear-out at spot welds.",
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


def test_full_graph_validates_rationale_and_does_not_apply_it():
    rationale = "The cited flange tear-out history may be relevant to this spot-welded crash-load structure."
    result = run_engineering_workflow(
        example_inputs(),
        FixedResearchStore(),
        rationale_generator=lambda _request: rationale,
    )

    assert result["risk_rationale_proposal"] == {
        "rationale_id": "RR-FM-REVIEW-001",
        "parent_proposal_id": "FM-REVIEW-001",
        "rationale": rationale,
        "source_chunk_ids": ["retrieved-dfmea-1"],
        "review_status": "proposed",
    }
    rationale_validation = next(
        validation
        for validation in result["citation_validations"]
        if validation["citation_id"] == "RR-FM-REVIEW-001"
    )
    assert rationale_validation["status"] == "valid"
    assert rationale not in result["dfmea_df"].to_string()
    assert rationale not in result["dvp_df"].to_string()


def test_rationale_module_has_no_live_provider_or_external_dependencies():
    source = Path(rationale_module.__file__).read_text().lower()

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
