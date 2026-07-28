"""Deterministic DVP&R generation services."""

from typing import Any

import pandas as pd

from .common import empty_df
from .risk import human_review_reason, review_required
from .schemas import DVP_COLUMNS, RAG_FALLBACK_LABEL

def validation_profile(test: str, validation_type: str) -> dict[str, str]:
    text = f"{test} {validation_type}".lower()
    if "crash" in text:
        return {
            "Validation Level": "Subsystem / Vehicle",
            "Test Method / Procedure": "Crash CAE correlation and physical crash validation procedure",
            "Test Standard Reference": "FMVSS / internal crash procedure CR-BIW-001 (synthetic ref)",
            "Test Stage": "DV",
            "Build Phase": "Alpha",
            "Sample Size": "1 CAE model + 1 vehicle or subsystem build",
            "Test Duration / Cycles": "One crash event with pre and post-test teardown",
            "Test Conditions": "Representative regulated or internal crash load case",
        }
    if "durability" in text or "fatigue" in text:
        return {
            "Validation Level": "Component",
            "Test Method / Procedure": "CAE durability review plus physical durability schedule",
            "Test Standard Reference": "TS-DUR-BIW-014 durability schedule (synthetic ref)",
            "Test Stage": "DV",
            "Build Phase": "Beta",
            "Sample Size": "3 components minimum",
            "Test Duration / Cycles": "Program durability target cycles",
            "Test Conditions": "Representative road load and body torsion inputs",
        }
    if "weld" in text or "nugget" in text:
        return {
            "Validation Level": "Coupon",
            "Test Method / Procedure": "Weld destruct, peel, nugget, and teardown inspection",
            "Test Standard Reference": "WS-JOIN-003 weld quality standard (synthetic ref)",
            "Test Stage": "DV / PV",
            "Build Phase": "Alpha",
            "Sample Size": "10 weld coupons or representative body joints",
            "Test Duration / Cycles": "Per weld validation plan",
            "Test Conditions": "Nominal and boundary process window",
        }
    if "corrosion" in text or "e-coat" in text:
        return {
            "Validation Level": "Component",
            "Test Method / Procedure": "Corrosion cycle test and coating section review",
            "Test Standard Reference": "TS-COR-021 cyclic corrosion procedure (synthetic ref)",
            "Test Stage": "DV / PV",
            "Build Phase": "Beta",
            "Sample Size": "3 components minimum",
            "Test Duration / Cycles": "Program corrosion cycle target",
            "Test Conditions": "Underbody splash, salt, and humidity exposure",
        }
    if "dimensional" in text:
        return {
            "Validation Level": "Subsystem",
            "Test Method / Procedure": "Body build dimensional measurement study",
            "Test Standard Reference": "DIM-BUILD-007 body dimensional procedure (synthetic ref)",
            "Test Stage": "PV",
            "Build Phase": "Alpha",
            "Sample Size": "10 builds or measurement events",
            "Test Duration / Cycles": "Build event duration",
            "Test Conditions": "Representative fixture, locator, and joining process",
        }
    if "forming" in text or "thickness" in text:
        return {
            "Validation Level": "Component",
            "Test Method / Procedure": "Forming simulation and tryout thickness inspection",
            "Test Standard Reference": "FORM-TRY-002 tryout inspection procedure (synthetic ref)",
            "Test Stage": "Virtual / CAE",
            "Build Phase": "Concept",
            "Sample Size": "3 tryout parts minimum",
            "Test Duration / Cycles": "Die tryout event",
            "Test Conditions": "Nominal and boundary material lot conditions",
        }
    if "modal" in text or "stiffness" in text:
        return {
            "Validation Level": "Subsystem",
            "Test Method / Procedure": "Modal analysis and local stiffness test",
            "Test Standard Reference": "NVH-MOD-005 modal test procedure (synthetic ref)",
            "Test Stage": "DV",
            "Build Phase": "Beta",
            "Sample Size": "1 body structure or subsystem",
            "Test Duration / Cycles": "Modal sweep and stiffness measurement",
            "Test Conditions": "Representative body boundary conditions",
        }
    return {
        "Validation Level": "Component",
        "Test Method / Procedure": "Engineering validation procedure to be defined",
        "Test Standard Reference": "TBD - assign approved internal test standard",
        "Test Stage": "DV",
        "Build Phase": "Alpha",
        "Sample Size": "TBD",
        "Test Duration / Cycles": "TBD",
        "Test Conditions": "Representative engineering condition",
    }


