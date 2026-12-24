"""Topological call sequences and cycle breaking on the ODG (FR5.3, FR17.2). Pure functions.

Rules:
- FR17.2: dependency cycles are broken at the edge with the lowest confidence. Ties go to the
  lexicographically smallest ``(source, target)`` pair.
- FR5.3: every operation is preceded by its prerequisites; authentication operations always
  precede protected operations. Order is deterministic: auth producers, then POST, GET,
  PUT/PATCH, DELETE, then the operation key.
- Producer selection for a required input (DECISIONS.md, Prompt 08): first prefer the
  producer of the resource's own ``id`` (``POST /books.id`` for ``bookId``). Only when there
  is none, take the highest-confidence producer. Ties: confidence, then method priority,
  then producer key. A response field such as ``Order.bookId`` *references* a book; it is
  not where books are created, so it must not be the prerequisite of ``GET /books/{bookId}``.
"""

from collections.abc import Iterable
from typing import Any, Literal

import networkx as nx
from pydantic import BaseModel

from app.services.odg.inference import path_resource, tokenize

AUTH_RESOURCE = "auth"
POOL_PREFIX = "pool:"
_METHOD_PRIORITY: dict[str, int] = {
    "POST": 1, "GET": 2, "PUT": 3, "PATCH": 3, "DELETE": 4,
}
_OTHER_PRIORITY = 5


class SequenceBinding(BaseModel):
    """Where a step's input value comes from: a resource-pool key (FR5.4)."""

    consumer_location: str
    consumer_field: str
    source: str  # "pool:<resource>.<field>"
    producer_operation: str


class SequenceStep(BaseModel):
    """One operation of a call sequence with the bindings of its inputs."""

    operation: str
    bindings: list[SequenceBinding] = []


class CallSequence(BaseModel):
    """An ordered, valid call sequence (FR5.3)."""

    id: str
    kind: Literal["operation", "crud"]
    name: str
    target: str
    steps: list[SequenceStep]


class BrokenEdge(BaseModel):
    """An ODG edge removed to break a dependency cycle (FR17.2)."""

    source: str
    target: str
    confidence: float
    dependency_ids: list[int] = []


# --- Helpers ------------------------------------------------------------------------------


def _bindings(graph: nx.DiGraph, source: str, target: str) -> list[dict[str, Any]]:
    data = graph.edges[source, target]
    return list(data.get("bindings") or [data])


def is_auth_producer(graph: nx.DiGraph, node: str) -> bool:
    """True when ``node`` has an outgoing auth binding (it issues a token)."""
    return any(
        b.get("kind") == "auth"
        for succ in graph.successors(node)
        for b in _bindings(graph, node, succ)
    )


def method_priority(graph: nx.DiGraph, node: str) -> int:
    """Sort priority: auth producer 0, POST 1, GET 2, PUT/PATCH 3, DELETE 4, other 5."""
    if is_auth_producer(graph, node):
        return 0
    method = str(graph.nodes[node].get("method") or node.split(" ", 1)[0]).upper()
    return _METHOD_PRIORITY.get(method, _OTHER_PRIORITY)


def _leaf_path(producer_field: str) -> str:
    """Producer field without a leading ``[].`` (first array item): ``[].id`` -> ``id``."""
    return producer_field.removeprefix("[].")


def resource_name(path: str) -> str:
    """Pool resource of a path: last non-parameter segment, singular (``/books/{id}`` -> book)."""
    return "_".join(path_resource(path)) or "root"


def pool_key(graph: nx.DiGraph, producer: str, binding: dict[str, Any]) -> str:
    """Resource-pool key of a binding: ``auth.<token field>`` or ``<resource>.<field>``."""
    field = _leaf_path(str(binding.get("producer_field") or ""))
    if binding.get("kind") == "auth":
        return f"{AUTH_RESOURCE}.{field}"
    return f"{resource_name(str(graph.nodes[producer].get('path') or ''))}.{field}"


def _is_own_id(graph: nx.DiGraph, producer: str, binding: dict[str, Any]) -> bool:
    """True when the binding feeds the producer resource's own ``id`` (e.g. book.id -> bookId)."""
    field = _leaf_path(str(binding.get("producer_field") or ""))
    if field.rsplit(".", 1)[-1] != "id":
        return False
    resource = path_resource(str(graph.nodes[producer].get("path") or ""))
    return bool(resource) and tokenize(str(binding.get("consumer_field") or "")) == (
        *resource, "id",
    )


# --- Cycle breaking (FR17.2) --------------------------------------------------------------


def break_cycles(graph: nx.DiGraph) -> tuple[nx.DiGraph, list[BrokenEdge]]:
    """Remove the lowest-confidence edge of each cycle until the graph is a DAG (FR17.2).

    Ties go to the lexicographically smallest ``(source, target)``. The input graph is not
    modified. Returns the DAG and the removed edges, in removal order.
    """
    dag = graph.copy()
    broken: list[BrokenEdge] = []
    while True:
        try:
            cycle = nx.find_cycle(dag)
        except nx.NetworkXNoCycle:
            break
        source, target = min(
            ((u, v) for u, v, *_ in cycle),
            key=lambda e: (float(dag.edges[e]["confidence"]), e),
        )
        data = dag.edges[source, target]
        broken.append(BrokenEdge(
            source=source, target=target, confidence=float(data["confidence"]),
            dependency_ids=sorted(
                b["dependency_id"] for b in _bindings(dag, source, target)
                if b.get("dependency_id") is not None
            ),
        ))
        dag.remove_edge(source, target)
    return dag, broken


