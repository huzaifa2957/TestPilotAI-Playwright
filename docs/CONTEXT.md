# TestPilot AI: Project Context

## Project summary
TestPilot AI is a web-based, AI-assisted platform for automated REST API testing (SRS 1.1). A user registers, creates a project and uploads an OpenAPI/Swagger specification in YAML or JSON. The system extracts the operations and infers producer–consumer dependencies between endpoints to build an Operation Dependency Graph (ODG). From the ODG it plans valid multi-step call sequences, for example authentication → create → read → update → delete (SRS 1.4). Test cases are then generated and executed against the target API, with verdicts and masked evidence stored. Black-box API coverage (operations, paths, parameters, value partitions, status codes) is measured, and every execution adds a labelled record to a dataset used to train an ML outcome-prediction model (Module 10). This is the Final Year Project (BS Software Engineering, COMSATS University Islamabad, 2023-2027) of a two-member team.

## Evaluation context
- The **SDS evaluation on 14 Dec 2026** requires **at least 30% real, working CORE functionality**. Login, registration, UI screens and basic CRUD **do not count** as core.
- Automated testing with **ATC IDs** is mandatory, as is an **RTM** (FR → feature → ATC → script → pass/fail).

## In scope (29 of 94 FRs = 30.9%; 31 with the optional FR17.4 and FR7.5)
| Group | FRs | Notes |
|---|---|---|
| M1 Auth minimum | FR1.1, FR1.2, FR2.1, FR2.2 | bcrypt hashing, JWT, lock after 5 failed attempts for 15 min (SEC-8) |
| Workspace | FR3.1, FR3.2 | each user sees only their own projects (SEC-2) |
| API Setup | FR4.1–FR4.5 | OpenAPI 3.x / Swagger 2.0, YAML/JSON (SI-4.1); base URL; auth Bearer / API key header or query / Basic / None, encrypted and masked; explorer (M08) |
| Dependency Map | FR5.1–FR5.4 | name/type/schema matching with confidence and reason; NetworkX ODG; topological sequences, auth first, cycles broken at the lowest-confidence edge; resource pool with secrets masked |
| Test Session | FR6.1, FR6.3, FR6.4 (schema-rule strategy; LLM-assisted via Gemini added in optional P18), FR6.7 | authorization confirmation stored with user and time (CON-8, SEC-9) |
| Functional Testing | FR7.1–FR7.4 | verdict from the assertion; expected 4xx = PASS; masked evidence; timestamped log |
| Coverage (black-box only) | FR10.1, FR10.2, FR10.4 | |
| Backend events | FR17.1, FR17.2, FR17.5 | |

Also in scope:
- **Module 10 ML** (not counted in the FR %): an offline Random Forest baseline predicting 2xx/4xx/5xx from pre-execution features, with metrics and a confusion matrix. No UI.
- **Demo target API** (bookstore/orders with planted bugs) plus the public **Petstore** spec.
- **Minimal frontend**: public Landing page (M00, Prompt 21), Sign in (M01) / Create account (M02), Workspace (M05), API Setup (M07) + explorer (M08), Dependency Map (M09), New Test Session (M10), Functional Results (M12), Coverage (M17).

## Optional stretch (only if time remains, max ~33 FRs)
- FR6.4 LLM-assisted generation via Gemini (**done, P18**)
- FR17.4 fallback to Groq, then schema rules (**done, P19**)
- FR7.5 parallel execution, max 4 (**done, P20**: ordered batches, read-only cases in parallel, state-changing cases as barriers)

## Out of scope (designed in the report only, must NOT be built)
- Email verification (FR2.3), password reset (FR1.4)
- Admin panel (FR16.x), account settings (FR15.x)
- Security testing (FR8.x), load testing / K6 (FR9.x)
- Adaptive engine / bandit (FR11.x, FR17.7), AI recommendations (FR12.x)
- ML prediction UI and ranking (FR13.x, FR17.3)
- Reports / PDF export (FR14.x)
- White-box code coverage (FR10.5, FR17.8), coverage trend and uncovered-item generation (FR10.3, FR10.6)
- Theme switch (FR1.6)
- Redis, WebSockets, transformer models, Docker for anything except PostgreSQL

