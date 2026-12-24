"""ATC-18 [FR5.1, FR5.2]: dependencies inferred for the demo target API contract."""

from pathlib import Path

import pytest

from app.models.enums import DependencyKind
from app.services.odg.graph import build_odg
from app.services.odg.inference import AUTH_CONSUMER_FIELD, infer_dependencies
from app.services.parser.pipeline import parse_specification

DEMO_SPEC = Path(__file__).resolve().parents[3] / "demo_target_api" / "openapi.yaml"

EXPECTED_DATA_EDGES = {
    ("POST /books", "id", "GET /books/{bookId}", "bookId"),
    ("POST /books", "id", "POST /orders", "bookId"),
    ("POST /orders", "id", "GET /orders/{orderId}", "orderId"),
    ("POST /orders", "id", "DELETE /orders/{orderId}", "orderId"),
}
SECURED = {"POST /books", "POST /orders", "GET /orders/{orderId}", "DELETE /orders/{orderId}"}
PUBLIC = {"POST /auth/login", "GET /books", "GET /books/{bookId}"}


@pytest.mark.fr("FR5.1", "FR5.2")
def test_ATC_18_dependencies_inferred_for_demo_api() -> None:
    parsed = parse_specification(DEMO_SPEC.name, DEMO_SPEC.read_bytes())
    assert parsed.is_valid and parsed.normalized is not None
    operations = parsed.normalized.operations

    result = infer_dependencies(operations)
    deps = result.dependencies

    data = {
        (d.producer, d.producer_field, d.consumer, d.consumer_field): d
        for d in deps if d.kind is DependencyKind.DATA
    }
    assert EXPECTED_DATA_EDGES <= data.keys()
    for key in EXPECTED_DATA_EDGES:  # resource-qualified match from a POST producer
        assert data[key].confidence == pytest.approx(0.9)
        assert "resource match" in data[key].reason

    auth = [d for d in deps if d.kind is DependencyKind.AUTH]
    assert {d.consumer for d in auth} == SECURED
    assert not {d.consumer for d in auth} & PUBLIC
    for d in auth:
        assert d.producer == "POST /auth/login"
        assert d.producer_field == "access_token"
        assert d.consumer_field == AUTH_CONSUMER_FIELD
        assert d.consumer_location == "header"
        assert d.confidence == 1.0

    for d in deps:
        assert 0.5 <= d.confidence <= 1.0
        assert d.reason.strip()
        assert d.producer != d.consumer
    assert all(d.consumer != "POST /auth/login" for d in deps)

    # Every required path parameter has a producer.
    assert result.unresolved_parameters == []

    # Deterministic: same spec -> same edges, same order.
    assert infer_dependencies(operations) == result

    graph = build_odg(operations, deps)
    assert graph.number_of_nodes() == 7
    assert graph.has_edge("POST /books", "GET /books/{bookId}")
    assert not list(graph.predecessors("POST /auth/login"))
