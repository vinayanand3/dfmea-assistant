"""Rules for joints and materials beyond spot-welded steel stampings."""

from __future__ import annotations

from typing import Any, Callable

# Each rule triggers when every group has at least one term present in the inputs.
PART_RULES: list[dict[str, Any]] = [
    {
        "triggers": [["rivet", "self-piercing", "flow drill"]],
        "failure_mode": "Self-piercing rivet or flow drill screw joint failure",
        "category": "Joining / Durability",
        "effect": "Joint separation, reduced load transfer, or loosening over vehicle life",
        "cause": "Insufficient interlock, low remaining bottom thickness, unsuitable stack-up, or limited tool access",
        "ratings": (8, 4, 5),
        "prevention": "Joint stack-up review, rivet and die selection study, tool access review",
        "detection_control": "Joint cross-section inspection, lap shear and cross-tension tests",
        "action": "Qualify each stack-up for interlock, bottom thickness, and head height before design release",
        "owner": "BIW / Joining / Manufacturing",
        "test": {
            "test": "Rivet joint CAE load review and physical cross-section, strength, and fatigue test",
            "validation_type": "CAE + Physical",
            "objective": "Confirm joint interlock, strength, and fatigue life for each stack-up",
            "criteria": "Interlock, bottom thickness, strength, and fatigue life meet joint targets",
            "team": "BIW / Joining / Validation",
        },
    },
    {
        "triggers": [["casting", "die cast", "die-cast", "cast node", "porosity"]],
        "failure_mode": "Casting porosity in a high-load or joint area",
        "category": "Durability",
        "effect": "Reduced strength and ductility, early cracking, or poor joint quality",
        "cause": "Gas entrapment, shrinkage, unsuitable gating, or thick-to-thin section change",
        "ratings": (8, 4, 5),
        "prevention": "Casting fill and solidification simulation, gating and section review",
        "detection_control": "X-ray or CT inspection, tensile samples cut from the part",
        "action": "Define porosity limits by zone and keep joints and peak loads away from last-to-fill areas",
        "owner": "BIW / Materials / Casting",
        "test": {
            "test": "Casting porosity inspection with CAE fatigue review and physical part test",
            "validation_type": "CAE + Physical",
            "objective": "Confirm porosity by zone does not reduce strength or fatigue life below target",
            "criteria": "Porosity, elongation, and fatigue life meet the limits for each zone",
            "team": "Materials / Casting / Validation",
        },
    },
    {
        "triggers": [["aluminum", "aluminium", "galvanic"], ["steel", "galvanic", "dissimilar", "mixed"]],
        "failure_mode": "Galvanic corrosion at a mixed-metal joint",
        "category": "Corrosion",
        "effect": "Joint strength loss, coating blistering, or perforation over vehicle life",
        "cause": "Direct contact between dissimilar metals, trapped moisture, or incomplete isolation",
        "ratings": (7, 4, 5),
        "prevention": "Isolation strategy review covering adhesive, sealer, coating, and fastener finish",
        "detection_control": "Cyclic corrosion test of the joined stack-up with sectioning",
        "action": "Isolate the metals at every contact point and seal the joint against moisture",
        "owner": "Materials / Corrosion / BIW",
        "test": {
            "test": "Mixed-metal joint cyclic corrosion test with residual strength check",
            "validation_type": "Environmental / Physical",
            "objective": "Confirm isolation prevents galvanic attack and strength loss",
            "criteria": "Corrosion and residual joint strength stay within approved limits",
            "team": "Materials / Corrosion",
        },
    },
    {
        "triggers": [["ultra-high-strength", "ultra high strength", "uhss", "press hardened", "press-hardened", "hydrogen"]],
        "failure_mode": "Hydrogen-induced delayed cracking in ultra-high-strength steel",
        "category": "Durability",
        "effect": "Cracking after assembly without warning, with loss of structural strength",
        "cause": "Residual stress at trimmed edges or joints combined with hydrogen from processing or corrosion",
        "ratings": (8, 3, 6),
        "prevention": "Material grade, trimming method, coating process, and residual stress review",
        "detection_control": "Delayed cracking exposure test on formed and joined samples",
        "action": "Limit residual tensile stress at edges and joints, and control hydrogen sources in processing",
        "owner": "Materials / BIW / Manufacturing",
        "test": {
            "test": "Residual stress CAE review and physical delayed cracking exposure test",
            "validation_type": "CAE + Physical",
            "objective": "Confirm formed and joined areas resist delayed cracking",
            "criteria": "No cracks after the approved exposure time at representative residual stress",
            "team": "Materials / Validation",
        },
    },
]

TEST_BY_FAILURE_MODE = {rule["failure_mode"]: rule["test"] for rule in PART_RULES}


def triggered_rules(trigger: Callable[[list[str]], str]) -> list[tuple[dict[str, Any], str]]:
    """Return each rule that applies, with the inputs that triggered it."""
    found = []
    for rule in PART_RULES:
        sources = [trigger(terms) for terms in rule["triggers"]]
        if all(sources):
            found.append((rule, " and ".join(dict.fromkeys(sources))))
    return found
