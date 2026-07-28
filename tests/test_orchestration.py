"""Regression tests for the first learning-oriented LangGraph milestone."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

import orchestration.workflow as workflow_module
from orchestration import build_engineering_workflow, run_engineering_workflow
from rag.store import VectorStore
from services import (
    generate_dfmea,
    generate_dvp,
    generate_gap_analysis,
    generate_lessons,
    generate_p_diagram,
    generate_traceability,
)


REPO = Path(__file__).resolve().parent.parent


def example_inputs() -> dict[str, str]:
    path = REPO / "examples" / "parts" / "rear_floor_crossmember_reinforcement.json"
    return {key: str(value) for key, value in json.loads(path.read_text()).items()}


def test_graph_has_eleven_explainable_nodes_in_order(tmp_path):
    graph = build_engineering_workflow(VectorStore(tmp_path / "empty-store")).get_graph()

    assert set(graph.nodes) == {
        "__start__",
        "research_context",
        "generate_drafts",
        "evidence_triage_specialist",
        "validate_triage_citations",
        "risk_rationale_specialist",
        "validate_rationale_citations",
        "analyze_coverage",
        "test_coverage_specialist",
        "validate_test_coverage_citations",
        "test_relevance_specialist",
        "validate_test_relevance_citations",
        "__end__",
    }
    assert {(edge.source, edge.target) for edge in graph.edges} == {
        ("__start__", "research_context"),
        ("research_context", "generate_drafts"),
        ("generate_drafts", "evidence_triage_specialist"),
        ("evidence_triage_specialist", "validate_triage_citations"),
        ("validate_triage_citations", "risk_rationale_specialist"),
        ("risk_rationale_specialist", "validate_rationale_citations"),
        ("validate_rationale_citations", "analyze_coverage"),
        ("analyze_coverage", "test_coverage_specialist"),
        ("test_coverage_specialist", "validate_test_coverage_citations"),
        (
            "validate_test_coverage_citations",
            "test_relevance_specialist",
        ),
        (
            "test_relevance_specialist",
            "validate_test_relevance_citations",
        ),
        ("validate_test_relevance_citations", "__end__"),
    }


def test_graph_outputs_match_direct_deterministic_services(tmp_path):
    inputs = example_inputs()
    settings = {"demo_gap_mode": True}
    store = VectorStore(tmp_path / "empty-store")

    expected_dfmea = generate_dfmea(inputs)
    expected_dvp = generate_dvp(expected_dfmea, settings)
    expected_p_diagram = generate_p_diagram(inputs)
    expected_lessons = generate_lessons(expected_dfmea)
    expected_traceability = generate_traceability(expected_dfmea, expected_dvp)
    expected_gaps = generate_gap_analysis(expected_traceability)

    result = run_engineering_workflow(inputs, store, settings)

    pd.testing.assert_frame_equal(result["dfmea_df"], expected_dfmea)
    pd.testing.assert_frame_equal(result["dvp_df"], expected_dvp)
    pd.testing.assert_frame_equal(result["p_diagram_df"], expected_p_diagram)
    pd.testing.assert_frame_equal(result["lessons_df"], expected_lessons)
    pd.testing.assert_frame_equal(result["traceability_df"], expected_traceability)
    pd.testing.assert_frame_equal(result["gaps_df"], expected_gaps)
    assert result["completed_steps"] == [
        "research_context",
        "generate_drafts",
        "evidence_triage_specialist",
        "validate_triage_citations",
        "risk_rationale_specialist",
        "validate_rationale_citations",
        "analyze_coverage",
        "test_coverage_specialist",
        "validate_test_coverage_citations",
        "test_relevance_specialist",
        "validate_test_relevance_citations",
    ]
    assert result["specialist_proposal"] is None
    assert result["risk_rationale_proposal"] is None
    assert result["risk_rationale_status"] == "abstained"
    assert result["test_coverage_consideration"] is None
    assert result["test_relevance_proposal"] is None
    assert result["test_relevance_status"] == "abstained"
    assert result["citation_validations"] == []
    assert result["errors"] == []


def test_graph_preserves_unique_ids_and_links(tmp_path):
    store = VectorStore(tmp_path / "empty-store")
    result = run_engineering_workflow(
        example_inputs(),
        store,
        {"demo_gap_mode": True},
    )
    dfmea_df = result["dfmea_df"]
    dvp_df = result["dvp_df"]

    assert dfmea_df["Failure Mode ID"].is_unique
    assert dvp_df["Test ID"].is_unique
    assert set(dvp_df["Linked Failure Mode ID"]) <= set(dfmea_df["Failure Mode ID"])
    assert len(result["traceability_df"]) == len(dfmea_df)


def test_orchestration_module_has_no_streamlit_dependency():
    assert "streamlit" not in workflow_module.__dict__
