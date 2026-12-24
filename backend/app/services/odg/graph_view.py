"""Presentation annotations of the ODG for the Dependency Map (FR5.1, FR5.3). Pure functions.

Inference and scores are not touched. This module only labels what the call-sequence planner
(``sequences.py``, FR5.3) already decides:

- Edge ``role``: ``primary`` when the dependency is the producer chosen for a required input of
  its consumer by the Prompt 08 rule (``sequences.choose_producer``: resource's own id first,
  then confidence, then POST over GET, then key), or the token producer chosen for a protected
  operation (``sequences.auth_producer``). Every other dependency, including edges removed to
  break a cycle (FR17.2), is ``alternative``. FR5.1 still shows all of them on demand.
- Node ``layer``: longest path from a node with no incoming primary edge, on the DAG of primary
  edges. Auth producers without prerequisites are therefore layer 0. Nodes without any primary
  edge (in or out) are layer -1 ("independent"). Every primary edge goes from a lower layer to a
  higher layer.
- Node ``inputs``: ``Authorization`` first for protected operations, then the required inputs and
  every field that some dependency targets, ordered path, query, header, body, then name.
- Node ``outputs``: producer fields used by any dependency, sorted.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

import networkx as nx

from app.services.odg.graph import build_odg, is_protected, required_inputs
from app.services.odg.sequences import auth_producer, break_cycles, choose_producer

PRIMARY = "primary"
ALTERNATIVE = "alternative"
INDEPENDENT_LAYER = -1
AUTH_INPUT = "Authorization"
_LOCATION_ORDER: dict[str, int] = {"path": 0, "query": 1, "header": 2, "body": 3}


@dataclass
class NodeAnnotation:
    """Column index and field ports of one operation."""

    layer: int
    protected: bool
    inputs: list[dict[str, str]] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)


@dataclass
class GraphAnnotation:
    """Roles of the dependencies (by id) and annotations of the operations (by key)."""

    roles: dict[int, str]
    nodes: dict[str, NodeAnnotation]


def _input_key(port: tuple[str, str]) -> tuple[int, str]:
    location, name = port
    return _LOCATION_ORDER.get(location, len(_LOCATION_ORDER)), name


def primary_dependency_ids(dag: nx.DiGraph) -> set[int]:
    """Ids of the dependencies the call-sequence planner uses (FR5.3 producer selection)."""
    primary: set[int] = set()
    for node in dag.nodes:
        for location, name in dag.nodes[node].get("required_inputs") or ():
            chosen = choose_producer(dag, node, location, name)
            if chosen is not None and chosen[1].get("dependency_id") is not None:
                primary.add(int(chosen[1]["dependency_id"]))
        if dag.nodes[node].get("protected"):
            auth = auth_producer(dag, node)
            if auth is not None and auth[1].get("dependency_id") is not None:
                primary.add(int(auth[1]["dependency_id"]))
    return primary


def compute_layers(nodes: Iterable[str], primary_pairs: Iterable[tuple[str, str]]) -> dict[str, int]:
    """Longest-path layer on the primary DAG; nodes without any primary edge get -1.

    ``primary_pairs`` must be acyclic (they are a subset of the cycle-free ODG).
    """
    graph = nx.DiGraph()
    graph.add_nodes_from(nodes)
    graph.add_edges_from(primary_pairs)
    layers: dict[str, int] = {}
    for node in nx.lexicographical_topological_sort(graph):
        if graph.degree(node) == 0:
            layers[node] = INDEPENDENT_LAYER
            continue
        layers[node] = max((layers[p] + 1 for p in graph.predecessors(node)), default=0)
    return layers


def annotate_graph(operations: Sequence[Any], dependencies: Sequence[Any]) -> GraphAnnotation:
    """Edge roles and node layers/ports for the Dependency Map (FR5.1, FR5.3).

    ``operations`` are normalized operations (``key``, ``method``, ``path``, ``parameters``,
    ``request_body_schema``, ``security``); ``dependencies`` carry the fields read by
    ``build_odg`` plus ``dependency_id`` and optionally ``is_broken``.
    """
    usable = [d for d in dependencies if not getattr(d, "is_broken", False)]
    dag, _ = break_cycles(build_odg(operations, usable))
    primary = primary_dependency_ids(dag)
    roles = {
        int(d.dependency_id): PRIMARY if d.dependency_id in primary else ALTERNATIVE
        for d in dependencies
    }
    primary_pairs = {
        (d.producer, d.consumer) for d in dependencies if roles[int(d.dependency_id)] == PRIMARY
    }
    keys = [op.key for op in operations]
    layers = compute_layers(keys, primary_pairs)

    consumed: dict[str, set[tuple[str, str]]] = {k: set() for k in keys}
    produced: dict[str, set[str]] = {k: set() for k in keys}
    for d in dependencies:
        produced[d.producer].add(str(d.producer_field or ""))
        if str(getattr(d, "kind", "")) != "auth":
            consumed[d.consumer].add((str(d.consumer_location or ""), str(d.consumer_field or "")))
    nodes: dict[str, NodeAnnotation] = {}
    for op in operations:
        protected = is_protected(op)
        ports = sorted(consumed[op.key] | set(required_inputs(op)), key=_input_key)
        inputs = [{"field": AUTH_INPUT, "location": "header"}] if protected else []
        inputs += [{"field": name, "location": location} for location, name in ports]
        nodes[op.key] = NodeAnnotation(
            layer=layers[op.key], protected=protected, inputs=inputs,
            outputs=sorted(produced[op.key]),
        )
    return GraphAnnotation(roles=roles, nodes=nodes)
