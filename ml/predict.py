"""Load the Module 10 baseline and predict outcomes before execution (FE-4; used by IT-2).

Rule (FR13.1): the input dicts hold pre-execution features only (the keys of
``backend/app/services/executor/features.py::FEATURE_KEYS``); the leakage guard rejects
post-execution keys.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from ml.features import align, assert_no_leakage, encode


def load_model(path: Path | str) -> dict[str, Any]:
    """Load the bundle written by ``ml.train_baseline``: ``{model, feature_columns, labels}``."""
    bundle = joblib.load(Path(path))
    if not {"model", "feature_columns", "labels"} <= set(bundle):
        raise ValueError(f"{path} is not a Module 10 model bundle")
    return bundle


def predict(
    bundle: Mapping[str, Any], features_dicts: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Predict ``2xx``/``4xx``/``5xx`` for each feature dict, with class probabilities.

    Returns one ``{"label": str, "probabilities": {label: float}}`` per input, in order.

    Raises:
        LeakageError: an input dict has a post-execution key.
    """
    if not features_dicts:
        return []
    for features in features_dicts:
        assert_no_leakage(features)
    matrix = align(encode(pd.DataFrame([dict(f) for f in features_dicts])),
                   bundle["feature_columns"])
    model = bundle["model"]
    probabilities = model.predict_proba(matrix)
    classes = [str(c) for c in model.classes_]
    out = []
    for row in probabilities:
        probs = {label: 0.0 for label in bundle["labels"]}
        probs.update({c: round(float(p), 4) for c, p in zip(classes, row, strict=True)})
        out.append({"label": classes[int(row.argmax())], "probabilities": probs})
    return out
