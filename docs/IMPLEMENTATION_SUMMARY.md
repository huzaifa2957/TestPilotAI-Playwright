# TestPilot AI: Implementation Summary (SDS evaluation, 14 Dec 2026)

This is the state at the end of **Prompt 17** (final verification). All figures were re-measured on 2026-12-12:
- a fresh clone that followed README.md only;
- `scripts/run_tests.ps1`;
- `scripts/generate_rtm.py`;
- a manual browser run of the demo flow.

The SRS is in `docs/srs/` (Chapters 1-2), and the exact FR wording is in `docs/design/fr_catalog.json`.

---

## a. Implemented functional requirements

| # | FR | Statement (SRS) | Module / code | Status | ATC IDs |
|---|---|---|---|---|---|
| 1 | FR1.1 | The system shall allow a registered user to sign in with an email address and password. | M1 · `app/auth`, `api/auth.py`, M01 | completed | ATC-05, ATC-06 |
| 2 | FR1.2 | The system shall validate the credentials against stored records and start a JWT-based session on success. | M1 · `app/auth` (bcrypt, PyJWT, 5-attempt lock, SEC-8) | completed | ATC-05, ATC-07, ATC-08 |
| 3 | FR2.1 | The system shall allow a new user to register by providing a full name, email address, password and password confirmation. | M1 · `services/auth_service.py`, M02 | completed | ATC-03 |
| 4 | FR2.2 | The system shall validate that the password meets the password policy and that both password fields match. | M1 · `services/auth_service.py` | completed | ATC-04 |
| 5 | FR3.1 | The system shall display all projects of the signed-in user with name, description, exercised operations and status. | M1 · `services/project_service.py`, M05 | completed | ATC-09 |
| 6 | FR3.2 | The system shall allow the user to create a new project by entering a name and description (S02). | M1 · `services/project_rules.py`, M05 | completed | ATC-09, ATC-10 |
| 7 | FR4.1 | The system shall allow the user to upload an OpenAPI/Swagger specification in YAML or JSON format by drag-and-drop or file selection. | M2 · `services/parser`, M07 `SpecUpload` | completed | ATC-13, ATC-14, ATC-36 |
| 8 | FR4.2 | The system shall validate the specification and display either the number of paths and operations found or the validation errors. | M2 · `services/parser/pipeline.py` | completed | ATC-13, ATC-14, ATC-36 |
| 9 | FR4.3 | The system shall allow the user to set the environment name and the base URL of the target API. | M2 · `api/projects.py`, M07 | completed | ATC-11 |
| 10 | FR4.4 | The system shall allow the user to configure authentication as Bearer token, API key (header or query), Basic or None. | M2 · `core/crypto.py`, `core/masking.py`, M07 | completed | ATC-12 |
| 11 | FR4.5 | The system shall save the setup and open the API explorer (M08) showing the extracted operations, parameters, responses and authentication schemes. | M2 · `services/parser/normalizer.py`, M08 | completed | ATC-16 |
| 12 | FR5.1 | The system shall infer producer–consumer dependencies between operations and display them as an Operation Dependency Graph. | M2 · `services/odg/inference.py`, `graph.py`, M09 | completed | ATC-18, ATC-19, ATC-20, ATC-36 |
| 13 | FR5.2 | The system shall display the producer field, consumer field, match confidence and reason when the user selects a dependency. | M2 · `services/odg`, M09 binding panel | completed | ATC-18, ATC-20 |
| 14 | FR5.3 | The system shall generate and display valid call sequences in which every operation is preceded by its prerequisites. | M2 · `services/odg/sequences.py`, M09 | completed | ATC-21, ATC-26, ATC-36 |
| 15 | FR5.4 | The system shall store values produced at runtime (such as IDs and tokens) in a resource pool and reuse them in later requests. | M2 · `services/odg/resource_pool.py`, executor | completed | ATC-23 |
| 16 | FR6.1 | The system shall allow the user to select the operations or workflow to be tested. | M3 · `services/session_service.py`, M10 | completed | ATC-32, ATC-36 |
| 17 | FR6.3 | The system shall allow the user to select positive, negative, boundary and multi-step workflow test cases. | M3 · `services/generator/rules.py`, M10 | completed | ATC-24, ATC-25, ATC-26, ATC-32, ATC-36 |
| 18 | FR6.4 | The system shall allow the user to enable schema-rule, LLM-assisted and mutation-based generation and prioritisation of critical endpoints. | M3 · `services/generator`, `services/generator/llm` | **partial**: **both** the schema-rule strategy (agreed scope) **and** the LLM-assisted strategy (Gemini, optional Prompt 18) are built; mutation and prioritisation not built | ATC-24, ATC-25, ATC-31, ATC-38 |
| 19 | FR6.7 | The system shall require the user to confirm ownership of, or authorization to test, the target API before starting a session. | M3 · `services/session_service.py` (CON-8, SEC-9), M10 | completed | ATC-31, ATC-36 |
| 20 | FR7.1 | The system shall display the total, passed and failed tests and the duration of the selected functional run. | M4 · `services/executor/service.py`, M12 | completed | ATC-28, ATC-36 |
| 21 | FR7.2 | The system shall display, for each executed test, the operation, expected outcome, actual status, verdict and latency. | M4 · `services/executor/verdict.py`, M12 | completed | ATC-27, ATC-28, ATC-36 |
| 22 | FR7.3 | The system shall display the full request, response and assertion comparison of a selected test. | M4 · `services/executor/evidence.py`, `assertions.py`, M12 drawer | completed | ATC-29 |
| 23 | FR7.4 | The system shall display a time-stamped execution log of the run, including resolved prerequisites and captured values. | M4 · `services/executor/runner.py`, M12 Log tab | completed | ATC-28 |
| 24 | FR10.1 | The system shall display operation, path, parameter and value-partition coverage, each with its numerator and denominator. | M7 · `services/coverage/calculator.py`, M17 | completed | ATC-33, ATC-36 |
| 25 | FR10.2 | The system shall display the share of documented operation/status-code pairs that were observed. | M7 · `services/coverage`, M17 | completed | ATC-34, ATC-36 |
| 26 | FR10.4 | The system shall display, for each operation, whether it was exercised, its covered input partitions and its observed responses. | M7 · `services/coverage`, M17 table | completed | ATC-34 |
| 27 | FR17.1 | The system shall parse and validate an uploaded specification and store its operations, parameters, schemas and authentication schemes. | M2 · `services/parser/service.py` | completed | ATC-13, ATC-15, ATC-36 |
| 28 | FR17.2 | The system shall build the Operation Dependency Graph and topologically ordered call sequences after a specification is validated. | M2 · `services/odg/service.py` | completed | ATC-20, ATC-22, ATC-36 |
| 29 | FR17.5 | The system shall evaluate assertions, store evidence and add a labelled record to the ML dataset for every executed test. | M4 · `services/executor/dataset.py`, `features.py` | completed | ATC-29, ATC-30, ATC-37 |
| 30 | FR17.4 | The system shall retry failed LLM requests, switch to the alternate provider and continue generation without the LLM if both fail. | M3 · `services/generator/llm/provider.py` (`FallbackChain`, `GroqProvider`), `session_service.py`, M12 warning | completed (optional Prompt 19) | ATC-39 |
| 31 | FR7.5 | The system shall execute tests in batches with parallel requests. | M4 · `services/executor/batching.py`, `runner.py` (`Executor.run_cases`), `service.py` | completed (optional Prompt 20) | ATC-40 |

