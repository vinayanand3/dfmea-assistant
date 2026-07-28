"""Focused regressions for the private Agentic Preview UI."""

from __future__ import annotations

from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import app
from streamlit.testing.v1 import AppTest


def test_one_sidebar_generate_action_enables_review_controls(
    monkeypatch,
):
    monkeypatch.setenv("RAG_FORCE_FALLBACK_EMBEDDER", "1")
    monkeypatch.setenv(
        "AGENTIC_TEST_RELEVANCE_GEMINI_ENABLED",
        "1",
    )
    monkeypatch.setenv(
        "AGENTIC_RISK_RATIONALE_GEMINI_ENABLED",
        "1",
    )

    test_app = AppTest.from_file(
        str(Path(app.__file__)),
        default_timeout=60,
    ).run()
    key_input = next(
        item
        for item in test_app.text_input
        if item.label == "Gemini API key"
    )
    key_input.set_value("offline-placeholder").run(timeout=60)
    for consent in test_app.checkbox:
        if "opt in to send" in consent.label:
            consent.check().run(timeout=60)

    sidebar_generate = next(
        button
        for button in test_app.sidebar.button
        if button.label == "Generate Drafts"
    )
    sidebar_generate.click().run(timeout=60)

    review_buttons = {
        button.label: button
        for button in test_app.button
        if button.label
        in {
            "Generate review-only relevance",
            "Generate Risk Review packet",
        }
    }
    assert test_app.session_state["last_generated"] is True
    assert len(test_app.session_state["dfmea_df"]) > 0
    assert len(test_app.session_state["dvp_df"]) > 0
    assert review_buttons["Generate review-only relevance"].disabled is False
    assert review_buttons["Generate Risk Review packet"].disabled is False
    assert not list(test_app.exception)


class FakeSessionState(dict):
    __getattr__ = dict.__getitem__
    __setattr__ = dict.__setitem__


class ReviewInventoryStreamlit:
    def __init__(self, packets):
        self.session_state = FakeSessionState(
            agent_review_packets=packets,
            agent_review_decisions=[],
            active_agent_review_packet_id=packets[-1].packet_id,
        )
        self.messages = []
        self.selectboxes = []
        self.selected_options = {}

    def _record(self, value, *_args, **_kwargs):
        self.messages.append(str(value))

    subheader = _record
    caption = _record
    info = _record
    markdown = _record

    def selectbox(
        self,
        label,
        options,
        index=0,
        format_func=None,
        **_kwargs,
    ):
        formatted_options = [
            format_func(option) if format_func else option
            for option in options
        ]
        self.selectboxes.append((label, formatted_options))
        self.selected_options[label] = options[index]
        return options[index]

    def radio(self, _label, options, **_kwargs):
        return options[0]

    def text_area(self, _label, **_kwargs):
        return ""

    def button(self, _label, **_kwargs):
        return False

    def divider(self):
        return None

    def expander(self, _label):
        return nullcontext()


def test_agent_review_inventory_identifies_both_packet_types(
    monkeypatch,
):
    test_packet = SimpleNamespace(
        packet_id="test-packet-1",
        proposal_type="test_relevance",
        source_test_id="TEST-001",
        gap_id="GAP-001",
    )
    risk_packet = SimpleNamespace(
        packet_id="risk-packet-1",
        proposal_type="risk_rationale",
        failure_mode="Historical flange tear-out",
    )
    fake = ReviewInventoryStreamlit([test_packet, risk_packet])
    monkeypatch.setattr(app, "st", fake)
    monkeypatch.setattr(
        app,
        "render_test_relevance_review_packet",
        lambda _packet: None,
    )
    monkeypatch.setattr(
        app,
        "render_risk_review_packet",
        lambda _packet: None,
    )
    monkeypatch.setattr(
        app,
        "component_inputs",
        lambda: {"engineer_name": ""},
    )

    app.render_agent_review()

    assert "2 review packet(s) in this session" in "\n".join(fake.messages)
    assert "1 Test Relevance, 1 Risk Review" in "\n".join(fake.messages)
    packet_selector = next(
        item
        for item in fake.selectboxes
        if item[0] == "Review packet (2 available)"
    )
    assert any(
        "Test Relevance" in option for option in packet_selector[1]
    )
    assert any("Risk Review" in option for option in packet_selector[1])
    assert (
        fake.selected_options["Review packet (2 available)"]
        == risk_packet.packet_id
    )
