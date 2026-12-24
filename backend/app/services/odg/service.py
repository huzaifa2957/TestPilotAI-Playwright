"""ODG service: infer and store dependencies, expose the graph (FR5.1, FR5.2, FR17.2).

FR17.2: :func:`analyse_specification` runs automatically after every *valid* upload (hooked
into ``parser.service.upload_specification``). An invalid upload never reaches it, so the
existing dependencies stay untouched. The same run breaks dependency cycles at the
lowest-confidence edge and marks those rows ``is_broken`` (FR17.2 part 2); call sequences
(FR5.3) are planned on the remaining DAG.
"""

import logging
from dataclasses import dataclass
from typing import Any

import networkx as nx
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.enums import DependencyKind, ParamLocation
from app.models.project import Project
from app.models.specification import Dependency, Operation, Specification
from app.services.odg.graph import build_odg
from app.services.odg.graph_view import annotate_graph
from app.services.odg.inference import UnresolvedParameter, find_unresolved, infer_dependencies
from app.services.odg.sequences import BrokenEdge, all_sequences, break_cycles
from app.services.parser.normalizer import NormalizedOperation, NormalizedSpec
from app.services.parser.service import NoValidSpecificationError, get_active_specification

logger = logging.getLogger(__name__)

#: Column length of ``dependencies.producer_field`` / ``consumer_field``.
_FIELD_MAX = 255


class DependencyNotFoundError(Exception):
    """The dependency does not exist in the project's active specification."""


class AnalysisSummary(BaseModel):
    """Result of one ODG analysis run."""

    specification_id: int
    nodes: int
    edges: int
    dependencies: int
    data_edges: int
    auth_edges: int
    broken_edges: int
    unresolved_parameters: list[UnresolvedParameter]


@dataclass(frozen=True)
class DependencyView:
    """A stored dependency with operation keys instead of ids (input for graph/unresolved)."""

    dependency_id: int
    producer: str
    consumer: str
    kind: str
    confidence: float
    producer_field: str | None
    consumer_field: str | None
    consumer_location: str | None
    reason: str | None
    is_broken: bool = False


def _normalized_operations(spec: Specification) -> list[NormalizedOperation]:
    return NormalizedSpec.model_validate(spec.normalized or {}).operations


def analyse_specification(db: Session, spec_id: int, *, commit: bool = True) -> AnalysisSummary:
    """Infer dependencies of a valid spec, replace its stored rows and build the ODG (FR17.2).

    With ``commit=False`` the caller owns the transaction (the upload flow commits the spec
    and its dependencies together).
    """
    spec = db.get(Specification, spec_id)
    if spec is None or not spec.is_valid or spec.normalized is None:
        raise NoValidSpecificationError(spec_id)
    operations = _normalized_operations(spec)
    op_ids = dict(
        db.execute(
            select(Operation.operation_key, Operation.id).where(
                Operation.specification_id == spec.id
            )
        ).all()
    )
    result = infer_dependencies(operations)
    db.execute(delete(Dependency).where(Dependency.specification_id == spec.id))
    graph = build_odg(operations, result.dependencies)
    _, broken = break_cycles(graph)
    broken_pairs = {(b.source, b.target) for b in broken}
    for dep in result.dependencies:
        db.add(
            Dependency(
                specification_id=spec.id,
                producer_operation_id=op_ids[dep.producer],
                consumer_operation_id=op_ids[dep.consumer],
                producer_field=dep.producer_field[:_FIELD_MAX],
                consumer_field=dep.consumer_field[:_FIELD_MAX],
                consumer_location=ParamLocation(dep.consumer_location),
                kind=dep.kind,
                confidence=dep.confidence,
                reason=dep.reason,
                is_broken=(dep.producer, dep.consumer) in broken_pairs,
            )
        )
    db.flush()
    summary = AnalysisSummary(
        specification_id=spec.id,
        nodes=graph.number_of_nodes(),
        edges=graph.number_of_edges(),
        dependencies=len(result.dependencies),
        data_edges=sum(d.kind is DependencyKind.DATA for d in result.dependencies),
        auth_edges=sum(d.kind is DependencyKind.AUTH for d in result.dependencies),
        broken_edges=len(broken),
        unresolved_parameters=result.unresolved_parameters,
    )
    logger.info(
        "ODG built for spec %s: %d nodes, %d edges, %d dependencies (%d unresolved parameters, "
        "%d cycle edges broken)",
        spec.id, summary.nodes, summary.edges, summary.dependencies,
        len(summary.unresolved_parameters), summary.broken_edges,
    )
    if commit:
        db.commit()
    return summary


def _active_spec(db: Session, project: Project) -> Specification:
    spec = get_active_specification(db, project)
    if spec is None:
        raise NoValidSpecificationError(project.id)
    return spec


