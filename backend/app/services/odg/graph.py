"""Operation Dependency Graph built with NetworkX (FR5.1, FR17.2).

A ``DiGraph`` holds one edge per (producer, consumer) operation pair. When several bindings
link the same pair (e.g. ``GET /books/{bookId}`` feeds ``title``, ``author``, ... of
``POST /books``), the edge carries the attributes of the highest-confidence binding and the
full list in ``bindings``. Nodes also carry ``protected`` (the operation has a security
requirement) and ``required_inputs`` (required path/query parameters and body properties),
used by the call-sequence planner (``sequences.py``, FR5.3).
"""

from collections.abc import Iterable
from typing import Any, Protocol

import networkx as nx


class OperationLike(Protocol):
    """Anything with an operation ``key``, ``method`` and ``path``."""

    key: str
    method: str
    path: str


EDGE_FIELDS: tuple[str, ...] = (
    "dependency_id", "kind", "confidence", "producer_field", "consumer_field",
    "consumer_location", "reason",
)


def _binding(dep: Any) -> dict[str, Any]:
    kind = getattr(dep, "kind", None)
    location = getattr(dep, "consumer_location", None)
    return {
        "dependency_id": getattr(dep, "dependency_id", None),
        "kind": str(kind) if kind is not None else None,
        "confidence": float(dep.confidence),
        "producer_field": dep.producer_field,
        "consumer_field": dep.consumer_field,
        "consumer_location": str(location) if location is not None else None,
        "reason": dep.reason,
    }


def required_inputs(op: Any) -> frozenset[tuple[str, str]]:
    """Required ``(location, name)`` inputs: path/query parameters and body properties."""
    inputs = {
        (str(p.location), p.name)
        for p in getattr(op, "parameters", None) or []
        if getattr(p, "required", False) and str(p.location) in ("path", "query")
    }
    body = getattr(op, "request_body_schema", None)
    if isinstance(body, dict):
        inputs.update(("body", name) for name in body.get("required") or [] if isinstance(name, str))
    return frozenset(inputs)


def is_protected(op: Any) -> bool:
    """True when the operation has at least one non-empty security requirement."""
    return any(getattr(op, "security", None) or [])


def build_odg(operations: Iterable[OperationLike], dependencies: Iterable[Any]) -> nx.DiGraph:
    """Build the ODG: node = operation key (method/path attributes), edge = producer -> consumer.

    ``dependencies`` items need ``producer``, ``consumer``, ``kind``, ``confidence``,
    ``producer_field``, ``consumer_field``, ``consumer_location``, ``reason`` and optionally
    ``dependency_id`` attributes. Node attributes: ``method``, ``path``, ``protected`` and
    ``required_inputs``. Edge attributes are those of the strongest binding (the
    first one wins a tie) plus ``bindings``: every binding of the pair, in input order.
    """
    graph = nx.DiGraph()
    for op in operations:
        graph.add_node(
            op.key, method=op.method, path=op.path,
            protected=is_protected(op), required_inputs=required_inputs(op),
        )
    for dep in dependencies:
        binding = _binding(dep)
        if graph.has_edge(dep.producer, dep.consumer):
            data = graph.edges[dep.producer, dep.consumer]
            data["bindings"].append(binding)
            if binding["confidence"] > data["confidence"]:
                data.update(binding)
        else:
            graph.add_edge(dep.producer, dep.consumer, **binding, bindings=[binding])
    return graph
