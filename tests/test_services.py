"""Regression tests for the extracted deterministic service boundary."""

from __future__ import annotations

import json
from pathlib import Path

import app
from services import (
    generate_dfmea,
    generate_dvp,
    generate_gap_analysis,
    generate_lessons,
    generate_traceability,
    recalculate_dfmea_derived_fields,
)


REPO = Path(__file__).resolve().parent.parent


def test_app_keeps_service_api_compatibility():
    assert app.generate_dfmea is generate_dfmea
    assert app.generate_dvp is generate_dvp
    assert app.generate_traceability is generate_traceability
    assert app.generate_gap_analysis is generate_gap_analysis
    assert app.generate_lessons is generate_lessons
    assert app.recalculate_dfmea_derived_fields is recalculate_dfmea_derived_fields


def test_services_run_without_streamlit_session_state():
    path = REPO / "examples" / "parts" / "rear_floor_crossmember_reinforcement.json"
    inputs = {key: str(value) for key, value in json.loads(path.read_text()).items()}

    dfmea = generate_dfmea(inputs)
    dvpr = generate_dvp(dfmea, {"demo_gap_mode": True})
    traceability = generate_traceability(dfmea, dvpr)
    gaps = generate_gap_analysis(traceability)
    lessons = generate_lessons(dfmea)

    assert dfmea["Failure Mode ID"].is_unique
    assert dvpr["Test ID"].is_unique
    assert len(traceability) == len(dfmea)
    assert not gaps.empty
    assert not lessons.empty
