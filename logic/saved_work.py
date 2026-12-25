"""Write a visitor's work to one JSON file and read it back.

The hosted demo has no accounts and no durable disk, so the visitor keeps the file.
Files are treated as untrusted: everything is checked before the app changes any state.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import pandas as pd

FILE_FORMAT = "biw-dfmea-saved-work"
FILE_VERSION = 1

NUMERIC_COLUMNS = {
    "Initial Severity", "Initial Occurrence", "Initial Detection", "Initial RPN",
    "Severity", "Occurrence", "Detection", "RPN",
    "Revised Severity", "Revised Occurrence", "Revised Detection", "Revised RPN",
    "RPN Reduction %", "AI Confidence Score", "Citation Count", "Coverage Score",
    "Source Rank", "Similarity Score",
}
# Text everywhere else, but a number in the retrieval log.
NUMERIC_CELLS = {("retrieved_sources_df", "Source Row")}


class SavedWorkError(ValueError):
    """The file cannot be opened. The message is shown to the visitor."""


@dataclass
class SavedWork:
    saved_at: str
    inputs: dict[str, str]
    draft_inputs: dict[str, str] | None
    demo_gap_mode: bool
    tables: dict[str, pd.DataFrame]
    chunks: list[dict[str, Any]]


def dump(
    inputs: dict[str, str],
    draft_inputs: dict[str, str] | None,
    demo_gap_mode: bool,
    tables: dict[str, pd.DataFrame],
    chunks: list[dict[str, Any]],
) -> bytes:
    payload = {
        "format": FILE_FORMAT,
        "version": FILE_VERSION,
        "saved_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "inputs": inputs,
        "draft_inputs": draft_inputs,
        "demo_gap_mode": bool(demo_gap_mode),
        "tables": {
            name: json.loads(
                frame.reset_index(drop=True).to_json(orient="split", index=False, double_precision=15)
            )
            for name, frame in tables.items()
        },
        "knowledge_base": chunks,
    }
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def fingerprint(raw: bytes) -> str:
    """Identify the contents of a saved file, ignoring when it was saved."""
    payload = json.loads(raw)
    del payload["saved_at"]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def load(raw: bytes, input_fields: list[str], table_columns: dict[str, list[str]]) -> SavedWork:
    """Parse and check a saved file. Raises SavedWorkError if any part is unusable."""
    try:
        payload = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError) as exc:
        raise SavedWorkError("This is not a saved work file, or it is damaged.") from exc
    if not isinstance(payload, dict) or payload.get("format") != FILE_FORMAT:
        raise SavedWorkError("This is not a saved work file from this app.")
    version = payload.get("version")
    if not isinstance(version, int) or version < 1:
        raise SavedWorkError("This saved work file is damaged (version).")
    if version > FILE_VERSION:
        raise SavedWorkError("This file was saved by a newer version of the app and cannot be opened here.")

    drafted = payload.get("draft_inputs")
    tables = _mapping(payload.get("tables"), "tables")
    chunks = payload.get("knowledge_base")
    if not isinstance(chunks, list):
        raise _damaged("knowledge base")
    return SavedWork(
        saved_at=str(payload.get("saved_at", "")),
        inputs=_inputs(payload.get("inputs"), input_fields),
        draft_inputs=None if drafted is None else _inputs(drafted, input_fields),
        demo_gap_mode=payload.get("demo_gap_mode") is not False,
        tables={name: _table(name, tables.get(name), columns) for name, columns in table_columns.items()},
        chunks=[_chunk(chunk) for chunk in chunks],
    )


def _damaged(part: str) -> SavedWorkError:
    return SavedWorkError(f"This saved work file is damaged ({part}).")


def _mapping(value: Any, part: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise _damaged(part)
    return value


def _inputs(value: Any, fields: list[str]) -> dict[str, str]:
    values = _mapping(value, "part inputs")
    return {field: _text(values.get(field), "part inputs") or "" for field in fields}


def _text(value: Any, part: str) -> str | None:
    if value is None or isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        return str(value)
    raise _damaged(part)


def _number(value: Any, part: str) -> float | int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise _damaged(part)
    return value


def _table(name: str, value: Any, columns: list[str]) -> pd.DataFrame:
    table = _mapping(value, name)
    saved_columns, rows = table.get("columns"), table.get("data")
    if not isinstance(saved_columns, list) or not isinstance(rows, list):
        raise _damaged(name)
    if any(not isinstance(row, list) or len(row) != len(saved_columns) for row in rows):
        raise _damaged(name)
    if not rows:
        return pd.DataFrame(columns=columns)
    data: dict[str, Any] = {}
    for column in columns:
        # A column added to the app after the file was saved opens as blank.
        cells = [row[saved_columns.index(column)] for row in rows] if column in saved_columns else [None] * len(rows)
        if column in NUMERIC_COLUMNS or (name, column) in NUMERIC_CELLS:
            data[column] = pd.to_numeric(pd.Series([_number(cell, f"{name}, {column}") for cell in cells]))
        elif column in saved_columns:
            data[column] = [_text(cell, f"{name}, {column}") for cell in cells]
        else:
            data[column] = [""] * len(rows)
    return pd.DataFrame(data, columns=columns)


def _chunk(value: Any) -> dict[str, Any]:
    chunk = _mapping(value, "knowledge base")
    metadata = _mapping(chunk.get("metadata"), "knowledge base")
    if not isinstance(chunk.get("chunk_id"), str) or not isinstance(chunk.get("chunk_text"), str):
        raise _damaged("knowledge base")
    return {
        "chunk_id": chunk["chunk_id"],
        "chunk_text": chunk["chunk_text"],
        "metadata": {
            key: item if key == "row_number" and type(item) is int else _text(item, "knowledge base") or ""
            for key, item in metadata.items()
        },
    }
