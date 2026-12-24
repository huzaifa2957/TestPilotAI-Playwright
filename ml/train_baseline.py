"""Train the Module 10 Random Forest baseline and write metrics (FE-3, FE-4, FE-6).

Usage (repo root, venv active):
    python -m ml.train_baseline --data ml/data/dataset.jsonl \
        --out-models ml/models --out-reports ml/reports --min-records 1500

Steps: load the JSONL -> encode pre-execution features only (ml.features, FR13.1 rule) ->
drop exact duplicate (features, label) rows -> stratified 80/20 split (random_state 42) ->
RandomForestClassifier(n_estimators=300, class_weight="balanced") plus a majority-class
baseline (and XGBoost if it is installed) -> metrics, confusion matrix and plots.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import joblib
import matplotlib

matplotlib.use("Agg")  # headless: files only, no window

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.dummy import DummyClassifier  # noqa: E402
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    accuracy_score,
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.model_selection import StratifiedKFold, cross_validate, train_test_split  # noqa: E402

from ml.features import LABEL_COLUMN, LABELS, SOURCE_COLUMN, load_jsonl, split_xy  # noqa: E402

RANDOM_STATE = 42
TEST_SIZE = 0.2
CV_FOLDS = 5
MODEL_FILE = "rf_baseline.joblib"
COLUMNS_FILE = "feature_columns.json"
REPO_ROOT = Path(__file__).resolve().parents[1]


class DatasetTooSmallError(ValueError):
    """The dataset has fewer records than ``--min-records``."""


def _scores(y_true: pd.Series, y_pred: np.ndarray) -> dict[str, Any]:
    """Accuracy, macro and per-class precision/recall/F1 over the fixed label order."""
    labels = list(LABELS)
    p, r, f, s = precision_recall_fscore_support(
        y_true, y_pred, labels=labels, zero_division=0
    )
    pm, rm, fm, _ = precision_recall_fscore_support(
        y_true, y_pred, labels=labels, average="macro", zero_division=0
    )
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision_macro": round(float(pm), 4),
        "recall_macro": round(float(rm), 4),
        "f1_macro": round(float(fm), 4),
        "per_class": {
            lab: {"precision": round(float(p[i]), 4), "recall": round(float(r[i]), 4),
                  "f1": round(float(f[i]), 4), "support": int(s[i])}
            for i, lab in enumerate(labels)
        },
    }


def _report(y_true: pd.Series, y_pred: np.ndarray) -> str:
    return classification_report(
        y_true, y_pred, labels=list(LABELS), digits=3, zero_division=0
    )


def _xgboost_scores(
    x_train: pd.DataFrame, y_train: pd.Series, x_test: pd.DataFrame, y_test: pd.Series,
) -> dict[str, Any] | None:
    """Optional XGBoost comparison; ``None`` when xgboost is not installed (no hard dep)."""
    try:
        from xgboost import XGBClassifier
    except ImportError:
        return None
    from sklearn.preprocessing import LabelEncoder

    enc = LabelEncoder().fit(list(LABELS))
    model = XGBClassifier(
        n_estimators=300, random_state=RANDOM_STATE, eval_metric="mlogloss",
        num_class=len(LABELS), objective="multi:softprob",
    )
    model.fit(x_train, enc.transform(y_train))
    return _scores(y_test, enc.inverse_transform(model.predict(x_test)))


def _cross_validation(x: pd.DataFrame, y: pd.Series) -> dict[str, Any] | None:
    """Stratified 5-fold CV of RF vs. majority on the deduplicated rows (stability check).

    The 80/20 split stays the headline result; with few unique rows its test set is small,
    so mean +- std over 5 folds shows how much the score depends on the split. ``None`` if a
    class has fewer than 5 rows.
    """
    if y.value_counts().min() < CV_FOLDS:
        return None
    folds = StratifiedKFold(n_splits=CV_FOLDS, shuffle=True, random_state=RANDOM_STATE)
    out: dict[str, Any] = {"folds": CV_FOLDS}
    for name, model in (
        ("random_forest", RandomForestClassifier(
            n_estimators=300, class_weight="balanced", random_state=RANDOM_STATE, n_jobs=-1)),
        ("baseline_majority", DummyClassifier(strategy="most_frequent")),
    ):
        res = cross_validate(model, x, y, cv=folds, scoring=("accuracy", "f1_macro"))
        out[name] = {
            "accuracy_mean": round(float(res["test_accuracy"].mean()), 4),
            "accuracy_std": round(float(res["test_accuracy"].std()), 4),
            "f1_macro_mean": round(float(res["test_f1_macro"].mean()), 4),
            "f1_macro_std": round(float(res["test_f1_macro"].std()), 4),
        }
    return out


def _plot_confusion(cm: np.ndarray, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(5, 4.4))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(LABELS)), LABELS)
    ax.set_yticks(range(len(LABELS)), LABELS)
    ax.set_xlabel("Predicted outcome")
    ax.set_ylabel("Actual outcome")
    ax.set_title("Random Forest baseline: confusion matrix")
    threshold = cm.max() / 2 if cm.size and cm.max() else 0
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax.text(j, i, str(int(cm[i, j])), ha="center", va="center",
                    color="white" if cm[i, j] > threshold else "black", fontsize=12)
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _plot_importance(model: RandomForestClassifier, columns: list[str], path: Path) -> None:
    order = np.argsort(model.feature_importances_)[::-1][:15][::-1]
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.barh([columns[i] for i in order], model.feature_importances_[order], color="#4C72B0")
    ax.set_xlabel("Mean decrease in impurity")
    ax.set_title("Random Forest baseline: top 15 features")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _counts(series: pd.Series) -> dict[str, int]:
    return {str(k): int(v) for k, v in series.value_counts().sort_index().items()}


def _summary_md(frame: pd.DataFrame, dedup: pd.DataFrame, metrics: dict[str, Any]) -> str:
    def table(title: str, raw: dict[str, int], uniq: dict[str, int]) -> list[str]:
        lines = [f"## {title}", "", "| value | records | after dedup |", "|---|---|---|"]
        lines += [f"| {k} | {raw[k]} | {uniq.get(k, 0)} |" for k in raw]
        return [*lines, ""]

    rf, base = metrics, metrics["baseline_majority"]
    out = [
        "# Module 10 dataset summary", "",
        f"- Records: {metrics['records_raw']} raw, {metrics['records_dedup']} after dropping "
        f"exact duplicate (features, label) rows.",
        f"- Split: {metrics['train_size']} train / {metrics['test_size']} test "
        f"(stratified: {metrics['stratified']}, random_state {RANDOM_STATE}).",
        f"- Features: {metrics['n_features']} pre-execution columns.", "",
    ]
    out += table("Label", _counts(frame[LABEL_COLUMN]), _counts(dedup[LABEL_COLUMN]))
    src = f"_{SOURCE_COLUMN}"
    if src in frame.columns:
        out += table("Source (project_id)", _counts(frame[src]), _counts(dedup[src]))
    if "category" in frame.columns:
        out += table("Test category", _counts(frame["category"]), _counts(dedup["category"]))
    out += [
        "## Test-set metrics", "",
        "| model | accuracy | precision (macro) | recall (macro) | F1 (macro) |",
        "|---|---|---|---|---|",
        f"| Random Forest | {rf['accuracy']} | {rf['precision_macro']} | "
        f"{rf['recall_macro']} | {rf['f1_macro']} |",
        f"| Majority class | {base['accuracy']} | {base['precision_macro']} | "
        f"{base['recall_macro']} | {base['f1_macro']} |",
    ]
    if metrics.get("xgboost"):
        xg = metrics["xgboost"]
        out.append(f"| XGBoost | {xg['accuracy']} | {xg['precision_macro']} | "
                   f"{xg['recall_macro']} | {xg['f1_macro']} |")
    if metrics.get("cv_5fold"):
        cv = metrics["cv_5fold"]
        out += ["", f"## Stratified {cv['folds']}-fold cross-validation (deduplicated rows)", "",
                "| model | accuracy (mean ± std) | F1 macro (mean ± std) |", "|---|---|---|"]
        for name, label in (("random_forest", "Random Forest"),
                            ("baseline_majority", "Majority class")):
            s = cv[name]
            out.append(f"| {label} | {s['accuracy_mean']} ± {s['accuracy_std']} | "
                       f"{s['f1_macro_mean']} ± {s['f1_macro_std']} |")
    return "\n".join(out) + "\n"


def train(data: Path, out_models: Path, out_reports: Path, min_records: int) -> dict[str, Any]:
    """Train the baseline on ``data`` and write the model and reports; return the metrics.

    Raises:
        DatasetTooSmallError: fewer than ``min_records`` records (nothing is written).
        LeakageError: a feature column mentions post-execution information.
    """
    frame = load_jsonl(data)
    if len(frame) < min_records:
        raise DatasetTooSmallError(
            f"dataset has {len(frame)} records, fewer than --min-records {min_records}"
        )
    frame = frame[frame[LABEL_COLUMN].isin(LABELS)].reset_index(drop=True)
    x_all, y_all = split_xy(frame)

    # Exact duplicates (same features AND label) come from re-running the same rules with
    # other seeds; left in, copies land on both sides of the split and inflate test scores.
    keep = ~pd.concat([x_all, y_all], axis=1).duplicated()
    x, y, dedup = x_all[keep], y_all[keep], frame[keep]

    stratified = bool(y.value_counts().min() >= 2 and y.nunique() > 1)
    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=TEST_SIZE, random_state=RANDOM_STATE,
        stratify=y if stratified else None,
    )

    rf = RandomForestClassifier(
        n_estimators=300, class_weight="balanced", random_state=RANDOM_STATE, n_jobs=-1,
    )
    rf.fit(x_train, y_train)
    rf_pred = rf.predict(x_test)
    dummy = DummyClassifier(strategy="most_frequent").fit(x_train, y_train)
    dummy_pred = dummy.predict(x_test)

    columns = list(x.columns)
    cm = confusion_matrix(y_test, rf_pred, labels=list(LABELS))
    metrics: dict[str, Any] = {
        **_scores(y_test, rf_pred),
        "confusion_matrix": cm.tolist(),
        "labels": list(LABELS),
        "baseline_majority": {
            **_scores(y_test, dummy_pred), "predicts": str(dummy_pred[0]),
        },
        "records_raw": int(len(frame)),
        "records_dedup": int(len(x)),
        "train_size": int(len(x_train)),
        "test_size": int(len(x_test)),
        "n_features": len(columns),
        "stratified": stratified,
        "model": "RandomForestClassifier(n_estimators=300, class_weight='balanced', "
                 "random_state=42)",
    }
    cv = _cross_validation(x, y)
    if cv is not None:
        metrics["cv_5fold"] = cv
    xgb = _xgboost_scores(x_train, y_train, x_test, y_test)
    if xgb is not None:
        metrics["xgboost"] = xgb

    out_models.mkdir(parents=True, exist_ok=True)
    out_reports.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": rf, "feature_columns": columns, "labels": list(LABELS)},
                out_models / MODEL_FILE)
    (out_models / COLUMNS_FILE).write_text(json.dumps(columns, indent=2) + "\n",
                                           encoding="utf-8")
    (out_reports / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n",
                                              encoding="utf-8")
    (out_reports / "classification_report.txt").write_text(
        "Random Forest baseline (test set)\n\n" + _report(y_test, rf_pred)
        + "\n\nMajority-class baseline (test set)\n\n" + _report(y_test, dummy_pred),
        encoding="utf-8",
    )
    _plot_confusion(cm, out_reports / "confusion_matrix.png")
    _plot_importance(rf, columns, out_reports / "feature_importance.png")
    (out_reports / "dataset_summary.md").write_text(_summary_md(frame, dedup, metrics),
                                                    encoding="utf-8")
    return metrics


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: parse arguments, train, print the headline metrics."""
    parser = argparse.ArgumentParser(description="Train the Module 10 Random Forest baseline.")
    parser.add_argument("--data", type=Path, default=REPO_ROOT / "ml" / "data" / "dataset.jsonl")
    parser.add_argument("--out-models", type=Path, default=REPO_ROOT / "ml" / "models")
    parser.add_argument("--out-reports", type=Path, default=REPO_ROOT / "ml" / "reports")
    parser.add_argument("--min-records", type=int, default=1500)
    args = parser.parse_args(argv)
    if not args.data.is_file():
        parser.exit(2, f"error: dataset file not found: {args.data}\n")
    try:
        m = train(args.data, args.out_models, args.out_reports, args.min_records)
    except DatasetTooSmallError as exc:
        parser.exit(2, f"error: {exc}\n")
    base = m["baseline_majority"]
    print(f"records {m['records_raw']} -> {m['records_dedup']} after dedup; "
          f"train {m['train_size']} / test {m['test_size']}")
    print(f"Random Forest : accuracy {m['accuracy']}  macro F1 {m['f1_macro']}")
    print(f"Majority class: accuracy {base['accuracy']}  macro F1 {base['f1_macro']}")
    if "cv_5fold" in m:
        rf_cv, base_cv = m["cv_5fold"]["random_forest"], m["cv_5fold"]["baseline_majority"]
        print(f"5-fold CV     : RF macro F1 {rf_cv['f1_macro_mean']} ± {rf_cv['f1_macro_std']}"
              f"  vs majority {base_cv['f1_macro_mean']}")
    if "xgboost" in m:
        print(f"XGBoost       : accuracy {m['xgboost']['accuracy']}  "
              f"macro F1 {m['xgboost']['f1_macro']}")
    print(f"reports in {args.out_reports}, model in {args.out_models / MODEL_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