# --- Ordering and sequences (FR5.3) -------------------------------------------------------


def order_operations(dag: nx.DiGraph) -> list[str]:
    """Deterministic topological order: auth producers, POST, GET, PUT/PATCH, DELETE, key."""
    return list(nx.lexicographical_topological_sort(
        dag, key=lambda n: (method_priority(dag, n), n)
    ))


def choose_producer(
    dag: nx.DiGraph, node: str, location: str, field: str
) -> tuple[str, dict[str, Any]] | None:
    """Pick the producer of one required input (resource's own id first, then confidence)."""
    candidates = [
        (pred, b)
        for pred in dag.predecessors(node)
        for b in _bindings(dag, pred, node)
        if b.get("kind") == "data"
        and b.get("consumer_field") == field
        and b.get("consumer_location") == location
    ]
    if not candidates:
        return None
    own = [c for c in candidates if _is_own_id(dag, *c)]
    return min(own or candidates, key=lambda c: (
        -float(c[1]["confidence"]), method_priority(dag, c[0]), c[0],
    ))


def auth_producer(dag: nx.DiGraph, node: str) -> tuple[str, dict[str, Any]] | None:
    """Pick the token producer of a protected operation (highest confidence, then key)."""
    candidates = [
        (pred, b)
        for pred in dag.predecessors(node)
        for b in _bindings(dag, pred, node)
        if b.get("kind") == "auth"
    ]
    return min(candidates, key=lambda c: (-float(c[1]["confidence"]), c[0]), default=None)


def _binding(dag: nx.DiGraph, producer: str, b: dict[str, Any]) -> SequenceBinding:
    return SequenceBinding(
        consumer_location=str(b.get("consumer_location") or ""),
        consumer_field=str(b.get("consumer_field") or ""),
        source=POOL_PREFIX + pool_key(dag, producer, b),
        producer_operation=producer,
    )


def _plan(dag: nx.DiGraph, targets: Iterable[str]) -> list[SequenceStep]:
    """Minimal prerequisite closure of ``targets``, topologically ordered, with bindings."""
    steps: set[str] = set()
    bindings: dict[str, list[SequenceBinding]] = {}
    stack = list(targets)
    while stack:
        node = stack.pop()
        if node in steps:
            continue
        steps.add(node)
        node_bindings: list[SequenceBinding] = []
        for location, field in sorted(dag.nodes[node].get("required_inputs") or ()):
            chosen = choose_producer(dag, node, location, field)
            if chosen is not None:
                node_bindings.append(_binding(dag, *chosen))
                stack.append(chosen[0])
        bindings[node] = node_bindings
    if any(dag.nodes[n].get("protected") for n in steps):
        for node in sorted(steps):
            if dag.nodes[node].get("protected") and (auth := auth_producer(dag, node)):
                bindings[node].insert(0, _binding(dag, *auth))
                if auth[0] not in steps:
                    steps.add(auth[0])
                    bindings[auth[0]] = []
    return [
        SequenceStep(operation=n, bindings=bindings[n])
        for n in order_operations(dag.subgraph(steps))
    ]


def sequence_for(dag: nx.DiGraph, target: str) -> list[SequenceStep]:
    """Valid call sequence ending with ``target``: its minimal prerequisites first (FR5.3).

    The auth producer is included when the target or any step is protected.
    """
    steps = _plan(dag, [target])
    if steps[-1].operation != target:  # pragma: no cover - guaranteed by construction
        raise ValueError(f"{target} is not last in its own sequence")
    return steps


def _crud_operations(dag: nx.DiGraph, nodes: list[str]) -> list[str]:
    def by_method(*methods: str) -> list[str]:
        return [n for n in nodes if str(dag.nodes[n].get("method")).upper() in methods]

    def has_param(n: str) -> bool:
        return "{" in str(dag.nodes[n].get("path"))

    gets = by_method("GET")
    read = sorted(gets, key=lambda n: (not has_param(n), n))[:1]
    update = (by_method("PUT") or by_method("PATCH"))[:1]
    return by_method("POST")[:1] + read + update + by_method("DELETE")[:1]


def all_sequences(dag: nx.DiGraph) -> list[CallSequence]:
    """One sequence per operation with prerequisites, plus one CRUD workflow per resource."""
    order = order_operations(dag)
    sequences: list[CallSequence] = []
    for node in order:
        steps = sequence_for(dag, node)
        if len(steps) > 1:
            sequences.append(CallSequence(
                id=f"op:{node}", kind="operation", name=node, target=node, steps=steps,
            ))
    resources: dict[str, list[str]] = {}
    for node in order:
        if not is_auth_producer(dag, node):
            resources.setdefault(resource_name(str(dag.nodes[node].get("path") or "")), []).append(
                node
            )
    for resource in sorted(resources):
        crud = _crud_operations(dag, resources[resource])
        if len(crud) < 2:
            continue
        steps = _plan(dag, crud)
        sequences.append(CallSequence(
            id=f"crud:{resource}", kind="crud", name=f"CRUD workflow: {resource}",
            target=steps[-1].operation, steps=steps,
        ))
    return sequences
