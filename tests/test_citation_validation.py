"""Tests for deterministic citation provenance validation."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path

os.environ["RAG_FORCE_FALLBACK_EMBEDDER"] = "1"

import orchestration.citations as citations_module
from orchestration import (
    known_research_chunk_ids,
    run_engineering_workflow,
    validate_citation_candidates,
)
from rag.loader import load_file_to_chunks
from rag.retriever import retrieve_groups
from rag.store import VectorStore


REPO = Path(__file__).resolve().parent.parent
CORPUS = REPO / "evaluation" / "corpus"


def research_results():
    return {
        "dfmea": [{"chunk_id": "dfmea-1", "chunk_text": "DFMEA evidence"}],
        "dvpr": [{"chunk_id": "dvpr-1", "chunk_text": "DVP&R evidence"}],
        "lessons": [{"chunk_id": "lesson-1", "chunk_text": "Lesson evidence"}],
        "standards": [
            {"chunk_id": "standard-1", "chunk_text": "Standard evidence"},
            {"chunk_id": "", "chunk_text": "Malformed blank ID"},
            {"chunk_text": "Malformed missing ID"},
        ],
    }


def example_inputs() -> dict[str, str]:
    path = REPO / "examples" / "parts" / "front_rail_reinforcement.json"
    return {key: str(value) for key, value in json.loads(path.read_text()).items()}


def test_known_ids_include_all_groups_and_ignore_malformed_records():
    assert known_research_chunk_ids(research_results()) == {
        "dfmea-1",
        "dvpr-1",
        "lesson-1",
        "standard-1",
    }


def test_validator_accepts_known_ids_from_every_group():
    candidates = [
        {
            "citation_id": "candidate-1",
            "source_chunk_ids": [
                "dfmea-1",
                "dvpr-1",
                "lesson-1",
                "standard-1",
            ],
        }
    ]

    assert validate_citation_candidates(candidates, research_results()) == [
        {
            "citation_id": "candidate-1",
            "requested_chunk_ids": [
                "dfmea-1",
                "dvpr-1",
                "lesson-1",
                "standard-1",
            ],
            "validated_chunk_ids": [
                "dfmea-1",
                "dvpr-1",
                "lesson-1",
                "standard-1",
            ],
            "rejected_chunk_ids": [],
            "status": "valid",
        }
    ]


def test_validator_partitions_invented_ids_and_preserves_inputs():
    candidates = [
        {
            "citation_id": "candidate-2",
            "source_chunk_ids": ["dfmea-1", "invented-1", "dvpr-1"],
        }
    ]
    evidence = research_results()
    original_candidates = copy.deepcopy(candidates)
    original_evidence = copy.deepcopy(evidence)

    validations = validate_citation_candidates(candidates, evidence)

    assert validations == [
        {
            "citation_id": "candidate-2",
            "requested_chunk_ids": ["dfmea-1", "invented-1", "dvpr-1"],
            "validated_chunk_ids": ["dfmea-1", "dvpr-1"],
            "rejected_chunk_ids": ["invented-1"],
            "status": "invalid",
        }
    ]
    assert candidates == original_candidates
    assert evidence == original_evidence


def test_empty_candidate_is_uncited():
    assert validate_citation_candidates(
        [{"citation_id": "candidate-3", "source_chunk_ids": []}],
        research_results(),
    ) == [
        {
            "citation_id": "candidate-3",
            "requested_chunk_ids": [],
            "validated_chunk_ids": [],
            "rejected_chunk_ids": [],
            "status": "uncited",
        }
    ]


def test_full_graph_validates_real_retrieved_chunk(tmp_path):
    store = VectorStore(tmp_path / "store")
    chunks = load_file_to_chunks(
        CORPUS / "historical_dfmea_front_rail_alpha.csv",
        "Historical DFMEA",
        "Synthetic Demo",
    )
    store.add_chunks(chunks)
    inputs = example_inputs()
    retrieved = retrieve_groups(store, inputs)
    known_chunk_id = retrieved["dfmea"][0]["chunk_id"]

    result = run_engineering_workflow(
        inputs,
        store,
        citation_candidates=[
            {
                "citation_id": "future-specialist-1",
                "source_chunk_ids": [known_chunk_id, "invented-id"],
            }
        ],
    )

    caller_validation = next(
        validation
        for validation in result["citation_validations"]
        if validation["citation_id"] == "future-specialist-1"
    )
    assert caller_validation == {
        "citation_id": "future-specialist-1",
        "requested_chunk_ids": [known_chunk_id, "invented-id"],
        "validated_chunk_ids": [known_chunk_id],
        "rejected_chunk_ids": ["invented-id"],
        "status": "invalid",
    }


def test_citation_module_has_no_external_or_mutating_dependencies():
    source = Path(citations_module.__file__).read_text()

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
