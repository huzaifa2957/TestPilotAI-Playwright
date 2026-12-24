"""ATC-13 [FR4.1, FR4.2, FR17.1], ATC-14 [FR4.1, FR4.2], ATC-16 [FR4.5]: spec upload & explorer."""

import json
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.specification import Operation, Parameter, Specification
from app.services.parser.loader import MAX_SPEC_BYTES


def _has_ref(node: Any) -> bool:
    return "$ref" in json.dumps(node)


@pytest.mark.fr("FR4.1", "FR4.2", "FR17.1")
@pytest.mark.parametrize(
    ("filename", "fmt", "paths", "operations", "schemes", "body_key", "response_key"),
    [
        pytest.param(
            "mini_openapi3.yaml", "openapi3", 3, 5, {"bearerAuth"},
            "POST /books", ("GET /books/{bookId}", "200"), id="mini_openapi3",
        ),
        pytest.param(
            "petstore_v3.json", "openapi3", 13, 19, {"petstore_auth", "api_key"},
            "POST /pet", ("GET /pet/{petId}", "200"), id="petstore_v3",
        ),
        pytest.param(
            "petstore_v2.json", "swagger2", 14, 20, {"petstore_auth", "api_key"},
            "POST /pet", ("GET /pet/{petId}", "200"), id="petstore_v2",
        ),
    ],
)
def test_ATC_13_valid_specs_parsed_and_stored(
    client: TestClient,
    db: Session,
    auth_headers,
    new_project,
    upload_spec,
    filename: str,
    fmt: str,
    paths: int,
    operations: int,
    schemes: set[str],
    body_key: str,
    response_key: tuple[str, str],
) -> None:
    headers = auth_headers()
    pid = new_project(headers)

    response = upload_spec(headers, pid, filename)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["format"] == fmt
    assert body["paths_count"] == paths
    assert body["operations_count"] == operations

    spec = db.get(Specification, body["specification_id"])
    assert spec is not None and spec.is_valid and spec.is_active and spec.errors == []
    assert spec.raw_content  # raw content stored
    op_count = db.scalar(
        select(func.count()).select_from(Operation).where(Operation.specification_id == spec.id)
    )
    assert op_count == operations
    param_count = db.scalar(
        select(func.count())
        .select_from(Parameter)
        .join(Operation)
        .where(Operation.specification_id == spec.id)
    )
    assert param_count and param_count > 0

    # $refs resolved in request and response schemas.
    ops = {o.operation_key: o for o in db.scalars(select(Operation).where(
        Operation.specification_id == spec.id))}
    request_schema = ops[body_key].request_body_schema
    assert request_schema and "properties" in request_schema and not _has_ref(request_schema)
    # Body properties are also stored as "body" parameters.
    body_params = {p.name for p in ops[body_key].parameters if p.location == "body"}
    assert body_params == set(request_schema["properties"])
    response_schema = ops[response_key[0]].responses[response_key[1]]["schema"]
    assert response_schema and not _has_ref(response_schema)

    # Security schemes extracted.
    assert set(spec.normalized["security_schemes"]) == schemes

    # Project status flips to spec_valid; total = operations_count.
    project = client.get(f"/api/projects/{pid}", headers=headers).json()
    assert project["status"] == "spec_valid"
    assert project["exercised_operations"] == {"covered": 0, "total": operations}


BIG = b"openapi: 3.0.3\n#" + b"x" * MAX_SPEC_BYTES


