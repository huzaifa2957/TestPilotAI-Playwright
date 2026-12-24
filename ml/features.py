"""Feature matrix for the Module 10 outcome model (FE-2; FR13.1 rule).

Only the pre-execution ``features`` dict of each dataset record (written by
``backend/app/services/executor/features.py``) becomes model input. Top-level fields of the
exported JSONL such as ``status_code``, ``id`` or ``created_at`` are never features, and a
leakage guard rejects any column whose name mentions post-execution information.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

import pandas as pd

#: Words that mark post-execution information; no feature column may contain them.
FORBIDDEN: tuple[str, ...] = ("status", "latency", "response", "verdict")
#: Categorical features that are one-hot encoded.
CATEGORICAL: tuple[str, ...] = ("method", "category", "rule_type")
#: The three outcome classes (FE-4).
LABELS: tuple[str, ...] = ("2xx", "4xx", "5xx")
LABEL_COLUMN = "label"
SOURCE_COLUMN = "project_id"


class LeakageError(ValueError):
    """A feature column carries post-execution information (FR13.1 rule)."""


def assert_no_leakage(columns: Iterable[str]) -> None:
    """Raise :class:`LeakageError` if any column name contains a :data:`FORBIDDEN` word.

    An explicit ``raise`` (not ``assert``) so that ``python -O`` cannot disable the guard.
    """
    leaked = sorted(
        str(c) for c in columns if any(word in str(c).lower() for word in FORBIDDEN)
    )
    if leaked:
        raise LeakageError(f"post-execution columns are not allowed as features: {leaked}")


def read_records(path: Path) -> list[dict[str, Any]]:
    """Read a JSON Lines dataset file into a list of row dicts (blank lines skipped)."""
    with Path(path).open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def records_to_frame(records: Sequence[Mapping[str, Any]]) -> pd.DataFrame:
    """Expand each record's ``features`` dict into columns, plus ``label`` and the source.

    Raises:
        LeakageError: a feature key mentions post-execution information.
    """
    rows: list[dict[str, Any]] = []
    for rec in records:
        features = dict(rec.get("features") or {})
        assert_no_leakage(features)
        row = {**features, LABEL_COLUMN: rec.get(LABEL_COLUMN)}
        if SOURCE_COLUMN in rec:
            row[f"_{SOURCE_COLUMN}"] = rec[SOURCE_COLUMN]
        rows.append(row)
    return pd.DataFrame(rows)


def load_jsonl(path: Path) -> pd.DataFrame:
    """Load an exported dataset JSONL file into a DataFrame (features + label + source)."""
    return records_to_frame(read_records(path))


def _numeric(column: pd.Series) -> pd.Series:
    """Bools (also inside object columns) as 0/1; everything else as a number (NaN if not)."""
    return pd.to_numeric(
        column.map(lambda v: int(v) if isinstance(v, bool) else v), errors="coerce"
    )


def encode(features: pd.DataFrame) -> pd.DataFrame:
    """Numeric feature matrix: bools as 0/1, numbers as stored, one-hot of :data:`CATEGORICAL`.

    Columns starting with ``_`` (metadata such as the source) and ``label`` are dropped.

    Raises:
        LeakageError: a resulting column mentions post-execution information.
    """
    df = features.drop(
        columns=[c for c in features.columns if c == LABEL_COLUMN or str(c).startswith("_")]
    ).copy()
    present = [c for c in CATEGORICAL if c in df.columns]
    for col in present:
        df[col] = df[col].astype(str)
    df = pd.get_dummies(df, columns=present, prefix=present, prefix_sep="=", dtype=int)
    df = df.apply(_numeric).fillna(0)
    df = df[sorted(df.columns)]
    assert_no_leakage(df.columns)
    return df


def align(matrix: pd.DataFrame, feature_columns: Sequence[str]) -> pd.DataFrame:
    """Reindex ``matrix`` to the training columns; unseen one-hot columns become 0."""
    return matrix.reindex(columns=list(feature_columns), fill_value=0)


def split_xy(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Return the encoded feature matrix and the label series of a loaded dataset."""
    return encode(frame), frame[LABEL_COLUMN].astype(str)
