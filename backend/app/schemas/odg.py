"""Response schemas of the ODG and call-sequence endpoints (FR5.1-FR5.3, FR17.2)."""

from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import DependencyKind, ParamLocation


class PortOut(BaseModel):
    """An input field of an operation (a consumer port on the Dependency Map)."""

    field: str
    location: str


class GraphNodeOut(BaseModel):
    """One operation of the ODG with its column and field ports (FR5.1, FR5.3)."""

    id: str = Field(description="Operation key, e.g. 'POST /books'")
    method: str
    path: str
    protected: bool = False
    layer: int = Field(
        default=-1,
        description="Column: longest path on the primary-edge DAG; -1 = no primary edge",
    )
    inputs: list[PortOut] = []
    outputs: list[str] = []


class GraphEdgeOut(BaseModel):
    """One producer -> consumer dependency (select it to see the binding, FR5.2)."""

    id: int
    source: str
    target: str
    kind: DependencyKind
    confidence: float
    role: Literal["primary", "alternative"] = Field(
        default="alternative",
        description="primary = used by the call-sequence planner (FR5.3)",
    )
    producer_field: str | None = None
    consumer_field: str | None = None
    consumer_location: str | None = None
    reason: str | None = None


class UnresolvedParameterOut(BaseModel):
    """A required path parameter with no inferred producer (FR17.2: flagged to the user)."""

    operation: str
    parameter: str
    location: str


class DependencyGraphOut(BaseModel):
    """The ODG of the project's active specification (FR5.1)."""

    specification_id: int
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
    unresolved_parameters: list[UnresolvedParameterOut]


class DependencyDetailOut(BaseModel):
    """Producer field, consumer field, match confidence and reason of a dependency (FR5.2)."""

    id: int
    producer_operation: str
    producer_field: str | None
    consumer_operation: str
    consumer_field: str | None
    consumer_location: ParamLocation | None
    kind: DependencyKind
    confidence: float
    reason: str | None


class SequenceBindingOut(BaseModel):
    """Source of a step input: a resource-pool key filled at runtime (FR5.4)."""

    consumer_location: str
    consumer_field: str
    source: str = Field(description="Resource-pool key, e.g. 'pool:book.id'")
    producer_operation: str


class SequenceStepOut(BaseModel):
    """One operation of a call sequence."""

    operation: str
    bindings: list[SequenceBindingOut]


class CallSequenceOut(BaseModel):
    """A valid call sequence: prerequisites first, auth first, target last (FR5.3)."""

    id: str
    kind: Literal["operation", "crud"]
    name: str
    target: str
    steps: list[SequenceStepOut]


class BrokenEdgeOut(BaseModel):
    """An operation-pair edge removed to break a dependency cycle (FR17.2)."""

    source: str
    target: str
    confidence: float
    dependency_ids: list[int]


class SequencesOut(BaseModel):
    """Call sequences of the active spec and the edges removed to make the ODG acyclic."""

    sequences: list[CallSequenceOut]
    broken_edges: list[BrokenEdgeOut]