**Totals** (the SRS has 94 FRs, FR1.1-FR17.10):

| View | FRs | Share of 94 |
|---|---|---|
| Agreed scope implemented and tested (FR6.4 counted in its agreed form: schema rules, plus LLM since P18; FR17.4 since P19; FR7.5 since P20) | **31** | **33.0%** |
| Strict count against the full SRS statements (FR6.4 counted as partial) | 30 completed + 1 partial | 31.9% completed (33.0% incl. partial) |
| **Core only**: without auth/workspace CRUD FR1.1, FR1.2, FR2.1, FR2.2, FR3.1, FR3.2 | **25** | **26.6%** |
| Core only, strict (FR6.4 partial) | 24 completed + 1 partial | 25.5% completed (26.6% incl. partial) |

- **Not counted in the FR %:** Module 10 ML baseline (section d), the demo target API with planted bugs (section e) and the black-box coverage engine.
- These add core functionality beyond the FR count. Every in-scope FR has at least one passing ATC in `docs/RTM.md`.

---

## b. Module status (SRS Modules 1-10)

| Module | Status | Note |
|---|---|---|
| 1 · User Authentication & Registration | partial | Implemented: sign-in, JWT, 5-attempt lock, registration with password policy, workspace list/create (FR1.1, FR1.2, FR2.1, FR2.2, FR3.1, FR3.2). Not built: recovery, verification e-mail, theme, search and dashboard stats. |
| 2 · API Parsing & Dependency Extraction | completed (in scope) | Implemented: OpenAPI 3 / Swagger 2 parsing, explorer, ODG, confidence + reason, cycle breaking, call sequences and resource pool (FR4.1-FR4.5, FR5.1-FR5.4, FR17.1, FR17.2). FR5.5 is out of scope (see Scope check). |
| 3 · AI-Based Test Generation | partial | Implemented: scope selection, 4 categories, authorization gate, the deterministic schema-rule generator the optional LLM-assisted generator via Gemini with strict schema validation of its output, and the LLM fallback chain Gemini → Groq → schema rules with retry and back-off (FR6.1, FR6.3, FR6.4 schema rules + LLM, FR6.7, FR17.4). Not built yet: mutation/prioritisation (FR6.4 rest). |
| 4 · Functional Testing | completed (in scope) | Implemented: executor with pool binding, retry-once timeout, verdict rule, masked evidence, log and dataset records (FR7.1-FR7.4, FR17.5), and ordered parallel batches with max concurrency 4 (FR7.5, optional P20). Not built: FR7.6 re-run/history. |
| 5 · Security Testing | pending | Designed only (FR8.x). BUG-06 shows why it is needed. |
| 6 · Load Testing | pending | Designed only (FR9.x, K6). |
| 7 · Coverage Monitoring & Analytics | partial | Implemented: black-box operation/path/parameter/partition/status-code coverage and the per-operation view (FR10.1, FR10.2, FR10.4). Not built: trend, white-box and uncovered-item generation (FR10.3, FR10.5, FR10.6). |
| 8 · AI Agents & Adaptive Refinement | pending | Designed only (FR11.x, FR17.7 bandit). |
| 9 · AI Suggestion & Recommendation | pending | Designed only (FR12.x). |
| 10 · ML-Based Test Validity Prediction | partial | Implemented: offline Random Forest baseline on pre-execution features, with metrics and a confusion matrix (`ml/`). Not built: prediction UI and runtime ranking (FR13.x, FR17.3). |

---

## c. Algorithms (pseudocode for report Chapter 4)

