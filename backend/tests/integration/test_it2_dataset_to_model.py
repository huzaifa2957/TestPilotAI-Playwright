"""ATC-37 (IT-2): executor -> dataset export -> trained baseline -> predictions (FR17.5, M10).

Two sessions (seeds 1 and 2) run against the demo fixture; the dataset is exported to
``tmp_path``, the Module 10 Random Forest is trained there (``min_records`` lowered for the
test) and the loaded model predicts on five exported feature dicts. Nothing is written to
the committed ``ml/models`` or ``ml/reports``.
"""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from ml.predict import load_model, predict
from ml.train_baseline import MODEL_FILE, train
from sqlalchemy.orm import Session

from app.services.executor.dataset import export_dataset
from tests.conftest import demo_token

LABELS = {"2xx", "4xx", "5xx"}
CATEGORIES = ["positive", "negative", "boundary", "multi_step"]


@pytest.mark.fr("FR17.5", "M10")
def test_ATC_37_IT2_executor_dataset_trained_model_predicts(
    client: TestClient, db: Session, make_demo_project, demo_api_clean: dict[str, Any],
    tmp_path,
) -> None:
    base_url = demo_api_clean["base_url"]
    token = demo_token(base_url)
    pid, headers = make_demo_project(base_url, {"auth_type": "bearer", "token": token})
    keys = [n["id"] for n in client.get(f"/api/projects/{pid}/dependency-graph",
                                        headers=headers).json()["nodes"]]

    for seed in (1, 2):
        created = client.post(f"/api/projects/{pid}/sessions", json={
            "scope": {"operation_keys": keys}, "categories": CATEGORIES,
            "strategies": {"schema_rules": True}, "authorization_confirmed": True,
            "seed": seed,
        }, headers=headers)
        assert created.status_code == 201, created.text
        run = client.post(f"/api/sessions/{created.json()['session_id']}/run", headers=headers)
        assert run.status_code == 200 and run.json()["status"] == "completed", run.text

    data = tmp_path / "dataset.jsonl"
    count = export_dataset(db, data, project_ids=[pid])
    assert count > 0
    text = data.read_text(encoding="utf-8")
    assert token not in text  # FR17.5: credentials masked in the dataset
    rows = [json.loads(line) for line in text.splitlines()]
    assert len(rows) == count and {r["label"] for r in rows} <= LABELS

    metrics = train(data, tmp_path / "models", tmp_path / "reports", min_records=50)
    assert metrics["records_raw"] == count
    assert (tmp_path / "models" / MODEL_FILE).is_file()
    assert (tmp_path / "reports" / "metrics.json").is_file()

    bundle = load_model(tmp_path / "models" / MODEL_FILE)
    preds = predict(bundle, [r["features"] for r in rows[:5]])
    assert len(preds) == 5
    for p in preds:
        assert p["label"] in LABELS
        assert set(p["probabilities"]) <= LABELS
        assert abs(sum(p["probabilities"].values()) - 1.0) < 1e-3