## Tech stack
| Layer | Technology |
|---|---|
| Backend | Python 3.11, FastAPI, Pydantic v2 + pydantic-settings, SQLAlchemy 2, Alembic (from Prompt 02), psycopg 3 |
| Database | PostgreSQL 15/16, installed locally **or** in Docker (same `DATABASE_URL`) |
| Security | bcrypt, PyJWT, cryptography (Fernet) |
| Spec / graph | PyYAML, openapi-spec-validator, jsonschema, NetworkX |
| HTTP client | httpx (only in `services/executor`) |
| Testing | pytest, pytest-cov, pytest-html, pytest-json-report, ruff |
| ML | scikit-learn, pandas, numpy, matplotlib, joblib (`requirements-ml.txt`) |
| Frontend | React 18, TypeScript, Vite 5, Tailwind CSS 3 (SRS 1.9), react-router 6, React Flow (`@xyflow/react`) + `@dagrejs/dagre` for the ODG; Prompt 21 design tokens (replace UI-1): see **Design system** below |
| CI | GitHub Actions (backend pytest with a postgres:15 service; frontend build on Node 20) |

## Layered architecture
Presentation (React) → API (FastAPI routers) → Service/Domain → Data/Integration (SQLAlchemy, target-API executor)

```
backend/app/
  api/          routers only, no business logic
  core/         config.py (settings), crypto.py (Fernet), masking.py (THE masking utility), clock.py
  auth/         auth domain (Prompt 03)
  models/       SQLAlchemy models
  db/           engine/session, Alembic glue
  services/
    parser/     spec parsing & validation (FR4.x, FR17.1)
    odg/        dependency inference, ODG, sequences, resource pool (FR5.x, FR17.2)
    generator/  schema-rule test generation (FR6.3, FR6.4)
      llm/      LLMProvider + GeminiProvider (the only non-target outbound HTTP), strict LLM case parser (FR6.4, P18)
    executor/   the ONLY outbound HTTP to target APIs; evidence, dataset (FR7.x, FR17.5)
    coverage/   black-box coverage (FR10.x)
backend/tests/{unit,api,integration,business_rules,fixtures}
frontend/            React + Vite + Tailwind
demo_target_api/     bookstore/orders API with planted bugs (Prompt 06)
ml/{data,notebooks,models,reports}   Module 10 baseline
scripts/db/          init.sql + create_local_db.{ps1,sh}
docs/{srs,design}    SRS PDF, fr_catalog.json, design notes
reports/             generated test reports (git-ignored except .gitkeep)
```

## Secrets: encryption and masking (Prompt 04)
- `app/core/crypto.py`: `encrypt_secret` / `decrypt_secret` (Fernet, `APP_ENCRYPTION_KEY`). Target-API credentials are stored only in `projects.auth_secret_encrypted` (JSON of the secret fields, encrypted).
- `app/core/masking.py` is the **single masking utility** (CON-9, SEC-4, SEC-5). Every credential or token passes through it before it is logged, returned, stored as evidence or written to the dataset:
  - `mask_value(s)`: `""` → `""`; up to 8 chars → `"****"`; otherwise `"****"` + the last 4 chars.
  - `mask_headers(headers, extra_names=())`: Authorization, Proxy-Authorization, Cookie, Set-Cookie, X-API-Key, any name containing token/secret/key/auth, plus `extra_names`.
  - `mask_query(params, extra_names=())`, `mask_mapping(obj)`: password, token, access_token, refresh_token, secret, api_key, apikey, authorization, at any depth.
- `app/services/auth_material.py::build_auth_material(project)` returns the plaintext headers/query params for the executor (Prompt 10). Mask them before logging.
- No endpoint ever returns a decrypted credential. `GET /api/projects/{id}/auth` returns masked values only.

## Specification parsing (Prompt 05)
- Pipeline in `app/services/parser/`: load (ext/size/syntax) → detect format → check `$ref`s (local only) → openapi-spec-validator → normalise into one model for OpenAPI 3 and Swagger 2.
- Every upload is stored; only a valid one becomes the project's active spec (FR17.1). Project status: `no_spec` / `spec_valid`.

