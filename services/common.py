"""Shared data structures for deterministic engineering services."""

from dataclasses import dataclass

import pandas as pd

@dataclass(frozen=True)
class RuleContext:
    inputs: dict[str, str]
    text: str

    def has_any(self, terms: list[str]) -> bool:
        return any(term.lower() in self.text for term in terms)


def empty_df(columns: list[str]) -> pd.DataFrame:
    return pd.DataFrame(columns=columns)
