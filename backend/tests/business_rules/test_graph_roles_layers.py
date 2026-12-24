"""ATC-42 [FR5.1, FR5.3]: Dependency Map edge roles, node layers and field ports (Prompt 23).

Decision table over three cases:
- ``demo``: the demo bookstore spec. Exactly one primary edge per required consumer field that
  has a producer (the Prompt 08 producer choice); login is column 0, then POST /books, then
  GET /books/{bookId} and POST /orders, then GET/DELETE /orders/{orderId}; GET /books has no
  primary edge, so it is independent (-1).
- ``cycle_isolated``: a hand-made graph with an A <-> B cycle and an isolated operation. The
  cycle edge removed by FR17.2 is an alternative; the isolated operation is -1.
- ``api_endpoint``: GET /dependency-graph exposes role, layer, inputs, outputs and the spec id.
Invariant in every case: each primary edge goes from a lower layer to a higher layer.
"""

from collections import Counter
from functools import cache
from types import SimpleNamespace as NS
from typing import Any

import pytest

from app.services.odg.graph import build_odg, required_inputs
from app.services.odg.graph_view import GraphAnnotation, annotate_graph
from app.services.odg.inference import infer_dependencies
from app.services.odg.sequences import break_cycles
from app.services.parser.pipeline import parse_specification
from tests.conftest import DEMO_API_DIR

DEMO_SPEC = DEMO_API_DIR / "openapi.yaml"
LOGIN = "POST /auth/login"

DEMO_LAYERS: dict[str, int] = {
    LOGIN: 0,
    "POST /books": 1,
    "GET /books/{bookId}": 2,
    "POST /orders": 2,
    "GET /orders/{orderId}": 3,
    "DELETE /orders/{orderId}": 3,
    "GET /books": -1,
}
PROTECTED = {"POST /books", "POST /orders", "GET /orders/{orderId}", "DELETE /orders/{orderId}"}


@cache
def _demo() -> tuple[list[Any], list[Any], GraphAnnotation]:
    result = parse_specification(DEMO_SPEC.name, DEMO_SPEC.read_bytes())
    assert result.normalized is not None
    ops = result.normalized.operations
    deps = [
        NS(dependency_id=i, **d.model_dump())
        for i, d in enumerate(infer_dependencies(ops).dependencies, start=1)
    ]
    return ops, deps, annotate_graph(ops, deps)


def _param(name: str, location: str = "path") -> NS:
    return NS(name=name, location=location, required=True)


def _dep(i: int, producer: str, consumer: str, pfield: str, cfield: str, conf: float) -> NS:
    return NS(
        dependency_id=i, producer=producer, consumer=consumer, kind="data", confidence=conf,
        producer_field=pfield, consumer_field=cfield, consumer_location="body", reason="test",
    )


def _cycle_case() -> tuple[list[Any], list[Any], GraphAnnotation]:
    body = {"type": "object"}
    ops = [
        NS(key="POST /a", method="POST", path="/a", parameters=[], security=[],
           request_body_schema={**body, "required": ["bId"]}),
        NS(key="POST /b", method="POST", path="/b", parameters=[], security=[],
           request_body_schema={**body, "required": ["aId"]}),
        NS(key="GET /health", method="GET", path="/health", parameters=[], security=[],
           request_body_schema=None),
    ]
    deps = [
        _dep(1, "POST /a", "POST /b", "id", "aId", 0.9),
        _dep(2, "POST /b", "POST /a", "id", "bId", 0.7),  # lowest confidence: broken (FR17.2)
    ]
    return ops, deps, annotate_graph(ops, deps)


def _assert_invariants(ops: list[Any], deps: list[Any], ann: GraphAnnotation) -> None:
    layers = {k: n.layer for k, n in ann.nodes.items()}
    assert set(ann.roles) == {d.dependency_id for d in deps}
    for d in deps:
        if ann.roles[d.dependency_id] == "primary":
            assert layers[d.producer] < layers[d.consumer], (d.producer, d.consumer)
    # At most one primary data edge per consumer field; exactly one when a producer survives
    # cycle breaking (FR17.2), i.e. when the call-sequence planner can bind the field.
    dag, _ = break_cycles(build_odg(ops, deps))
    primary = Counter(
        (d.consumer, d.consumer_location, d.consumer_field)
        for d in deps if ann.roles[d.dependency_id] == "primary" and str(d.kind) == "data"
    )
    assert all(n == 1 for n in primary.values())
    for op in ops:
        for location, name in required_inputs(op):
            has_producer = any(
                (b["consumer_location"], b["consumer_field"]) == (location, name)
                and b["kind"] == "data"
                for pred in dag.predecessors(op.key)
                for b in dag.edges[pred, op.key]["bindings"]
            )
            assert primary[(op.key, location, name)] == int(has_producer), (op.key, name)
        # Every consumed field is an input port, every produced field an output port.
        ports = {(p["location"], p["field"]) for p in ann.nodes[op.key].inputs}
        for d in deps:
            if d.consumer == op.key and str(d.kind) == "data":
                assert (d.consumer_location, d.consumer_field) in ports
            if d.producer == op.key:
                assert d.producer_field in ann.nodes[op.key].outputs


