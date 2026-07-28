"""Deterministic traceability, gap, and lessons services."""

from typing import Any

import pandas as pd

from .common import empty_df
from .risk import human_review_reason, review_required
from .schemas import GAP_COLUMNS, LESSON_COLUMNS, RAG_FALLBACK_LABEL, TRACE_COLUMNS

def coverage_assessment(dfmea_row_data: pd.Series, matches: pd.DataFrame) -> dict[str, Any]:
    severity = int(dfmea_row_data.get("Severity", 0) or 0)
    mode = str(dfmea_row_data.get("Potential Failure Mode", "")).lower()
    category = str(dfmea_row_data.get("Risk Category", ""))

    if matches.empty:
        return {
            "Coverage Status": "Gap",
            "Coverage Score": 0,
            "Coverage Reason": "No linked DVP&R validation item exists.",
            "Missing Validation Type": "CAE + Physical" if severity >= 8 else "Validation method",
            "Recommended Additional Test": "Add a linked validation test and assign accountable owner.",
            "Gap Description": "Failure mode has no linked validation item.",
        }

    val_text = " ".join(
        str(value).lower()
        for value in matches[["Validation Type", "Validation Level", "Recommended Validation Test"]].fillna("").to_numpy().flatten()
    )
    has_cae = "cae" in val_text
    has_physical = any(term in val_text for term in ["physical", "teardown", "pull-out", "crash validation"])
    has_acceptance = matches["Acceptance Criteria"].astype(str).str.strip().ne("").all()
    target_required = (
        "Acceptance Criteria Status" in matches.columns
        and matches["Acceptance Criteria Status"].astype(str).eq("Target Required").any()
    )
    has_evidence = matches["Evidence Link"].astype(str).str.strip().ne("").all()
    proposed = matches["Validation Status"].astype(str).str.contains("Proposed", case=False, na=False).any()

    if proposed:
        proposed_test = str(matches.iloc[0].get("Recommended Validation Test", "AI-recommended validation test"))
        return {
            "Coverage Status": "Proposed Coverage",
            "Coverage Score": 70,
            "Coverage Reason": "AI-recommended validation exists, but engineer approval and test evidence are still required.",
            "Missing Validation Type": "Engineer approval and execution evidence",
            "Recommended Additional Test": proposed_test,
            "Gap Description": "Before AI review this risk had no linked validation. AI has proposed a closure test.",
        }

    if (category == "Crash / Safety" or "crash" in mode or "load-path" in mode or "load path" in mode) and not (
        has_cae and has_physical
    ):
        return {
            "Coverage Status": "Partial",
            "Coverage Score": 50,
            "Coverage Reason": "Crash risk requires linked CAE and physical validation evidence.",
            "Missing Validation Type": "CAE + Physical crash validation",
            "Recommended Additional Test": "Add crash CAE correlation and physical crash validation.",
            "Gap Description": "Crash validation coverage is incomplete.",
        }

    if severity >= 8 and not (has_cae and has_physical):
        return {
            "Coverage Status": "Partial",
            "Coverage Score": 50,
            "Coverage Reason": "High-severity risk is not covered by both CAE and physical validation.",
            "Missing Validation Type": "Independent CAE or physical confirmation",
            "Recommended Additional Test": "Add independent CAE, physical, or teardown confirmation.",
            "Gap Description": "High-severity validation coverage is partial.",
        }

    if not has_acceptance:
        return {
            "Coverage Status": "Partial",
            "Coverage Score": 50,
            "Coverage Reason": "Linked validation exists but acceptance criteria are missing.",
            "Missing Validation Type": "Acceptance criteria",
            "Recommended Additional Test": "Define measurable acceptance criteria.",
            "Gap Description": "Validation acceptance criteria are missing.",
        }

    if target_required:
        return {
            "Coverage Status": "Partial",
            "Coverage Score": 50,
            "Coverage Reason": "Validation methods are linked, but controlled quantitative targets and sources are still required.",
            "Missing Validation Type": "Controlled target value, unit, tolerance, and requirement source",
            "Recommended Additional Test": "Complete Requirement Target and Requirement Source, then approve the acceptance criteria.",
            "Gap Description": "Acceptance logic exists but is not yet tied to a controlled measurable target.",
        }

    if not has_evidence:
        score = 100 if has_cae and has_physical else 70
        return {
            "Coverage Status": "Covered",
            "Coverage Score": score,
            "Coverage Reason": "Validation is planned. Execution evidence has not yet been attached.",
            "Missing Validation Type": "",
            "Recommended Additional Test": "Attach evidence after test execution.",
            "Gap Description": "",
        }

    return {
        "Coverage Status": "Covered",
        "Coverage Score": 100 if has_cae and has_physical else 70,
        "Coverage Reason": "Linked validation coverage exists.",
        "Missing Validation Type": "",
        "Recommended Additional Test": "",
        "Gap Description": "",
    }


