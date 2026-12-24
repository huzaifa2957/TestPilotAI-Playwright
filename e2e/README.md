# TestPilot AI: Playwright test framework

End-to-end, API, visual and responsive tests for TestPilot AI, written in TypeScript with the Page Object Model.

Playwright starts everything it needs: the bookstore API (port 8101), the backend (8100) and a fresh build of the frontend (5183). It uses its own database, `testpilot_e2e`, which is **dropped and recreated on every run**. Your development ports and data are not touched.

## Setup
You need Python 3.11, Node.js 20.12 or newer, and a running PostgreSQL 15/16.

**Windows**, from the repository root:
```powershell
powershell -ExecutionPolicy Bypass -File e2e\scripts\setup.ps1
```
Then open `e2e\.env` and enter your PostgreSQL password.

**Linux / macOS**, with the backend's virtual environment active:
```bash
pip install -r backend/requirements.txt && npm ci --prefix frontend
cd e2e && npm ci && npx playwright install --with-deps
cp .env.example .env      # then enter your PostgreSQL password
```

**First run on Windows or macOS:** fonts look different on each system, and only Linux baselines are included. Create yours once with `npm run test:visual:update`, look at the pictures in `tests/visual/__screenshots__`, and commit them.

## Run
| Command (in `e2e/`) | What it does |
|---|---|
| `npm test` | Everything, on Chromium, Firefox and WebKit |
| `npm run test:chromium` | Everything except Firefox, WebKit and the AI tests |
| `npm run test:cross` | UI tests on all three browsers |
| `npm run test:smoke`, `test:regression` | By tag; also `--grep @api`, `@visual`, `@mock`, `@data`, `@responsive`, `@defect`, `@mobile` |
| `npm run test:ui` | Interactive UI mode |
| `npm run report` | Open the HTML report |
| `python scripts/build_docs.py` | Rebuild the test-case list, RTM and defect log from the last run |

Options, as environment variables: `E2E_EVIDENCE=1` records a screenshot and a video of every test, and `E2E_REPEAT=2` runs every test twice. In PowerShell: `$env:E2E_EVIDENCE=1; npm test`.

## Folders
| Folder | Content |
|---|---|
| `pages/` | Page objects: locators and actions, one class per screen |
| `fixtures/test.ts` | Custom fixtures: page objects, signed-in page, ready-made projects, diagnostics |
| `tests/` | `ui`, `api`, `visual`, `responsive`, `ai`, `setup` |
| `test-data/` | JSON and CSV data, specification files |
| `utils/` | API client, addresses, server start-up |
| `specs/`, `.claude/agents/`, `.mcp.json` | Planner output, agent definitions, MCP servers |
| `docs/` | Test cases, RTM, defects, AI transcripts, Codegen recording, evidence |

## Expected failures
Tests of open defects use `test.fail()`. They count as passed while the defect exists and turn red once it is fixed, which is the signal to remove the mark.

## Codegen and the AI agents
```bash
npm run serve        # terminal 1: keeps the servers running
npm run codegen      # terminal 2: records your clicks
```
To run tests against servers that are already running, set `E2E_REUSE=1`. Without it a busy port is an error, so an old server can never hide a change.

For the agents, open the `e2e` folder in Claude Code, approve the `playwright-test` MCP server, and ask for example: "Use the playwright-test-planner agent to plan tests for the coverage page". Other tools: `npx playwright init-agents --loop=vscode`.
