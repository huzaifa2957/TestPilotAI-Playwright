# Demo target API (bookstore/orders) with planted bugs

A small, independent FastAPI app used as the TestPilot AI live demo target, the integration-test
fixture and the main ML data source. `openapi.yaml` is the hand-written **contract** (OpenAPI
3.0.3, 5 paths / 7 operations). The implementation follows it exactly, except for six
**planted bugs**, each marked `# PLANTED BUG-0n` in `app.py`.

Everything is in memory (5 seed books, 2 users). **Test values only:**
`alice` / `alice-pass-1` and `bob` / `bob-pass-2`.

## Run
```
cd demo_target_api
pip install -r requirements.txt      # or reuse the repo .venv (it already has fastapi/uvicorn)
uvicorn app:app --port 8001
```
Or use `scripts\run_demo_api.ps1` (Windows) or `scripts/run_demo_api.sh` (Linux/macOS).

- Contract: http://localhost:8001/openapi.yaml (FastAPI's `/docs` and `/openapi.json` are disabled)
- Fixture-only, not in the spec: `GET /__health`, `POST /__reset` (restores the seed data; tokens are kept)

## Endpoints (contract)
| Method | Path | Auth | Success |
|---|---|---|---|
| POST | /auth/login | - | 200 `{access_token, token_type}` (non-expiring token, demo only) |
| GET | /books?limit=1..50&genre= | - | 200 `Book[]` |
| POST | /books | bearer | 201 `Book` |
| GET | /books/{bookId} | - | 200 `Book` / 404 |
| POST | /orders | bearer | 201 `Order` / 404 unknown book |
| GET | /orders/{orderId} | bearer | 200 `Order` / 404 |
| DELETE | /orders/{orderId} | bearer | 204 (own order is set to `cancelled`; idempotent) / 404 |

Every 4xx body is `Error {detail: string}`. Validation errors give 422, a missing or invalid token gives 401.

## Planted bugs
| ID | Endpoint | Trigger | Contract | Actual | Detected by |
|---|---|---|---|---|---|
| BUG-01 | POST /books | `title: ""` | 422 | 500 (`title[0]` before validation) | boundary / negative |
| BUG-02 | GET /books/{bookId} | unknown id, e.g. 9999 | 404 | 200 `{}` | negative (unknown id) |
| BUG-03 | POST /orders | any valid order | 201 | 200 | positive |
| BUG-04 | GET /orders/{orderId} | any existing order | `total` is a number | `total` is a string, e.g. `"25.98"` | positive (schema) |
| BUG-05 | POST /orders | `quantity: 100` (documented max, valid) | 201 | 500 (off-by-one discount table) | boundary |
| BUG-06 | GET /orders/{orderId} | bob reads alice's order | 404 (not yours) | 200 with alice's order | not detectable in this phase (authorization; needs Module 5 security testing, out of scope) |

ATC-17 (`backend/tests/integration/test_demo_api.py`) reproduces each bug, so fixing one makes that test fail on purpose.
