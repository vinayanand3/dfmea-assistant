"""Minimal LangGraph workflow over the verified deterministic service layer."""

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph
from rag.store import VectorStore

from services import (
    generate_dfmea,
    generate_dvp,
    generate_gap_analysis,
    generate_lessons,
    generate_p_diagram,
    generate_traceability,
)

from .citations import make_citation_validation_node
from .rationale import RationaleGenerator, make_risk_rationale_node
from .research import make_research_node
from .specialist import evidence_triage_specialist
from .state import CitationCandidate, EngineeringWorkflowState
from .test_coverage import coverage_consideration_specialist
from .test_relevance import (
    TestRelevanceGenerator,
    make_test_relevance_node,
)


def generate_drafts(state: EngineeringWorkflowState) -> dict[str, Any]:
    """Generate the deterministic engineering draft artifacts."""
    inputs = state["inputs"]
    dfmea_df = generate_dfmea(inputs)
    return {
        "dfmea_df": dfmea_df,
        "dvp_df": generate_dvp(dfmea_df, state["settings"]),
        "p_diagram_df": generate_p_diagram(inputs),
        "lessons_df": generate_lessons(dfmea_df),
        "completed_steps": ["generate_drafts"],
    }


def analyze_coverage(state: EngineeringWorkflowState) -> dict[str, Any]:
    """Build traceability and identify deterministic validation gaps."""
    traceability_df = generate_traceability(state["dfmea_df"], state["dvp_df"])
    return {
        "traceability_df": traceability_df,
        "gaps_df": generate_gap_analysis(traceability_df),
        "completed_steps": ["analyze_coverage"],
    }


def build_engineering_workflow(
    store: VectorStore,
    rationale_generator: RationaleGenerator | None = None,
    test_relevance_generator: TestRelevanceGenerator | None = None,
):
    """Compile the read-only research and deterministic engineering workflow."""
    builder = StateGraph(EngineeringWorkflowState)
    builder.add_node("research_context", make_research_node(store))
    builder.add_node("generate_drafts", generate_drafts)
    builder.add_node("evidence_triage_specialist", evidence_triage_specialist)
    builder.add_node(
        "validate_triage_citations",
        make_citation_validation_node("validate_triage_citations"),
    )
    builder.add_node(
        "risk_rationale_specialist",
        make_risk_rationale_node(rationale_generator),
    )
    builder.add_node(
        "validate_rationale_citations",
        make_citation_validation_node("validate_rationale_citations"),
    )
    builder.add_node("analyze_coverage", analyze_coverage)
    builder.add_node(
        "test_coverage_specialist",
        coverage_consideration_specialist,
    )
    builder.add_node(
        "validate_test_coverage_citations",
        make_citation_validation_node(
            "validate_test_coverage_citations"
        ),
    )
    builder.add_node(
        "test_relevance_specialist",
        make_test_relevance_node(test_relevance_generator),
    )
    builder.add_node(
        "validate_test_relevance_citations",
        make_citation_validation_node(
            "validate_test_relevance_citations"
        ),
    )
    builder.add_edge(START, "research_context")
    builder.add_edge("research_context", "generate_drafts")
    builder.add_edge("generate_drafts", "evidence_triage_specialist")
    builder.add_edge(
        "evidence_triage_specialist",
        "validate_triage_citations",
    )
    builder.add_edge(
        "validate_triage_citations",
        "risk_rationale_specialist",
    )
    builder.add_edge(
        "risk_rationale_specialist",
        "validate_rationale_citations",
    )
    builder.add_edge("validate_rationale_citations", "analyze_coverage")
    builder.add_edge("analyze_coverage", "test_coverage_specialist")
    builder.add_edge(
        "test_coverage_specialist",
        "validate_test_coverage_citations",
    )
    builder.add_edge(
        "validate_test_coverage_citations",
        "test_relevance_specialist",
    )
    builder.add_edge(
        "test_relevance_specialist",
        "validate_test_relevance_citations",
    )
    builder.add_edge("validate_test_relevance_citations", END)
    return builder.compile()


def run_engineering_workflow(
    inputs: dict[str, str],
    store: VectorStore,
    settings: dict[str, Any] | None = None,
    citation_candidates: list[CitationCandidate] | None = None,
    rationale_generator: RationaleGenerator | None = None,
    test_relevance_generator: TestRelevanceGenerator | None = None,
) -> EngineeringWorkflowState:
    """Run the isolated deterministic graph with a clean initial state."""
    graph = build_engineering_workflow(
        store,
        rationale_generator,
        test_relevance_generator,
    )
    return graph.invoke(
        {
            "inputs": inputs,
            "settings": settings or {},
            "citation_candidates": citation_candidates or [],
            "completed_steps": [],
            "errors": [],
        }
    )
