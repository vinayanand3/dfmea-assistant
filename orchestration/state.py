"""Typed shared state for the first deterministic LangGraph workflow."""

from __future__ import annotations

import operator
from typing import Annotated, Any, Literal, TypedDict

import pandas as pd


ResearchMatch = dict[str, Any]


class ResearchGroups(TypedDict):
    """The four result groups returned by the existing retriever."""

    dfmea: list[ResearchMatch]
    dvpr: list[ResearchMatch]
    lessons: list[ResearchMatch]
    standards: list[ResearchMatch]


class CitationCandidate(TypedDict):
    """Chunk IDs a future specialist wants to cite."""

    citation_id: str
    source_chunk_ids: list[str]


class CitationValidation(TypedDict):
    """Deterministic provenance result for one citation candidate."""

    citation_id: str
    requested_chunk_ids: list[str]
    validated_chunk_ids: list[str]
    rejected_chunk_ids: list[str]
    status: Literal["valid", "invalid", "uncited"]


class FailureModeReviewCandidate(TypedDict):
    """One source-derived failure mode held for engineer review."""

    proposal_id: str
    failure_mode: str
    rationale: str
    source_chunk_ids: list[str]
    review_status: Literal["proposed"]


class RiskRationaleEvidence(TypedDict):
    """One validated source record exposed to the rationale generator."""

    chunk_id: str
    chunk_text: str
    source_metadata: dict[str, str]


class RiskRationaleRequest(TypedDict):
    """The complete bounded input passed to the injected generator."""

    parent_proposal_id: str
    failure_mode: str
    component_context: dict[str, str]
    evidence: list[RiskRationaleEvidence]


class RiskRationaleProposal(TypedDict):
    """One short rationale held for engineer review."""

    rationale_id: str
    parent_proposal_id: str
    rationale: str
    source_chunk_ids: list[str]
    review_status: Literal["proposed"]


class TestCoverageConsideration(TypedDict):
    """One historical DVP&R record paired with one open gap for review."""

    consideration_id: str
    gap_id: str
    failure_mode_id: str
    failure_mode: str
    source_test_id: str
    consideration: str
    source_chunk_ids: list[str]
    review_status: Literal["proposed"]


class TestRelevanceEvidence(TypedDict):
    """One validated historical test record exposed to the generator."""

    chunk_id: str
    chunk_text: str
    source_metadata: dict[str, str]


class TestRelevanceRequest(TypedDict):
    """The complete bounded input passed to the relevance generator."""

    parent_consideration_id: str
    gap_id: str
    failure_mode_id: str
    failure_mode: str
    source_test_id: str
    component_context: dict[str, str]
    evidence: list[TestRelevanceEvidence]


class TestRelevanceProposal(TypedDict):
    """One short test-relevance explanation held for engineer review."""

    relevance_id: str
    parent_consideration_id: str
    explanation: str
    source_chunk_ids: list[str]
    review_status: Literal["proposed"]


class EngineeringWorkflowState(TypedDict):
    """Artifacts passed between explicit engineering workflow nodes.

    The first invocation supplies inputs, settings, and empty history lists.
    Each node returns only the fields it produces. LangGraph merges those
    updates into this shared state.
    """

    inputs: dict[str, str]
    settings: dict[str, Any]
    research_query: str
    research_results: ResearchGroups
    citation_candidates: list[CitationCandidate]
    citation_validations: list[CitationValidation]
    specialist_proposal: FailureModeReviewCandidate | None
    risk_rationale_proposal: RiskRationaleProposal | None
    risk_rationale_status: Literal["generated", "abstained"]
    risk_rationale_reason: str
    test_coverage_consideration: TestCoverageConsideration | None
    test_relevance_proposal: TestRelevanceProposal | None
    test_relevance_status: Literal["generated", "abstained"]
    test_relevance_reason: str
    dfmea_df: pd.DataFrame
    dvp_df: pd.DataFrame
    p_diagram_df: pd.DataFrame
    lessons_df: pd.DataFrame
    traceability_df: pd.DataFrame
    gaps_df: pd.DataFrame
    completed_steps: Annotated[list[str], operator.add]
    errors: Annotated[list[str], operator.add]