def _views(db: Session, spec: Specification) -> tuple[list[Operation], list[DependencyView]]:
    operations = list(
        db.scalars(
            select(Operation).where(Operation.specification_id == spec.id).order_by(Operation.id)
        )
    )
    keys = {op.id: op.operation_key for op in operations}
    rows = db.scalars(
        select(Dependency).where(Dependency.specification_id == spec.id).order_by(Dependency.id)
    )
    views = [
        DependencyView(
            dependency_id=d.id,
            producer=keys[d.producer_operation_id],
            consumer=keys[d.consumer_operation_id],
            kind=str(d.kind),
            confidence=d.confidence,
            producer_field=d.producer_field,
            consumer_field=d.consumer_field,
            consumer_location=str(d.consumer_location) if d.consumer_location else None,
            reason=d.reason,
            is_broken=d.is_broken,
        )
        for d in rows
    ]
    return operations, views


def get_dependency_graph(db: Session, project: Project) -> dict[str, Any]:
    """Nodes, edges (one per dependency) and unresolved parameters of the active spec (FR5.1).

    Prompt 23: each edge carries its ``role`` (primary = used for call sequences, FR5.3) and
    its fields; each node its ``layer`` (column) and input/output ports (``graph_view``).

    Raises:
        NoValidSpecificationError: when the project has no active, valid specification.
    """
    spec = _active_spec(db, project)
    operations, views = _views(db, spec)
    normalized = _normalized_operations(spec)
    annotation = annotate_graph(normalized, views)
    nodes = []
    for op in operations:
        ann = annotation.nodes.get(op.operation_key)
        nodes.append({
            "id": op.operation_key, "method": op.method, "path": op.path,
            **({"protected": ann.protected, "layer": ann.layer, "inputs": ann.inputs,
                "outputs": ann.outputs} if ann else {}),
        })
    return {
        "specification_id": spec.id,
        "nodes": nodes,
        "edges": [
            {"id": v.dependency_id, "source": v.producer, "target": v.consumer,
             "kind": v.kind, "confidence": v.confidence,
             "role": annotation.roles[v.dependency_id],
             "producer_field": v.producer_field, "consumer_field": v.consumer_field,
             "consumer_location": v.consumer_location, "reason": v.reason}
            for v in views
        ],
        "unresolved_parameters": [
            u.model_dump() for u in find_unresolved(normalized, views)
        ],
    }


def get_dependency(db: Session, project: Project, dependency_id: int) -> dict[str, Any]:
    """Binding details of one dependency of the active spec (FR5.2).

    Raises:
        NoValidSpecificationError: when the project has no active, valid specification.
        DependencyNotFoundError: unknown id, or a dependency of another/inactive spec.
    """
    spec = _active_spec(db, project)
    dep = db.get(Dependency, dependency_id)
    if dep is None or dep.specification_id != spec.id:
        raise DependencyNotFoundError(dependency_id)
    return {
        "id": dep.id,
        "producer_operation": dep.producer.operation_key,
        "producer_field": dep.producer_field,
        "consumer_operation": dep.consumer.operation_key,
        "consumer_field": dep.consumer_field,
        "consumer_location": dep.consumer_location,
        "kind": dep.kind,
        "confidence": dep.confidence,
        "reason": dep.reason,
    }


def _dag_from_views(
    spec: Specification, views: list[DependencyView],
) -> tuple[nx.DiGraph, list[BrokenEdge]]:
    graph = build_odg(_normalized_operations(spec), [v for v in views if not v.is_broken])
    return break_cycles(graph)


def session_dag(db: Session, spec: Specification) -> nx.DiGraph:
    """Cycle-free ODG of ``spec`` (stored ``is_broken`` edges removed), used by the executor."""
    _, views = _views(db, spec)
    return _dag_from_views(spec, views)[0]


def get_sequences(db: Session, project: Project) -> dict[str, Any]:
    """Topologically ordered call sequences and the broken cycle edges (FR5.3, FR17.2).

    The DAG is the active spec's ODG without the stored ``is_broken`` edges. ``break_cycles``
    runs again as a safety net (a no-op when the stored flags are current).

    Raises:
        NoValidSpecificationError: when the project has no active, valid specification.
    """
    spec = _active_spec(db, project)
    _, views = _views(db, spec)
    dag, extra = _dag_from_views(spec, views)
    broken: dict[tuple[str, str], BrokenEdge] = {}
    for v in views:
        if not v.is_broken:
            continue
        edge = broken.setdefault((v.producer, v.consumer), BrokenEdge(
            source=v.producer, target=v.consumer, confidence=v.confidence,
        ))
        edge.confidence = max(edge.confidence, v.confidence)
        edge.dependency_ids.append(v.dependency_id)
    for e in extra:
        broken.setdefault((e.source, e.target), e)
    return {
        "sequences": [s.model_dump() for s in all_sequences(dag)],
        "broken_edges": [broken[k].model_dump() for k in sorted(broken)],
    }