### C1. Specification normalisation (`services/parser`, FR4.2, FR17.1)
```
ParseSpecification(filename, bytes):
1.  if extension ∉ {.yaml,.yml,.json} or size > limit: return error(file)
2.  doc ← YAML/JSON parse(bytes); on syntax error return error(line, column)
3.  fmt ← "openapi3" if doc.openapi starts with "3." else "swagger2" if doc.swagger = "2.0" else UNKNOWN
4.  if fmt = UNKNOWN: return error(NOT_OPENAPI)
5.  issues ← every $ref that is not local ("#/...") or does not resolve
6.  if issues: return error(issues)
7.  issues ← openapi-spec-validator(doc, fmt); if issues: return error(issues)
8.  ops ← []
9.  for each path p, path item I in doc.paths (I resolved):
10.     for each method m in HTTP_METHODS with I[m] defined:
11.         params ← merge(I.parameters, op.parameters) keyed by (name, in), resolved
12.         body   ← OAS3: requestBody.content[json-like].schema; Swagger2: the "in: body" parameter
13.         resps  ← {code → (description, schema)} for every documented response
14.         sec    ← op.security if present else doc.security
15.         ops.append(Operation(key = "M p", params, body, resps, sec))
16. schemes ← components.securitySchemes (OAS3) | securityDefinitions (Swagger2)
17. return NormalizedSpec(fmt, #paths with ops, |ops|, schemes, ops)   // stored; becomes active only if valid
```

### C2. Dependency inference and confidence scoring (`services/odg/inference.py`, FR5.1, FR5.2)
```
InferDependencies(ops, θ = MIN_CONFIDENCE = 0.5):
1.  edges ← []
2.  // auth edges
3.  for each op P with a 2xx response field named like a token (access_token, token, ...):
4.      for each op C ≠ P with a non-empty security requirement:
5.          edges.add(P → C, kind = auth, field = token, consumer = "Authorization header", conf = 1.0)
6.  // data edges
7.  for each consumer op C, for each consumer field c (path/query/header param, top-level body prop):
8.      for each producer op P ≠ C:
9.          best ← max over producer fields p of P (2xx response props, one level into arrays/objects) of Score(p, c)
10.         if best ≠ ⊥: edges.add(P → C, kind = data, best.field, best.conf, best.reason)
11. sort edges deterministically (consumer order, auth first, location, field, −conf, producer order)
12. unresolved ← required path params with no incoming data edge
13. return edges, unresolved

Score(p, c):
1.  if p.op = c.op or types incompatible (type gate): return ⊥
2.  tp ← tokens(p.name), tc ← tokens(c.name)        // camel/snake/kebab split, singularised
3.  if tp = tc:                               name ← 1.0  (exact)
4.  elif tc = resource(p.path) + tp:          name ← 0.9  (e.g. bookId ← POST /books .id)
5.  else:                                     name ← 0.6 · |tp ∩ tc| / |tp ∪ tc|  (Jaccard)
6.  bonus ← 0.05 if format, enum or pattern match else 0
7.  w ← 1.0 if p.method = POST, 0.9 if GET, else 0.8
8.  conf ← round(min(1, name + bonus) · w, 4)
9.  if conf < θ: return ⊥
10. return (conf, reason = "name …; type …; schema bonus …; method …; confidence …")
```

### C3. ODG construction (`services/odg/graph.py`, FR5.1, FR17.2)
```
BuildODG(ops, deps):
1.  G ← empty DiGraph
2.  for each op: G.addNode(op.key, method, path, protected = any(op.security), required_inputs = required path/query params + required body props)
3.  for each dep d:
4.      b ← binding(d)        // kind, confidence, producer_field, consumer_field, location, reason, id
5.      if G has edge (d.producer, d.consumer):
6.          append b to the edge's bindings; if b.conf > edge.conf: edge attributes ← b
7.      else: G.addEdge(d.producer, d.consumer, attributes = b, bindings = [b])
8.  return G
```

### C4. Cycle breaking at the lowest-confidence edge (`services/odg/sequences.py`, FR17.2)
```
BreakCycles(G):
1.  D ← copy(G); broken ← []
2.  loop:
3.      cycle ← find_cycle(D); if none: break
4.      e ← argmin over edges of cycle of (confidence(e), (source, target))   // tie → lexicographic
5.      D.removeEdge(e); broken.append(e with its confidence and dependency ids)
6.  return D (a DAG), broken      // broken edges are marked is_broken and listed in M09
```

### C5. Topological sequence generation, auth first (`services/odg/sequences.py`, FR5.3)
```
priority(n) = 0 if n issues a token (auth producer), 1 POST, 2 GET, 3 PUT/PATCH, 4 DELETE, 5 other
Order(D) = lexicographical_topological_sort(D, key = (priority(n), n))

Plan(D, targets):
1.  steps ← ∅; bindings ← {}; stack ← targets
2.  while stack not empty:
3.      n ← pop(stack); if n ∈ steps: continue
4.      steps.add(n)
5.      for each required input (location, field) of n:
6.          P ← ChooseProducer(D, n, location, field)   // the resource's own id first, then max confidence, priority, key
7.          if P: bindings[n].add(field ← pool:<resource>.<field>); push(stack, P)
8.  if some step is protected:
9.      for each protected step n: A ← highest-confidence auth predecessor; prepend binding Authorization ← pool:auth.<token>; steps.add(A)
10. return [Step(n, bindings[n]) for n in Order(D.subgraph(steps))]

AllSequences(D):
1.  for each n in Order(D): s ← Plan(D, [n]); if |s| > 1: emit "op:n"
2.  for each resource r (non-auth ops grouped by last path segment):
3.      crud ← first POST, first GET (with a path parameter first), first PUT/PATCH, first DELETE
4.      if |crud| ≥ 2: emit "crud:r" ← Plan(D, crud)
```

