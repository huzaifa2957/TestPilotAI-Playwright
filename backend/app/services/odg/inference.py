"""Producer -> consumer dependency inference (FR5.1, FR5.2, FR17.2). Pure functions, no DB.

Rule (FR5.1): dependencies are inferred from name, type and schema similarity; each one has
a match confidence score. Scoring for a (producer field P, consumer field C) pair:

1. Type gate: JSON types must be compatible, otherwise there is no edge.
2. Name score: exact (same token sequence) 1.0; resource-qualified (consumer ``bookId`` vs
   producer ``id`` of a ``/books`` operation) 0.9; otherwise token Jaccard x 0.6.
3. Schema bonus: +0.05 when format, enum or pattern match; capped at 1.0.
4. Producer method weight: POST x1.0, GET x0.9, others x0.8.
5. The edge is kept when the score (rounded to 4 decimals) is >= ``MIN_CONFIDENCE``.

Only field *names* ever appear in a reason, never values (CON-9 is not affected).
"""

import re
from collections.abc import Iterable, Sequence
from typing import Any

from pydantic import BaseModel

from app.core.config import get_settings
from app.models.enums import DependencyKind, ParamLocation
from app.services.parser.normalizer import NormalizedOperation

EXACT_SCORE = 1.0
RESOURCE_MATCH_SCORE = 0.9
JACCARD_WEIGHT = 0.6
SCHEMA_BONUS = 0.05
METHOD_WEIGHTS: dict[str, float] = {"POST": 1.0, "GET": 0.9}
OTHER_METHOD_WEIGHT = 0.8

#: Token-like response fields that make an operation an auth producer (snake-normalised).
TOKEN_FIELD_NAMES: frozenset[str] = frozenset({"access_token", "token", "jwt", "id_token"})
AUTH_CONSUMER_FIELD = "Authorization header"

#: Compatible JSON type pairs (type gate). Order-insensitive.
_COMPATIBLE_TYPES: frozenset[frozenset[str]] = frozenset(
    {
        frozenset({"integer"}),
        frozenset({"integer", "number"}),
        frozenset({"number"}),
        frozenset({"string"}),
        frozenset({"boolean"}),
    }
)
_SCALAR_TYPES = frozenset({"integer", "number", "string", "boolean"})
_CONSUMER_LOCATIONS: tuple[str, ...] = (
    ParamLocation.PATH.value, ParamLocation.QUERY.value, ParamLocation.BODY.value,
)
_CAMEL_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


class SchemaFacts(BaseModel):
    """The schema facts used for matching: type, format, enum and pattern."""

    type: str | None = None
    format: str | None = None
    enum: list[Any] | None = None
    pattern: str | None = None


class ProducerField(SchemaFacts):
    """A property of a 2xx response schema of operation ``op_key``."""

    op_key: str
    method: str
    path: str
    field: str  # full path within the response, e.g. "id", "data.id", "[].id"
    name: str  # leaf name used for matching


class ConsumerField(SchemaFacts):
    """A path/query parameter or top-level request-body property of ``op_key``."""

    op_key: str
    name: str
    location: str
    required: bool = False


class ScoredMatch(BaseModel):
    """Result of :func:`score_pair`: the confidence and a human-readable reason (FR5.2)."""

    confidence: float
    reason: str


class InferredDependency(BaseModel):
    """One producer -> consumer edge of the ODG (FR5.1, FR5.2)."""

    producer: str
    producer_field: str
    consumer: str
    consumer_field: str
    consumer_location: str
    kind: DependencyKind
    confidence: float
    reason: str


class UnresolvedParameter(BaseModel):
    """A required path parameter with no incoming data edge (FR17.2 event table)."""

    operation: str
    parameter: str
    location: str


class InferenceResult(BaseModel):
    """All inferred dependencies (deterministic order) and the unresolved parameters."""

    dependencies: list[InferredDependency]
    unresolved_parameters: list[UnresolvedParameter]


# --- Names --------------------------------------------------------------------------------


def singularize(word: str) -> str:
    """Singularise a simple English plural (books -> book, categories -> category)."""
    if len(word) > 3 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith(("ses", "xes", "zes", "ches", "shes")):
        return word[:-2]
    if len(word) > 1 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def _raw_tokens(name: str) -> list[str]:
    """camelCase / snake_case / kebab-case split into lowercase tokens (no singularising)."""
    return [
        t.lower() for part in re.split(r"[^A-Za-z0-9]+", name) for t in _CAMEL_RE.findall(part)
    ]


def tokenize(name: str) -> tuple[str, ...]:
    """Split camelCase / snake_case / kebab-case into lowercase singular tokens."""
    return tuple(singularize(t) for t in _raw_tokens(name))


def path_resource(path: str) -> tuple[str, ...]:
    """Tokens of the last non-parameter path segment, singularised (/books/{id} -> book)."""
    for segment in reversed([s for s in path.split("/") if s]):
        if not (segment.startswith("{") and segment.endswith("}")):
            return tokenize(segment)
    return ()


