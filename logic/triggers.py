"""Find which part inputs trigger a rule, ignoring terms the engineer ruled out."""

from __future__ import annotations

import re

# Words that rule out the term right after them: "no welds", "without structural adhesive".
_NEGATOR = re.compile(r"\b(?:no|without|non|not (?:exposed|subject|subjected) to|free (?:of|from))\b")
_CLAUSE_END = re.compile(r"[.;,\n]|\bbut\b|\bhowever\b")

# "Impact" here is a surface or road load, not a crash load case.
_NON_CRASH_IMPACT = re.compile(r"\b(?:stone|pothole|gravel|curb) impacts?\b")

_CRASH_CASES = (
    ("roof crush", r"\broof crush\b"),
    ("frontal impact", r"\b(?:front|frontal|offset)(?: \w+)? (?:impact|crash)\b"),
    ("rear impact", r"\brear (?:impact|crash)\b"),
    ("side impact", r"\b(?:side|pole) (?:impact|crash)\b"),
)


def _is_ruled_out(clause: str, start: int) -> bool:
    """Tell whether a negator applies to the term at ``start``.

    Only one word may sit between them, or an "X or Y" list. So "no margin on crash load"
    still counts as a crash concern: a surplus row is easy to reject, a missing one is
    easy to miss.
    """
    negators = list(_NEGATOR.finditer(clause, 0, start))
    if not negators:
        return False
    *listed, last = re.split(r"\b(?:or|nor)\b", clause[negators[-1].end():start])
    return len(re.findall(r"\w+", last)) <= 1 and all(len(re.findall(r"\w+", item)) <= 2 for item in listed)


def find_trigger(fields: dict[str, str], terms: list[str]) -> str:
    """Return where a term is present, such as '"spot weld" in joining method', or ''."""
    for name, value in fields.items():
        for clause in _CLAUSE_END.split(str(value).lower()):
            for term in terms:
                start = clause.find(term.lower())
                while start != -1:
                    if not _is_ruled_out(clause, start):
                        return f'"{term}" in {name.replace("_", " ")}'
                    start = clause.find(term.lower(), start + 1)
    return ""


def crash_load_cases(fields: dict[str, str]) -> list[str]:
    """Name the crash load cases that the inputs state, in a fixed order."""
    clauses = [
        _NON_CRASH_IMPACT.sub(" ", clause)
        for value in fields.values()
        for clause in _CLAUSE_END.split(str(value).lower())
    ]
    return [
        name
        for name, pattern in _CRASH_CASES
        if any(
            (match := re.search(pattern, clause)) and not _is_ruled_out(clause, match.start())
            for clause in clauses
        )
    ]