### C6. Schema-rule test generation (`services/generator`, FR6.3, FR6.4)
```
Generate(ops, scope, categories, seed):
1.  require strategies ∩ {schema_rules, llm} ≠ ∅   // mutation/prioritisation → rejected; LLM cases: see C6b
2.  for each op in scope (rng_op ← Random(f"{seed}:{op.key}")  →  deterministic per operation):
3.      base ← PositiveRequest(op, rng_op)    // values honour type, format, enum, min/max, length, pattern; example/default preferred
4.      if positive ∈ categories: case(base, expect = documented 2xx, check response schema)
5.      if negative ∈ categories:
6.          for each required non-path field f: case(base without f, expect documented 4xx among 400/404/422, else any 4xx)   // missing_required
7.          for each typed field f (not a non-body string): case(base with wrong-type value, expect 4xx)                     // wrong_type
8.          for each enum field f: case(base with max(numeric enum)+1 or "__invalid_enum__", expect 4xx)                     // invalid_enum
9.          if 404 documented: for each path param: case(base with 999999 / random uuid, expect 404)                         // unknown_resource
10.         if op protected and 401 documented: case(base, use_auth = false, expect 401)                                     // missing_auth
11.     if boundary ∈ categories (≤ 12 per op):
12.         numbers: at_min, at_max (expect 2xx); below_min, above_max (expect 4xx)
13.         strings: at_min_length, at_max_length (2xx); below_min_length (+ empty_string), above_max_length (4xx)
14.     every case records the value partitions it exercises (C7)
15. if multi_step ∈ categories: for each selected sequence S (C5) with > 1 step:
16.     case(steps = S, each step = PositiveRequest, bindings from the resource pool, expect each step's 2xx)
17. return cases (persisted as test_cases with expected outcome and partitions)
```

### C6b. LLM-assisted generation (`services/generator/llm`, FR6.4, SI-1.1, CI-4; optional Prompt 18)
```
GenerateLLM(ops, scope, categories, provider):
1.  if categories ∩ {positive, negative} = ∅: return []
2.  for each op in scope (spec order):
3.      prompt ← {op.key, parameter schemas, request-body schema, documented responses} + "≤ 5 JSON cases"
4.      text ← provider.generate(prompt)       // Gemini over HTTPS, JSON mime type, 30 s timeout, key in header
5.      data ← json.loads(text); if invalid or data.cases is not a list: no cases for op
6.      for each item (stop at 5 kept):
7.          drop if: not an object | unknown key | category ∉ {positive, negative} ∩ categories
8.                   | expected_status not int or contradicts label (positive 2xx, negative 4xx)
9.                   | unknown parameter / body property | body on an op without a body
10.                  | positive and any value violates its schema (JSON Schema draft 4)
11.         fill missing path params with schema-valid values
12.         case(strategy = llm, expect = documented 2xx (+ schema) | documented 4xx)   // from the spec, not the model
13. on LLMError (every provider failed, see C6c): keep no LLM case, continue with schema rules
    (also when only llm was selected), log WARNING "LLM unavailable: generation continued with
    schema rules" and add it to the session summary's warnings (M12)
```

### C6c. LLM fallback chain (`services/generator/llm/provider.py`, FR17.4, SI-2.1, CI-4; optional Prompt 19)
```
FallbackChain.generate(prompt), providers = [Gemini, Groq], max_retries = 2, backoff = 1 s:
1.  if unavailable: raise LLMError                       // sticky: no new attempts later in the session
2.  for provider in providers, starting with the one that last answered:
3.      for attempt k = 1 .. 1 + max_retries:
4.          try: return provider.generate(prompt)        // 30 s timeout
5.          except LLMError e:
6.              if not e.retryable (not timeout/429/5xx) or k = 1 + max_retries: break
7.              sleep(backoff · 2^(k-1))                 // 1 s, 2 s
8.      events += "provider failed after n attempt(s); switched to next"
9.  unavailable ← true; raise LLMError("all LLM providers failed")
```

### C7. Value partitioning (`services/partitions.py`, FR6.3; reused by FR10.1)
```
Partitions(field f with schema s):
1.  if s.enum:                       P ← {each enum value} ∪ {invalid_enum}
2.  elif s.type = boolean:           P ← {true, false}
3.  elif s.type ∈ {integer, number}: P ← {valid} ∪ {below_min if minimum} ∪ {above_max if maximum}
4.  elif s.type = string:            P ← {valid} ∪ {too_short if minLength ≥ 1} ∪ {too_long if maxLength}
5.  else:                            P ← {valid, invalid_type}
6.  if f.required and f.location ≠ path: P ← P ∪ {missing}
7.  return keys "M /path|location.name|partition"

Classify(f, value):   // which partition a sent value belongs to
1.  absent → missing; wrong type → invalid_type; enum: the value or invalid_enum;
2.  number < min → below_min; > max → above_max; string length < minLength → too_short; > maxLength → too_long; else valid
```