def snake_name(name: str) -> str:
    """snake_case form of a name (accessToken -> access_token)."""
    return "_".join(_raw_tokens(name))


_snake = snake_name


# --- Field extraction ---------------------------------------------------------------------


def _facts(schema: Any) -> dict[str, Any]:
    """Type/format/enum/pattern of a schema; OAS 3.1 type lists use the first non-null."""
    if not isinstance(schema, dict):
        return {}
    raw_type = schema.get("type")
    if isinstance(raw_type, list):
        raw_type = next((t for t in raw_type if t != "null"), None)
    enum = schema.get("enum")
    return {
        "type": raw_type if isinstance(raw_type, str) else None,
        "format": schema.get("format") if isinstance(schema.get("format"), str) else None,
        "enum": list(enum) if isinstance(enum, list) else None,
        "pattern": schema.get("pattern") if isinstance(schema.get("pattern"), str) else None,
    }


def _properties(schema: Any) -> dict[str, Any]:
    if isinstance(schema, dict) and isinstance(schema.get("properties"), dict):
        return schema["properties"]
    return {}


def _is_array_of_objects(schema: Any) -> bool:
    return isinstance(schema, dict) and schema.get("type") == "array" and bool(
        _properties(schema.get("items"))
    )


def _success_schemas(op: NormalizedOperation) -> list[dict[str, Any]]:
    """Response schemas of the 2xx responses, in status-code order."""
    return [
        r.schema_
        for code, r in sorted(op.responses.items())
        if code.startswith("2") and isinstance(r.schema_, dict)
    ]


def producer_fields(op: NormalizedOperation) -> list[ProducerField]:
    """Properties of 2xx response schemas: top level plus one level into arrays/objects."""
    fields: list[ProducerField] = []
    seen: set[str] = set()

    def add(field: str, name: str, schema: Any) -> None:
        if field not in seen:
            seen.add(field)
            fields.append(ProducerField(
                op_key=op.key, method=op.method, path=op.path, field=field, name=name,
                **_facts(schema),
            ))

    for schema in _success_schemas(op):
        if _is_array_of_objects(schema):
            for name, sub in _properties(schema["items"]).items():
                add(f"[].{name}", name, sub)
            continue
        for name, sub in _properties(schema).items():
            add(name, name, sub)
            if _is_array_of_objects(sub):
                for inner, inner_schema in _properties(sub["items"]).items():
                    add(f"{name}[].{inner}", inner, inner_schema)
            else:
                for inner, inner_schema in _properties(sub).items():
                    add(f"{name}.{inner}", inner, inner_schema)
    return fields


def consumer_fields(op: NormalizedOperation) -> list[ConsumerField]:
    """Path and query parameters plus top-level request-body properties."""
    fields = [
        ConsumerField(
            op_key=op.key, name=p.name, location=p.location, required=p.required,
            **_facts(p.schema_),
        )
        for p in op.parameters
        if p.location in (ParamLocation.PATH.value, ParamLocation.QUERY.value)
    ]
    body = op.request_body_schema
    required = set(body.get("required") or []) if isinstance(body, dict) else set()
    fields.extend(
        ConsumerField(
            op_key=op.key, name=name, location=ParamLocation.BODY.value,
            required=name in required, **_facts(schema),
        )
        for name, schema in _properties(body).items()
    )
    return fields


# --- Scoring ------------------------------------------------------------------------------


def _types_compatible(a: str | None, b: str | None) -> bool:
    if a not in _SCALAR_TYPES or b not in _SCALAR_TYPES:
        return False
    return frozenset({a, b}) in _COMPATIBLE_TYPES


def _schema_bonus(p: SchemaFacts, c: SchemaFacts) -> str | None:
    """Which schema fact matched (format, enum or pattern), or None."""
    if p.format and p.format == c.format:
        return f"format {p.format}"
    if p.enum and c.enum and {repr(v) for v in p.enum} == {repr(v) for v in c.enum}:
        return "enum"
    if p.pattern and p.pattern == c.pattern:
        return "pattern"
    return None


def method_weight(method: str) -> float:
    """Producer method weighting: POST x1.0, GET x0.9, others x0.8."""
    return METHOD_WEIGHTS.get(method.upper(), OTHER_METHOD_WEIGHT)