## Planted bugs
The demo target API (`demo_target_api/`, Prompt 06) breaks its own hand-written contract (`openapi.yaml`, OpenAPI 3.0.3, 5 paths / 7 operations) in exactly six places, each marked `# PLANTED BUG-0n` in `app.py`. Everything else follows the contract: 422 `{detail}` for validation errors, 401 for a missing or invalid token, 404 for unknown resources. ATC-17 reproduces each bug.

| ID | Endpoint | Trigger | Contract | Actual | Test category that should detect it |
|---|---|---|---|---|---|
| BUG-01 | POST /books | `title: ""` | 422 | 500 (`title[0]` used before validation) | boundary / negative |
| BUG-02 | GET /books/{bookId} | unknown id (e.g. 9999) | 404 | 200 `{}` | negative (unknown id) |
| BUG-03 | POST /orders | any valid order | 201 | 200 | positive |
| BUG-04 | GET /orders/{orderId} | any existing order | `total` number | `total` string (`"25.98"`) | positive (schema) |
| BUG-05 | POST /orders | `quantity: 100` (documented maximum, valid) | 201 | 500 (off-by-one discount table) | boundary |
| BUG-06 | GET /orders/{orderId} | another user's order (bob reads alice's) | 404 | 200 with the other user's order | **not detectable in this phase**: an authorization (security) fault, which needs Module 5 security testing (out of scope). It documents why Module 5 is needed. |

Test users (test values only): `alice` / `alice-pass-1`, `bob` / `bob-pass-2`. Fixtures: `demo_api` (session; uvicorn subprocess on a free port, yields `{base_url, spec_path}`) and `demo_api_clean` (function; `POST /__reset` first) in `backend/tests/conftest.py`.

## How to run everything
| What | Command | Port |
|---|---|---|
| Database (A, local) | `scripts\db\create_local_db.ps1` (or `.sh`) once | 5432 |
| Database (B, Docker) | `docker compose up -d` | 5432 |
| Backend | `cd backend && uvicorn app.main:app --reload` | 8000 |
| Demo target API | `scripts\run_demo_api.ps1` (or `.sh`), or `cd demo_target_api && uvicorn app:app --port 8001` | 8001 |
| Frontend | `cd frontend && npm run dev` | 5173 |
| Tests | `cd backend && pytest` | – |
| Tests + reports (Prompt 16) | `scripts\run_tests.ps1` (or `.sh`) → `reports/test_report.html`, `reports/coverage_html/index.html`, `reports/pytest_report.json` | – |
| RTM (Prompt 16) | `python scripts/generate_rtm.py` (after run_tests) → `docs/RTM.md` | – |
| ML dataset (Module 10) | `python scripts/generate_dataset.py [--petstore]` (dev DB, demo API auto-started) | – |
| ML baseline (Module 10) | `python -m ml.train_baseline --data ml/data/dataset.jsonl --out-models ml/models --out-reports ml/reports --min-records 1500` | – |

The venv lives at the repo root (`.venv`). Configuration is read from the repo-root `.env` (see `.env.example`). Optional LLM generation (P18) needs `GEMINI_API_KEY` (and optionally `GEMINI_MODEL`) in `.env`; without it an `llm` session logs a warning and runs the schema-rule cases only.

## Frontend routes (Prompts 13-14, 21)
| Screen | Route |
|---|---|
| M00 Landing page (public; signed-in visitors see "Open workspace") | `/` (unknown routes also go here) |
| M01 Sign in / M02 Create account | `/signin`, `/register` |
| M05 Workspace | `/workspace` |
| M07 API Setup + M08 explorer (project page, latest-session line) | `/projects/:id/setup` |
| M09 Dependency Map | `/projects/:id/dependencies` |
| M10 New Test Session | `/projects/:id/sessions/new` |
| M12 Functional Results | `/sessions/:id/results` |
| M17 Coverage | `/projects/:id/coverage?session=<id>` |

