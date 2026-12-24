"""ATC-23 [FR5.4]: the resource pool stores runtime values, reuses them and masks secrets."""

import json

import pytest

from app.services.odg.graph import build_odg
from app.services.odg.inference import infer_dependencies
from app.services.odg.resource_pool import ResourcePool, UnresolvedBinding
from app.services.odg.sequences import SequenceBinding, break_cycles, sequence_for
from app.services.parser.pipeline import parse_specification
from tests.conftest import DEMO_API_DIR

DEMO_SPEC = DEMO_API_DIR / "openapi.yaml"
TOKEN_1 = "tok-aaaaaaaaaaaaaaaaaaaaaaaa1111"  # test value only
TOKEN_2 = "tok-bbbbbbbbbbbbbbbbbbbbbbbb2222"  # test value only


def _demo_graph():
    result = parse_specification(DEMO_SPEC.name, DEMO_SPEC.read_bytes())
    assert result.normalized is not None
    ops = result.normalized.operations
    return build_odg(ops, infer_dependencies(ops).dependencies)


@pytest.mark.fr("FR5.4")
def test_ATC_23_resource_pool_stores_reuses_and_masks() -> None:
    graph = _demo_graph()
    pool = ResourcePool(graph)

    # Login response: the token is stored as a secret.
    keys = pool.capture_from_response(
        "POST /auth/login", {"access_token": TOKEN_1, "token_type": "bearer"}
    )
    assert keys == ["auth.access_token"]
    assert pool.has("auth", "access_token")
    assert pool.resolve("pool:auth.access_token") == TOKEN_1

    # POST /books response: book.id is stored and resolvable.
    book = {"id": 6, "title": "Dune", "author": "Herbert", "price": 9.5, "genre": "scifi",
            "stock": 1}
    assert "book.id" in pool.capture_from_response("POST /books", book)
    assert pool.resolve("pool:book.id") == 6
    assert pool.resolve({"source": "pool:book.id"}) == 6
    assert pool.get("book", "id") == 6

    # The binding produced by the planner resolves against the pool.
    dag, _ = break_cycles(graph)
    order_step = sequence_for(dag, "POST /orders")[-1]
    assert {b.source for b in order_step.bindings} == {"pool:auth.access_token", "pool:book.id"}
    assert [pool.resolve(b) for b in order_step.bindings] == [TOKEN_1, 6]

    # A later value overwrites the earlier one.
    pool.capture_from_response("POST /books", {**book, "id": 7})
    pool.capture_from_response("POST /auth/login", {"access_token": TOKEN_2})
    assert pool.resolve("pool:book.id") == 7
    assert pool.resolve("pool:auth.access_token") == TOKEN_2

    # Array producer: GET /books [].id is captured from the first item.
    other = ResourcePool(graph)
    other.capture_from_response("GET /books", [{"id": 3, "genre": "fantasy"}, {"id": 4}])
    assert other.resolve("pool:book.id") == 3

    # Snapshot: token masked as "****" + last 4, the id in clear, no raw secret anywhere.
    snapshot = {row["key"]: row for row in pool.snapshot(masked=True)}
    assert snapshot["auth.access_token"]["value"] == "****2222"
    assert snapshot["auth.access_token"]["secret"] is True
    assert snapshot["auth.access_token"]["producer_operation"] == "POST /auth/login"
    assert snapshot["book.id"]["value"] == 7
    assert snapshot["book.id"]["secret"] is False
    assert snapshot["book.id"]["captured_at"]
    dumped = json.dumps(pool.snapshot())
    assert TOKEN_1 not in dumped and TOKEN_2 not in dumped
    assert TOKEN_2 in json.dumps(pool.snapshot(masked=False))

    # A token-like field put manually is forced to secret (defence in depth).
    pool.put("session", "refresh_token", "refresh-cccccccccccc3333")
    assert {r["key"]: r["value"] for r in pool.snapshot()}["session.refresh_token"] == "****3333"

    # Missing keys and malformed sources raise UnresolvedBinding.
    with pytest.raises(UnresolvedBinding):
        pool.resolve("pool:order.id")
    with pytest.raises(UnresolvedBinding):
        pool.get("order", "id")
    with pytest.raises(UnresolvedBinding):
        pool.resolve("book.id")
    with pytest.raises(UnresolvedBinding):
        pool.resolve(SequenceBinding(
            consumer_location="path", consumer_field="x", source="pool:nodot",
            producer_operation="POST /books",
        ))
    # Unknown operations and missing fields capture nothing.
    assert pool.capture_from_response("GET /nowhere", {"id": 1}) == []
    assert ResourcePool(graph).capture_from_response("POST /orders", {"status": "x"}) == []
