"""Deterministic risk rating and engineering classification services."""

from typing import Any

import pandas as pd

from .common import RuleContext

def make_context(inputs: dict[str, str]) -> RuleContext:
    text = " ".join(str(value).lower() for value in inputs.values())
    return RuleContext(inputs=inputs, text=text)


def item_name(inputs: dict[str, str]) -> str:
    return inputs.get("component_name") or "BIW sheet metal component"


def primary_function(inputs: dict[str, str]) -> str:
    return inputs.get("primary_function") or "Meet intended structural, dimensional, and durability requirements"


def rpn(severity: int, occurrence: int, detection: int) -> int:
    return int(severity) * int(occurrence) * int(detection)


def aiag_vda_action_priority(severity: int, occurrence: int, detection: int) -> str:
    """Condensed implementation of the AIAG-VDA 2019 Action Priority (AP) logic.

    The official handbook uses a 1000-cell S/O/D lookup table. This function reproduces
    the table's intent in banded form: AP is driven first by Severity, then Occurrence,
    then Detection - it is NOT an RPN threshold. Production use must adopt the company's
    approved AP table verbatim.
    """
    s, o, d = int(severity), int(occurrence), int(detection)
    if s >= 9:
        if o >= 4 or (o >= 2 and d >= 5):
            return "H"
        if o >= 2 or d >= 7:
            return "M"
        return "L"
    if s >= 7:
        if o >= 6 or (o >= 4 and d >= 5):
            return "H"
        if o >= 4 or (o >= 2 and d >= 5) or d >= 7:
            return "M"
        return "L"
    if s >= 4:
        if o >= 8 or (o >= 6 and d >= 7):
            return "H"
        if o >= 4 and d >= 5:
            return "M"
        return "L"
    return "L"


def action_priority(severity: int, occurrence: int, detection: int) -> str:
    """Return the readable label for the same AIAG-VDA AP calculation.

    Keeping this column aligned with ``AP (AIAG-VDA)`` prevents conflicting
    priorities caused by a second RPN-threshold scheme.
    """
    return {"H": "High", "M": "Medium", "L": "Low"}[
        aiag_vda_action_priority(severity, occurrence, detection)
    ]


def special_characteristic(severity: int, occurrence: int) -> str:
    """Flag potential special characteristics for engineering review.

    Severity 9-10 -> potential critical characteristic (YC): safety or regulatory effect.
    Severity 5-8 with elevated occurrence -> potential significant characteristic (SC).
    Final designation always belongs to the responsible engineer and program SC process.
    """
    if severity >= 9:
        return "YC (Potential Critical)"
    if severity >= 5 and occurrence >= 4:
        return "SC (Potential Significant)"
    return ""


def end_effect_for_category(category: str) -> str:
    mapping = {
        "Crash / Safety": "Degraded occupant protection or regulatory non-compliance at vehicle level",
        "Durability": "Reduced vehicle service life; potential warranty repair and customer dissatisfaction",
        "Joining / Durability": "Structural joint degradation over vehicle life; potential noise and warranty claim",
        "Manufacturing Quality": "Inconsistent body structure quality reaching the customer; rework and cost impact",
        "Corrosion": "Visible corrosion or perforation in the field; durability and perceived-quality impact",
        "Dimensional": "Poor fit-and-finish, wind noise, or water leak perceived by the customer",
        "Stamping / Formability": "Part quality escape or launch delay; potential durability margin reduction",
        "NVH": "Buzz, squeak, rattle, or booming perceived by the customer during operation",
        "Attachment / Durability": "Loss of component attachment function in service; noise and safety margin impact",
        "Serviceability": "Extended repair time and cost of ownership impact for the customer",
        "Assembly": "Assembly line disruption, rework, or quality escape to the customer",
    }
    return mapping.get(category, "Reduced vehicle-level performance, quality, or customer satisfaction")


def residual_risk_level(rpn_value: int) -> str:
    if rpn_value >= 100:
        return "High"
    if rpn_value >= 50:
        return "Medium"
    return "Low"


def risk_category_for_failure(failure_mode: str) -> str:
    mode = failure_mode.lower()
    if "crash" in mode or "load-path" in mode or "load path" in mode:
        return "Crash / Safety"
    if "spot weld fatigue" in mode:
        return "Joining / Durability"
    if "weld" in mode or "nugget" in mode:
        return "Manufacturing Quality"
    if "fatigue" in mode or "crack" in mode:
        return "Durability"
    if "corrosion" in mode or "e-coat" in mode or "flange" in mode:
        return "Corrosion"
    if "dimensional" in mode or "variation" in mode or "fit" in mode:
        return "Dimensional"
    if "forming" in mode or "thinning" in mode or "wrinkling" in mode:
        return "Stamping / Formability"
    if "nvh" in mode or "vibration" in mode or "stiffness" in mode:
        return "NVH"
    if "pull-out" in mode or "fastener" in mode or "bracket" in mode:
        return "Attachment / Durability"
    if "service" in mode:
        return "Serviceability"
    return "Assembly"


