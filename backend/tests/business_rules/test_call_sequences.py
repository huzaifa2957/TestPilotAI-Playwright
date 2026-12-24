"""ATC-21 [FR5.3]: every call sequence of the demo spec respects its prerequisites.

Rules: each step's producers appear earlier; authentication precedes protected operations;
the target is last; ordering is deterministic. Producer selection prefers the resource's own
``id`` (DECISIONS.md, Prompt 08), so ``GET /books/{bookId}`` does not go through
``POST /orders``.
"""

from functools import cache

import networkx as nx
import pytest
from sqlalchemy import select

from app.models.specification import Dependency
from app.services.odg.graph import build_odg
from app.services.odg.inference import infer_dependencies
from app.services.odg.sequences import CallSequence, all_sequences, break_cycles
from app.services.parser.pipeline import parse_specification
from tests.conftest import DEMO_API_DIR

DEMO_SPEC = DEMO_API_DIR / "openapi.yaml"
LOGIN = "POST /auth/login"

EXPECTED_STEPS: dict[str, list[str]] = {
    "op:GET /orders/{orderId}": [LOGIN, "POST /books", "POST /orders", "GET /orders/{orderId}"],
    # Resource's own id first: POST /books.id, not the 1.0 exact echo POST /orders.bookId.
    "op:GET /books/{bookId}": [LOGIN, "POST /books", "GET /books/{bookId}"],
    "crud:book": [LOGIN, "POST /books", "GET /books/{bookId}"],
    "crud:order": [
        LOGIN, "POST /books", "POST /orders", "GET /orders/{orderId}", "DELETE /orders/{orderId}",
    ],
}


@cache
def _demo_dag() -> nx.DiGraph:
    result = parse_specification(DEMO_SPEC.name, DEMO_SPEC.read_bytes())
    assert result.normalized is not None
    ops = result.normalized.operations
    dag, _ = break_cycles(build_odg(ops, infer_dependencies(ops).dependencies))
    return dag


def _demo_sequences() -> dict[str, CallSequence]:
    return {s.id: s for s in all_sequences(_demo_dag())}


SEQUENCE_IDS = sorted(_demo_sequences())


def _assert_valid(dag: nx.DiGraph, seq: CallSequence) -> None:
    ops = [s.operation for s in seq.steps]
    assert len(ops) == len(set(ops)), "an operation appears twice"
    assert ops[-1] == seq.target, "the target must be last"
    position = {op: i for i, op in enumerate(ops)}
    for i, step in enumerate(seq.steps):
        for binding in step.bindings:
            assert position[binding.producer_operation] < i, (
                f"{binding.producer_operation} must precede {step.operation}"
            )
            assert binding.source.startswith("pool:")
        # Every required input that has a producer in the DAG is bound.
        bound = {(b.consumer_location, b.consumer_field) for b in step.bindings}
        for location, field in dag.nodes[step.operation]["required_inputs"]:
            has_producer = any(
                b["kind"] == "data" and (b["consumer_location"], b["consumer_field"])
                == (location, field)
                for pred in dag.predecessors(step.operation)
                for b in dag.edges[pred, step.operation]["bindings"]
            )
            assert not has_producer or (location, field) in bound
    if any(dag.nodes[op]["protected"] for op in ops):
        assert ops[0] == LOGIN, "authentication must be the first step"
        for step in seq.steps:
            if dag.nodes[step.operation]["protected"]:
                assert "pool:auth.access_token" in {b.source for b in step.bindings}
    # Order respects every DAG edge among the steps.
    for u, v in dag.subgraph(ops).edges:
        assert position[u] < position[v]


@pytest.mark.fr("FR5.3")
@pytest.mark.parametrize("case", [*SEQUENCE_IDS, "api_endpoint"])
def test_ATC_21_sequences_respect_prerequisites(case: str, request: pytest.FixtureRequest) -> None:
    dag = _demo_dag()
    sequences = _demo_sequences()
    if case != "api_endpoint":
        seq = sequences[case]
        _assert_valid(dag, seq)
        assert all_sequences(dag) == list(sequences.values()), "must be deterministic"
        if case in EXPECTED_STEPS:
            assert [s.operation for s in seq.steps] == EXPECTED_STEPS[case]
        if case == "crud:book":
            assert "POST /orders" not in [s.operation for s in seq.steps]
        return

    # Expected sequences all exist; unprotected/unparametrised GET /books has no sequence.
    assert set(EXPECTED_STEPS) <= set(sequences)
    assert "op:GET /books" not in sequences
    assert "op:POST /auth/login" not in sequences

    # API: GET /sequences after the demo upload (FR5.3, FR17.2).
    client = request.getfixturevalue("client")
    db = request.getfixturevalue("db")
    headers = request.getfixturevalue("auth_headers")()
    pid = request.getfixturevalue("new_project")(headers)
    url = f"/api/projects/{pid}/sequences"
    assert client.get(url, headers=headers).status_code == 409
    upload = request.getfixturevalue("upload_spec")
    assert upload(headers, pid, "openapi.yaml", content=DEMO_SPEC.read_bytes()).status_code == 201

    response = client.get(url, headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["sequences"] == [s.model_dump() for s in sequences.values()]
    broken = {(e["source"], e["target"]) for e in body["broken_edges"]}
    assert ("GET /orders/{orderId}", "POST /orders") in broken
    stored = {
        d.id for d in db.scalars(select(Dependency).where(Dependency.is_broken.is_(True)))
    }
    assert stored and stored == {i for e in body["broken_edges"] for i in e["dependency_ids"]}
    assert client.get(response.request.url.path, headers=headers).json() == body

    other = request.getfixturevalue("auth_headers")("bob@example.com")
    assert client.get(url, headers=other).status_code == 404
