"""Immutable, session-only human review records for agentic proposals."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any, Literal, Sequence


ReviewDecisionValue = Literal["accept", "reject", "defer"]
MAX_REVIEW_NOTE_CHARS = 500

REVIEW_REASON_CODES: dict[ReviewDecisionValue, tuple[str, ...]] = {
    "accept": (
        "relevant_for_follow_up",
        "engineering_review_warranted",
    ),
    "reject": (
        "not_applicable",
        "insufficient_evidence",
        "duplicate",
        "incorrect_linkage",
        "other",
    ),
    "defer": (
        "needs_more_data",
        "needs_specialist_review",
        "later_program_phase",
    ),
}


@dataclass(frozen=True)
class ReviewEvidence:
    """One exact cited source snapshot shown to the engineer."""

    chunk_id: str
    chunk_text: str
    file_name: str
    sheet_name: str
    row_number: str
    document_type: str


@dataclass(frozen=True)
class TestRelevanceReviewPacket:
    """One immutable composite proposal, citation, and evidence snapshot."""

    packet_id: str
    fingerprint: str
    captured_at_utc: str
    proposal_type: Literal["test_relevance"]
    component_name: str
    research_query: str
    consideration_id: str
    gap_id: str
    failure_mode_id: str
    failure_mode: str
    source_test_id: str
    consideration: str
    relevance_id: str
    explanation: str
    source_chunk_ids: tuple[str, ...]
    citation_status: Literal["valid"]
    requested_chunk_ids: tuple[str, ...]
    validated_chunk_ids: tuple[str, ...]
    rejected_chunk_ids: tuple[str, ...]
    evidence: tuple[ReviewEvidence, ...]
    provider: str
    model: str
    application_status: Literal["not_applied"]


@dataclass(frozen=True)
class RiskReviewPacket:
    """One immutable triage, rationale, citation, and evidence snapshot."""

    packet_id: str
    fingerprint: str
    captured_at_utc: str
    proposal_type: Literal["risk_rationale"]
    component_name: str
    research_query: str
    triage_proposal_id: str
    failure_mode: str
    triage_reason: str
    rationale_id: str
    parent_proposal_id: str
    rationale: str
    source_chunk_ids: tuple[str, ...]
    triage_citation_status: Literal["valid"]
    triage_requested_chunk_ids: tuple[str, ...]
    triage_validated_chunk_ids: tuple[str, ...]
    triage_rejected_chunk_ids: tuple[str, ...]
    rationale_citation_status: Literal["valid"]
    rationale_requested_chunk_ids: tuple[str, ...]
    rationale_validated_chunk_ids: tuple[str, ...]
    rationale_rejected_chunk_ids: tuple[str, ...]
    evidence: tuple[ReviewEvidence, ...]
    provider: str
    model: str
    application_status: Literal["not_applied"]


ReviewPacket = TestRelevanceReviewPacket | RiskReviewPacket


@dataclass(frozen=True)
class ReviewDecision:
    """One append-only, review-record-only human decision."""

    decision_id: str
    packet_id: str
    packet_fingerprint: str
    decision: ReviewDecisionValue
    reason_code: str
    note: str
    reviewer_display_name: str
    decided_at_utc: str
    effect: Literal["review_record_only"]


def build_test_relevance_review_packet(
    result: dict[str, Any],
    *,
    provider: str,
    model: str,
    captured_at: datetime | None = None,
) -> TestRelevanceReviewPacket | None:
    """Build a packet only from a final, valid, exactly matched citation."""
    proposal = result.get("test_relevance_proposal")
    consideration = result.get("test_coverage_consideration")
    if not isinstance(proposal, dict) or not isinstance(consideration, dict):
        return None

    validation = next(
        (
            item
            for item in result.get("citation_validations", [])
            if item.get("citation_id") == proposal.get("relevance_id")
        ),
        None,
    )
    if not isinstance(validation, dict) or validation.get("status") != "valid":
        return None

    proposal_ids = tuple(
        str(item).strip()
        for item in proposal.get("source_chunk_ids", [])
        if str(item).strip()
    )
    validated_ids = tuple(
        str(item).strip()
        for item in validation.get("validated_chunk_ids", [])
        if str(item).strip()
    )
    rejected_ids = tuple(
        str(item).strip()
        for item in validation.get("rejected_chunk_ids", [])
        if str(item).strip()
    )
    if not proposal_ids or proposal_ids != validated_ids or rejected_ids:
        return None

    matches_by_id = {
        str(match.get("chunk_id", "")).strip(): match
        for match in result.get("research_results", {}).get("dvpr", [])
        if str(match.get("chunk_id", "")).strip()
    }
    evidence: list[ReviewEvidence] = []
    for chunk_id in proposal_ids:
        match = matches_by_id.get(chunk_id)
        if match is None:
            return None
        metadata = match.get("metadata", {})
        evidence.append(
            ReviewEvidence(
                chunk_id=chunk_id,
                chunk_text=str(match.get("chunk_text", "")),
                file_name=str(metadata.get("file_name", "")),
                sheet_name=str(metadata.get("sheet_name", "")),
                row_number=str(metadata.get("row_number", "")),
                document_type=str(metadata.get("document_type", "")),
            )
        )

    captured = _utc_text(captured_at)
    payload = {
        "captured_at_utc": captured,
        "component_name": str(
            result.get("inputs", {}).get("component_name", "")
        ),
        "research_query": str(result.get("research_query", "")),
        "consideration": {
            key: str(consideration.get(key, ""))
            for key in (
                "consideration_id",
                "gap_id",
                "failure_mode_id",
                "failure_mode",
                "source_test_id",
                "consideration",
            )
        },
        "proposal": {
            "relevance_id": str(proposal.get("relevance_id", "")),
            "explanation": str(proposal.get("explanation", "")),
            "source_chunk_ids": proposal_ids,
        },
        "citation": {
            "status": "valid",
            "requested_chunk_ids": tuple(
                str(item).strip()
                for item in validation.get("requested_chunk_ids", [])
            ),
            "validated_chunk_ids": validated_ids,
            "rejected_chunk_ids": rejected_ids,
        },
        "evidence": [asdict(item) for item in evidence],
        "provider": provider.strip(),
        "model": model.strip(),
    }
    fingerprint = hashlib.sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    return TestRelevanceReviewPacket(
        packet_id=f"TRP-{fingerprint[:16]}",
        fingerprint=fingerprint,
        captured_at_utc=captured,
        proposal_type="test_relevance",
        component_name=payload["component_name"],
        research_query=payload["research_query"],
        consideration_id=payload["consideration"]["consideration_id"],
        gap_id=payload["consideration"]["gap_id"],
        failure_mode_id=payload["consideration"]["failure_mode_id"],
        failure_mode=payload["consideration"]["failure_mode"],
        source_test_id=payload["consideration"]["source_test_id"],
        consideration=payload["consideration"]["consideration"],
        relevance_id=payload["proposal"]["relevance_id"],
        explanation=payload["proposal"]["explanation"],
        source_chunk_ids=proposal_ids,
        citation_status="valid",
        requested_chunk_ids=payload["citation"]["requested_chunk_ids"],
        validated_chunk_ids=validated_ids,
        rejected_chunk_ids=rejected_ids,
        evidence=tuple(evidence),
        provider=payload["provider"],
        model=payload["model"],
        application_status="not_applied",
    )


def build_risk_review_packet(
    result: dict[str, Any],
    *,
    provider: str,
    model: str,
    captured_at: datetime | None = None,
) -> RiskReviewPacket | None:
    """Build a packet only when both risk citation gates match exactly."""
    triage = result.get("specialist_proposal")
    rationale = result.get("risk_rationale_proposal")
    if not isinstance(triage, dict) or not isinstance(rationale, dict):
        return None

    triage_id = str(triage.get("proposal_id", "")).strip()
    rationale_id = str(rationale.get("rationale_id", "")).strip()
    parent_id = str(rationale.get("parent_proposal_id", "")).strip()
    failure_mode = str(triage.get("failure_mode", "")).strip()
    triage_reason = str(triage.get("rationale", "")).strip()
    rationale_text = " ".join(
        str(rationale.get("rationale", "")).strip().split()
    )
    if (
        not triage_id
        or not rationale_id
        or parent_id != triage_id
        or not failure_mode
        or not triage_reason
        or not rationale_text
    ):
        return None

    validations = {
        str(item.get("citation_id", "")).strip(): item
        for item in result.get("citation_validations", [])
        if isinstance(item, dict)
    }
    triage_validation = validations.get(triage_id)
    rationale_validation = validations.get(rationale_id)
    if (
        not isinstance(triage_validation, dict)
        or triage_validation.get("status") != "valid"
        or not isinstance(rationale_validation, dict)
        or rationale_validation.get("status") != "valid"
    ):
        return None

    triage_ids = _clean_ids(triage.get("source_chunk_ids", []))
    triage_requested = _clean_ids(
        triage_validation.get("requested_chunk_ids", [])
    )
    triage_validated = _clean_ids(
        triage_validation.get("validated_chunk_ids", [])
    )
    triage_rejected = _clean_ids(
        triage_validation.get("rejected_chunk_ids", [])
    )
    rationale_ids = _clean_ids(rationale.get("source_chunk_ids", []))
    rationale_requested = _clean_ids(
        rationale_validation.get("requested_chunk_ids", [])
    )
    rationale_validated = _clean_ids(
        rationale_validation.get("validated_chunk_ids", [])
    )
    rationale_rejected = _clean_ids(
        rationale_validation.get("rejected_chunk_ids", [])
    )
    if (
        not triage_ids
        or triage_ids != triage_requested
        or triage_ids != triage_validated
        or triage_rejected
        or rationale_ids != rationale_requested
        or rationale_ids != rationale_validated
        or rationale_rejected
        or rationale_ids != triage_ids
    ):
        return None

    evidence = _evidence_from_matches(
        result.get("research_results", {}).get("dfmea", []),
        rationale_ids,
    )
    if evidence is None:
        return None

    captured = _utc_text(captured_at)
    payload = {
        "captured_at_utc": captured,
        "component_name": str(
            result.get("inputs", {}).get("component_name", "")
        ),
        "research_query": str(result.get("research_query", "")),
        "triage": {
            "proposal_id": triage_id,
            "failure_mode": failure_mode,
            "reason": triage_reason,
            "source_chunk_ids": triage_ids,
        },
        "rationale": {
            "rationale_id": rationale_id,
            "parent_proposal_id": parent_id,
            "text": rationale_text,
            "source_chunk_ids": rationale_ids,
        },
        "triage_citation": {
            "status": "valid",
            "requested_chunk_ids": triage_requested,
            "validated_chunk_ids": triage_validated,
            "rejected_chunk_ids": triage_rejected,
        },
        "rationale_citation": {
            "status": "valid",
            "requested_chunk_ids": rationale_requested,
            "validated_chunk_ids": rationale_validated,
            "rejected_chunk_ids": rationale_rejected,
        },
        "evidence": [asdict(item) for item in evidence],
        "provider": provider.strip(),
        "model": model.strip(),
    }
    fingerprint = hashlib.sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    return RiskReviewPacket(
        packet_id=f"RRP-{fingerprint[:16]}",
        fingerprint=fingerprint,
        captured_at_utc=captured,
        proposal_type="risk_rationale",
        component_name=payload["component_name"],
        research_query=payload["research_query"],
        triage_proposal_id=triage_id,
        failure_mode=payload["triage"]["failure_mode"],
        triage_reason=payload["triage"]["reason"],
        rationale_id=rationale_id,
        parent_proposal_id=parent_id,
        rationale=payload["rationale"]["text"],
        source_chunk_ids=rationale_ids,
        triage_citation_status="valid",
        triage_requested_chunk_ids=payload["triage_citation"][
            "requested_chunk_ids"
        ],
        triage_validated_chunk_ids=triage_validated,
        triage_rejected_chunk_ids=triage_rejected,
        rationale_citation_status="valid",
        rationale_requested_chunk_ids=payload["rationale_citation"][
            "requested_chunk_ids"
        ],
        rationale_validated_chunk_ids=rationale_validated,
        rationale_rejected_chunk_ids=rationale_rejected,
        evidence=tuple(evidence),
        provider=payload["provider"],
        model=payload["model"],
        application_status="not_applied",
    )


def record_review_decision(
    packet: ReviewPacket,
    existing: Sequence[ReviewDecision],
    *,
    decision: ReviewDecisionValue,
    reason_code: str,
    note: str = "",
    reviewer_display_name: str = "",
    decided_at: datetime | None = None,
) -> ReviewDecision:
    """Validate and create one decision without mutating the packet or history."""
    if any(item.packet_id == packet.packet_id for item in existing):
        raise ValueError("This review packet already has a decision")
    if decision not in REVIEW_REASON_CODES:
        raise ValueError("Unsupported review decision")

    clean_reason = reason_code.strip()
    if clean_reason not in REVIEW_REASON_CODES[decision]:
        raise ValueError("Reason code does not match the review decision")
    clean_note = " ".join(note.strip().split())
    if len(clean_note) > MAX_REVIEW_NOTE_CHARS:
        raise ValueError(
            f"Review note exceeds {MAX_REVIEW_NOTE_CHARS} characters"
        )
    if decision == "reject" and clean_reason == "other" and not clean_note:
        raise ValueError("A note is required for the 'other' rejection reason")

    decided = _utc_text(decided_at)
    event_hash = hashlib.sha256(
        (
            f"{packet.packet_id}|{packet.fingerprint}|{decision}|"
            f"{clean_reason}|{decided}"
        ).encode("utf-8")
    ).hexdigest()
    return ReviewDecision(
        decision_id=f"REV-{event_hash[:16]}",
        packet_id=packet.packet_id,
        packet_fingerprint=packet.fingerprint,
        decision=decision,
        reason_code=clean_reason,
        note=clean_note,
        reviewer_display_name=reviewer_display_name.strip(),
        decided_at_utc=decided,
        effect="review_record_only",
    )


def _clean_ids(values: Any) -> tuple[str, ...]:
    return tuple(
        str(item).strip()
        for item in (values or ())
        if str(item).strip()
    )


def _evidence_from_matches(
    matches: Any,
    source_chunk_ids: tuple[str, ...],
) -> list[ReviewEvidence] | None:
    matches_by_id = {
        str(match.get("chunk_id", "")).strip(): match
        for match in (matches or ())
        if isinstance(match, dict)
        and str(match.get("chunk_id", "")).strip()
    }
    evidence: list[ReviewEvidence] = []
    for chunk_id in source_chunk_ids:
        match = matches_by_id.get(chunk_id)
        if match is None:
            return None
        metadata = match.get("metadata", {})
        evidence.append(
            ReviewEvidence(
                chunk_id=chunk_id,
                chunk_text=str(match.get("chunk_text", "")),
                file_name=str(metadata.get("file_name", "")),
                sheet_name=str(metadata.get("sheet_name", "")),
                row_number=str(metadata.get("row_number", "")),
                document_type=str(metadata.get("document_type", "")),
            )
        )
    return evidence


def _utc_text(value: datetime | None) -> str:
    current = value or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc).isoformat()