## Design system (Prompt 21, replaces SRS UI-1 and UI-3)
- **Tokens**: `frontend/src/styles/tokens.css` (CSS variables) exposed by `frontend/tailwind.config.js`.
  - page `#FBFBF9` (`bg-page`), surface `#FFFFFF`, subtle `#EFF0EB`;
  - text `#151916` (`text-fg`), secondary `#5B625C` (`text-fg-2`), muted `#6F756F` (`text-fg-muted`, AA), faint `#838A84` (`text-fg-faint`, large/decorative only);
  - ink `#0B0E0E` / hover `#1D2A21` (primary buttons), accent teal `#1F6A75` (`teal`), teal light `#0A7C8B` at 50% for accent borders;
  - dark band / footer / toasts `#0F1311` with `#F5F5F4`;
  - borders `rgba(0,0,0,.06)` (`line`) and `rgba(0,0,0,.10)` (`line-strong`);
  - status success `#1E7F4F`, warning `#B26B00`, error `#C0392B`, each with a tint and an AA text shade (`*-fg`).
- **Fonts** (Google Fonts in `index.html`): Newsreader (`font-display`, headlines), Geist (`font-sans`, interface), Geist Mono (`font-mono`, endpoints, IDs, JSON).
- **Shape**: radius 8 px (`rounded-ctl`) / 12 px (`rounded-card`), 1 px borders, `shadow-float` only on dropdowns, drawers and toasts.
- **Shell** (`components/AppLayout.tsx`): sticky 64 px top bar (logo, Workspace + project switcher, account menu with client-side Sign out → `/`), project tabs (API Setup, Dependency Map, New Session, Results, Coverage), breadcrumb. No sidebar.
- **Primitives** in `components/ui.tsx` (Button, TextField, Alert, StatusBadge, MethodBadge, Card, Dialog, Drawer, Tabs, StatCard, ProgressBar, Toast). Every status badge has a text label (UI-7); one primary button per screen (UI-4).
- **Landing** (`pages/Landing.tsx`): figures from `src/content/projectFacts.ts` (each value names its repo source). Contrast ratios are in DECISIONS (P21).
  - **Hero animation (Prompt 22)**: `components/landing/HeroAnimation.tsx` draws a live inline SVG (1600 x 900 viewBox, 10 s loop) of an illustrative run against the demo bookstore API. Pulses follow the dependency edges in call order, each card shows a PASS/FAIL tag with its latency, and BUG-03 (POST /orders) and BUG-04 (GET /orders/{orderId}) fail with a red ripple.
  - Every value is in `components/landing/heroScene.ts`, copied from the reference `docs/design/hero/scene.py`. The rendered `hero-loop.mp4/.webm`, poster and keyframes in that folder are for the report only; the site never loads them.
  - One rAF clock updates attributes only. It pauses off-screen and in hidden tabs. With `prefers-reduced-motion` the frame at t = 5 s is shown still. In dev, `window.__heroSeek(t)` freezes the frame at t (`null` resumes) for comparison with `hero-keyframes.png`.

## Screenshots to capture (report / SDS evaluation)
**Retake all of them after Prompt 21**; the full list, with the landing page as #0, is in IMPLEMENTATION_SUMMARY section g.

Use the demo project (demo spec, base URL `http://localhost:8001`, Bearer token from `POST /auth/login` as alice) at 1280+ px width:
1. M01 Sign in (with an inline error), M02 Create account (password-policy errors).
2. M05 Workspace with the demo project (`7/7`, "Tested") and the New project dialog.
3. M07 API Setup after upload (format/paths/operations, masked token, latest-session line).
4. M08 explorer (operations grouped by tag).
5. M09 Dependency Map: the full graph with confidence labels and dashed auth edges.
6. M09 with an edge selected: the binding panel (producer/consumer field, confidence, reason), plus the "Valid call sequences" and "Unresolved parameters" lists.
7. M10 New Test Session with the authorization box **unticked** (Start disabled) and **ticked**.
8. M12 Functional Results: summary cards (72 total / 60 passed / 12 failed in the demo).
9. M12 filtered to **FAIL**: the planted bugs BUG-01..05 with their reasons (server_error, accepted_invalid_input, unexpected_status, schema_violation).
10. M12 evidence drawer for `POST /books [boundary] below_min_length:title`: Authorization `****xxxx`, assertion table (expected 422, got 500).
11. M12 Log tab and Resource pool tab (`auth.access_token` masked).
12. M17 Coverage: five cards with `covered / total` (7/7, 5/5, 14/14, 40/46, 19/23) and the per-operation table with "undocumented" codes.
13. (Optional) Petstore v3 dependency graph (19 operations).