### C8. Execution with resource-pool binding and retry-once timeout (`services/executor/runner.py`, FR5.4, FR7.x, FR17.5)
```
RunCase(case):
1.  pool ← new ResourcePool (seeded with the project's auth material, masked for display)
2.  for i, step in case.steps:
3.      for each binding (field ← pool:key) of step:
4.          if key ∉ pool: stop chain, verdict FAIL prerequisite_failed:<op>
5.          put pool[key] into the request (path/query/header/body)
6.      req ← request + auth header/query unless use_auth = false
7.      SendStep(req):
8.          try send with timeout T (TARGET_TIMEOUT_SECONDS)
9.          on timeout: log WARNING "retrying once"; try again
10.         on second timeout: result ← NO_RESPONSE (never a fault, REL-6)
11.     assertions ← [status matches expected] + [response body ⊨ documented schema of the actual code]
12.     (verdict, reason) ← DecideVerdict(C9)
13.     evidence ← mask_headers / mask_query / mask_mapping(request, response)     // CON-9, SEC-4, SEC-5
14.     store execution_result(evidence, assertions, verdict, latency); log timestamped lines
15.     dataset ← record(pre-execution features (C11), label = status class)   // FR17.5
16.     if status 2xx: capture response fields into pool as <resource>.<field> (tokens as auth.<field>, secret)
17.     elif not last step: stop chain with prerequisite_failed:<op>
18. overall ← FAIL (first failing step's reason) if any FAIL; NO_RESPONSE if only timeouts; else PASS
```

### C8b. Ordered parallel batches (`services/executor/batching.py`, `runner.py`, FR7.5; optional Prompt 20)
```
RunCases(cases in id order, max_concurrency = EXECUTOR_MAX_CONCURRENCY = 4):
1.  require 1 ≤ max_concurrency ≤ 4, else ValueError
2.  batches ← []; open ← []
3.  for i, case in cases:
4.      if every request of case uses GET/HEAD/OPTIONS: open ← open + [i]      // read-only
5.      else: close open (if any) as a batch; add [i] as its own batch          // state change = barrier
6.  close open
7.  for batch in batches:
8.      if |batch| = 1 or max_concurrency = 1: RunCase each inline (C8)
9.      else: ThreadPool(min(max_concurrency, |batch|)) runs RunCase per case  // one worker per case
10.     merge each case's captured pool values into the session pool, in case order
11. log lines: timestamp taken and appended under one lock → ordered by timestamp (FR7.4)
12. main thread writes execution_results, dataset_records and verdicts in case-id order
```

### C9. Verdict decision (`services/executor/verdict.py`, FR7.2)
```
DecideVerdict(expected, actual_status, schema_ok, timed_out):
1.  if timed_out or actual_status = none: return NO_RESPONSE, no_response
2.  if 500 ≤ actual_status ≤ 599:          return FAIL, server_error
3.  if actual_status matches expected (exact code or class; an expected 4xx counts as PASS):
4.      return (FAIL, schema_violation) if schema_ok = false else (PASS, ok)
5.  if expected is a 4xx and actual is 2xx: return FAIL, accepted_invalid_input
6.  return FAIL, unexpected_status
```

### C10. Black-box coverage computation (`services/coverage/calculator.py`, FR10.1, FR10.2, FR10.4)
```
ComputeCoverage(spec, executions of a session):
1.  responded ← executions with a response (NO_RESPONSE excluded); sent ← all executions
2.  operation   = |{op : ∃ e ∈ responded, e.op = op}| / |ops|
3.  path        = |{p : some op of p is exercised}| / |paths|
4.  parameter   = |{(op, field) : field present in some sent request}| / |documented fields|     // auth headers excluded
5.  partition   = |∪ Classify(sent values)| / |∪ Partitions(all documented fields)|
6.  status_code = |{(op, k) documented, k ≠ default : some responded code matches k (exact or NXX)}| / |documented pairs|
7.  undocumented ← observed (op, code) matching no documented key        // listed, not counted
8.  per operation: exercised?, covered/total partitions, observed vs documented codes
9.  each metric = {covered, total, percent = round(100·covered/total, 1) or 0.0}
```

### C11. ML feature extraction and training (`services/executor/features.py`, `ml/`, Module 10)
```
Features(case, step):     // known BEFORE sending: never status, latency or response
1.  method, path_depth, #path/query/body params, required_count, provided_count, missing_required_count
2.  violation counts: type, enum, below_min, above_max, length (per provided value vs schema)
3.  has_auth (op protected), auth_omitted, body_field_count, category, rule_type, is_multi_step, step_index
4.  label = "2xx" | "4xx" | "5xx" from the actual status (target only)

TrainBaseline(dataset.jsonl, min_records):
1.  rows ← records; if |rows| < min_records: exit 2
2.  X ← one-hot(method, category, rule_type) + numeric/bool features; LeakageGuard(X) rejects status/latency/response/verdict
3.  drop exact duplicate (X, y) rows
4.  (X_tr, X_te) ← stratified 80/20 split, random_state 42
5.  RF ← RandomForest(n_estimators = 300, class_weight = balanced).fit(X_tr, y_tr)
6.  baseline ← majority class of y_tr
7.  report accuracy, macro precision/recall/F1, per class, confusion matrix (PNG), feature importance (PNG)
8.  stratified 5-fold CV of RF vs majority on the deduplicated rows
9.  save rf_baseline.joblib + feature_columns.json; metrics.json, classification_report.txt, dataset_summary.md
```

---

## d. ML results (Module 10)

Source: `ml/reports/metrics.json` and `ml/reports/dataset_summary.md`, produced by `python scripts/export_dataset.py` (all dataset records in the dev DB) and `python -m ml.train_baseline`. Retrained in Prompt 24 on a wider dataset; the Prompt 15 figures are kept at the end of this section for comparison.

**Dataset (Prompt 24)**
- 7,132 labelled records from 15 projects:
  - the Prompt 15 runs (`scripts/generate_dataset.py --petstore`): demo API 2,670 and Petstore v3 3,118;
  - earlier manual sessions on the demo API and Petstore v3 (487);
  - 10 sessions run on 13 Dec 2026 against 9 more APIs: Swagger Petstore v2, httpbin, FakeRESTApi, Cat Facts, APIs.guru and PokeAPI (public sandboxes or read-only public APIs), plus VAmPI and the EMB benchmark APIs rest-ncs and rest-scs (run locally on 127.0.0.1) (857);
  - by label: **2xx 3,160 / 4xx 3,021 / 5xx 951**.
