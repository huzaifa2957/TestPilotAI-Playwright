"""Test execution against the target API: the ONLY outbound HTTP of the system (FR7.x, FR17.5).

- Single cases: one request built from the case's ``RequestSpec``.
- Multi-step cases: steps run in order. Bindings are resolved from a per-case
  :class:`ResourcePool` and values are captured after every 2xx step (FR5.4).
- Prerequisite gate (user decision, 2026-12-10). The chain stops with
  ``prerequisite_failed:<op>`` when a non-final step gets no 2xx, or when a binding of the
  next step cannot be resolved. A 2xx step that breaks the contract is stored as FAIL and the
  chain continues.
- Overall multi-step verdict (refines the "last step" rule):
  - FAIL if any step failed, with the reason of the first failing step;
  - NO_RESPONSE if the only problem is a timeout (REL-6);
  - PASS only if every step passed.
- Timeout event (FR17.5, REL-6): retry once; a second timeout is NO_RESPONSE, never a fault.
- Dropped keep-alive connection (``RemoteProtocolError`` / ``ReadError`` / ``WriteError``,
  e.g. the target closed the socket after an unhandled 500): retry once on a new
  connection; a second one is NO_RESPONSE. Other transport errors (e.g. ``ConnectError``)
  are NO_RESPONSE without a retry.
- Every credential is masked (CON-9, SEC-4, SEC-5) before it reaches evidence or the log.
- Parallel batches (FR7.5): :meth:`Executor.run_cases` runs the ordered batches of
  ``batching.plan_batches`` with at most ``max_concurrency`` (default 4) workers, one worker
  per case. Shared state (log, secrets, session pool) is guarded by one lock; the log
  timestamp is taken inside the lock, so the log stays ordered by timestamp. Captures of a
  case are merged into the session pool in case order after its batch.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import quote

import httpx
import networkx as nx

from app.core import clock, masking
from app.core.config import get_settings
from app.models.enums import Verdict
from app.services.auth_material import AuthMaterial
from app.services.executor import assertions, evidence
from app.services.executor.batching import MAX_CONCURRENCY, plan_batches, validate_concurrency
from app.services.executor.features import build_pre_execution_features
from app.services.executor.verdict import PREREQUISITE_FAILED, decide_verdict
from app.services.generator.models import RequestSpec, TestCaseSpec
from app.services.odg.graph import is_protected
from app.services.odg.inference import AUTH_CONSUMER_FIELD
from app.services.odg.resource_pool import ResourcePool, UnresolvedBinding
from app.services.odg.sequences import POOL_PREFIX, SequenceBinding
from app.services.parser.normalizer import NormalizedOperation

INFO = "INFO"
WARNING = "WARNING"
ERROR = "ERROR"
_MIN_LATENCY_MS = 0.001
#: Transport errors of a connection the server dropped: retried once on a new connection.
_DROPPED_CONNECTION = (httpx.RemoteProtocolError, httpx.ReadError, httpx.WriteError)


@dataclass
class StepResult:
    """Outcome of one sent request (one ``execution_results`` row)."""

    step_index: int
    operation_key: str
    request: dict[str, Any]
    response: dict[str, Any] | None
    assertions: list[dict[str, Any]]
    verdict: Verdict
    reason: str
    status_code: int | None
    latency_ms: float | None
    executed_at: datetime
    features: dict[str, Any]
    #: Parsed JSON body, kept in memory only for pool capture (never stored).
    body_json: Any = field(default=None, repr=False)


@dataclass
class _Capture:
    """A value captured by a case, merged into the session-wide pool later (FR5.4)."""

    resource: str
    field: str
    value: Any
    secret: bool
    producer_operation: str


@dataclass
class CaseOutcome:
    """All sent steps of a test case plus its overall verdict."""

    steps: list[StepResult] = field(default_factory=list)
    verdict: Verdict = Verdict.FAIL
    reason: str = ""
    #: Captured pool values, merged into the session pool in case order (FR7.5).
    captured: list[_Capture] = field(default_factory=list, repr=False)


@dataclass
class _Prepared:
    path_params: dict[str, Any]
    query: dict[str, Any]
    headers: dict[str, str]
    body: Any
    use_auth: bool


def _is_2xx(status: int | None) -> bool:
    return status is not None and 200 <= status < 300


def _format_ts(moment: datetime) -> str:
    """ISO-8601 UTC with milliseconds: ``2026-12-10T09:15:02.123Z``."""
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


class Executor:
    """Executes test cases against ``base_url`` with the project's auth material (FR7.x)."""

    def __init__(
        self,
        base_url: str,
        auth_material: AuthMaterial,
        timeout: float | None = None,
        client: httpx.Client | None = None,
        *,
        operations: dict[str, NormalizedOperation],
        graph: nx.DiGraph,
    ) -> None:
        """Create an executor.

        ``client`` can be injected (tests use ``httpx.MockTransport``); otherwise an
        ``httpx.Client`` with ``timeout`` (default ``TARGET_TIMEOUT_SECONDS``) is created.
        ``operations`` maps operation keys to normalized operations; ``graph`` is the
        cycle-free ODG used by the resource pool.
        """
        self.base_url = base_url.rstrip("/")
        self.auth = auth_material
        self.timeout = float(timeout if timeout is not None else
                             get_settings().TARGET_TIMEOUT_SECONDS)
        self._own_client = client is None
        self.client = client or httpx.Client(timeout=self.timeout)
        self.operations = operations
        self.graph = graph
        self.pool = ResourcePool(graph)  # session-wide pool (masked snapshot is stored)
        self.log: list[dict[str, str]] = []
        self._last_ts: datetime | None = None
        self._lock = threading.Lock()  # FR7.5: guards log, secrets and the session pool
        self.secret_names: list[str] = [*auth_material.headers, *auth_material.query]
        self.secrets: set[str] = set()
        for value in [*auth_material.headers.values(), *auth_material.query.values()]:
            self._add_secret(value)

    # --- housekeeping ---------------------------------------------------------------------

    def close(self) -> None:
        """Close the HTTP client if the executor created it."""
        if self._own_client:
            self.client.close()

    def _add_secret(self, value: Any) -> None:
        if not isinstance(value, str) or not value:
            return
        scheme, _, credential = value.partition(" ")
        with self._lock:
            self.secrets.add(value)
            if credential and scheme.lower() in ("bearer", "basic", "token"):
                self.secrets.add(credential)

    def _secret_view(self) -> frozenset[str]:
        """A stable copy of the known secrets (workers may add secrets concurrently)."""
        with self._lock:
            return frozenset(self.secrets)

    def _log(self, level: str, message: str) -> None:
        """Append a timestamped entry (ordered timestamps, secrets redacted, thread-safe)."""
        with self._lock:
            now = clock.utcnow()
            if self._last_ts is not None and now < self._last_ts:
                now = self._last_ts
            self._last_ts = now
            self.log.append({
                "ts": _format_ts(now), "level": level,
                "message": masking.redact_secrets(message, self.secrets),
            })

    def info(self, message: str) -> None:
        """Log an INFO entry."""
        self._log(INFO, message)

    def warning(self, message: str) -> None:
        """Log a WARNING entry."""
        self._log(WARNING, message)

    def pool_snapshot(self) -> list[dict[str, Any]]:
        """Masked snapshot of the session-wide resource pool (FR5.4, SEC-5)."""
        with self._lock:
            return masking.redact_secrets(self.pool.snapshot(masked=True), self.secrets)

    # --- request building -----------------------------------------------------------------

    @staticmethod
    def _display(key: str, value: Any, secret: bool) -> str:
        return masking.mask_value(str(value)) if secret else str(value)

    def _prepare(
        self, request: RequestSpec, bindings: list[SequenceBinding], pool: ResourcePool | None,
    ) -> _Prepared:
        """Copy the planned request and fill pool bindings. Raises :class:`UnresolvedBinding`."""
        prepared = _Prepared(
            path_params=dict(request.path_params),
            query=dict(request.query),
            headers={k: str(v) for k, v in request.headers.items()},
            body=(dict(request.body) if isinstance(request.body, dict) else request.body),
            use_auth=request.use_auth,
        )
        bearer: str | None = None
        for b in bindings:
            if pool is None:
                raise UnresolvedBinding(f"No resource pool for {b.source}")
            value = pool.resolve(b)
            key = b.source[len(POOL_PREFIX):]
            secret = b.consumer_field == AUTH_CONSUMER_FIELD or _is_secret_entry(pool, key)
            self.info(
                f"resolved prerequisite {b.producer_operation} -> {key}="
                f"{self._display(key, value, secret)}"
            )
            if b.consumer_field == AUTH_CONSUMER_FIELD:
                bearer = str(value)
                self._add_secret(bearer)
            elif b.consumer_location == "path":
                prepared.path_params[b.consumer_field] = value
            elif b.consumer_location == "query":
                prepared.query[b.consumer_field] = value
            elif b.consumer_location == "header":
                prepared.headers[b.consumer_field] = str(value)
            elif b.consumer_location == "body":
                body = prepared.body if isinstance(prepared.body, dict) else {}
                body[b.consumer_field] = value
                prepared.body = body
        if bearer is not None:
            # A token captured in the pool (login step) overrides the static Bearer token.
            prepared.headers["Authorization"] = f"Bearer {bearer}"
        return prepared

    def _url(self, op: NormalizedOperation, path_params: dict[str, Any]) -> str:
        path = op.path
        for name, value in path_params.items():
            path = path.replace("{" + name + "}", quote(str(value), safe=""))
        return f"{self.base_url}{path}"

    # --- sending --------------------------------------------------------------------------

    def _send_step(
        self, case: TestCaseSpec, step_index: int, op: NormalizedOperation, prepared: _Prepared,
        expected: Any,
    ) -> StepResult:
        """Send one request (retry once on timeout) and evaluate its assertions."""
        headers = dict(prepared.headers)
        query = dict(prepared.query)
        if prepared.use_auth and is_protected(op):
            for name, value in self.auth.headers.items():
                headers.setdefault(name, value)  # a pool token already set wins
            query.update(self.auth.query)
        url = self._url(op, prepared.path_params)
        method = op.method.upper()
        req_evidence = evidence.request_evidence(
            method, url, query, headers, prepared.body, self.secret_names, self._secret_view(),
        )
        features = build_pre_execution_features(case, op, step_index)
        label = f"{method} {req_evidence['url'].removeprefix(self.base_url)}"

        response: httpx.Response | None = None
        latency: float | None = None
        timed_out = False
        executed_at = clock.utcnow()
        for attempt in (1, 2):
            executed_at = clock.utcnow()
            started = time.perf_counter()
            try:
                response = self.client.request(
                    method, url, params=query or None, headers=headers,
                    json=prepared.body if prepared.body is not None else None,
                    timeout=self.timeout,
                )
                latency = max((time.perf_counter() - started) * 1000.0, _MIN_LATENCY_MS)
                timed_out = False
                break
            except httpx.TimeoutException:
                timed_out = True
                if attempt == 1:
                    self.warning(f"{label} timed out after {self.timeout:g} s, retrying once")
                else:
                    self.warning(f"{label} timed out again: no response")
            except _DROPPED_CONNECTION as exc:
                # The server closed a pooled keep-alive connection (e.g. uvicorn after an
                # unhandled 500) before this request was answered. Depending on the OS this is
                # an EOF (RemoteProtocolError) or a TCP reset (ReadError/WriteError): retry
                # once on a new connection. A second drop is NO_RESPONSE.
                timed_out = True
                if attempt == 1:
                    self.warning(f"{label} connection closed by server "
                                 f"({type(exc).__name__}), retrying once on a new connection")
                else:
                    self.warning(f"{label} connection closed again "
                                 f"({type(exc).__name__}): no response")
            except httpx.TransportError as exc:
                timed_out = True
                self.warning(f"{label} transport error ({type(exc).__name__}): no response")
                break

        if response is None:
            verdict, reason = decide_verdict(expected, None, None, timed_out=True)
            self._log(WARNING, f"{label} -> no response {verdict} {reason}")
            return StepResult(
                step_index=step_index, operation_key=op.key, request=req_evidence,
                response=None, assertions=[{
                    "assertion": "status", "expected": None, "actual": None, "passed": False,
                    "message": "no response (timeout)" if timed_out else "no response",
                }], verdict=verdict, reason=reason, status_code=None, latency_ms=None,
                executed_at=executed_at, features=features,
            )

        text = response.text
        body_json: Any = None
        body_is_json = False
        if text:
            try:
                body_json = response.json()
                body_is_json = True
            except ValueError:
                body_is_json = False
        rows, schema_ok = assertions.evaluate(expected, op, response.status_code, body_json,
                                              body_is_json)
        verdict, reason = decide_verdict(expected, response.status_code, schema_ok,
                                         timed_out=False)
        result = StepResult(
            step_index=step_index, operation_key=op.key, request=req_evidence,
            response=evidence.response_evidence(
                response.status_code, response.headers, text, body_json, body_is_json,
                self._secret_view(),
            ),
            assertions=masking.redact_secrets(rows, self._secret_view()), verdict=verdict,
            reason=reason, status_code=response.status_code, latency_ms=latency,
            executed_at=executed_at, features=features,
        )
        result.body_json = body_json if body_is_json else None
        level = INFO if verdict is Verdict.PASS else WARNING
        self._log(level, f"{label} -> {response.status_code} {verdict} {reason} "
                         f"({latency:.0f} ms)")
        return result

    def _capture(
        self, pool: ResourcePool, op_key: str, body_json: Any, outcome: CaseOutcome,
    ) -> None:
        """Capture into the case's own pool; the session pool is updated by the merge."""
        if body_json is None:
            return
        keys = pool.capture_from_response(op_key, body_json)
        rows = {r["key"]: r for r in pool.snapshot(masked=False)}
        for key in keys:
            row = rows[key]
            if row["secret"]:
                self._add_secret(str(row["value"]))
            resource, _, fld = key.partition(".")
            outcome.captured.append(_Capture(resource, fld, row["value"], bool(row["secret"]),
                                             op_key))
            self.info(f"captured {key}={self._display(key, row['value'], row['secret'])}")

    def _merge_captures(self, outcome: CaseOutcome) -> None:
        """Write a case's captured values into the session-wide pool (main thread)."""
        with self._lock:
            for c in outcome.captured:
                self.pool.put(c.resource, c.field, c.value, secret=c.secret,
                              producer_operation=c.producer_operation)

    # --- cases ----------------------------------------------------------------------------

    def run_case(self, case: TestCaseSpec) -> CaseOutcome:
        """Execute one test case (single or multi-step) and return its outcome."""
        outcome = self._execute_case(case)
        self._merge_captures(outcome)
        return outcome

    def run_cases(
        self, cases: list[TestCaseSpec], max_concurrency: int = MAX_CONCURRENCY,
    ) -> list[CaseOutcome]:
        """Execute cases in ordered parallel batches (FR7.5); outcomes in input order.

        Read-only cases of one batch run on up to ``max_concurrency`` worker threads (one
        worker per case, so at most ``max_concurrency`` requests are in flight); a
        state-changing case runs alone. Raises ValueError for a concurrency outside 1-4.
        """
        workers = validate_concurrency(max_concurrency)
        outcomes: list[CaseOutcome | None] = [None] * len(cases)
        for batch in plan_batches(cases, self.operations):
            if workers == 1 or len(batch) == 1:
                for i in batch:
                    outcomes[i] = self._execute_case(cases[i])
            else:
                with ThreadPoolExecutor(max_workers=min(workers, len(batch)),
                                        thread_name_prefix="tp-exec") as pool:
                    futures = {i: pool.submit(self._execute_case, cases[i]) for i in batch}
                    for i in batch:
                        outcomes[i] = futures[i].result()
            for i in batch:
                self._merge_captures(outcomes[i])  # type: ignore[arg-type]
        return [o for o in outcomes if o is not None]

    def _execute_case(self, case: TestCaseSpec) -> CaseOutcome:
        """Run one case without touching the session pool (safe on a worker thread)."""
        self.info(f"test case: {case.name}")
        if not case.steps:
            op = self.operations[case.operation_key]
            prepared = self._prepare(case.request, [], None)
            step = self._send_step(case, 0, op, prepared, case.expected)
            return CaseOutcome(steps=[step], verdict=step.verdict, reason=step.reason)
        return self._run_multi_step(case)

    def _run_multi_step(self, case: TestCaseSpec) -> CaseOutcome:
        steps = case.steps or []
        pool = ResourcePool(self.graph)
        outcome = CaseOutcome()
        stop_reason: str | None = None
        stop_index: int | None = None
        last = len(steps) - 1
        for i, step in enumerate(steps):
            op = self.operations[step.operation]
            try:
                prepared = self._prepare(step.request, step.bindings, pool)
            except UnresolvedBinding as exc:
                producer = next(
                    (b.producer_operation for b in step.bindings
                     if not _resolvable(pool, b)), step.operation,
                )
                stop_reason = f"{PREREQUISITE_FAILED}:{producer}"
                self.warning(f"{stop_reason} ({exc}); {step.operation} and later steps not sent")
                break
            result = self._send_step(case, i, op, prepared, step.expected)
            outcome.steps.append(result)
            if _is_2xx(result.status_code):
                self._capture(pool, op.key, result.body_json, outcome)
            elif i < last:
                stop_index = i
                stop_reason = f"{PREREQUISITE_FAILED}:{op.key}"
                self.warning(f"{stop_reason} ({result.reason}); later steps not sent")
                break
        outcome.verdict, outcome.reason = _overall(outcome.steps, stop_reason, stop_index)
        return outcome


def _is_secret_entry(pool: ResourcePool, key: str) -> bool:
    return any(r["key"] == key and r["secret"] for r in pool.snapshot(masked=True))


def _resolvable(pool: ResourcePool, binding: SequenceBinding) -> bool:
    try:
        pool.resolve(binding)
    except UnresolvedBinding:
        return False
    return True


def _overall(
    steps: list[StepResult], stop_reason: str | None, stop_index: int | None,
) -> tuple[Verdict, str]:
    """Overall multi-step verdict (user decision 2026-12-10, see module docstring)."""
    for s in steps:
        if s.verdict is Verdict.FAIL:
            if stop_index is not None and s.step_index == stop_index and stop_reason:
                return Verdict.FAIL, stop_reason
            return Verdict.FAIL, f"{s.reason} at {s.operation_key}"
    if any(s.verdict is Verdict.NO_RESPONSE for s in steps):
        return Verdict.NO_RESPONSE, "no_response"
    if stop_reason:
        return Verdict.FAIL, stop_reason
    if not steps:
        return Verdict.FAIL, f"{PREREQUISITE_FAILED}:none"
    return Verdict.PASS, "ok"


__all__ = ["CaseOutcome", "Executor", "StepResult"]
