# CLAUDE.md: standing rules for every session (TestPilot AI)

## 1. Read first
At the start of every session, read:
- `docs/CONTEXT.md`: project, agreed scope, architecture, how to run
- `docs/TASKS.md`: prompt plan and the **Next free ATC ID**
- `docs/RESUME.md`: where work stopped
- the **last 3 entries** of `docs/PROGRESS.md`

The SRS is in `docs/srs/` (Chapters 1-2). Whenever a prompt names an FR, read the matching SRS section. `docs/design/fr_catalog.json` has the exact wording of every in-scope FR.

## 2. Scope
- Implement **only** what the current prompt asks for. The agreed scope is in `docs/CONTEXT.md`.
- Never build out-of-scope features, not even partially or "for later". If something seems necessary but is out of scope, record it under **Known issues** in `docs/PROGRESS.md` and ask.
- Use exact SRS IDs (`FRx.y`, `CON-n`, `SEC-n`, ...) in comments, tests and docs.

## 3. Coding standards
- Python 3.11 with type hints everywhere.
- Every request and response body uses a Pydantic v2 schema.
- Layered architecture:
  `api/` (routers, **no business logic**) → `services/` (domain logic, pure functions where possible) → `db/` + `models/` (SQLAlchemy).
- Outbound HTTP to target APIs happens **only** in `services/executor`.
- No secrets in code. Settings come only from `app/core/config.py`.
- Every credential or token passes through `app/core/masking.py` before it is logged, returned, stored as evidence or written to the dataset (CON-9, SEC-4, SEC-5).
- Public functions have docstrings. Code is `ruff` clean (`ruff check .` in `backend/`).

## 4. Testing rules
- Tests are written **in the same prompt** as the feature.
- Name tests `test_ATC_XX_<description>` and mark them `@pytest.mark.fr("FRx.y")`. Several IDs are allowed: `@pytest.mark.fr("FR4.1", "FR17.1")`.
- Non-FR tags: `"INFRA"`, `"DEMO"`, `"M10"`.
- One ATC ID = one test function. A parametrized decision table counts as one ATC.
- Take the number from **"Next free ATC ID"** in `docs/TASKS.md`. Never reuse a number.
- Cover positive, negative, boundary and exception cases.
- Business rules become parametrized decision tables in `backend/tests/business_rules/`.
- LLM services are **always mocked**.
- A pytest fixture starts the demo target API.
- `pytest` in `backend/` must be fully green before every commit. Any failing test must be explained in `PROGRESS.md`.

## 5. End of session
1. `pytest` is green (and `npm run build` passes if the frontend changed).
2. Update `docs/PROGRESS.md`, `docs/TASKS.md`, `docs/DECISIONS.md` and `docs/RESUME.md`.
3. Commit, then push.
4. Print a short manual-check summary for the user.

## 6. Git rules
- Run `git pull` at session start.
- Commit message format: `[PNN] area: summary`, e.g. `[P05] parser: validate OpenAPI 3 and Swagger 2 specs`.
- **NEVER** add `Co-Authored-By`, `Generated with Claude Code`, `Claude-Session` or any other AI attribution line to commit messages or PR descriptions. (The `.githooks/commit-msg` hook strips them as a safety net; enable it with `git config core.hooksPath .githooks`.)
- Never commit `.env` or secrets.
- Never ask for, print or handle git tokens or passwords. Git is already authenticated by the user.
- Never force-push or rewrite pushed history.
