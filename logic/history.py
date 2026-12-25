"""Turn indexed historical records into draft content for a similar part."""

from __future__ import annotations

import re
from typing import Any

SAME_PART = "Prior record: same part family"
OTHER_PART = "Prior record: different part"
RULES_WITH_PRIOR = "Rules, with experience from another part"
RULES_ONLY = "Rules only"
# Drafts with these bases must cite the exact record they came from.
PINNED_BASES = (SAME_PART, OTHER_PART, RULES_WITH_PRIOR)

SAME_FAILURE_OVERLAP = 0.6
MAX_OTHER_PART_ROWS = 3

_ALIASES = {
    "component": ("Component", "Component Name", "Item"),
    "failure_mode": ("Failure Mode", "Potential Failure Mode"),
    "effect": ("Effect", "Potential Effect of Failure"),
    "cause": ("Cause", "Potential Cause / Mechanism"),
    "prevention": ("Prevention Control",),
    "detection_control": ("Detection Control",),
    "action": ("Recommended Action",),
    "severity": ("Severity",),
    "occurrence": ("Occurrence",),
    "detection": ("Detection",),
    "category": ("Risk Category",),
    "function": ("Function",),
    "program": ("Program",),
    "failure_mode_id": ("Failure Mode ID",),
    "linked_failure_mode": ("Linked Failure Mode",),
    "linked_failure_mode_id": ("Linked Failure Mode ID",),
    "test": ("Recommended Validation Test",),
    "validation_type": ("Validation Type",),
    "validation_level": ("Validation Level",),
    "objective": ("Test Objective",),
    "criteria": ("Acceptance Criteria",),
    "team": ("Responsible Team",),
    "standard": ("Standard Reference", "Test Standard Reference"),
}
_FIELD_LINE = re.compile(r"^([A-Z][\w /&%()-]{0,40}): (.*)$")

_SPECIFIC_FAMILIES = (
    "front rail", "rear rail", "roof rail", "rear floor", "front floor",
    "shock tower", "b pillar", "a pillar", "c pillar", "rocker", "wheelhouse",
)
_NAME_FILLER = {"reinforcement", "assembly", "panel", "the", "of"}
_FAILURE_FILLER = {"a", "an", "and", "at", "by", "during", "for", "from", "in", "of", "on", "or", "the", "to", "under", "with"}

# Traits that make experience from a different part worth raising on this one.
_TRAITS = {
    "ultra-high-strength steel": r"ultra[- ]high[- ]strength|\buhss\b|press[- ]hardened",
    "battery interface": r"\bbattery\b",
    "aluminum": r"\balumini?um\b",
    "casting": r"\bcast(?:ing|ings)?\b",
    "rivets": r"\brivet|\bspr\b",
}


def parse_record(chunk: dict[str, Any]) -> dict[str, str]:
    """Read the labeled fields back out of one indexed spreadsheet row."""
    values: dict[str, str] = {}
    label = ""
    for line in str(chunk.get("chunk_text", "")).splitlines():
        match = _FIELD_LINE.match(line)
        if match:
            label = match.group(1)
            values.setdefault(label, match.group(2).strip())
        elif label in values and line.strip():
            values[label] += " " + line.strip()
    record = {
        key: next((values[name] for name in names if values.get(name)), "")
        for key, names in _ALIASES.items()
    }
    record["chunk_id"] = str(chunk.get("chunk_id", ""))
    record["file_name"] = str(chunk.get("metadata", {}).get("file_name", ""))
    return record


def _rating(value: str) -> int | None:
    try:
        number = float(value)
    except ValueError:
        return None
    return int(number) if number.is_integer() and 1 <= number <= 10 else None


