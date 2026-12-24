"""ATC-22 [FR17.2]: dependency cycles are broken at the edge with the lowest confidence."""

from dataclasses import dataclass

import networkx as nx
import pytest

from app.services.odg.graph import build_odg
from app.services.odg.sequences import break_cycles


@dataclass(frozen=True)
class Op:
    key: str
    method: str = "GET"
    path: str = "/x"


@dataclass(frozen=True)
class Dep:
    producer: str
    consumer: str
    confidence: float
    kind: str = "data"
    producer_field: str = "id"
    consumer_field: str = "id"
    consumer_location: str = "path"
    reason: str = "test"


def _graph(edges: list[tuple[str, str, float]]) -> nx.DiGraph:
    nodes = sorted({n for s, t, _ in edges for n in (s, t)})
    return build_odg([Op(n) for n in nodes], [Dep(s, t, c) for s, t, c in edges])


@pytest.mark.fr("FR17.2")
@pytest.mark.parametrize(
    ("edges", "expected_removed"),
    [
        pytest.param([("A", "B", 0.9), ("B", "A", 0.6)], {("B", "A")}, id="two_node_cycle"),
        pytest.param(
            [("A", "B", 0.8), ("B", "C", 0.7), ("C", "A", 0.55)], {("C", "A")},
            id="three_node_cycle",
        ),
        pytest.param(
            [("A", "B", 0.9), ("B", "A", 0.6), ("C", "D", 0.5), ("D", "C", 0.95),
             ("B", "C", 0.7)],
            {("B", "A"), ("C", "D")}, id="two_disjoint_cycles",
        ),
        pytest.param([("B", "A", 0.7), ("A", "B", 0.7)], {("A", "B")}, id="tie_lexicographic"),
        pytest.param([("A", "B", 0.6), ("B", "C", 0.5), ("A", "C", 0.9)], set(), id="acyclic"),
        pytest.param([], set(), id="empty_graph"),
    ],
)
def test_ATC_22_cycle_broken_at_lowest_confidence(
    edges: list[tuple[str, str, float]], expected_removed: set[tuple[str, str]]
) -> None:
    graph = _graph(edges)
    before = set(graph.edges)
    dag, broken = break_cycles(graph)
    assert {(b.source, b.target) for b in broken} == expected_removed
    assert len(broken) == len(expected_removed)
    assert nx.is_directed_acyclic_graph(dag)
    assert set(dag.edges) == before - expected_removed
    assert set(graph.edges) == before, "the input graph must not be modified"
    confidences = {(s, t): c for s, t, c in edges}
    assert all(b.confidence == confidences[(b.source, b.target)] for b in broken)
