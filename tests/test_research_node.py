"""Tests for the read-only Research node and its retriever boundary."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

os.environ["RAG_FORCE_FALLBACK_EMBEDDER"] = "1"

import pytest

import orchestration.research as research_module
from orchestration import make_research_node, run_engineering_workflow
from rag.loader import load_file_to_chunks
from rag.retriever import build_component_query, retrieve_groups
from rag.store import VectorStore


REPO = Path(__file__).resolve().parent.parent
CORPUS = REPO / "evaluation" / "corpus"
DOCUMENT_TYPES = {
    "historical_dfmea_front_rail_alpha.csv": "Historical DFMEA",
    "historical_dvpr_front_rail_alpha.csv": "Historical DVP&R",
    "lessons_learned_front_rail_and_underbody.md": "Lessons Learned",
    "weld_standard_ws_join_017.md": "Weld Standard",
}


def example_inputs() -> dict[str, str]:
    path = REPO / "examples" / "parts" / "front_rail_reinforcement.json"
    return {key: str(value) for key, value in json.loads(path.read_text()).items()}


def seed_store(path: Path) -> VectorStore:
    store = VectorStore(path)
    for file_name, document_type in DOCUMENT_TYPES.items():
        chunks = load_file_to_chunks(
            CORPUS / file_name,
            document_type,
            "Synthetic Demo",
        )
        store.add_chunks(chunks)
    return store


def store_snapshot(path: Path) -> dict[str, bytes]:
    return {
        file.name: file.read_bytes()
        for file in path.iterdir()
        if file.is_file()
    }


def test_research_node_delegates_once_and_preserves_raw_results(monkeypatch):
    inputs = example_inputs()
    store = object()
    expected_results = {
        "dfmea": [{"chunk_id": "dfmea-1", "metadata": {}, "similarity": 0.9}],
        "dvpr": [],
        "lessons": [],
        "standards": [],
    }
    calls: list[tuple[str, Any, dict[str, str]]] = []

    def fake_build_component_query(actual_inputs):
        calls.append(("query", None, actual_inputs))
        return "exact component query"

    def fake_retrieve_groups(actual_store, actual_inputs):
        calls.append(("retrieve", actual_store, actual_inputs))
        return expected_results

    monkeypatch.setattr(
        research_module,
        "build_component_query",
        fake_build_component_query,
    )
    monkeypatch.setattr(research_module, "retrieve_groups", fake_retrieve_groups)

    update = make_research_node(store)({"inputs": inputs})

    assert calls == [
        ("query", None, inputs),
        ("retrieve", store, inputs),
    ]
    assert update["research_query"] == "exact component query"
    assert update["research_results"] is expected_results
    assert update["completed_steps"] == ["research_context"]


def test_empty_store_returns_empty_groups_and_workflow_continues(tmp_path):
    store = VectorStore(tmp_path / "empty-store")
    inputs = example_inputs()

    result = run_engineering_workflow(inputs, store)

    assert result["research_query"] == build_component_query(inputs)
    assert result["research_results"] == {
        "dfmea": [],
        "dvpr": [],
        "lessons": [],
        "standards": [],
    }
    assert not result["dfmea_df"].empty
    assert not result["traceability_df"].empty


def test_prepared_store_results_match_retriever_without_writes(tmp_path):
    store_path = tmp_path / "prepared-store"
    store = seed_store(store_path)
    inputs = example_inputs()
    before = store_snapshot(store_path)
    expected = retrieve_groups(store, inputs)

    update = make_research_node(store)({"inputs": inputs})

    assert update["research_results"] == expected
    assert store_snapshot(store_path) == before


def test_retriever_exception_propagates_unchanged(monkeypatch):
    expected = RuntimeError("retrieval unavailable")

    def fail_retrieval(_store, _inputs):
        raise expected

    monkeypatch.setattr(research_module, "retrieve_groups", fail_retrieval)

    with pytest.raises(RuntimeError) as captured:
        make_research_node(object())({"inputs": example_inputs()})

    assert captured.value is expected


def test_research_module_exposes_no_mutating_store_calls():
    source = Path(research_module.__file__).read_text()

    assert ".add_chunks(" not in source
    assert ".upsert_document(" not in source
    assert ".delete_collection(" not in source
    assert "streamlit" not in research_module.__dict__