def failure_records(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Historical DFMEA rows complete enough to draft from."""
    records = []
    for chunk in chunks:
        record: dict[str, Any] = parse_record(chunk)
        ratings = {key: _rating(record[key]) for key in ("severity", "occurrence", "detection")}
        required = ("component", "failure_mode", "effect", "cause", "action")
        if all(record[key] for key in required) and all(ratings.values()):
            records.append({**record, **ratings})
    return records


def validation_records(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records = [parse_record(chunk) for chunk in chunks]
    return [record for record in records if record["test"] and record["linked_failure_mode"]]


def _text_key(value: str) -> str:
    return " ".join(value.lower().split())


def _program(record: dict[str, Any]) -> str:
    """Program from its own column, or from a component name such as 'P1 Front Rail'."""
    tag = re.search(r"\bp\d+\b", record.get("component", "").lower())
    return _text_key(record.get("program", "")) or (tag.group(0) if tag else "")


def _same_origin(first: dict[str, Any], second: dict[str, Any]) -> bool:
    """True unless both records state a component or program and those differ."""
    components = first.get("component", ""), second.get("component", "")
    programs = _program(first), _program(second)
    if all(components) and not same_part_family(*components):
        return False
    return not all(programs) or programs[0] == programs[1]


def _describes(test: dict[str, Any], failure: dict[str, Any]) -> bool:
    ids = test["linked_failure_mode_id"], failure["failure_mode_id"]
    return (
        _text_key(test["linked_failure_mode"]) == _text_key(failure["failure_mode"])
        and (not all(ids) or ids[0] == ids[1])
        and _same_origin(test, failure)
    )


def tests_for_failure(
    failure: dict[str, Any],
    tests: list[dict[str, Any]],
    failures: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Prior tests that clearly belong to one prior failure.

    IDs and names repeat across programs. A test that fits failures from different
    origins is left out, because its criteria may belong to another part.
    """
    return [
        test
        for test in tests
        if _describes(test, failure)
        and all(_same_origin(failure, other) for other in failures if _describes(test, other))
    ]


def _part_words(name: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", name.lower())
    return {word for word in words if word not in _NAME_FILLER and not re.fullmatch(r"p\d+", word)}


def same_part_family(first: Any, second: Any) -> bool:
    """Compare part names. Broad words such as 'underbody' or 'crossmember' are not enough."""
    names = [" ".join(re.findall(r"[a-z0-9]+", str(name or "").lower())) for name in (first, second)]
    families = [next((family for family in _SPECIFIC_FAMILIES if family in name), "") for name in names]
    if any(families):
        return families[0] == families[1]
    left, right = _part_words(names[0]), _part_words(names[1])
    return bool(left and right) and len(left & right) / len(left | right) >= 0.6


def same_failure(first: str, second: str) -> bool:
    left, right = (
        {word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in _FAILURE_FILLER}
        for text in (first, second)
    )
    return bool(left and right) and len(left & right) / min(len(left), len(right)) >= SAME_FAILURE_OVERLAP


def _traits(text: str) -> set[str]:
    return {trait for trait, pattern in _TRAITS.items() if re.search(pattern, text.lower())}


def plan_history(
    inputs: dict[str, str],
    rule_failure_modes: list[str],
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Decide how each prior record shapes the draft.

    Returns ``replace`` (rule failure mode -> record of the same part family),
    ``support`` (rule failure mode -> record of another part), and ``add``
    (records with no matching rule, each with its basis and shared traits).
    """
    part = inputs.get("component_name", "")
    part_traits = _traits(
        " ".join(
            inputs.get(field, "")
            for field in ("component_name", "vehicle_area", "material", "joining_method", "manufacturing_process", "interfaces")
        )
    )
    ordered = sorted(records, key=lambda record: -record["severity"])
    same = [record for record in ordered if same_part_family(part, record["component"])]
    other = [record for record in ordered if not same_part_family(part, record["component"])]

    replace: dict[str, dict[str, Any]] = {}
    support: dict[str, dict[str, Any]] = {}
    add: list[dict[str, Any]] = []
    drafted: set[str] = set()

    for record in same:
        key = _text_key(record["failure_mode"])
        if key in drafted:
            continue
        drafted.add(key)
        rule = next(
            (mode for mode in rule_failure_modes if mode not in replace and same_failure(mode, record["failure_mode"])),
            None,
        )
        if rule:
            replace[rule] = record
        else:
            add.append({"record": record, "basis": SAME_PART, "traits": []})

    added = 0
    for record in other:
        rule = next((mode for mode in rule_failure_modes if same_failure(mode, record["failure_mode"])), None)
        if rule:
            if rule not in replace:
                support.setdefault(rule, record)
            continue
        shared = part_traits & _traits(" ".join(record[key] for key in ("component", "function", "failure_mode")))
        key = _text_key(record["failure_mode"])
        if shared and key not in drafted and added < MAX_OTHER_PART_ROWS:
            drafted.add(key)
            added += 1
            add.append({"record": record, "basis": OTHER_PART, "traits": sorted(shared)})
    return {"replace": replace, "support": support, "add": add}
