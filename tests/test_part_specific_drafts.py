"""Drafts must reflect the part's inputs and the prior records behind them."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ["RAG_FORCE_FALLBACK_EMBEDDER"] = "1"

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import pandas as pd
import pytest

import app
from logic import history
from logic.triggers import crash_load_cases, find_trigger
from rag.loader import chunk_dataframe_rows
from rag.store import VectorStore

FRONT, REAR, ROOF, SHOCK, BATTERY = (
    "Front Rail Reinforcement",
    "Rear Floor Crossmember Reinforcement",
    "Roof Rail Reinforcement",
    "Shock Tower Reinforcement",
    "Underbody Battery Mounting Bracket",
)


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    store = VectorStore(tmp_path / "vs")
    monkeypatch.setattr(app, "get_rag_store", lambda: store)
    app.seed_knowledge_base(store)
    return store


def _draft(part):
    inputs = app.PART_EXAMPLES[part] if isinstance(part, str) else part
    failures, tests = app.prior_records()
    dfmea = app.generate_dfmea(inputs, failures)
    return dfmea, app.generate_dvp(dfmea, {}, failures, tests), inputs


def _row(dfmea, text):
    rows = dfmea[dfmea["Potential Failure Mode"].str.contains(text, regex=False)]
    assert len(rows) == 1, rows["Potential Failure Mode"].tolist()
    return rows.iloc[0]


def _tests(dvp, row):
    return dvp[dvp["Linked Failure Mode ID"] == row["Failure Mode ID"]]


# ------------------------------------------------------------------- Triggers
@pytest.mark.parametrize(
    "text, terms, expected",
    [
        ("No welds", ["weld"], False),
        ("no welds or structural adhesive", ["adhesive"], False),
        ("without structural adhesive", ["adhesive"], False),
        ("Not exposed to corrosion", ["corrosion"], False),
        ("non-welded", ["weld"], False),
        ("No adhesive, spot welds", ["weld"], True),
        ("no adhesive but corrosion exposure", ["corrosion"], True),
        ("no margin on crash load path", ["crash"], True),
        ("does not meet fatigue target", ["fatigue"], True),
        ("no welds. Spot weld added later", ["weld"], True),
        ("notable weld distortion", ["weld"], True),
        ("No weld penetration", ["weld"], True),
        ("No crash margin", ["crash"], True),
        ("No fatigue life margin", ["fatigue"], True),
        ("No corrosion protection", ["corrosion"], True),
        ("no stiffness", ["stiffness"], True),
        ("no load path to the sill", ["load path"], True),
        ("no spot welds used on this part", ["weld"], False),
        ("no corrosion exposure", ["corrosion"], False),
    ],
)
def test_ruled_out_terms_do_not_trigger(text, terms, expected):
    assert bool(find_trigger({"known_design_concerns": text}, terms)) is expected


def test_ruled_out_inputs_draft_no_matching_failures():
    dfmea, _, _ = _draft(
        {"component_name": "Hood hinge", "known_design_concerns": "No crash load. No welds. No adhesive. Not exposed to corrosion."}
    )
    assert dfmea["Potential Failure Mode"].tolist() == ["Dimensional variation during body build"]


@pytest.mark.parametrize(
    "text, cases",
    [
        ("Frontal impact, offset impact", ["frontal impact"]),
        ("Rear impact, road durability", ["rear impact"]),
        ("Pole impact and roof crush", ["roof crush", "side impact"]),
        ("Pothole impact, stone impact", []),
        ("no rear impact", []),
    ],
)
def test_crash_load_cases(text, cases):
    assert crash_load_cases({"load_cases": text}) == cases


@pytest.mark.parametrize(
    "part, case",
    [(REAR, "rear impact"), (ROOF, "roof crush"), (SHOCK, app.CRASH_CASE_UNKNOWN), (BATTERY, app.CRASH_CASE_UNKNOWN)],
)
def test_crash_row_and_test_name_the_parts_own_load_case(part, case):
    dfmea, dvp, _ = _draft(part)
    row = _row(dfmea, "Crash load-path")
    assert row["Potential Failure Mode"].endswith(f"({case})")
    assert _tests(dvp, row)["Recommended Validation Test"].str.endswith(f"({case})").all()
    assert not dvp["Recommended Validation Test"].str.contains("Front").any()


# -------------------------------------------------------------- Prior records
def test_same_part_record_replaces_the_generic_row_and_brings_its_test():
    dfmea, dvp, _ = _draft(REAR)
    row = _row(dfmea, "Fatigue crack at formed radius")
    assert row["Draft Basis"] == history.SAME_PART
    assert row["Potential Cause / Mechanism"].startswith("3.5 mm radius")
    assert row["Recommended Action"].startswith("Check whether the P1 Rear Floor Crossmember action applies here")
    test = _tests(dvp, row).iloc[0]
    assert test["Recommended Validation Test"] == "Component durability test with strain-gauged radius"
    assert test["Acceptance Criteria"].startswith("Prior program criterion, to confirm for this part")
    assert test["Acceptance Criteria Status"] == "Target Required"


def test_same_part_record_the_rules_missed_is_added():
    dfmea, _, _ = _draft(ROOF)
    row = _row(dfmea, "Roof ditch wrinkle")
    assert row["Draft Basis"] == history.SAME_PART
    assert row["Risk Category"] == "Stamping / Formability"
    assert row[["Severity", "Occurrence", "Detection"]].tolist() == [5, 5, 3]


def test_other_part_experience_is_added_without_changing_ratings():
    plain = _row(app.generate_dfmea(app.PART_EXAMPLES[ROOF]), "Fatigue crack at formed radius")
    row = _row(_draft(ROOF)[0], "Fatigue crack at formed radius")
    ratings = ["Severity", "Occurrence", "Detection"]
    assert row["Draft Basis"] == history.RULES_WITH_PRIOR
    assert row[ratings].tolist() == plain[ratings].tolist()
    assert "Prior cause on P1 Rear Floor Crossmember" in row["Potential Cause / Mechanism"]


def test_other_part_failure_is_raised_only_for_a_shared_trait():
    leak = "Water leak path at crossmember joint"
    row = _row(_draft(BATTERY)[0], leak)
    assert row["Draft Basis"] == history.OTHER_PART
    assert "battery interface" in row["Notes / Rationale"]
    assert leak not in _draft(ROOF)[0]["Potential Failure Mode"].tolist()


def test_high_severity_prior_test_is_topped_up_to_cae_and_physical():
    dfmea, dvp, _ = _draft(ROOF)
    types = " ".join(_tests(dvp, _row(dfmea, "Roof crush resistance"))["Validation Type"])
    assert "CAE" in types and "Physical" in types


def test_weld_failure_at_a_flange_does_not_get_corrosion_tests():
    dfmea, dvp, _ = _draft(FRONT)
    tests = _tests(dvp, _row(dfmea, "Spot weld fatigue at rail flange"))
    assert not tests["Recommended Validation Test"].str.contains("Corrosion|E-coat").any()


@pytest.mark.parametrize("part", [FRONT, REAR, ROOF, SHOCK, BATTERY])
def test_rows_cite_the_exact_record_they_came_from(part, store):
    dfmea, dvp, inputs = _draft(part)
    lessons = app.generate_lessons(dfmea)
    grounded = app.ground_with_rag(dfmea, dvp, lessons, inputs)[:2]
    for before, after in zip((dfmea, dvp), grounded):
        pinned = before["Draft Basis"].isin(history.PINNED_BASES)
        assert pinned.any()
        assert after.loc[pinned, "Source Chunk ID"].tolist() == before.loc[pinned, "Source Chunk ID"].tolist()
        assert after.loc[pinned, "Source File"].ne("").all()

    store.delete_collection()
    cleared = app._mark_frame_as_rag_fallback(grounded[0])
    from_prior = cleared["Draft Basis"].isin([history.SAME_PART, history.OTHER_PART])
    assert cleared.loc[from_prior, "Source Type"].eq("Prior record (no longer indexed)").all()


def test_example_parts_no_longer_share_most_causes():
    causes = [set(_draft(part)[0]["Potential Cause / Mechanism"]) for part in app.PART_EXAMPLES]
    assert len(set.intersection(*causes)) <= 4


def test_without_prior_records_the_rules_still_draft(store):
    store.delete_collection()
    dfmea, dvp, _ = _draft(FRONT)
    assert dfmea["Draft Basis"].eq(history.RULES_ONLY).all()
    assert not dvp.empty


# ------------------------------------------------------------ Record handling
RECORD = {
    "Component": "P3 Front Rail", "Failure Mode": "Tow hook tear-out", "Effect": "Loss of towing",
    "Cause": "Thin local gauge", "Recommended Action": "Added doubler", "Severity": 7,
    "Occurrence": 3, "Detection": 4, "Failure Mode ID": "X-1",
}


def _records(**changes):
    frame = pd.DataFrame([{**RECORD, **changes}]).astype(str)
    return history.failure_records(chunk_dataframe_rows(frame, "u.xlsx", "S", "Historical DFMEA", "Unknown"))


def test_incomplete_or_invalid_records_are_not_drafted():
    assert len(_records()) == 1
    assert _records(Severity="7.0")[0]["severity"] == 7
    assert _records(Severity=11) == []
    assert _records(Severity="high") == []
    assert _records(Cause="") == []


def test_record_text_may_span_lines_and_contain_colons():
    record = _records(Cause="Thin gauge: see report\nsecond line")[0]
    assert record["cause"] == "Thin gauge: see report second line"


TEST = {"linked_failure_mode_id": "X-1", "linked_failure_mode": "tow hook  Tear-out", "test": "Pull test"}


@pytest.mark.parametrize(
    "changes, expected",
    [
        ({}, True),
        ({"component": "P3 Front Rail Reinforcement"}, True),
        ({"program": "P3"}, True),
        ({"linked_failure_mode": "Something else"}, False),
        ({"linked_failure_mode_id": "X-2"}, False),
        ({"component": "P3 Roof Rail"}, False),
        ({"component": "P4 Front Rail"}, False),
        ({"program": "P4"}, False),
    ],
)
def test_prior_tests_must_come_from_the_same_origin(changes, expected):
    failure = _records()[0]
    assert bool(history.tests_for_failure(failure, [{**TEST, **changes}], [failure])) is expected


def test_unlabeled_test_is_not_reused_when_it_fits_two_parts():
    front, roof = _records()[0], _records(Component="P3 Roof Rail")[0]
    assert history.tests_for_failure(front, [TEST], [front]) == [TEST]
    assert history.tests_for_failure(front, [TEST], [front, roof]) == []
    labeled = {**TEST, "component": "P3 Front Rail"}
    assert history.tests_for_failure(front, [labeled], [front, roof]) == [labeled]


@pytest.mark.parametrize(
    "first, second, expected",
    [
        (FRONT, "P1 Front Rail Reinforcement", True),
        ("B-Pillar Reinforcement", "P2 B Pillar", True),
        (BATTERY, "P1 Underbody Bracket", False),
        ("Dash Panel Crossmember", "Battery Tray Crossmember", False),
        (FRONT, "P1 Roof Rail Reinforcement", False),
        ("", "", False),
    ],
)
def test_same_part_family(first, second, expected):
    assert history.same_part_family(first, second) is expected


# --------------------------------------------------- Newer joints and materials
def test_mixed_material_casting_gets_its_own_failures_and_tests():
    dfmea, dvp, _ = _draft(
        {
            "component_name": "Aluminum die cast node",
            "material": "A356 aluminum casting",
            "joining_method": "Self-piercing rivets to steel rail",
        }
    )
    for text in ("Self-piercing rivet", "Casting porosity", "Galvanic corrosion"):
        assert len(_tests(dvp, _row(dfmea, text))) == 1
    assert not dfmea["Potential Failure Mode"].str.contains("weld", case=False).any()


def test_spring_is_not_mistaken_for_a_rivet():
    dfmea, _, _ = _draft({"component_name": "Spring seat", "material": "Mild steel"})
    assert not dfmea["Potential Failure Mode"].str.contains("rivet").any()