def dvp_row(
    dfmea_row_data: pd.Series,
    test: str,
    validation_type: str,
    objective: str,
    criteria: str,
    team: str,
    notes: str,
    validation_status: str = "Planned",
    pass_fail: str = "Not Run",
    test_id: str = "",
) -> dict[str, Any]:
    severity = int(dfmea_row_data.get("Severity", 0) or 0)
    ap = str(dfmea_row_data.get("Action Priority", "Low"))
    confidence = float("nan")
    source_type = "Rules-based draft"
    reason = human_review_reason(severity, ap, confidence, source_type)
    profile = validation_profile(test, validation_type)
    requirement_target = str(dfmea_row_data.get("Requirement Target", ""))
    criteria_status = "Target Required" if not requirement_target or requirement_target.startswith("TBD") else "Draft"
    return {
        "Test ID": test_id,
        "Item": dfmea_row_data.get("Item", ""),
        "Function ID": dfmea_row_data.get("Function ID", ""),
        "Function": dfmea_row_data.get("Function", ""),
        "Requirement ID": dfmea_row_data.get("Requirement ID", "REQ-GEN-001"),
        "Requirement": dfmea_row_data.get("Requirement", ""),
        "Requirement Target": requirement_target,
        "Requirement Source": dfmea_row_data.get("Requirement Source", ""),
        "Linked Failure Mode ID": dfmea_row_data.get("Failure Mode ID", ""),
        "Linked Failure Mode": dfmea_row_data.get("Potential Failure Mode", ""),
        "Recommended Validation Test": test,
        "Validation Type": validation_type,
        "Validation Level": profile["Validation Level"],
        "Test Objective": objective,
        "Test Method / Procedure": profile["Test Method / Procedure"],
        "Test Standard Reference": profile["Test Standard Reference"],
        "Test Stage": profile["Test Stage"],
        "Build Phase": profile["Build Phase"],
        "Sample Size": profile["Sample Size"],
        "Test Duration / Cycles": profile["Test Duration / Cycles"],
        "Test Conditions": profile["Test Conditions"],
        "Acceptance Criteria": criteria,
        "Acceptance Criteria Status": criteria_status,
        "Planned Start Date": "",
        "Planned Completion Date": "",
        "Actual Completion Date": "",
        "Actual Result": "",
        "Pass / Fail": pass_fail,
        "Issue ID": "",
        "Evidence Link": "",
        "Validation Status": validation_status,
        "Responsible Team": team,
        "Test Owner": "",
        "Notes": notes,
        "AI Suggestion ID": "",
        "AI Confidence Score": confidence,
        "Source Type": source_type,
        "Source Strength": "Low",
        "Citation Count": 0,
        "Human Review Required": review_required(reason),
        "Reason for Human Review": reason,
        "Future RAG Citation": RAG_FALLBACK_LABEL,
        "Source Evidence": "",
        "Source File": "",
        "Source Sheet": "",
        "Source Row": "",
        "Source Chunk ID": "",
        "Source Component": "",
        "Source Match Type": "No retrieved source",
        "Review Status": "Draft",
        "Engineer Decision": "Pending",
        "Rejection Reason": "",
        "Final Approved Text": "",
        "Reviewed By": "",
        "Review Date": "",
        "Approval Status": "Draft",
        "Approval Notes": "",
        "Change Log": "Initial validation recommendation generated by prototype.",
    }


