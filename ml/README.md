# Module 10: ML outcome-prediction baseline (offline)

This is an offline Random Forest that predicts the outcome class of a test request **before it is sent**:
- `2xx`: valid;
- `4xx`: rejected;
- `5xx`: fault.

SRS references: FE-1 (dataset), FE-2 (features), FE-3 (baseline model), FE-4 (2xx/4xx/5xx), FE-6 (metrics).

Rule (FR13.1): only pre-execution features are used. There is no UI and no runtime ranking (FR13.x and FR17.3 are out of scope).

## Files
| Path | What |
|---|---|
| `features.py` | JSONL → DataFrame. One-hot encoding of `method`, `category`, `rule_type`. Numeric features as stored by `backend/app/services/executor/features.py`. The leakage guard rejects any column containing `status`, `latency`, `response` or `verdict`. |
| `train_baseline.py` | Drops duplicates, makes a stratified 80/20 split (random_state 42), trains `RandomForestClassifier(n_estimators=300, class_weight="balanced")` plus a majority-class baseline (and XGBoost if it is installed), then writes the metrics and plots. |
| `predict.py` | `load_model(path)` and `predict(bundle, feature_dicts)`, which return a label and class probabilities. Used by IT-2. |
| `data/dataset.jsonl` | The exported dataset (git-ignored; regenerate it as below). |
| `models/rf_baseline.joblib` | `{model, feature_columns, labels}`; `feature_columns.json` holds the column list. |
| `reports/` | `metrics.json`, `classification_report.txt`, `confusion_matrix.png`, `feature_importance.png`, `dataset_summary.md`. |

## Regenerate the dataset and retrain
From the repo root with the venv active:

```powershell
pip install -r backend/requirements-ml.txt          # once (also pulled in by requirements-dev.txt)
cd backend; alembic upgrade head; cd ..              # dev DB from DATABASE_URL in .env
python scripts/generate_dataset.py --petstore        # 30 seeds x (demo API + Petstore v3), ~25 min
python -m ml.train_baseline --data ml/data/dataset.jsonl `
    --out-models ml/models --out-reports ml/reports --min-records 1500
```

What `generate_dataset.py` does:
- It starts the demo API on `--demo-url` (default `http://localhost:8001`) if nothing answers there.
- It creates or reuses the user `ml-dataset@testpilot-ai.dev` and two projects.
- For each seed it runs a full session (all operations, all categories, schema rules, authorization confirmed by the script user). The demo API is reset before every demo run.
- Petstore failures are logged and skipped.
- At the end it exports only these projects' records and prints the counts per label and per source.

Re-running appends sessions. The trainer removes the exact duplicates.

Without Petstore (offline): `python scripts/generate_dataset.py`. That gives 30 demo runs only.

## Limitations (LI-7)
- **Small, synthetic-leaning dataset.** The data comes from 11 APIs: our own demo API (with planted bugs), Swagger Petstore v3 and v2, httpbin, FakeRESTApi, Cat Facts, APIs.guru, PokeAPI, VAmPI and the EMB benchmark APIs rest-ncs and rest-scs. The requests come from our own schema-rule generator, not from real traffic.
- **Coarse features, so heavy deduplication.** The features are counts and categories. Different seeds produce different concrete values but mostly identical feature vectors, so most records are exact duplicates and are dropped before the split. In the committed run (Prompt 24), 7,132 records from 15 projects (11 APIs) became 314 unique rows. The test set therefore has 63 rows, and `metrics.json` also reports a stratified 5-fold CV. (The Prompt 15 run had 5,788 records from 2 APIs and 120 unique rows.)
- **The labels mirror the generator.** A negative case is designed to produce a 4xx, so 4xx is easy to predict from `category`/`rule_type`. The 5xx class is rare: it comes from the planted bugs plus Petstore's server errors. Its scores rest on few test rows.
- **Noisy labels on Petstore.** Petstore is a live, shared server: its state changes between runs, so the same features can carry different labels.
- **No generalisation claim.** The model has not been validated on an unseen API. Treat it as a baseline for FE-3/FE-6, not as a production predictor. Transformer models (CodeBERT/DistilBERT) are out of scope in this phase.