@pytest.mark.fr("FR4.1", "FR4.2")
@pytest.mark.parametrize(
    ("filename", "content", "message_pattern", "location_pattern"),
    [
        pytest.param("notes.txt", None, r"\.yaml, \.yml, \.json", r"^file$", id="txt_extension"),
        pytest.param(
            "broken_syntax.yaml", None, r"Invalid YAML", r"^line \d+, column \d+$",
            id="broken_yaml",
        ),
        pytest.param(
            "invalid_missing_info.yaml", None, r"'info' is a required property", r"^\(root\)$",
            id="missing_info",
        ),
        pytest.param(
            "invalid_missing_info.yaml", None, r"is not of type 'object'",
            r"^paths\./books\.get\.responses$", id="bad_responses_json_path",
        ),
        pytest.param(
            "invalid_bad_ref.yaml", None, r"Unresolvable \$ref: #/components/schemas/Missing",
            r"^paths\./books\.get\.responses\.200\..*\$ref$", id="bad_ref",
        ),
        pytest.param(
            "not_openapi.json", None, r"^Not an OpenAPI/Swagger document$", r"^\(root\)$",
            id="not_openapi",
        ),
        pytest.param("empty.yaml", b"", r"empty", r"^file$", id="empty_file"),
        pytest.param("SPEC.YAML", BIG, r"larger than 5 MB", r"^file$", id="over_5mb"),
        pytest.param(
            "broken.json", b'{"openapi": "3.0.3",\n  "info": }', r"Invalid JSON",
            r"^line 2, column \d+$", id="broken_json",
        ),
    ],
)
def test_ATC_14_invalid_uploads_rejected_with_location(
    client: TestClient,
    db: Session,
    auth_headers,
    new_project,
    upload_spec,
    filename: str,
    content: bytes | None,
    message_pattern: str,
    location_pattern: str,
) -> None:
    headers = auth_headers()
    pid = new_project(headers)

    response = upload_spec(headers, pid, filename, content)
    assert response.status_code == 422, response.text
    errors = response.json()["errors"]
    assert errors and all(e["message"] and e["location"] for e in errors)
    assert any(
        re.search(message_pattern, e["message"]) and re.search(location_pattern, e["location"])
        for e in errors
    ), errors

    # FR4.2: the failed upload is recorded but cannot be used for testing.
    spec = db.scalar(select(Specification).where(Specification.project_id == pid))
    assert spec is not None and not spec.is_valid and not spec.is_active and spec.errors
    assert client.get(f"/api/projects/{pid}/explorer", headers=headers).status_code == 409
    history = client.get(f"/api/projects/{pid}/specifications", headers=headers).json()
    assert [h["is_valid"] for h in history] == [False]


@pytest.mark.fr("FR4.5")
def test_ATC_16_operation_explorer_lists_operations(
    client: TestClient, auth_headers, new_project, upload_spec
) -> None:
    alice = auth_headers("alice@example.com")
    bob = auth_headers("bob@example.com")
    pid = new_project(alice)
    upload = upload_spec(alice, pid, "petstore_v3.json")
    assert upload.status_code == 201

    response = client.get(f"/api/projects/{pid}/explorer", headers=alice)
    assert response.status_code == 200
    explorer = response.json()
    assert explorer["specification_id"] == upload.json()["specification_id"]
    assert explorer["format"] == "openapi3"
    assert set(explorer["security_schemes"]) == {"petstore_auth", "api_key"}
    assert explorer["security_schemes"]["api_key"] == {
        "type": "apiKey", "name": "api_key", "in": "header"
    }

    ops = {o["key"]: o for o in explorer["operations"]}
    assert len(ops) == 19
    assert {"GET /pet/{petId}", "POST /pet", "DELETE /user/{username}", "GET /user/login"} <= set(
        ops
    )
    for op in ops.values():
        assert op["key"] == f"{op['method']} {op['path']}"
        assert op["responses"], op["key"]

    get_pet = ops["GET /pet/{petId}"]
    assert get_pet["tags"] == ["pet"] and get_pet["summary"] == "Find pet by ID."
    assert get_pet["parameters"] == [
        {
            "name": "petId",
            "location": "path",
            "required": True,
            "schema": {"type": "integer", "format": "int64"},
        }
    ]
    assert {"200", "400", "404", "default"} <= set(get_pet["responses"])
    assert get_pet["responses"]["404"]["description"] == "Pet not found"
    assert get_pet["responses"]["200"]["schema"]["properties"]["name"]["type"] == "string"
    assert get_pet["security"] == [
        {"api_key": []}, {"petstore_auth": ["write:pets", "read:pets"]}
    ]

    # Required vs optional query parameters, header parameters; body parameters for POST /pet.
    by_status = {p["name"]: p for p in ops["GET /pet/findByStatus"]["parameters"]}
    assert by_status["status"]["location"] == "query" and by_status["status"]["required"] is True
    login = {p["name"]: p for p in ops["GET /user/login"]["parameters"]}
    assert login["username"]["location"] == "query" and login["username"]["required"] is False
    delete_pet = {(p["name"], p["location"]) for p in ops["DELETE /pet/{petId}"]["parameters"]}
    assert delete_pet == {("api_key", "header"), ("petId", "path")}
    post_pet_body = {p["name"]: p for p in ops["POST /pet"]["parameters"]}
    assert post_pet_body["name"]["location"] == "body" and post_pet_body["name"]["required"]
    assert post_pet_body["id"]["required"] is False
    # Operations without security in the spec have an empty effective requirement.
    assert ops["GET /user/login"]["security"] == []

    # SEC-2: another user gets 404 on every specification route.
    assert client.get(f"/api/projects/{pid}/explorer", headers=bob).status_code == 404
    assert client.get(f"/api/projects/{pid}/specifications", headers=bob).status_code == 404
    assert upload_spec(bob, pid, "mini_openapi3.yaml").status_code == 404
    assert client.get(f"/api/projects/{pid}/explorer").status_code == 401
