"""Read-only Research node wrapping the evaluated RAG retriever."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from rag.retriever import build_component_query, retrieve_groups
from rag.store import VectorStore

from .state import EngineeringWorkflowState


def make_research_node(
    store: VectorStore,
) -> Callable[[EngineeringWorkflowState], dict[str, Any]]:
    """Inject a vector store into a node that only observes retrieved evidence."""

    def research_context(state: EngineeringWorkflowState) -> dict[str, Any]:
        inputs = state["inputs"]
        return {
            "research_query": build_component_query(inputs),
            "research_results": retrieve_groups(store, inputs),
            "completed_steps": ["research_context"],
        }

    return research_context
