"""UI boundary tests for the session-only Risk Review interface."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path

import app
import orchestration.review as review_module
from orchestration import build_risk_review_packet


def risk_result():
    return {
        "inputs": {"component_name": "Front Rail Reinforcement"},
        "research_query": "Front Rail Reinforcement",
        "research_results": {
            "dfmea": [
                {
                    "chunk_id": "dfmea-chunk-1",
                    "chunk_text": "Historical flange tear-out at spot welds.",
                    "metadata": {
                        "file_name": "history.csv",
                        "sheet_name": "DFMEA",
                        "row_number": 7,
                        "document_type": "Historical DFMEA",
                    },
                }
            ]
        },
        "specialist_proposal": {
            "proposal_id": "FM-REVIEW-001",
            "failure_mode": "Historical flange tear-out",
            "rationale": (
                "Retrieved historical failure mode not present in "
                "deterministic draft"
            ),
            "source_chunk_ids": ["dfmea-chunk-1"],
        },
        "risk_rationale_proposal": {
            "rationale_id": "RR-FM-REVIEW-001",
            "parent_proposal_id": "FM-REVIEW-001",
            "rationale": (
                "The cited history may warrant engineering follow-up."
            ),
            "source_chunk_ids": ["dfmea-chunk-1"],
        },
        "citation_validations": [
            {
                "citation_id": "FM-REVIEW-001",
                "requested_chunk_ids": ["dfmea-chunk-1"],
                "validated_chunk_ids": ["dfmea-chunk-1"],
                "rejected_chunk_ids": [],
                "status": "valid",
            },
            {
                "citation_id": "RR-FM-REVIEW-001",
                "requested_chunk_ids": ["dfmea-chunk-1"],
                "validated_chunk_ids": ["dfmea-chunk-1"],
                "rejected_chunk_ids": [],
                "status": "valid",
            },
        ],
    }


def risk_packet():
    return build_risk_review_packet(
        risk_result(),
        provider="Injected test generator",
        model="fake-risk-rationale",
        captured_at=datetime(2026, 7, 28, tzinfo=timezone.utc),
    )


class FakeSessionState(dict):
    __getattr__ = dict.__getitem__
    __setattr__ = dict.__setitem__


class FakeStreamlit:
    def __init__(self, packet):
        self.session_state = FakeSessionState(
            agent_review_packets=[packet],
            agent_review_decisions=[],
            active_agent_review_packet_id=packet.packet_id,
            gemini_api_key="session-only-key",
            gemini_test_relevance_opt_in=True,
            gemini_test_relevance_result={"review": "session only"},
            gemini_test_relevance_status="generated",
            gemini_test_relevance_reason="",
            gemini_test_relevance_citation_status="valid",
        )
        self.messages = []
        self.radio_options = []
        self.button_labels = []

    def _record(self, value, *_args, **_kwargs):
        self.messages.append(str(value))

    subheader = _record
    caption = _record
    info = _record
    markdown = _record
    warning = _record
    write = _record
    success = _record
    code = _record

    def dataframe(self, value, **_kwargs):
        self.messages.append(value.to_string(index=False))

    def expander(self, label):
        self._record(label)
        return nullcontext()

    def selectbox(self, _label, options, index=0, **_kwargs):
        return options[index]

    def radio(self, _label, options, **_kwargs):
        self.radio_options = list(options)
        return options[0]

    def text_area(self, _label, **_kwargs):
        return ""

    def button(self, label, **_kwargs):
        self.button_labels.append(label)
        return False

    def divider(self):
        self._record("divider")

    def error(self, value):
        raise AssertionError(value)


def test_agent_review_renders_risk_packet_neutrally_with_shared_actions(
    monkeypatch,
):
    packet = risk_packet()
    fake = FakeStreamlit(packet)
    monkeypatch.setattr(app, "st", fake)
    monkeypatch.setattr(
        app,
        "component_inputs",
        lambda: {"engineer_name": "Self-entered reviewer"},
    )

    app.render_agent_review()

    rendered = "\n".join(fake.messages)
    assert "Risk Review proposal" in rendered
    assert "Not applied to DFMEA, risk ratings, actions, or exports" in rendered
    assert "Evidence Triage citation: valid" in rendered
    assert "Risk Rationale citation: valid" in rendered
    assert "Historical flange tear-out at spot welds." in rendered
    assert fake.radio_options == [
        "Accept for follow-up",
        "Reject proposal",
        "Defer review",
    ]
    assert "Record session decision" in fake.button_labels
    assert packet.application_status == "not_applied"


def test_shared_clear_removes_key_packets_and_decisions(monkeypatch):
    packet = risk_packet()
    fake = FakeStreamlit(packet)
    fake.session_state.agent_review_decisions = [object()]
    monkeypatch.setattr(app, "st", fake)

    app.clear_agent_review_session()

    assert fake.session_state.gemini_api_key == ""
    assert fake.session_state.gemini_test_relevance_result is None
    assert fake.session_state.agent_review_packets == []
    assert fake.session_state.agent_review_decisions == []
    assert fake.session_state.active_agent_review_packet_id == ""


def test_risk_review_state_has_no_export_or_logging_path():
    source = Path(app.__file__).read_text()
    workbook_source = source[
        source.index("def workbook_tables"):source.index("def build_report")
    ]
    report_source = source[
        source.index("def build_report"):source.index("def workbook_bytes")
    ]

    for forbidden in (
        "agent_review_packets",
        "agent_review_decisions",
        "gemini_api_key",
    ):
        assert forbidden not in workbook_source
        assert forbidden not in report_source

    review_source = Path(review_module.__file__).read_text().lower()
    for forbidden in (
        "import logging",
        "print(",
        "streamlit",
        ".to_csv(",
        ".to_excel(",
        ".add_chunks(",
        ".upsert_document(",
    ):
        assert forbidden not in review_source
