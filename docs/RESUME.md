# Resume

**Work stopped after Prompt 24 (ML baseline retrained on a wider dataset).** The 35% phase, the optional Prompts 18-20, the UI Prompts 21-23 and the Prompt 24 retrain are done. There is no further prompt in `docs/TASKS.md`. The next free ATC ID is still **ATC-43** (Prompt 24 added no test).

## What Prompt 24 changed
- **Module 10 data:** 10 new sessions against 9 more APIs (Petstore v2, httpbin, FakeRESTApi, Cat Facts, APIs.guru, PokeAPI as public sandboxes or read-only APIs; VAmPI, EMB rest-ncs and rest-scs locally on 127.0.0.1). The dataset is now 7,132 records → **314 unique rows** (was 5,788 → 120).
- **Model:** `ml/models` and `ml/reports` retrained with the unchanged command. Accuracy **0.603**, macro F1 **0.425** (2xx 0.61 / 4xx 0.67 / 5xx 0.00) vs majority 0.225; CV macro F1 0.396 ± 0.022. 41 features (new `method=PATCH`).
- **Landing page:** ML figure is now 0.42 vs 0.22.
- **Totals:** **175 passed**, `ruff` clean, `npm run build` passes.
- **Open:** 5xx is still 19 unique rows. The EMB APIs that return 500 need a Java 8 runtime (not installed). The SDS report and the slides still show the Prompt 15 ML figures (0.47 / 120 rows) and must be updated outside the repo if the new figures are used.

## What Prompt 23 changed
- **Backend (FR5.1, FR5.3).** Inference and scores are unchanged. `GET /api/projects/{id}/dependency-graph` now also returns:
  - per edge: `role` (`primary` = used by the call-sequence planner, otherwise `alternative`) and the binding fields;
  - per node: `layer` (column; -1 = independent), `protected`, `inputs` and `outputs`;
  - the `specification_id`.
  - The logic is in the pure module `services/odg/graph_view.py`. The test is ATC-42.
- **Frontend (M09):**
  - ELK `layered` column layout in a Web Worker (`lib/elkLayout.ts`), with node-editor style cards whose field ports sit on each row (`components/depmap/`).
  - Edges are orthogonal and port to port. Only primary edges show by default. "Show auth edges", "Show alternatives" and the confidence slider reveal the rest.
  - Hover tracing, a card click bindings panel, the unchanged FR5.2 edge panel, and sequence highlighting with Step N chips.
  - dagre was removed.
- **Totals:** **175 passed**. `npm run build` passes. Screenshots are in `docs/screenshots/p23/`.

## Open items
- **M09 screenshots:** retake them for the report and update the SDS M09 description (columns, field ports, toggles, tracing).
- **Known limitation:** with "Show alternatives" on, a same-column alternative splits that column into sub-columns. The default view is unaffected (see PROGRESS).
- **Test data:** the local test account `p23.check@example.com` with projects "P23 Demo" and "P23 Petstore" was created in the dev DB for the manual checks. It can be deleted.
- **Unchanged from before:**
  - DevTools checks of the hero: Slow 3G, reduced motion, tab switching, Performance panel;
  - SDS UI-1, UI-3 and the "M00 - Landing page" entry;
  - retaking all screenshots (dark top bar);
  - the team decision on the navigation-only M09 "New test session" button (FR5.5) and the M01↔M02 links (FR1.5).
- **Dev setup:**
  - restart the frontend dev server (`cd frontend && npm install && npm run dev`) so it picks up elkjs;
  - if a local dev DB is older than P18, run `cd backend && alembic upgrade head`.

## Next
No prompt is left. Before the evaluation on 14 Dec 2026:
1. Retake the screenshots (including M09).
2. Update the SDS UI section.
3. Do the DevTools checks.
4. Rehearse section h.
