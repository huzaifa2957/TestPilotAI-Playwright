"""ATC-41 [FR17.5]: a connection closed by the target is retried once on a new connection.

Decision table: uvicorn closes a keep-alive connection after an unhandled 500. The next request
on that pooled connection raises ``RemoteProtocolError`` (EOF) or ``ReadError``/``WriteError``
(TCP reset, typical on Linux). It is retried once; a second drop is NO_RESPONSE. Any other
transport error (``ConnectError``) is still NO_RESPONSE without a retry.
"""

import httpx
import pytest

from app.models.enums import Verdict
from app.services.auth_material import AuthMaterial
from app.services.executor.runner import Executor
from app.services.generator.service import generate
from app.services.odg.graph import build_odg
from app.services.odg.inference import infer_dependencies
from app.services.odg.sequences import break_cycles
from app.services.parser.pipeline import parse_specification
from tests.conftest import DEMO_API_DIR

BOOKS = [{"id": 1, "title": "T", "author": "A", "price": 1.0, "genre": "fiction", "stock": 1}]


def _client(plan: list[str], calls: list[str]) -> httpx.Client:
    """Mock transport: each request pops the next action ('disconnect', 'connect', 'ok')."""

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        action = plan.pop(0)
        if action == "disconnect":
            raise httpx.RemoteProtocolError("Server disconnected without sending a response.",
                                            request=request)
        if action == "reset":
            raise httpx.ReadError("[Errno 104] Connection reset by peer", request=request)
        if action == "write":
            raise httpx.WriteError("[Errno 32] Broken pipe", request=request)
        if action == "connect":
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(200, json=BOOKS)

    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.mark.fr("FR17.5")
@pytest.mark.parametrize(
    ("plan", "calls_expected", "verdict", "log_text"),
    [
        (["disconnect", "ok"], 2, Verdict.PASS, "retrying once on a new connection"),
        (["reset", "ok"], 2, Verdict.PASS, "(ReadError), retrying once"),
        (["write", "ok"], 2, Verdict.PASS, "(WriteError), retrying once"),
        (["disconnect", "reset"], 2, Verdict.NO_RESPONSE, "connection closed again (ReadError)"),
        (["connect"], 1, Verdict.NO_RESPONSE, "transport error (ConnectError)"),
    ],
    ids=["disconnect_then_ok", "reset_then_ok", "write_error_then_ok", "dropped_twice",
         "connect_error_no_retry"],
)
def test_ATC_41_stale_connection_retried_once(
    plan: list[str], calls_expected: int, verdict: Verdict, log_text: str,
) -> None:
    """RemoteProtocolError is retried once; other transport errors are not retried."""
    parsed = parse_specification("openapi.yaml", (DEMO_API_DIR / "openapi.yaml").read_bytes())
    ops = parsed.normalized.operations
    dag, _ = break_cycles(build_odg(ops, infer_dependencies(ops).dependencies))
    case = generate(parsed.normalized, operations_scope=["GET /books"],
                    categories=["positive"])[0]
    calls: list[str] = []
    executor = Executor("http://target.test", AuthMaterial(), timeout=1.0,
                        client=_client(list(plan), calls),
                        operations={o.key: o for o in ops}, graph=dag)
    outcome = executor.run_case(case)
    assert len(calls) == calls_expected
    assert outcome.verdict is verdict
    assert len(outcome.steps) == 1
    if verdict is Verdict.NO_RESPONSE:
        assert outcome.steps[0].response is None and outcome.steps[0].status_code is None
    assert any(log_text in e["message"] for e in executor.log)
