"""ATC-33 [FR10.1]: operation, path, parameter and value-partition coverage with fractions.

Hand-built spec: 4 operations on 3 paths with known parameters. The expected numerators and
denominators are computed by hand (USE-5: every percentage comes with its fraction).
"""

from typing import Any

import pytest

from app.services.coverage.calculator import (
    auth_header_names,
    compute_coverage,
    coverage_fields,
    execution_record,
    metric,
)
from app.services.coverage.models import ExecutionRecord
from app.services.generator.models import RequestSpec
from app.services.parser.normalizer import NormalizedOperation
from app.services.partitions import request_partitions


def _op(method: str, path: str, params: list[dict[str, Any]] | None = None,
        body: dict[str, Any] | None = None) -> NormalizedOperation:
    return NormalizedOperation.model_validate({
        "key": f"{method} {path}", "method": method.lower(), "path": path,
        "parameters": params or [], "request_body_schema": body,
        "responses": {"200": {"description": "ok"}},
    })


OPS = [
    # query.limit: valid, below_min, above_max | header.X-Trace: valid, invalid_type
    # header.Authorization: excluded (auth header)
    _op("GET", "/items", [
        {"name": "limit", "location": "query", "schema": {"type": "integer", "minimum": 1,
                                                          "maximum": 50}},
        {"name": "X-Trace", "location": "header", "schema": {"type": "string"}},
        {"name": "Authorization", "location": "header", "required": True,
         "schema": {"type": "string"}},
    ]),
    # body.name: valid, too_short, too_long, missing | body.active: true, false
    _op("POST", "/items", body={
        "type": "object", "required": ["name"],
        "properties": {
            "id": {"type": "integer", "readOnly": True},
            "name": {"type": "string", "minLength": 1, "maxLength": 20},
            "active": {"type": "boolean"},
        },
    }),
    # path.id: valid, below_min
    _op("GET", "/items/{id}", [
        {"name": "id", "location": "path", "required": True,
         "schema": {"type": "integer", "minimum": 1}},
    ]),
    # path.tag: a, b, invalid_enum
    _op("DELETE", "/tags/{tag}", [
        {"name": "tag", "location": "path", "required": True,
         "schema": {"type": "string", "enum": ["a", "b"]}},
    ]),
]
BY_KEY = {op.key: op for op in OPS}


def _rec(key: str, status: int | None, **request: Any) -> ExecutionRecord:
    return execution_record(BY_KEY[key], RequestSpec(**request), status)


EXECUTIONS = [
    _rec("GET /items", 200, query={"limit": 10}, headers={"Authorization": "Bearer t0ken"}),
    _rec("GET /items", 422, query={"limit": 0}),
    _rec("POST /items", 422, body={"name": ""}),
    _rec("POST /items", 201, body={"active": True}),
    _rec("GET /items/{id}", 200, path_params={"id": 1}),
    # NO_RESPONSE: the request was sent, so its parameter and partition count,
    # but the operation is not exercised.
    _rec("DELETE /tags/{tag}", None, path_params={"tag": "a"}),
]


@pytest.mark.fr("FR10.1")
def test_ATC_33_api_coverage_metrics_with_fractions() -> None:
    report = compute_coverage(OPS, EXECUTIONS)

    def frac(name: str) -> tuple[int, int, float]:
        m = getattr(report, name)
        return m.covered, m.total, m.percent

    # Operation = method + documented path; NO_RESPONSE (DELETE) is not exercised.
    assert frac("operation") == (3, 4, 75.0)
    # Paths /items and /items/{id} exercised; /tags/{tag} only had NO_RESPONSE.
    assert frac("path") == (2, 3, 66.7)
    # 6 params (Authorization excluded, readOnly id skipped); X-Trace never sent.
    assert frac("parameter") == (5, 6, 83.3)
    # 16 partitions; covered: limit valid/below_min, name too_short/missing, active true,
    # id valid, tag a (from the NO_RESPONSE request) = 7 -> 43.75 -> 43.8.
    assert frac("value_partition") == (7, 16, 43.8)
    per_op = {p.operation_key: p for p in report.per_operation}
    assert per_op["DELETE /tags/{tag}"].exercised is False
    assert per_op["DELETE /tags/{tag}"].partitions_covered == ["DELETE /tags/{tag}|path.tag|a"]
    assert per_op["POST /items"].partitions_covered == [
        "POST /items|body.name|too_short", "POST /items|body.name|missing",
        "POST /items|body.active|true",
    ]
    assert not any("Authorization" in k for p in report.per_operation
                   for k in p.partitions_covered)

    # The records use the generator's partition function (auth header keys dropped).
    req = RequestSpec(query={"limit": 99}, headers={"Authorization": "x", "X-Trace": 5})
    rec = execution_record(BY_KEY["GET /items"], req, 200)
    assert rec.partitions == [k for k in request_partitions(BY_KEY["GET /items"], req)
                              if "Authorization" not in k]
    assert rec.partitions == ["GET /items|query.limit|above_max",
                              "GET /items|header.X-Trace|invalid_type"]
    assert rec.sent_parameters == {"query.limit", "header.X-Trace"}

    # Empty execution list: every metric is 0/total.
    empty = compute_coverage(OPS, [])
    assert [(m.covered, m.total, m.percent) for m in (
        empty.operation, empty.path, empty.parameter, empty.value_partition)] == [
        (0, 4, 0.0), (0, 3, 0.0), (0, 6, 0.0), (0, 16, 0.0)]
    assert all(not p.exercised for p in empty.per_operation)

    # Total 0: percent 0.0, no division by zero; unknown operation keys are ignored.
    none = compute_coverage([], EXECUTIONS)
    for m in (none.operation, none.path, none.parameter, none.value_partition,
              none.status_code):
        assert (m.covered, m.total, m.percent) == (0, 0, 0.0)
    assert metric(1, 3).percent == 33.3 and metric(2, 3).percent == 66.7
    assert metric(0, 0).percent == 0.0 and metric(7, 7).percent == 100.0

    # API-key header schemes are auth headers too.
    names = auth_header_names({"k": {"type": "apiKey", "in": "header", "name": "X-API-Key"},
                               "q": {"type": "apiKey", "in": "query", "name": "key"}})
    assert names == {"authorization", "x-api-key"}
    keyed = _op("GET", "/k", [{"name": "X-API-Key", "location": "header",
                               "schema": {"type": "string"}}])
    assert coverage_fields(keyed, names) == []