- After dropping exact duplicates: **314 unique rows** (2xx 134 / 4xx 161 / 5xx 19). The split is 251 train / 63 test, stratified, with 41 features.

**Test-set metrics**

| Model | Accuracy | Precision (macro) | Recall (macro) | F1 (macro) |
|---|---|---|---|---|
| Random Forest (300 trees, balanced) | **0.603** | **0.421** | **0.429** | **0.425** |
| Majority-class baseline (4xx) | 0.508 | 0.169 | 0.333 | 0.225 |
| RF, stratified 5-fold CV | 0.532 ± 0.038 | | | 0.396 ± 0.022 |
| Majority, 5-fold CV | 0.513 ± 0.010 | | | 0.226 ± 0.003 |

**Per class (RF, test set):**

| Class | F1 | Test rows |
|---|---|---|
| 2xx | 0.61 | 27 |
| 4xx | 0.67 | 32 |
| 5xx | 0.00 | 4 |

**Confusion matrix** (rows = actual, columns = predicted, order 2xx/4xx/5xx): `[[17,9,1],[9,21,2],[3,1,0]]`. Image: `ml/reports/confusion_matrix.png`. Feature importance: `ml/reports/feature_importance.png`.

**Compared with Prompt 15** (5,788 records from 2 APIs → 120 unique rows, 24-row test set): accuracy 0.542, macro F1 0.473 (2xx 0.50 / 4xx 0.70 / 5xx 0.22), CV macro F1 0.537 ± 0.081; confusion matrix `[[4,3,3],[1,8,2],[1,1,1]]`. With more varied data, accuracy and 2xx improve and the larger test set makes the figures more reliable; macro F1 drops because 5xx stays at 19 unique rows (6 % of the data) and the model misses all 4 test rows.

