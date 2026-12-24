"""Module 10 baseline: leakage guard, training run and outputs (M10; FE-2, FE-3, FE-6).

No database and no network: the dataset is a small synthetic JSONL in ``tmp_path``.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from ml import predict as ml_predict
from ml.features import FORBIDDEN, LeakageError, assert_no_leakage, load_jsonl, split_xy
from ml.train_baseline import main as train_main

STATUS_FOR = {"2xx": 200, "4xx": 422, "5xx": 500}


def _features(label: str, i: int) -> dict[str, Any]:
    """Pre-execution features shaped like executor/features.py; unique per (label, i)."""
    base: dict[str, Any] = {
        "method": ("GET", "POST", "PUT", "DELETE")[i % 4],
        "path_depth": 1 + i % 3, "path_param_count": i % 2, "query_param_count": i % 3,
        "body_param_count": 2 + i % 4, "required_count": 2 + i % 3,
        "provided_count": 2 + i % 3, "missing_required_count": 0,
        "type_violation_count": 0, "enum_violation_count": 0, "below_min_count": 0,
        "above_max_count": 0, "length_violation_count": 0, "has_auth": bool(i % 2),
        "auth_omitted": False, "body_field_count": 2 + i % 4, "category": "positive",
        "rule_type": "valid", "is_multi_step": False, "step_index": i,
    }
    if label == "4xx":
        base.update(category="negative", rule_type=("missing_required", "wrong_type")[i % 2],
                    missing_required_count=1 + i % 2, type_violation_count=i % 2)
    elif label == "5xx":
        base.update(category="boundary", rule_type="below_min_length",
                    length_violation_count=1, method="POST")
    return base


def _record(label: str, i: int) -> dict[str, Any]:
    return {"id": i, "session_id": 1, "project_id": 1 + i % 2, "operation_key": "POST /x",
            "features": _features(label, i), "label": label,
            "status_code": STATUS_FOR[label], "created_at": None}


def _write(path: Path, records: list[dict[str, Any]]) -> Path:
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


@pytest.mark.fr("M10")
def test_ATC_35_ml_features_have_no_leakage_and_training_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    records = [_record(lab, i) for lab in STATUS_FOR for i in range(30)]
    data = _write(tmp_path / "data.jsonl", records)

    # Positive: only pre-execution columns; status_code (top level) is never a feature.
    x, y = split_xy(load_jsonl(data))
    assert len(x) == 90 and set(y) == {"2xx", "4xx", "5xx"}
    assert not [c for c in x.columns if any(w in c.lower() for w in FORBIDDEN)]
    assert "status_code" not in x.columns and "label" not in x.columns
    assert {"method=POST", "category=negative", "rule_type=below_min_length"} <= set(x.columns)
    assert not [c for c in x.columns if c.startswith("_")]  # source metadata dropped

    # Negative: a post-execution key in the features dict trips the leakage guard.
    leaky = _record("2xx", 99)
    leaky["features"]["status_code"] = 200
    with pytest.raises(LeakageError):
        load_jsonl(_write(tmp_path / "leaky.jsonl", [leaky]))
    for bad in (["latency_ms"], ["Response_size"], ["verdict"]):
        with pytest.raises(LeakageError):
            assert_no_leakage(bad)
    assert_no_leakage(["has_auth", "missing_required_count"])

    # Training run writes the model, metrics and confusion matrix (boundary: min == data size
    # is allowed after the 90 -> 90 dedup; min-records counts raw records).
    models, reports = tmp_path / "models", tmp_path / "reports"
    assert train_main(["--data", str(data), "--out-models", str(models),
                       "--out-reports", str(reports), "--min-records", "90"]) == 0
    assert (models / "rf_baseline.joblib").is_file()
    assert (reports / "confusion_matrix.png").stat().st_size > 0
    for name in ("classification_report.txt", "feature_importance.png", "dataset_summary.md"):
        assert (reports / name).is_file()
    metrics = json.loads((reports / "metrics.json").read_text(encoding="utf-8"))
    assert {"accuracy", "precision_macro", "recall_macro", "f1_macro",
            "confusion_matrix"} <= set(metrics)
    cm = metrics["confusion_matrix"]
    assert len(cm) == 3 and all(len(row) == 3 for row in cm)
    assert sum(map(sum, cm)) == metrics["test_size"] == 18
    assert metrics["records_raw"] == 90 and metrics["stratified"] is True
    assert 0.0 <= metrics["baseline_majority"]["accuracy"] <= metrics["accuracy"] <= 1.0

    # Duplicates across seeds are dropped before the split.
    dup = _write(tmp_path / "dup.jsonl", records + records[:30])
    assert train_main(["--data", str(dup), "--out-models", str(tmp_path / "m2"),
                       "--out-reports", str(tmp_path / "r2"), "--min-records", "60"]) == 0
    dup_metrics = json.loads((tmp_path / "r2" / "metrics.json").read_text(encoding="utf-8"))
    assert (dup_metrics["records_raw"], dup_metrics["records_dedup"]) == (120, 90)

    # predict(): labels and probabilities for pre-execution dicts.
    bundle = ml_predict.load_model(models / "rf_baseline.joblib")
    preds = ml_predict.predict(bundle, [_features("2xx", 1), _features("5xx", 2)])
    assert len(preds) == 2
    for p in preds:
        assert p["label"] in {"2xx", "4xx", "5xx"}
        assert set(p["probabilities"]) == {"2xx", "4xx", "5xx"}
        assert sum(p["probabilities"].values()) == pytest.approx(1.0, abs=1e-3)
    with pytest.raises(LeakageError):
        ml_predict.predict(bundle, [{**_features("2xx", 1), "latency_ms": 12}])

    # Exception: --min-records above the data size -> clean exit 2, nothing written.
    capsys.readouterr()
    empty_out = tmp_path / "never"
    with pytest.raises(SystemExit) as exc:
        train_main(["--data", str(data), "--out-models", str(empty_out),
                    "--out-reports", str(empty_out), "--min-records", "10000"])
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert "min-records" in err and "Traceback" not in err
    assert not empty_out.exists()
