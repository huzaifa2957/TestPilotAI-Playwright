"""Normalise OpenAPI 3.x and Swagger 2.0 into one internal model (FR4.5, FR17.1)."""

from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import SpecFormat
from app.services.parser.refs import resolve

HTTP_METHODS: tuple[str, ...] = ("get", "put", "post", "delete", "options", "head", "patch", "trace")

#: Swagger 2 parameter keywords that are copied into a JSON Schema.
_SWAGGER_SCHEMA_KEYS: tuple[str, ...] = (
    "type", "format", "items", "enum", "default", "minimum", "maximum", "exclusiveMinimum",
    "exclusiveMaximum", "minLength", "maxLength", "pattern", "minItems", "maxItems",
    "uniqueItems", "multipleOf",
)


class NormalizedParameter(BaseModel):
    """A path/query/header/cookie parameter of an operation."""

    name: str
    location: str
    required: bool = False
    schema_: dict[str, Any] | None = Field(default=None, alias="schema")

    model_config = {"populate_by_name": True}


class NormalizedResponse(BaseModel):
    """One documented response of an operation."""

    description: str = ""
    schema_: dict[str, Any] | None = Field(default=None, alias="schema")

    model_config = {"populate_by_name": True}


class NormalizedOperation(BaseModel):
    """One HTTP operation, identical in shape for OpenAPI 3 and Swagger 2."""

    key: str
    method: str
    path: str
    operation_id: str | None = None
    summary: str | None = None
    tags: list[str] = []
    parameters: list[NormalizedParameter] = []
    request_body_schema: dict[str, Any] | None = None
    responses: dict[str, NormalizedResponse] = {}
    security: list[dict[str, list[str]]] = []


class NormalizedSpec(BaseModel):
    """The normalised specification."""

    format: SpecFormat
    paths_count: int
    operations_count: int
    security_schemes: dict[str, Any] = {}
    operations: list[NormalizedOperation] = []


def _pick_media_schema(content: Any, root: dict[str, Any]) -> dict[str, Any] | None:
    """OAS3 content map: prefer application/json, else the first media type with a schema."""
    if not isinstance(content, dict) or not content:
        return None
    ordered = sorted(content.items(), key=lambda kv: kv[0] != "application/json")
    for _, media in ordered:
        if isinstance(media, dict) and isinstance(media.get("schema"), dict):
            return resolve(media["schema"], root)
    return None


def _swagger_param_schema(param: dict[str, Any], root: dict[str, Any]) -> dict[str, Any]:
    schema = {k: param[k] for k in _SWAGGER_SCHEMA_KEYS if k in param}
    if param.get("type") == "file":
        schema = {"type": "string", "format": "binary"}
    return resolve(schema, root)


def _merged_parameters(
    path_item: dict[str, Any], op: dict[str, Any], root: dict[str, Any]
) -> list[dict[str, Any]]:
    """Path-level + operation-level parameters, refs resolved; the operation wins."""
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for raw in [*(path_item.get("parameters") or []), *(op.get("parameters") or [])]:
        param = resolve(raw, root)
        if isinstance(param, dict) and "name" in param and "in" in param:
            merged[(param["name"], param["in"])] = param
    return list(merged.values())


def _effective_security(op: dict[str, Any], doc: dict[str, Any]) -> list[dict[str, list[str]]]:
    """Operation-level ``security`` if present (even ``[]``), else the global one."""
    if "security" in op:
        return list(op.get("security") or [])
    return list(doc.get("security") or [])


def _normalize_openapi3(path: str, method: str, path_item: dict, op: dict, doc: dict):
    params: list[NormalizedParameter] = []
    for p in _merged_parameters(path_item, op, doc):
        schema = p.get("schema")
        if schema is None and isinstance(p.get("content"), dict):
            schema = _pick_media_schema(p["content"], doc)
        # A parameter-level example is kept in the schema so generators can prefer it (FR6.4).
        if isinstance(schema, dict) and "example" in p and "example" not in schema:
            schema = {**schema, "example": p["example"]}
        params.append(
            NormalizedParameter(
                name=p["name"], location=p["in"], required=bool(p.get("required")),
                schema=schema if isinstance(schema, dict) else None,
            )
        )
    body = resolve(op.get("requestBody"), doc)
    body_schema = _pick_media_schema(body.get("content"), doc) if isinstance(body, dict) else None
    responses: dict[str, NormalizedResponse] = {}
    for code, raw in (op.get("responses") or {}).items():
        resp = resolve(raw, doc)
        if not isinstance(resp, dict):
            continue
        responses[str(code)] = NormalizedResponse(
            description=resp.get("description", ""),
            schema=_pick_media_schema(resp.get("content"), doc),
        )
    return params, body_schema, responses


def _normalize_swagger2(path: str, method: str, path_item: dict, op: dict, doc: dict):
    params: list[NormalizedParameter] = []
    body_schema: dict[str, Any] | None = None
    form_props: dict[str, Any] = {}
    form_required: list[str] = []
    for p in _merged_parameters(path_item, op, doc):
        location = p["in"]
        if location == "body":
            schema = p.get("schema")
            body_schema = resolve(schema, doc) if isinstance(schema, dict) else None
        elif location == "formData":
            form_props[p["name"]] = _swagger_param_schema(p, doc)
            if p.get("required"):
                form_required.append(p["name"])
        else:
            params.append(
                NormalizedParameter(
                    name=p["name"], location=location, required=bool(p.get("required")),
                    schema=_swagger_param_schema(p, doc),
                )
            )
    if form_props and body_schema is None:
        body_schema = {"type": "object", "properties": form_props}
        if form_required:
            body_schema["required"] = form_required
    responses: dict[str, NormalizedResponse] = {}
    for code, raw in (op.get("responses") or {}).items():
        resp = resolve(raw, doc)
        if not isinstance(resp, dict):
            continue
        schema = resp.get("schema")
        responses[str(code)] = NormalizedResponse(
            description=resp.get("description", ""),
            schema=resolve(schema, doc) if isinstance(schema, dict) else None,
        )
    return params, body_schema, responses


def normalize(doc: dict[str, Any], fmt: SpecFormat) -> NormalizedSpec:
    """Convert a *validated* OpenAPI 3 / Swagger 2 document into a :class:`NormalizedSpec`."""
    convert = _normalize_swagger2 if fmt is SpecFormat.SWAGGER2 else _normalize_openapi3
    operations: list[NormalizedOperation] = []
    paths_with_ops = 0
    for path, raw_item in (doc.get("paths") or {}).items():
        path_item = resolve(raw_item, doc) if isinstance(raw_item, dict) else {}
        found = False
        for method in HTTP_METHODS:
            op = path_item.get(method)
            if not isinstance(op, dict):
                continue
            found = True
            params, body_schema, responses = convert(path, method, path_item, op, doc)
            operations.append(
                NormalizedOperation(
                    key=f"{method.upper()} {path}",
                    method=method.upper(),
                    path=path,
                    operation_id=op.get("operationId"),
                    summary=op.get("summary"),
                    tags=[str(t) for t in op.get("tags") or []],
                    parameters=params,
                    request_body_schema=body_schema,
                    responses=responses,
                    security=_effective_security(op, doc),
                )
            )
        paths_with_ops += int(found)
    if fmt is SpecFormat.SWAGGER2:
        schemes = doc.get("securityDefinitions") or {}
    else:
        schemes = (doc.get("components") or {}).get("securitySchemes") or {}
    return NormalizedSpec(
        format=fmt,
        paths_count=paths_with_ops,
        operations_count=len(operations),
        security_schemes=resolve(schemes, doc),
        operations=operations,
    )