**Limitations**
- **Low diversity.** The schema-rule generator is deterministic per operation, so seeds change values, not features. 7,132 records collapse to 314 unique rows. Re-running an API adds records but no unique rows; only new APIs do.
- **5xx is rare.** 5xx comes mostly from BUG-01 and BUG-05 on the demo API and from Petstore v2/v3. None of the 9 APIs added in Prompt 24 produced a new 5xx feature vector (VAmPI's faults need authentication or injection payloads, which are security testing, M5), so 5xx prediction is the main gap.
- **Live data.** Petstore and the other public sandboxes are shared live servers, and their labels can drift between runs.
- **Offline only.** There is no prediction UI or runtime ranking (FR13.x, FR17.3 are out of scope).

---

## e. Planted bugs (demo target API)

The demo target API (`demo_target_api/app.py`, each bug marked `# PLANTED BUG-0n`) breaks its own contract (`openapi.yaml`) in exactly six places.
- ATC-17 reproduces each bug directly over HTTP.
- ATC-28 (executor) and ATC-36 (IT-1, full flow) show that the **generated** test cases detect BUG-01..05. The shared table is `backend/tests/demo_bugs.py`.

| Bug | Endpoint / trigger | Contract → actual | Detected by generated tests? | Test case (verdict reason) | ATC |
|---|---|---|---|---|---|
| BUG-01 | POST /books, `title: ""` | 422 → 500 | **yes** | `POST /books [boundary] below_min_length:title` (server_error) | ATC-17, ATC-28, ATC-36 |
| BUG-02 | GET /books/{bookId}, unknown id | 404 → 200 `{}` | **yes** | `GET /books/{bookId} [negative] unknown_resource:bookId` (accepted_invalid_input) | ATC-17, ATC-28, ATC-36 |
| BUG-03 | POST /orders, any valid order | 201 → 200 | **yes** | `POST /orders [positive] positive` (unexpected_status) | ATC-17, ATC-28, ATC-36 |
| BUG-04 | GET /orders/{orderId} | `total` number → string | **yes** | `GET /orders/{orderId} [positive] positive` (schema_violation) | ATC-17, ATC-28, ATC-36 |
| BUG-05 | POST /orders, `quantity: 100` (documented max) | 201 → 500 | **yes** | `POST /orders [boundary] at_max:quantity` (server_error) | ATC-17, ATC-28, ATC-36 |
| BUG-06 | GET /orders/{orderId}, another user's order | 404 → 200 (data leak) | **no** (by design) | an authorization fault: needs Module 5 security testing (out of scope). Reproduced only by ATC-17. | ATC-17 (reproduction only) |

**Detection rate of the functional tests: 5/5 detectable bugs (5/6 overall).**

---

## f. Automated tests

| Item | Value |
|---|---|
| ATC IDs | ATC-01 .. ATC-40 (40 ATC test functions, one ID each; next free ATC-41) |
| pytest items (parametrized rows counted separately) | 167 (145 before the optional Prompts 18-20) |
| Result (2026-12-12, `scripts/run_tests.ps1`, after Prompt 20) | **167 passed / 0 failed**, code coverage 93% |
| Fresh clone (README only, new DB) | 145 passed / 0 failed |
| Code coverage (`--cov=app`) | **93%** |
| RTM | 40/40 ATC PASS; in-scope FRs covered 31/31; NOT TESTED empty |
| Lint | `ruff check .` clean |
| Frontend | `npm run build` passes |

- Test types: unit, API, integration (IT-1 = ATC-36, IT-2 = ATC-37) and business-rule decision tables (`backend/tests/business_rules/`).
- The demo target API is started by a pytest fixture, and LLMs are never called: Gemini and Groq are `httpx.MockTransport` objects (ATC-38, ATC-39) and an autouse fixture fails any unmocked LLM call.
- Links:
  - [docs/RTM.md](RTM.md): FR → feature → ATC → script → result;
  - `reports/test_report.html` (pytest-html);
  - `reports/coverage_html/index.html` (coverage);
  - `reports/pytest_report.json`.
- The `reports/` folder is regenerated by `scripts/run_tests.ps1` and is git-ignored. CI uploads it as the `test-reports` artifact.

---

## g. Screenshots to capture

**Retake all screenshots after Prompt 21** (top navigation, new visual style, landing page M00).

Use the demo project at a width of 1280 px or more:
- demo spec `demo_target_api/openapi.yaml`;
- base URL `http://localhost:8001`;
- Bearer token from `POST /auth/login` as alice.

| # | Screen | Route | What must be visible |
|---|---|---|---|
| 0 | M00 Landing page | `/` | hero with the live SVG animation (Prompt 22) and its caption; How it works; Features; Project in numbers (31 / 94, 172, 5 / 5, 0.42 with sources); Roadmap "Planned - next phase"; dark CTA band; footer |
| 0b | M00 landing hero at t about 4.6 s | `/` (hero card) | all six PASS/FAIL tags with latencies, POST /orders and GET /orders/{orderId} red with the ripple; compare `docs/design/hero/hero-keyframes.png` (in dev, run `__heroSeek(4.6)` in the console to freeze it) |
| 1 | M01 Sign in / M02 Create account | `/signin`, `/register` | sign-in with an inline error; registration with password-policy errors |
| 2 | M05 Workspace | `/workspace` | the demo project with `7/7` and "Tested"; the New project dialog |
| 3 | M07 API Setup | `/projects/:id/setup` | "Uploaded and valid", format openapi3, Paths 5, Operations 7, masked token `****xxxx`, Latest session line |
| 4 | M08 Explorer | `/projects/:id/setup` (below) | operations grouped by tag (auth, books, orders), security scheme bearerAuth |
| 5 | M09 Dependency Map | `/projects/:id/dependencies` | "7 operations · 28 dependencies", confidence labels, dashed auth edges, legend |
| 6 | M09 edge selected | same | binding panel: producer `POST /auth/login`, field `access_token`, confidence 1.00 and reason; "Valid call sequences" (7), "Broken edges" (6), "Unresolved parameters: none" |
| 7 | M10 New Test Session | `/projects/:id/sessions/new` | authorization box unticked (Start disabled) and ticked (Start enabled); Schema rules checked, LLM-assisted (Gemini) checkbox available |
| 8 | M12 Functional Results | `/sessions/:id/results` | summary cards 72 total / 60 passed / 12 failed / 0 no response, ~8 s |
| 9 | M12 filtered to FAIL | same, Verdict = FAIL | BUG-01..05 rows with reasons server_error, accepted_invalid_input, unexpected_status, schema_violation |
| 10 | M12 evidence drawer | same, click `POST /books [boundary] below_min_length:title` | Authorization `****xxxx`, assertion row expected 422 / got 500, request body `title: ""` |
| 11 | M12 Log + Resource pool tabs | same | timestamped log lines; pool row `auth.access_token ****xxxx masked`, `book.id`, `order.id` |
| 12 | M17 Coverage | `/projects/:id/coverage?session=:sid` | five cards 7/7, 5/5, 14/14, 40/46 (87.0%), 19/23 (82.6%); per-operation table; undocumented POST /books 500, POST /orders 200/500 |
| 13 | (optional) Petstore v3 graph | `/projects/:id/dependencies` | 19 operations, dense graph |
| 14 | (report) ML confusion matrix | `ml/reports/confusion_matrix.png` | 3×3 matrix 2xx/4xx/5xx |
| 15 | (report) RTM + test report | `docs/RTM.md`, `reports/test_report.html`, `reports/coverage_html/index.html` | 41/41 PASS, 172 passed, 93% coverage |

---

## h. Live demo in 5 minutes

**Before the evaluation (once):** do the README setup. The DB must exist, `alembic upgrade head` must be run and `.env` must be filled.

**Start (three PowerShell terminals at the repo root, venv activated with `.venv\Scripts\Activate.ps1`):**
```powershell
# 0. PostgreSQL must be running (Windows service postgresql-x64-16, or: docker compose up -d)
# 1. Backend
cd backend; alembic upgrade head; uvicorn app.main:app --port 8000
# 2. Demo target API
scripts\run_demo_api.ps1
# 3. Frontend
cd frontend; npm run dev
```
To get the demo Bearer token (a test value), run this in a fourth terminal:
```powershell
(Invoke-RestMethod -Method Post http://localhost:8001/auth/login -ContentType application/json -Body '{"username":"alice","password":"alice-pass-1"}').access_token
```

**Click path (about 5 min):**
1. `http://localhost:5173/register`: create an account (password policy shown), then sign in (**M01/M02**). (0:30)
2. Workspace → **+ New project** "Bookstore demo" → it opens API Setup (**M05**). (0:20)
3. API Setup (**M07**):
   1. drop `demo_target_api/openapi.yaml` → "Uploaded and valid · openapi3 · Paths 5 · Operations 7";
   2. environment `local`, base URL `http://localhost:8001`;
   3. Auth = Bearer token, paste the token → **Save and explore** → the masked token `****xxxx` and the **M08** explorer appear.

   (0:50)
4. **Dependency Map** (**M09**):
   1. the graph shows 7 operations / 28 dependencies;
   2. click the dashed edge `POST /auth/login → POST /books` → the binding panel shows `access_token` → Authorization header, confidence 1.00 and the reason;
   3. scroll to the 7 call sequences (e.g. login → POST /books → POST /orders → GET /orders/{id}) and the 6 broken cycle edges.

   (1:00)
5. **New test session** (**M10**):
   1. all 7 operations and all 4 categories are selected;
   2. show that Start is disabled → tick the authorization box → **Start** (about 8 s).

   (0:30)
6. **Functional Results** (**M12**):
   1. 72 / 60 / 12 / 0;
   2. Verdict = FAIL → the planted bugs BUG-01..05;
   3. click `POST /books [boundary] below_min_length:title` → expected 422, got 500, Authorization masked;
   4. Log tab, Resource pool tab (`auth.access_token` masked).

   (1:00)
7. **View coverage** (**M17**): 7/7 operations, 5/5 paths, 14/14 parameters, 40/46 partitions, 19/23 status-code pairs, undocumented codes listed. (0:30)
8. Optional:
   - show `ml/reports/confusion_matrix.png` and `docs/RTM.md`;
   - explain BUG-06 (needs Module 5).

To reset the demo data between runs, `POST http://localhost:8001/__reset`, or just restart the demo API.

---

## Scope check (Prompt 17)

Every endpoint (from `app.main:app`'s OpenAPI), frontend route and database table maps to an in-scope FR or to infrastructure.

**Endpoints (26)**

| Endpoint | Maps to |
|---|---|
| GET /health | infra (ATC-01) |
| POST /api/auth/register | FR2.1, FR2.2 |
| POST /api/auth/login | FR1.1, FR1.2 |
| GET /api/auth/me | FR1.2 (session) / infra |
| GET, POST /api/projects | FR3.1, FR3.2 |
| GET /api/projects/{id} | FR3.1, FR4.3 |
| PUT /api/projects/{id}/environment | FR4.3 |
| PUT, GET /api/projects/{id}/auth | FR4.4 (masked only) |
| POST, GET /api/projects/{id}/specifications | FR4.1, FR4.2, FR17.1 |
| GET /api/projects/{id}/explorer | FR4.5 |
| GET /api/projects/{id}/dependency-graph | FR5.1, FR17.2 |
| GET /api/projects/{id}/dependencies/{dep_id} | FR5.2 |
| GET /api/projects/{id}/sequences | FR5.3 |
| POST, GET /api/projects/{id}/sessions | FR6.1, FR6.3, FR6.4, FR6.7 (list → latest-session link) |
| GET /api/sessions/{id} | FR6.1, FR6.7 |
| POST /api/sessions/{id}/run | FR7.x, FR17.5 |
| GET /api/sessions/{id}/summary | FR7.1 |
| GET /api/sessions/{id}/results, /results/{rid} | FR7.2, FR7.3 |
| GET /api/sessions/{id}/log | FR7.4 |
| GET /api/sessions/{id}/resource-pool | FR5.4 |
| GET /api/projects/{id}/coverage | FR10.1, FR10.2, FR10.4 |

FastAPI's own `/docs`, `/redoc` and `/openapi.json` are infra. The demo target API (`demo_target_api/`, including `POST /__reset`) is DEMO, not part of the product.

**Frontend routes (8 + fallback)**

| Route | Screen | Maps to |
|---|---|---|
| `/signin`, `/register` | M01 / M02 | FR1.1, FR1.2, FR2.1, FR2.2 |
| `/workspace` | M05 | FR3.1, FR3.2 |
| `/projects/:id/setup` | M07 + M08 | FR4.1-FR4.5 |
| `/projects/:id/dependencies` | M09 | FR5.1-FR5.4 |
| `/projects/:id/sessions/new` | M10 | FR6.1, FR6.3, FR6.4, FR6.7 |
| `/sessions/:id/results` | M12 | FR7.1-FR7.4, FR5.4 |
| `/projects/:id/coverage` | M17 | FR10.1, FR10.2, FR10.4 |
| `*` | redirect to `/workspace` | infra |

**Database tables (10 + `alembic_version`)**

| Table | Maps to |
|---|---|
| users | FR1.x, FR2.x, SEC-8 (failed_login_count, locked_until) |
| projects | FR3.x, FR4.3, FR4.4 (auth_secret_encrypted) |
| specifications | FR4.1, FR4.2, FR17.1 |
| operations | FR4.5, FR17.1 |
| parameters | FR4.5, FR17.1 |
| dependencies | FR5.1, FR5.2, FR17.2 (is_broken) |
| test_sessions | FR6.1, FR6.3, FR6.4 (seed), FR6.7 (authorization_confirmed_*), FR5.4 (resource_pool), FR7.4 (execution_log), FR17.4 (warnings) |
| test_cases | FR6.3, FR6.4, FR7.2 |
| execution_results | FR7.1-FR7.3 |
| dataset_records | FR17.5, Module 10 |

**Items that touch out-of-scope FRs (reported, not removed):**

| Item | Out-of-scope FR | What exists | Note |
|---|---|---|---|
| "New test session" button on M09 Dependency Map | **FR5.5**: start a new test session from the dependency map | a navigation link to `/projects/:id/sessions/new` (added in Prompt 14) | no new logic. It reuses the in-scope M10 flow (FR6.x). |
| "Create account" link on M01 Sign in, "Sign in" link on M02 | **FR1.5**: navigation from sign-in to registration | plain links between the two in-scope screens (Prompt 13) | no new logic. |

No out-of-scope **logic** exists: there is no security/load testing, adaptive engine, recommendation, ML UI, reports/PDF, admin, settings, password reset, e-mail verification, theme switch, coverage trend or white-box coverage. The two items above are navigation links only. They are kept until the team decides; removing them would make the demo flow less smooth.