def function_id_for_category(category: str) -> str:
    mapping = {
        "Crash / Safety": "F-001",
        "Durability": "F-002",
        "Joining / Durability": "F-011",
        "Dimensional": "F-003",
        "Corrosion": "F-004",
        "Stamping / Formability": "F-005",
        "Manufacturing Quality": "F-006",
        "NVH": "F-007",
        "Attachment / Durability": "F-008",
        "Serviceability": "F-009",
    }
    return mapping.get(category, "F-010")


def function_for_category(category: str, inputs: dict[str, str]) -> str:
    """Return the category-specific function represented by the stable Function ID."""
    mapping = {
        "Crash / Safety": "Manage crash loads through the intended load path with controlled structural deformation",
        "Durability": "Maintain structural integrity and load transfer over the specified vehicle service life",
        "Joining / Durability": "Transfer cyclic structural loads through welded joints without fatigue separation",
        "Dimensional": "Maintain component datums and interfaces within approved body-build tolerances",
        "Corrosion": "Protect surfaces, flanges, and closed sections against corrosion over vehicle life",
        "Stamping / Formability": "Enable repeatable forming of the component without splits, excessive thinning, or wrinkles",
        "Manufacturing Quality": "Provide production-feasible joints with consistent required weld quality",
        "NVH": "Provide local stiffness and joint integrity needed to control vibration and structure-borne noise",
        "Attachment / Durability": "Retain attached brackets and fasteners while distributing interface loads without pull-out",
        "Serviceability": "Provide access and interfaces needed for correct service removal and reassembly",
    }
    return mapping.get(category, primary_function(inputs))


def requirement_id_for_category(category: str) -> str:
    mapping = {
        "Crash / Safety": "REQ-CRASH-001",
        "Durability": "REQ-DUR-001",
        "Joining / Durability": "REQ-JOIN-DUR-001",
        "Manufacturing Quality": "REQ-JOIN-QUAL-001",
        "Corrosion": "REQ-COR-001",
        "Dimensional": "REQ-DIM-001",
        "Stamping / Formability": "REQ-MFG-001",
        "NVH": "REQ-NVH-001",
        "Attachment / Durability": "REQ-ATTACH-001",
        "Serviceability": "REQ-SERVICE-001",
    }
    return mapping.get(category, "REQ-GEN-001")


def requirement_for_category(category: str) -> str:
    """Return the engineering requirement statement linked to the Requirement ID."""
    mapping = {
        "Crash / Safety": "Control crash pulse, intrusion, deformation mode, and load-path response for applicable load cases",
        "Durability": "Maintain structural function through the specified durability life without crack initiation",
        "Joining / Durability": "Maintain joint load transfer through the specified durability life without weld fatigue separation",
        "Manufacturing Quality": "Control weld nugget size, joint strength, and production process capability",
        "Corrosion": "Control corrosion and coating coverage through the specified environmental exposure",
        "Dimensional": "Control datum, interface, and body-build dimensional variation",
        "Stamping / Formability": "Control thinning, wrinkling, splitting, and springback during forming",
        "NVH": "Control local stiffness, modal response, and structure-borne noise",
        "Attachment / Durability": "Maintain pull-out strength, torque retention, and attachment durability",
        "Serviceability": "Provide tool clearance, access, and a feasible service sequence",
    }
    return mapping.get(category, "Meet the controlled component-level engineering requirement")


def requirement_target_for_category(category: str) -> str:
    """Expose missing quantitative targets instead of implying that a target is approved."""
    return "TBD - enter controlled target value, unit, load case, and tolerance"


def requirement_source_for_category(category: str) -> str:
    """Reserve a traceable controlled-document reference for engineer completion."""
    return "TBD - link controlled program requirement or released engineering standard"


def revised_ratings(severity: int, occurrence: int, detection: int) -> tuple[int, int, int]:
    """Do not claim risk reduction before an action has evidence of implementation."""
    return severity, occurrence, detection


def human_review_reason(
    severity: int,
    ap: str,
    confidence: float,
    source_type: str,
    coverage_status: str | None = None,
    source_match_type: str | None = None,
) -> str:
    reasons: list[str] = []
    if severity >= 8:
        reasons.append("Severity >= 8")
    if ap == "High":
        reasons.append("Action Priority = High")
    if pd.isna(confidence):
        reasons.append("AI Confidence Score unavailable without retrieved evidence")
    elif confidence < 0.75:
        reasons.append("AI Confidence Score < 0.75")
    if source_type in {"Synthetic MVP Rule", "Rules-based draft"}:
        reasons.append(f"Source Type = {source_type}")
    if coverage_status in {"Gap", "Partial"}:
        reasons.append(f"Coverage Status = {coverage_status}")
    if source_match_type == "Cross-component analog":
        reasons.append("Retrieved source is a cross-component analog")
    return "; ".join(reasons) if reasons else "Standard engineer review"


def review_required(reason: str) -> str:
    return "Yes" if reason and reason != "Standard engineer review" else "No"