def generate_traceability(dfmea_df: pd.DataFrame, dvp_df: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    if dfmea_df.empty:
        return empty_df(TRACE_COLUMNS)

    for _, dfmea_row_data in dfmea_df.iterrows():
        fm_id = str(dfmea_row_data.get("Failure Mode ID", "")).strip()
        matches = pd.DataFrame()
        if not dvp_df.empty and fm_id:
            matches = dvp_df[dvp_df["Linked Failure Mode ID"].astype(str).str.strip() == fm_id]

        tests = [str(value).strip() for value in matches.get("Recommended Validation Test", pd.Series(dtype=str)).tolist()]
        test_ids = [str(value).strip() for value in matches.get("Test ID", pd.Series(dtype=str)).tolist()]
        assessment = coverage_assessment(dfmea_row_data, matches)
        status = assessment["Coverage Status"]
        proposed_matches = matches[
            matches.get("Validation Status", pd.Series(dtype=str)).astype(str).str.contains("Proposed", case=False, na=False)
        ] if not matches.empty else pd.DataFrame()
        ai_test_id = ""
        ai_test_name = ""
        if not proposed_matches.empty:
            ai_test_id = str(proposed_matches.iloc[0].get("Test ID", ""))
            ai_test_name = str(proposed_matches.iloc[0].get("Recommended Validation Test", ""))
        elif status in {"Gap", "Partial"}:
            ai_test_name = assessment["Recommended Additional Test"]
        expected_improvement = "0% to 70%" if status == "Proposed Coverage" else ("0% to 70% after AI recommendation" if status == "Gap" else "")
        severity = int(dfmea_row_data.get("Severity", 0) or 0)
        ap = str(dfmea_row_data.get("Action Priority", "Low"))
        confidence = float("nan")
        source_type = "Derived traceability"
        reason = human_review_reason(severity, ap, confidence, source_type, status)

        rows.append(
            {
                "Requirement ID": dfmea_row_data.get("Requirement ID", ""),
                "Requirement": dfmea_row_data.get("Requirement", ""),
                "Requirement Target": dfmea_row_data.get("Requirement Target", ""),
                "Requirement Source": dfmea_row_data.get("Requirement Source", ""),
                "Function ID": dfmea_row_data.get("Function ID", ""),
                "Function": dfmea_row_data.get("Function", ""),
                "Failure Mode ID": fm_id,
                "Failure Mode": dfmea_row_data.get("Potential Failure Mode", ""),
                "Risk Category": dfmea_row_data.get("Risk Category", ""),
                "Severity": severity,
                "RPN": int(dfmea_row_data.get("RPN", 0) or 0),
                "Action Priority": ap,
                "Linked Test IDs": "; ".join(test_ids) if test_ids else "Not linked",
                "Linked DVP&R Test": "; ".join(tests) if tests else "Not linked",
                "Coverage Status": status,
                "Coverage Score": assessment["Coverage Score"],
                "Coverage Reason": assessment["Coverage Reason"],
                "Missing Validation Type": assessment["Missing Validation Type"],
                "Recommended Additional Test": assessment["Recommended Additional Test"],
                "AI Recommended Test ID": ai_test_id,
                "AI Recommended Test Name": ai_test_name,
                "Before AI Review Coverage Status": "Gap" if status == "Proposed Coverage" else status,
                "After AI Recommendation Coverage Status": status,
                "Expected Coverage Improvement": expected_improvement,
                "Gap Description": assessment["Gap Description"],
                "Recommended Action": dfmea_row_data.get("Recommended Action", ""),
                "Priority": "High" if status != "Covered" and severity >= 8 else ("Medium" if status != "Covered" else "Normal"),
                "Owner": dfmea_row_data.get("Responsible Team", "BIW / Validation"),
                "AI Suggestion ID": f"AI-TRACE-{len(rows) + 1:03d}",
                "AI Confidence Score": confidence,
                "Source Type": source_type,
                "Source Strength": "Low",
                "Citation Count": 0,
                "Human Review Required": review_required(reason),
                "Reason for Human Review": reason,
                "Future RAG Citation": RAG_FALLBACK_LABEL,
                "Engineer Decision": "Pending",
                "Rejection Reason": "",
                "Final Approved Text": "",
                "Reviewed By": "",
                "Review Date": "",
                "Approval Status": "Draft",
                "Approval Notes": "",
                "Change Log": "Traceability generated from linked failure mode and validation test IDs.",
            }
        )

    return pd.DataFrame(rows, columns=TRACE_COLUMNS)


def generate_gap_analysis(trace_df: pd.DataFrame) -> pd.DataFrame:
    if trace_df.empty:
        return empty_df(GAP_COLUMNS)

    rows: list[dict[str, Any]] = []
    for _, row in trace_df.iterrows():
        status = str(row.get("Coverage Status", ""))
        if status == "Covered":
            continue
        if status == "Gap":
            gap_type = "Missing Validation Test"
        elif status == "Proposed Coverage":
            gap_type = "Proposed Validation Closure"
        else:
            gap_type = "Partial Validation Coverage"
        closure_status = "Proposed" if status == "Proposed Coverage" else "Open"
        final_text = row.get("AI Recommended Test Name", "") or row.get("Recommended Additional Test", "")
        evidence_link = ""
        final_gap_status = closure_status
        rows.append(
            {
                "Gap ID": f"GAP-{len(rows) + 1:03d}",
                "Failure Mode ID": row.get("Failure Mode ID", ""),
                "Failure Mode": row.get("Failure Mode", ""),
                "Severity": row.get("Severity", ""),
                "RPN": row.get("RPN", ""),
                "Action Priority": row.get("Action Priority", ""),
                "Risk Category": row.get("Risk Category", ""),
                "Gap Type": gap_type,
                "Gap Description": row.get("Gap Description", "") or row.get("Coverage Reason", ""),
                "Recommended Fix": row.get("Recommended Additional Test", "") or row.get("Recommended Action", ""),
                "Responsible Team": row.get("Owner", "BIW / Validation"),
                "Priority": row.get("Priority", "Medium"),
                "Status": closure_status,
                "Gap Status": closure_status,
                "AI Recommended Test ID": row.get("AI Recommended Test ID", ""),
                "AI Recommended Test Name": row.get("AI Recommended Test Name", ""),
                "AI Recommended Closure Test": final_text,
                "Expected Coverage Improvement": row.get("Expected Coverage Improvement", ""),
                "After Engineer Approval Coverage Status": "Covered if accepted and evidence is attached",
                "Engineer Decision": "Pending",
                "Gap Closure Status": closure_status,
                "Evidence Link": evidence_link,
                "Final Gap Closure Status": final_gap_status,
                "Rejection Reason": "Not applicable",
                "Final Approved Text": final_text,
                "Reviewed By": "TBD",
                "Review Date": "",
                "Approval Status": "Under Review" if status == "Proposed Coverage" else "Draft",
                "Change Log": "Gap row generated from traceability coverage status.",
            }
        )
    return pd.DataFrame(rows, columns=GAP_COLUMNS)


LESSON_LIBRARY = [
    {
        "keywords": ["formed radius", "crack at formed radius"],
        "Prior Issue Type": "Durability Failure",
        "Lesson Learned": "Small radii and abrupt section changes can increase local strain and fatigue risk.",
        "Recommended Design Action": "Review local radius, gauge, bead strategy, and CAE stress concentration.",
        "Recommended Validation Action": "Run CAE durability and physical durability teardown inspection.",
    },
    {
        "keywords": ["spot weld fatigue", "spot weld quality", "nugget"],
        "Prior Issue Type": "Weld Quality Issue",
        "Lesson Learned": "Poor weld pitch, access, or nugget consistency can reduce joint durability.",
        "Recommended Design Action": "Review weld pitch, access, nugget size, flange width, and load distribution.",
        "Recommended Validation Action": "Add weld fatigue assessment, nugget inspection, and teardown review.",
    },
    {
        "keywords": ["adhesive", "bond"],
        "Prior Issue Type": "Manufacturing Launch Issue",
        "Lesson Learned": "Surface prep, bond gap, and cure process variation can affect bonded joint performance.",
        "Recommended Design Action": "Review adhesive bead path, gap control, surface prep, and process window.",
        "Recommended Validation Action": "Run lap shear and environmental aging validation.",
    },
    {
        "keywords": ["corrosion", "flange", "e-coat"],
        "Prior Issue Type": "Corrosion Issue",
        "Lesson Learned": "Poor drainage and restricted coating access can create long-term corrosion risk.",
        "Recommended Design Action": "Review drainage, sealer path, e-coat access, and water traps.",
        "Recommended Validation Action": "Run corrosion cycle and e-coat coverage sectioning.",
    },
    {
        "keywords": ["dimensional", "variation", "fit"],
        "Prior Issue Type": "Dimensional Build Issue",
        "Lesson Learned": "Weak datum strategy and tolerance stack sensitivity can drive build variation.",
        "Recommended Design Action": "Review GD&T, locating strategy, fixture variation, and body framing sequence.",
        "Recommended Validation Action": "Run body build dimensional study.",
    },
    {
        "keywords": ["crash", "load-path", "load path", "instability"],
        "Prior Issue Type": "Crash Performance Issue",
        "Lesson Learned": "Local section instability or weak joint continuity can change crash energy management.",
        "Recommended Design Action": "Review load-path continuity, section stability, and CAE-to-test correlation.",
        "Recommended Validation Action": "Run crash CAE correlation and physical crash validation.",
    },
    {
        "keywords": ["nvh", "vibration", "stiffness"],
        "Prior Issue Type": "NVH Issue",
        "Lesson Learned": "Unsupported spans and compliant joints can create noise or vibration issues.",
        "Recommended Design Action": "Review local stiffness, attachment strategy, and modal response.",
        "Recommended Validation Action": "Run modal analysis and local stiffness validation.",
    },
    {
        "keywords": ["forming", "thinning", "wrinkling"],
        "Prior Issue Type": "Stamping/Formability Issue",
        "Lesson Learned": "Aggressive draw geometry can create thinning, wrinkles, splits, or scrap risk.",
        "Recommended Design Action": "Review draw strategy, radius, bead placement, material flow, and trim line.",
        "Recommended Validation Action": "Run forming simulation and tryout thickness inspection.",
    },
]


def generate_lessons(dfmea_df: pd.DataFrame) -> pd.DataFrame:
    if dfmea_df.empty:
        return empty_df(LESSON_COLUMNS)

    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for _, row in dfmea_df.iterrows():
        failure_mode = str(row.get("Potential Failure Mode", "")).strip()
        mode_text = failure_mode.lower()
        for lesson in LESSON_LIBRARY:
            if any(keyword in mode_text for keyword in lesson["keywords"]):
                key = (str(row.get("Failure Mode ID", "")), lesson["Prior Issue Type"])
                if key in seen:
                    continue
                seen.add(key)
                severity = int(row.get("Severity", 0) or 0)
                ap = str(row.get("Action Priority", "Low"))
                confidence = 0.7
                source_type = "Synthetic MVP Rule"
                reason = human_review_reason(severity, ap, confidence, source_type)
                rows.append(
                    {
                        "Lesson ID": f"LL-{len(rows) + 1:03d}",
                        "Related Failure Mode ID": row.get("Failure Mode ID", ""),
                        "Related Requirement ID": row.get("Requirement ID", ""),
                        "Risk Category": row.get("Risk Category", ""),
                        "Related Failure Mode": failure_mode,
                        "Lesson Learned": lesson["Lesson Learned"],
                        "Prior Issue Type": lesson["Prior Issue Type"],
                        "Applicability to Current Component": "Applicable based on generated risk category and component inputs.",
                        "Recommended Design Action": lesson["Recommended Design Action"],
                        "Recommended Validation Action": lesson["Recommended Validation Action"],
                        "Source Type": source_type,
                        "Source Confidence": "Medium",
                        "Engineer Decision": "Pending",
                        "AI Suggestion ID": f"AI-LESSON-{len(rows) + 1:03d}",
                        "AI Confidence Score": confidence,
                        "Source Strength": "Low",
                        "Citation Count": 0,
                        "Human Review Required": review_required(reason),
                        "Reason for Human Review": reason,
                        "Future RAG Citation": "Not connected",
                        "Source Evidence": "",
                        "Source File": "",
                        "Source Sheet": "",
                        "Source Row": "",
                        "Source Chunk ID": "",
                        "Source Component": "",
                        "Source Match Type": "No retrieved source",
                        "Review Status": "Draft",
                        "Rejection Reason": "",
                        "Final Approved Text": "",
                        "Reviewed By": "",
                        "Review Date": "",
                        "Approval Status": "Draft",
                        "Approval Notes": "",
                        "Change Log": "Lesson generated from synthetic lessons library.",
                    }
                )
    return pd.DataFrame(rows, columns=LESSON_COLUMNS)