def _role(deps: list[Any], ann: GraphAnnotation, producer: str, consumer: str, cfield: str) -> str:
    (dep,) = [
        d for d in deps
        if (d.producer, d.consumer, d.consumer_field) == (producer, consumer, cfield)
    ]
    return ann.roles[dep.dependency_id]


@pytest.mark.fr("FR5.1", "FR5.3")
@pytest.mark.parametrize("case", ["demo", "cycle_isolated", "api_endpoint"])
def test_ATC_42_graph_roles_and_layers(case: str, request: pytest.FixtureRequest) -> None:
    if case == "demo":
        ops, deps, ann = _demo()
        _assert_invariants(ops, deps, ann)
        assert {k: n.layer for k, n in ann.nodes.items()} == DEMO_LAYERS
        assert _role(deps, ann, "POST /books", "GET /books/{bookId}", "bookId") == "primary"
        assert _role(deps, ann, "GET /books", "GET /books/{bookId}", "bookId") == "alternative"
        assert _role(deps, ann, "POST /orders", "GET /books/{bookId}", "bookId") == "alternative"
        auth = [d for d in deps if str(d.kind) == "auth"]
        assert auth and all(ann.roles[d.dependency_id] == "primary" for d in auth)
        for key, node in ann.nodes.items():
            has_auth = node.inputs[:1] == [{"field": "Authorization", "location": "header"}]
            assert node.protected is (key in PROTECTED) is has_auth
        assert "access_token" in ann.nodes[LOGIN].outputs
        assert {"location": "path", "field": "bookId"} in ann.nodes["GET /books/{bookId}"].inputs
        return

    if case == "cycle_isolated":
        ops, deps, ann = _cycle_case()
        _assert_invariants(ops, deps, ann)
        assert ann.roles == {1: "primary", 2: "alternative"}
        assert {k: n.layer for k, n in ann.nodes.items()} == {
            "POST /a": 0, "POST /b": 1, "GET /health": -1,
        }
        assert ann.nodes["GET /health"].inputs == [] and ann.nodes["GET /health"].outputs == []
        # A stored is_broken flag gives the same answer (the API path).
        stored = [NS(**{**vars(d), "is_broken": d.dependency_id == 2}) for d in deps]
        assert annotate_graph(ops, stored).roles == ann.roles
        return

    # api_endpoint: the graph API carries the same annotations (FR5.1).
    client = request.getfixturevalue("client")
    headers = request.getfixturevalue("auth_headers")()
    pid = request.getfixturevalue("new_project")(headers)
    upload = request.getfixturevalue("upload_spec")
    assert upload(headers, pid, "openapi.yaml", content=DEMO_SPEC.read_bytes()).status_code == 201
    response = client.get(f"/api/projects/{pid}/dependency-graph", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert isinstance(body["specification_id"], int)
    assert {n["id"]: n["layer"] for n in body["nodes"]} == DEMO_LAYERS
    nodes = {n["id"]: n for n in body["nodes"]}
    assert nodes["POST /orders"]["protected"] is True
    assert nodes["POST /orders"]["inputs"][0] == {"field": "Authorization", "location": "header"}
    assert "id" in nodes["POST /books"]["outputs"]
    assert {e["role"] for e in body["edges"]} == {"primary", "alternative"}
    by_pair = {
        (e["source"], e["target"], e["consumer_field"]): e for e in body["edges"]
    }
    assert by_pair[("POST /books", "GET /books/{bookId}", "bookId")]["role"] == "primary"
    assert by_pair[("GET /books", "GET /books/{bookId}", "bookId")]["role"] == "alternative"
    assert by_pair[("POST /books", "GET /books/{bookId}", "bookId")]["producer_field"] == "id"
    layers = {n["id"]: n["layer"] for n in body["nodes"]}
    for e in body["edges"]:
        if e["role"] == "primary":
            assert layers[e["source"]] < layers[e["target"]]
    # Same number of primary edges as the pure function (one per required input + auth).
    _, deps, ann = _demo()
    assert sum(e["role"] == "primary" for e in body["edges"]) == sum(
        r == "primary" for r in ann.roles.values()
    )
