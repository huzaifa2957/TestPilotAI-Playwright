# TestPilot AI

TestPilot AI is a web-based, AI-assisted platform for automated REST API testing. A user uploads an OpenAPI 3.x / Swagger 2.0 specification (YAML or JSON). The system:
1. validates it;
2. infers producer–consumer dependencies between endpoints to build an Operation Dependency Graph;
3. plans valid multi-step call sequences;
4. generates and executes test cases against the target API, with masked evidence;
5. measures black-box API coverage.

Every execution feeds a labelled dataset used to train an ML outcome-prediction baseline. This is a Final Year Project (BS Software Engineering, COMSATS University Islamabad).

## Prerequisites
- Python 3.11
- Node.js 20+
- **Either** PostgreSQL 15/16 installed locally **or** Docker (used for PostgreSQL only)

All commands below run from the **repository root** unless a `cd` is shown.

## Setup

### 1. Clone and enable the commit hook (once per clone)
```bash
git clone https://github.com/huzaifa2957/TestPilotAI-Playwright.git
cd TestPilotAI-Playwright
git config core.hooksPath .githooks
```

### 2. Database: pick one option
**Option A: local PostgreSQL.** Install PostgreSQL and make sure `psql` is on your `PATH` (Windows: `C:\Program Files\PostgreSQL\16\bin`). Then create the databases `testpilot` and `testpilot_test`. psql prompts for the `postgres` password. The script is idempotent:
```powershell
# Windows
powershell -ExecutionPolicy Bypass -File scripts\db\create_local_db.ps1
```
```bash
# macOS / Linux / Git Bash
bash scripts/db/create_local_db.sh
```

**Option B: Docker.** Set `POSTGRES_PASSWORD` in `.env` (step 3 below, so do step 3 first), then run:
```bash
docker compose up -d
```

### 3. Environment
```bash
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
```
- In `.env`, replace every `<SET_ME>` with your postgres password:
  - `DATABASE_URL=postgresql+psycopg://postgres:<password>@localhost:5432/testpilot`
  - `TEST_DATABASE_URL=postgresql+psycopg://postgres:<password>@localhost:5432/testpilot_test`
  - `POSTGRES_PASSWORD` (Docker only)
- Replace every `<GENERATE_ME>`. Run the generator commands after step 4 has installed the packages:
  - `JWT_SECRET`: `python -c "import secrets; print(secrets.token_urlsafe(48))"`
  - `APP_ENCRYPTION_KEY`: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`

`.env` is git-ignored. Never commit it.

### 4. Backend
```bash
python -m venv .venv          # use your Python 3.11 (Windows: py -3.11 -m venv .venv)
# Activate: Windows PowerShell .venv\Scripts\Activate.ps1 | cmd .venv\Scripts\activate.bat | macOS/Linux source .venv/bin/activate
pip install -r backend/requirements-dev.txt   # includes the ML requirements
cd backend
alembic upgrade head          # creates/updates the schema; re-run after every git pull
uvicorn app.main:app --reload # http://localhost:8000/health -> {"status":"ok",...}
```

### 5. Demo target API (bookstore/orders with planted bugs)
In a second terminal with the venv active:
```powershell
scripts\run_demo_api.ps1      # Windows; macOS/Linux: bash scripts/run_demo_api.sh
```
It serves `http://localhost:8001`. Its spec is `demo_target_api/openapi.yaml`, and the test users are `alice` / `alice-pass-1` and `bob` / `bob-pass-2`. See `demo_target_api/README.md`.

### 6. Frontend
In a third terminal:
```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173
```
- The frontend calls the backend at `http://localhost:8000` by default. To change that, copy `frontend/.env.example` to `frontend/.env` and set `VITE_API_URL`.
- The backend accepts requests only from the origins in `CORS_ORIGINS` (default `http://localhost:5173`), so the dev server uses port 5173 strictly. If that port is taken, stop the other process. Otherwise, run it on another port and add that origin to `CORS_ORIGINS`.

## Running tests
```bash
cd backend
pytest                        # all tests (ATC-01..ATC-37); uses TEST_DATABASE_URL, starts the demo API itself
ruff check .                  # lint
```
To get test reports and the Requirements Traceability Matrix (venv active, from the repo root):
```powershell
scripts\run_tests.ps1         # macOS/Linux: bash scripts/run_tests.sh
python scripts/generate_rtm.py
```
- `scripts\run_tests.ps1` writes `reports/test_report.html`, `reports/coverage_html/index.html` and `reports/pytest_report.json`.
- `python scripts/generate_rtm.py` writes `docs/RTM.md`.

CI (GitHub Actions) runs the backend tests against PostgreSQL 15 and builds the frontend on every push and pull request.

## ML baseline (Module 10)
```bash
python scripts/generate_dataset.py --petstore      # dev DB; starts the demo API if needed
python -m ml.train_baseline --data ml/data/dataset.jsonl --out-models ml/models --out-reports ml/reports --min-records 1500
```
See [ml/README.md](ml/README.md).

## Project documentation
- Start with [docs/CONTEXT.md](docs/CONTEXT.md) for scope, architecture and how to run everything.
- [docs/IMPLEMENTATION_SUMMARY.md](docs/IMPLEMENTATION_SUMMARY.md) covers the implemented FRs, algorithms, results and the 5-minute demo.
- Progress and planning are in `docs/PROGRESS.md`, `docs/TASKS.md`, `docs/DECISIONS.md` and `docs/RESUME.md`.
- The SRS is in `docs/srs/`.

## End-to-end tests (Playwright)
The `e2e/` folder holds the Playwright test framework. It starts its own servers and database, so it never touches the dev data. See [e2e/README.md](e2e/README.md).

## Authors
TestPilot AI is the final year project of Rai Sardar Ahmed and Muhammad Huzaifa.