def score_pair(
    p: ProducerField, c: ConsumerField, min_confidence: float | None = None
) -> ScoredMatch | None:
    """Score a (producer field, consumer field) pair; None when there is no edge (FR5.1)."""
    threshold = get_settings().MIN_CONFIDENCE if min_confidence is None else min_confidence
    if p.op_key == c.op_key or not _types_compatible(p.type, c.type):
        return None
    p_tokens, c_tokens = tokenize(p.name), tokenize(c.name)
    if not p_tokens or not c_tokens:
        return None
    target = f"{p.method} {p.path}.{p.field}"
    if p_tokens == c_tokens:
        name_score, name_part = EXACT_SCORE, f"name: {c.name} = {target} (exact {EXACT_SCORE:.2f})"
    elif c_tokens == path_resource(p.path) + p_tokens:
        name_score = RESOURCE_MATCH_SCORE
        name_part = f"name: {c.name} ~ {target} (resource match {RESOURCE_MATCH_SCORE:.2f})"
    else:
        a, b = set(p_tokens), set(c_tokens)
        jaccard = len(a & b) / len(a | b)
        name_score = jaccard * JACCARD_WEIGHT
        name_part = (
            f"name: {c.name} ~ {target} (token overlap {jaccard:.2f} x {JACCARD_WEIGHT} "
            f"= {name_score:.2f})"
        )
    parts = [name_part, f"type {p.type}={c.type}" if p.type == c.type else f"type {p.type}~{c.type}"]
    bonus = _schema_bonus(p, c)
    if bonus:
        parts.append(f"schema bonus +{SCHEMA_BONUS:.2f} ({bonus})")
    weight = method_weight(p.method)
    parts.append(f"method {p.method} x{weight:.1f}")
    confidence = round(min(1.0, name_score + (SCHEMA_BONUS if bonus else 0.0)) * weight, 4)
    if confidence < threshold:
        return None
    parts.append(f"confidence {confidence:.2f}")
    return ScoredMatch(confidence=confidence, reason="; ".join(parts))


# --- Inference ----------------------------------------------------------------------------


def _token_field(op: NormalizedOperation) -> str | None:
    """The first token-like 2xx response field (auth producer), or None."""
    for field in producer_fields(op):
        if "." not in field.field and _snake(field.name) in TOKEN_FIELD_NAMES:
            return field.field
    return None


def _auth_edges(operations: Sequence[NormalizedOperation]) -> list[InferredDependency]:
    edges: list[InferredDependency] = []
    producers = [(op, f) for op in operations if (f := _token_field(op)) is not None]
    for producer, token_field in producers:
        for consumer in operations:
            if consumer.key == producer.key or not any(consumer.security):
                continue
            schemes = sorted({name for req in consumer.security for name in req})
            edges.append(InferredDependency(
                producer=producer.key, producer_field=token_field, consumer=consumer.key,
                consumer_field=AUTH_CONSUMER_FIELD, consumer_location=ParamLocation.HEADER.value,
                kind=DependencyKind.AUTH, confidence=1.0,
                reason=(
                    f"auth: {producer.key} returns token field {token_field}; consumer requires "
                    f"security {', '.join(schemes)}"
                ),
            ))
    return edges


def _data_edges(
    operations: Sequence[NormalizedOperation], min_confidence: float
) -> list[InferredDependency]:
    edges: list[InferredDependency] = []
    produced = [(op, producer_fields(op)) for op in operations]
    for consumer in operations:
        for c in consumer_fields(consumer):
            for producer, p_fields in produced:
                if producer.key == consumer.key:
                    continue
                best: tuple[ProducerField, ScoredMatch] | None = None
                for p in p_fields:
                    match = score_pair(p, c, min_confidence)
                    if match and (best is None or match.confidence > best[1].confidence):
                        best = (p, match)
                if best is not None:
                    edges.append(InferredDependency(
                        producer=producer.key, producer_field=best[0].field,
                        consumer=consumer.key, consumer_field=c.name,
                        consumer_location=c.location, kind=DependencyKind.DATA,
                        confidence=best[1].confidence, reason=best[1].reason,
                    ))
    return edges


def find_unresolved(
    operations: Iterable[NormalizedOperation], dependencies: Iterable[Any]
) -> list[UnresolvedParameter]:
    """Required path parameters with no incoming data edge (FR17.2: flagged to the user).

    ``dependencies`` items need ``consumer``, ``consumer_field``, ``consumer_location`` and
    ``kind`` attributes (inference output or an adapter over DB rows).
    """
    bound = {
        (d.consumer, d.consumer_field, str(d.consumer_location))
        for d in dependencies
        if str(d.kind) == DependencyKind.DATA.value
    }
    return [
        UnresolvedParameter(operation=op.key, parameter=p.name, location=p.location)
        for op in operations
        for p in op.parameters
        if p.location == ParamLocation.PATH.value and p.required
        and (op.key, p.name, p.location) not in bound
    ]


def infer_dependencies(
    operations: Sequence[NormalizedOperation], min_confidence: float | None = None
) -> InferenceResult:
    """Infer all data and auth dependencies of a spec, in a deterministic order (FR5.1)."""
    threshold = get_settings().MIN_CONFIDENCE if min_confidence is None else min_confidence
    order = {op.key: i for i, op in enumerate(operations)}
    deps = _auth_edges(operations) + _data_edges(operations, threshold)
    deps.sort(key=lambda d: (
        order[d.consumer],
        0 if d.kind is DependencyKind.AUTH else 1,
        _CONSUMER_LOCATIONS.index(d.consumer_location)
        if d.consumer_location in _CONSUMER_LOCATIONS else -1,
        d.consumer_field,
        -d.confidence,
        order[d.producer],
    ))
    return InferenceResult(dependencies=deps, unresolved_parameters=find_unresolved(operations, deps))
