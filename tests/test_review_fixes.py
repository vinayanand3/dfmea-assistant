"""Regression tests for results that could mislead an engineer."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ["RAG_FORCE_FALLBACK_EMBEDDER"] = "1"

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

import app
from rag.store import VectorStore

FRONT, ROOF = "Front Rail Reinforcement", "Roof Rail Reinforcement"


@pytest.fixture(autouse=True)
def isolated_store(tmp_path, monkeypatch):
    store = VectorStore(tmp_path / "vs")
    monkeypatch.setattr(app, "get_rag_store", lambda: store)
    return store


# ------------------------------------------------------------ Action Priority
# (severity, occurrence, detection) band -> expected letter, one line per severity and occurrence band.
AP_EXPECTED = """
9-10 8-10 H H H H
9-10 6-7  H H H H
9-10 4-5  H H H M
9-10 2-3  H M L L
9-10 1-1  L L L L
7-8  8-10 H H H H
7-8  6-7  H H H M
7-8  4-5  H M M M
7-8  2-3  M M L L
7-8  1-1  L L L L
4-6  8-10 H H M M
4-6  6-7  M M M L
4-6  4-5  M L L L
4-6  2-3  L L L L
4-6  1-1  L L L L
2-3  8-10 M M L L
2-3  6-7  L L L L
2-3  4-5  L L L L
2-3  2-3  L L L L
2-3  1-1  L L L L
1-1  1-10 L L L L
"""


def _span(text):
    low, high = map(int, text.split("-"))
    return range(low, high + 1)


def test_action_priority_matches_the_table_for_all_1000_combinations():
    checked = set()
    for line in AP_EXPECTED.strip().splitlines():
        severity, occurrence, *letters = line.split()
        for detection, expected in zip(("7-10", "5-6", "2-4", "1-1"), letters):
            for s in _span(severity):
                for o in _span(occurrence):
                    for d in _span(detection):
                        assert app.aiag_vda_action_priority(s, o, d) == expected, (s, o, d)
                        checked.add((s, o, d))
    assert len(checked) == 1000


@pytest.mark.parametrize("ratings", [(0, 5, 5), (5, 11, 5), (5, 5, 0)])
def test_action_priority_rejects_out_of_range_ratings(ratings):
    with pytest.raises(ValueError):
        app.aiag_vda_action_priority(*ratings)


# ------------------------------------------------------------------- Coverage
@pytest.fixture()
def crash():
    """The crash failure mode with one approved CAE + physical test."""
    dfmea = app.generate_dfmea(app.PART_EXAMPLES[FRONT])
    dfmea = dfmea[dfmea["Risk Category"] == "Crash / Safety"]
    dvp = app.generate_dvp(dfmea).assign(**{"Acceptance Criteria Status": "Approved"})
    assert len(dvp) == 1
    return dfmea, dvp


def _coverage(dfmea, dvp):
    return app.generate_traceability(dfmea, dvp).iloc[0]


PASSED = {"Pass / Fail": "Pass", "Validation Status": "Passed", "Evidence Link": "report-1"}


@pytest.mark.parametrize(
    "changes, status, score",
    [
        ({}, "Planned", 70),
        (PASSED, "Covered", 100),
        ({**PASSED, "Evidence Link": ""}, "Planned", 70),
        ({"Evidence Link": "report-1"}, "Planned", 70),
        ({"Pass / Fail": "Fail", "Evidence Link": "report-1"}, "Failed", 0),
        ({"Validation Status": "Failed", "Evidence Link": "report-1"}, "Failed", 0),
        ({**PASSED, "Validation Status": "Failed"}, "Failed", 0),
        ({**PASSED, "Engineer Decision": "Reject"}, "Gap", 0),
        ({**PASSED, "Approval Status": "Rejected"}, "Gap", 0),
        ({**PASSED, "Pass / Fail": "Waived"}, "Gap", 0),
        ({"Validation Status": "Proposed"}, "Proposed Coverage", 70),
        ({"Validation Status": "Proposed", "Engineer Decision": "Reject"}, "Gap", 0),
        ({"Pass / Fail": None, "Evidence Link": None}, "Planned", 70),
    ],
)
def test_coverage_follows_test_results_and_decisions(crash, changes, status, score):
    dfmea, dvp = crash
    row = _coverage(dfmea, dvp.assign(**changes))
    assert (row["Coverage Status"], row["Coverage Score"]) == (status, score)


def test_one_failed_test_outweighs_a_passed_one(crash):
    dfmea, dvp = crash
    passed = dvp.assign(**PASSED)
    failed = dvp.assign(**{"Test ID": "TEST-099", "Pass / Fail": "Fail"})
    row = _coverage(dfmea, pd.concat([passed, failed], ignore_index=True))
    assert row["Coverage Status"] == "Failed"
    assert "TEST-099" in row["Coverage Reason"]


def test_all_tests_must_pass_but_proposals_do_not_block_coverage(crash):
    dfmea, dvp = crash
    passed = dvp.assign(**PASSED)
    planned = dvp.assign(**{"Test ID": "TEST-099"})
    proposed = planned.assign(**{"Validation Status": "Proposed"})
    assert _coverage(dfmea, pd.concat([passed, planned], ignore_index=True))["Coverage Status"] == "Planned"
    assert _coverage(dfmea, pd.concat([passed, proposed], ignore_index=True))["Coverage Status"] == "Covered"


def test_failed_and_planned_tests_appear_in_gap_analysis(crash):
    dfmea, dvp = crash
    failed = app.generate_gap_analysis(app.generate_traceability(dfmea, dvp.assign(**{"Pass / Fail": "Fail"})))
    planned = app.generate_gap_analysis(app.generate_traceability(dfmea, dvp))
    covered = app.generate_gap_analysis(app.generate_traceability(dfmea, dvp.assign(**PASSED)))
    assert failed.iloc[0][["Gap Type", "Priority", "Gap Status"]].tolist() == ["Failed Validation Test", "High", "Open"]
    assert planned.iloc[0][["Gap Type", "Gap Status"]].tolist() == ["Validation Not Yet Proven", "In Progress"]
    assert covered.empty


# ------------------------------------------------------------------ LLM links
def _enrich(monkeypatch, linked):
    test = {
        "linked_failure_mode": linked,
        "test": "Slow strain rate test",
        "objective": "Check cracking",
        "acceptance_criteria": "No cracks",
        "source_chunk_ids": [],
    }
    monkeypatch.setattr(app, "generate_llm_enrichment", lambda prompt, ids: ([], [test], []))
    inputs = app.PART_EXAMPLES[FRONT]
    dfmea = app.generate_dfmea(inputs)
    dfmea, dvp, notes = app.apply_llm_enrichment(dfmea, app.generate_dvp(dfmea), inputs)
    return dfmea, dvp, dvp.iloc[-1], notes


def test_unmatched_llm_test_stays_unlinked_and_is_flagged(monkeypatch):
    dfmea, dvp, row, notes = _enrich(monkeypatch, "Hydrogen embrittlement")
    assert row["Linked Failure Mode ID"] == ""
    assert row["Linked Failure Mode"] == "Hydrogen embrittlement"
    assert row["Requirement ID"] == "" and row["Function ID"] == ""
    assert "no matching failure mode" in row["Reason for Human Review"]
    assert any("Hydrogen embrittlement" in note for note in notes)

    trace = app.generate_traceability(dfmea, dvp)
    assert not trace["Linked Test IDs"].str.contains(row["Test ID"]).any()
    gaps = app.augment_gap_analysis(app.generate_gap_analysis(trace), dfmea, dvp, pd.DataFrame())
    unlinked = gaps[gaps["Gap Type"] == "DVP&R test without linked DFMEA risk"]
    assert len(unlinked) == 1 and row["Test ID"] in unlinked.iloc[0]["Gap Description"]


def test_matching_llm_test_links_despite_case_and_spacing(monkeypatch):
    dfmea, _, row, notes = _enrich(monkeypatch, "  spot WELD  fatigue ")
    expected = dfmea.loc[dfmea["Potential Failure Mode"] == "Spot weld fatigue", "Failure Mode ID"].item()
    assert row["Linked Failure Mode ID"] == expected
    assert notes == []


# ---------------------------------------------------------- Drafts vs. inputs
@pytest.fixture()
def ui(tmp_path, monkeypatch):
    monkeypatch.setenv("VECTOR_DB_PATH", str(tmp_path / "ui"))
    return AppTest.from_file(str(REPO / "app.py"), default_timeout=60).run()


def _click(ui, label):
    next(button for button in ui.button if button.label == label).click()
    ui.run()
    assert not ui.exception


def _load(ui, part):
    ui.selectbox(key="component_tab_part_label").set_value(part).run()
    _click(ui, "Load Part")


def _report(ui):
    return next(m.value for m in ui.markdown if m.value.startswith("# BIW DFMEA-DVP&R Pilot Report"))


def _stale(ui):
    return [w.value for w in ui.warning if "drafts were generated for" in w.value]


def test_export_names_the_part_the_drafts_were_made_for(ui):
    _load(ui, FRONT)
    _click(ui, "Generate Drafts")
    assert _stale(ui) == []

    _load(ui, ROOF)
    assert f"Component name: {FRONT}" in _report(ui)
    assert ROOF not in _report(ui)
    assert len(_stale(ui)) == 1 and FRONT in _stale(ui)[0]

    _click(ui, "Generate DVP&R")  # must not adopt the new part for the old DFMEA
    assert set(ui.session_state["dvp_df"]["Item"]) == {FRONT}
    assert f"Component name: {FRONT}" in _report(ui)

    _click(ui, "Restore the drafts' inputs")
    assert ui.session_state["component_name"] == FRONT
    assert _stale(ui) == []


def test_regenerating_adopts_the_new_part(ui):
    _load(ui, FRONT)
    _click(ui, "Generate Drafts")
    _load(ui, ROOF)
    _click(ui, "Generate Drafts")
    assert _stale(ui) == []
    assert f"Component name: {ROOF}" in _report(ui)
    assert set(ui.session_state["dfmea_df"]["Item"]) == {ROOF}


def test_engineer_name_does_not_outdate_drafts(ui):
    _load(ui, FRONT)
    _click(ui, "Generate Drafts")
    ui.text_input(key="engineer_name").set_value("A. Reviewer").run()
    assert _stale(ui) == []
    assert "Engineer name: A. Reviewer" in _report(ui)