def validation_rows_for_failure(row: pd.Series, settings: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    settings = settings or {}
    failure_mode = str(row.get("Potential Failure Mode", "")).strip()
    mode = failure_mode.lower()
    category = str(row.get("Risk Category", ""))
    severity = int(row.get("Severity", 0) or 0)
    rows: list[dict[str, Any]] = []

    def add(
        test: str,
        val_type: str,
        objective: str,
        criteria: str,
        team: str,
        notes: str,
        validation_status: str = "Planned",
        pass_fail: str = "Not Run",
        test_id: str = "",
    ) -> None:
        rows.append(
            dvp_row(
                row,
                test,
                val_type,
                objective,
                criteria,
                team,
                notes,
                validation_status=validation_status,
                pass_fail=pass_fail,
                test_id=test_id,
            )
        )

    if "crash" in mode or "load-path" in mode or "load path" in mode or category == "Crash / Safety" or (
        severity >= 9 and any(term in mode for term in ["crash", "load path", "load-path", "deformation"])
    ):
        add(
            "Front crash load-path CAE correlation and physical crash validation",
            "CAE + Physical",
            "Confirm BIW reinforcement supports intended crash energy management",
            "Meets crash pulse, intrusion, deformation mode, and load-path targets",
            "BIW / Safety / CAE",
            "Required for crash or load-path risk. Crash risks are never intentionally left unlinked.",
        )

    if ("fatigue" in mode or "crack" in mode) and "spot weld" not in mode:
        add(
            "CAE durability analysis",
            "CAE",
            "Confirm fatigue margin under representative durability load cases",
            "Meets agreed durability margin and no high-risk stress concentration remains open",
            "BIW / CAE",
            "Use as early screening before physical validation.",
        )
        add(
            "Physical durability test with teardown inspection",
            "Physical",
            "Confirm component survives durability schedule without crack initiation",
            "No cracks, separated joints, or unacceptable permanent deformation",
            "BIW / Validation",
            "Teardown should focus on formed radii, beads, welds, and load-path transitions.",
        )

    if "spot weld fatigue" in mode:
        add(
            "Weld fatigue durability assessment",
            "CAE + Physical",
            "Confirm welded joint durability under representative load transfer conditions",
            "No weld fatigue, separation, or unacceptable joint degradation",
            "BIW / CAE / Validation",
            "Focused on cyclic load transfer rather than weld process conformance.",
        )
        add(
            "Weld teardown inspection after durability exposure",
            "Physical",
            "Confirm welded joints remain intact after durability loading",
            "No cracked welds, separated joints, or unacceptable heat affected zone damage",
            "BIW / Validation / Quality",
            "Use teardown evidence for high-load BIW joints.",
        )

    if "nugget" in mode or "quality" in mode or ("weld" in mode and "fatigue" not in mode):
        add(
            "Weld strength test and nugget inspection",
            "Physical / Manufacturing",
            "Confirm weld nugget size and joint strength meet engineering intent",
            "Nugget size, peel quality, and strength meet released criteria",
            "Manufacturing / Quality",
            "Include weld access and process window review.",
        )
        add(
            "Weld process audit",
            "Manufacturing",
            "Confirm weld process controls and access support consistent joint quality",
            "Process audit shows no unresolved access, shunting, or parameter concerns",
            "Manufacturing / Quality",
            "Connects weld quality risk to launch control plan.",
        )

    if "adhesive" in mode or "bond" in mode:
        add(
            "Adhesive lap shear and environmental aging validation",
            "Materials / Physical",
            "Confirm bonded joint strength after environmental exposure",
            "Bond strength and failure mode meet material and process targets",
            "Materials / Manufacturing",
            "Include surface prep and cure process assumptions.",
        )

    if "corrosion" in mode or "e-coat" in mode or "flange" in mode:
        add(
            "Corrosion cycle test",
            "Environmental",
            "Confirm long-term corrosion protection for exposed interfaces",
            "No unacceptable corrosion, perforation, or coating breakdown",
            "Materials / Corrosion",
            "Prioritize underbody, overlap, and water-trap areas.",
        )
        add(
            "E-coat coverage review with sectioning inspection",
            "Environmental / Manufacturing",
            "Confirm coating reaches closed sections and flange interfaces",
            "Coverage meets agreed minimum thickness and visual coverage criteria",
            "Materials / Corrosion / Manufacturing",
            "Use section cuts at representative restricted geometry.",
        )

    if "dimensional" in mode or "fit" in mode or "variation" in mode:
        add(
            "Body build dimensional study",
            "Manufacturing Validation",
            "Confirm assembly variation remains within tolerance intent",
            "Critical dimensions meet GD&T and build quality targets",
            "Dimensional Engineering",
            "Review datums, locators, fixture strategy, and measurement plan.",
        )

    if "nvh" in mode or "vibration" in mode or "stiffness" in mode:
        add(
            "Modal analysis and local stiffness validation",
            "CAE + Physical",
            "Confirm local modes and stiffness do not create objectionable vibration",
            "Modal and stiffness results meet agreed NVH targets",
            "NVH / BIW",
            "Correlate analysis with test where feasible.",
        )

    if "forming" in mode or "thinning" in mode or "wrinkling" in mode:
        add(
            "Forming simulation and tryout thickness inspection",
            "Manufacturing Validation",
            "Confirm part can be formed without unacceptable thinning or wrinkles",
            "Thickness, splits, wrinkles, and surface quality meet release targets",
            "Stamping / Manufacturing",
            "Connect findings to die changes or part geometry updates.",
        )

    if "pull-out" in mode or "fastener" in mode or "bracket" in mode:
        if settings.get("demo_gap_mode"):
            add(
                "Fastener pull-out and attachment durability validation",
                "CAE + Physical",
                "Confirm bracket and fastener attachment can withstand expected static and durability loads",
                "No pull-out, crack initiation, fastener loosening, or unacceptable permanent deformation",
                "BIW / Validation / Manufacturing",
                "AI-recommended closure for the open bracket or fastener pull-out validation gap.",
                validation_status="Proposed",
                pass_fail="Not Run",
                test_id="TEST-014",
            )
            rows[-1]["Test Method / Procedure"] = (
                "Local CAE stress review, pull-out test, torque-to-failure test, "
                "post-durability teardown inspection"
            )
            rows[-1]["Build Phase"] = "Alpha / Beta"
            rows[-1]["Sample Size"] = "3 components minimum"
            rows[-1]["Test Duration / Cycles"] = "Based on applicable durability loading profile"
            rows[-1]["Test Conditions"] = (
                "Worst-case bracket load, tolerance stack-up, and representative attachment condition"
            )
            rows[-1]["Approval Status"] = "Under Review"
            rows[-1]["Engineer Decision"] = "Pending"
            rows[-1]["Reason for Human Review"] = "Proposed validation for open gap; engineer approval required"
            rows[-1]["Human Review Required"] = "Yes"
            return rows
        add(
            "Fastener pull-out and attachment durability test",
            "Physical",
            "Confirm attachment strength and durability margin",
            "No pull-out, crack initiation, or unacceptable permanent deformation",
            "BIW / Validation",
            "Include worst-case load path and assembly variation assumptions.",
        )
        add(
            "Local CAE stiffness and stress review",
            "CAE",
            "Confirm local bracket and fastener load spread has acceptable margin",
            "CAE stress and stiffness results meet engineering target",
            "BIW / CAE",
            "Complements physical attachment testing.",
        )

    if "service access" in mode:
        add(
            "Service access mockup review",
            "Physical / Review",
            "Confirm service tool access and removal sequence are feasible",
            "Service operation can be completed with approved tool clearance",
            "BIW / Service / Manufacturing",
            "Supports serviceability risk closure.",
        )

    if not rows and severity >= 8:
        add(
            "Engineering validation plan review",
            "Review",
            "Define validation coverage for high-severity risk",
            "Responsible team approves coverage plan",
            "BIW / Validation",
            "High-severity risks need explicit validation linkage.",
        )

    return rows


def generate_dvp(dfmea_df: pd.DataFrame, settings: dict[str, Any] | None = None) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    if dfmea_df.empty:
        return empty_df(DVP_COLUMNS)

    for _, row in dfmea_df.iterrows():
        rows.extend(validation_rows_for_failure(row, settings))

    used_ids = {str(row.get("Test ID", "")).strip() for row in rows if str(row.get("Test ID", "")).strip()}
    next_id = 1
    for row in rows:
        if not str(row.get("Test ID", "")).strip():
            while f"TEST-{next_id:03d}" in used_ids:
                next_id += 1
            row["Test ID"] = f"TEST-{next_id:03d}"
            used_ids.add(row["Test ID"])
            next_id += 1
    dvp_df = sort_dvp_by_test_id(pd.DataFrame(rows, columns=DVP_COLUMNS))
    for idx, row in dvp_df.iterrows():
        test_number = test_id_sort_value(row.get("Test ID"))
        dvp_df.at[idx, "AI Suggestion ID"] = (
            f"AI-DVPR-{test_number:03d}" if test_number < 999999 else f"AI-DVPR-{idx + 1:03d}"
        )
    return dvp_df


def test_id_sort_value(test_id: Any) -> int:
    value = str(test_id or "").strip().upper()
    if value.startswith("TEST-"):
        value = value.replace("TEST-", "", 1)
    return int(value) if value.isdigit() else 999999


def sort_dvp_by_test_id(dvp_df: pd.DataFrame) -> pd.DataFrame:
    if dvp_df.empty or "Test ID" not in dvp_df:
        return dvp_df
    sorted_df = dvp_df.copy()
    sorted_df["_test_sort"] = sorted_df["Test ID"].map(test_id_sort_value)
    sorted_df = sorted_df.sort_values(["_test_sort", "Test ID"], kind="stable").drop(columns=["_test_sort"])
    return sorted_df.reset_index(drop=True)
