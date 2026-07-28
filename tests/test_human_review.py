"""Tests for the immutable, session-only human review contracts."""

from __future__ import annotations

import copy
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone

import pytest

from orchestration import (
    MAX_REVIEW_NOTE_CHARS,
    build_test_relevance_review_packet,
    record_review_decision,
)


CAPTURED = datetime(2026, 7, 28, 12, 0, tzinfo=timezone.utc)
DECIDED = datetime(2026, 7, 28, 12, 5, tzinfo=timezone.utc)


def valid_result():
    return {
        "inputs": {
            "component_name": "Front Rail Reinforcement",
            "engineer_name": "Self-entered reviewer",
        },
        "research_query": "Front Rail Reinforcement",
        "research_results": {
            "dfmea": [],
            "dvpr": [
                {
                    "chunk_id": "dvpr-chunk-1",
                    "chunk_text": "Exact historical frontal impact record.",
                    "metadata": {
                        "file_name": "history.csv",
                        "sheet_name": "DVP&R",
                        "row_number": 12,
                        "document_type": "Historical DVP&R",
                        "private_field": "Must not enter review packet",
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
            "consideration": (
                "Review whether historical test AFR-TEST-002 is applicable."
            ),
            "source_chunk_ids": ["dvpr-chunk-1"],
            "review_status": "proposed",
        },
        "test_relevance_proposal": {
            "relevance_id": "TR-TC-REVIEW-001",
            "parent_consideration_id": "TC-REVIEW-001",
            "explanation": "A cautious review-only explanation.",
            "source_chunk_ids": ["dvpr-chunk-1"],
            "review_status": "proposed",
        },
        "citation_validations": [
            {
                "citation_id": "TC-REVIEW-001",
                "requested_chunk_ids": ["dvpr-chunk-1"],
                "validated_chunk_ids": ["dvpr-chunk-1"],
                "rejected_chunk_ids": [],
                "status": "valid",
            },
            {
                "citation_id": "TR-TC-REVIEW-001",
                "requested_chunk_ids": ["dvpr-chunk-1"],
                "validated_chunk_ids": ["dvpr-chunk-1"],
                "rejected_chunk_ids": [],
                "status": "valid",
            },
        ],
    }


def build_packet(result=None):
    return build_test_relevance_review_packet(
        result or valid_result(),
        provider="Google Gemini",
        model="gemini-3.5-flash-lite",
        captured_at=CAPTURED,
    )


def test_builds_exact_composite_packet_from_valid_final_citation():
    packet = build_packet()

    assert packet is not None
    assert packet.proposal_type == "test_relevance"
    assert packet.consideration_id == "TC-REVIEW-001"
    assert packet.relevance_id == "TR-TC-REVIEW-001"
    assert packet.citation_status == "valid"
    assert packet.source_chunk_ids == ("dvpr-chunk-1",)
    assert packet.validated_chunk_ids == ("dvpr-chunk-1",)
    assert packet.rejected_chunk_ids == ()
    assert packet.application_status == "not_applied"
    assert packet.evidence[0].chunk_text == (
        "Exact historical frontal impact record."
    )
    assert not hasattr(packet.evidence[0], "private_field")


@pytest.mark.parametrize(
    "mutation",
    ["invalid_citation", "missing_evidence", "mismatched_ids"],
)
def test_packet_fails_closed_without_exact_valid_evidence(mutation):
    result = valid_result()
    if mutation == "invalid_citation":
        result["citation_validations"][-1]["status"] = "invalid"
    elif mutation == "missing_evidence":
        result["research_results"]["dvpr"] = []
    else:
        result["citation_validations"][-1]["validated_chunk_ids"] = [
            "another-chunk"
        ]

    assert build_packet(result) is None


def test_packet_is_frozen_and_detached_from_source_state():
    result = valid_result()
    packet = build_packet(result)
    result["test_relevance_proposal"]["explanation"] = "Changed later"
    result["research_results"]["dvpr"][0]["chunk_text"] = "Changed later"

    assert packet.explanation == "A cautious review-only explanation."
    assert packet.evidence[0].chunk_text == (
        "Exact historical frontal impact record."
    )
    with pytest.raises(FrozenInstanceError):
        packet.explanation = "Cannot mutate"


def test_fingerprint_is_stable_for_same_snapshot_and_changes_with_content():
    first = build_packet()
    second = build_packet()
    changed = valid_result()
    changed["test_relevance_proposal"]["explanation"] = "Different proposal"
    third = build_packet(changed)

    assert first.fingerprint == second.fingerprint
    assert first.packet_id == second.packet_id
    assert first.fingerprint != third.fingerprint


@pytest.mark.parametrize(
    ("decision", "reason"),
    [
        ("accept", "relevant_for_follow_up"),
        ("reject", "insufficient_evidence"),
        ("defer", "needs_more_data"),
    ],
)
def test_records_allowed_append_only_decisions(decision, reason):
    packet = build_packet()

    event = record_review_decision(
        packet,
        [],
        decision=decision,
        reason_code=reason,
        note="  Review   note  ",
        reviewer_display_name="Self-entered reviewer",
        decided_at=DECIDED,
    )

    assert event.packet_id == packet.packet_id
    assert event.packet_fingerprint == packet.fingerprint
    assert event.decision == decision
    assert event.reason_code == reason
    assert event.note == "Review note"
    assert event.effect == "review_record_only"


def test_rejects_duplicate_invalid_or_overlong_decisions():
    packet = build_packet()
    existing = record_review_decision(
        packet,
        [],
        decision="defer",
        reason_code="needs_specialist_review",
        decided_at=DECIDED,
    )

    with pytest.raises(ValueError, match="already has a decision"):
        record_review_decision(
            packet,
            [existing],
            decision="accept",
            reason_code="relevant_for_follow_up",
        )
    with pytest.raises(ValueError, match="does not match"):
        record_review_decision(
            packet,
            [],
            decision="accept",
            reason_code="not_applicable",
        )
    with pytest.raises(ValueError, match="note is required"):
        record_review_decision(
            packet,
            [],
            decision="reject",
            reason_code="other",
        )
    with pytest.raises(ValueError, match="exceeds"):
        record_review_decision(
            packet,
            [],
            decision="defer",
            reason_code="needs_more_data",
            note="x" * (MAX_REVIEW_NOTE_CHARS + 1),
        )


def test_packet_and_decision_do_not_mutate_workflow_result():
    result = valid_result()
    original = copy.deepcopy(result)
    packet = build_packet(result)
    record_review_decision(
        packet,
        [],
        decision="accept",
        reason_code="engineering_review_warranted",
        decided_at=DECIDED,
    )

    assert result == original
