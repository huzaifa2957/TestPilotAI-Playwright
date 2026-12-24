"""ATC-09 [FR3.1, FR3.2] ATC-10 [FR3.2] and ATC-43 [FR3.2]: workspace projects and per-user isolation."""

import pytest
from fastapi.testclient import TestClient

BASE = "/api/projects"


@pytest.mark.fr("FR3.1", "FR3.2")
def test_ATC_09_projects_create_list_and_isolation(client: TestClient, auth_headers) -> None:
    alice = auth_headers("alice@example.com")
    bob = auth_headers("bob@example.com")

    # Positive: user A creates two projects.
    first = client.post(BASE, json={"name": " Bookstore ", "description": "Demo API"}, headers=alice)
    assert first.status_code == 201
    created = first.json()
    assert created["name"] == "Bookstore"  # trimmed
    assert created["status"] == "no_spec"
    assert created["exercised_operations"] == {"covered": 0, "total": 0}
    assert created["auth_type"] == "none" and created["base_url"] is None
    second = client.post(BASE, json={"name": "Petstore"}, headers=alice)
    assert second.status_code == 201
    assert second.json()["description"] == ""

    # FR3.1: list shows name, description, status and exercised operations, newest first.
    listing = client.get(BASE, headers=alice)
    assert listing.status_code == 200
    rows = listing.json()
    assert [r["name"] for r in rows] == ["Petstore", "Bookstore"]
    for row in rows:
        assert set(row) == {
            "id", "name", "description", "status", "exercised_operations", "created_at"
        }
        assert row["status"] == "no_spec"
        assert row["exercised_operations"] == {"covered": 0, "total": 0}

    # Owner can open the project.
    pid = created["id"]
    opened = client.get(f"{BASE}/{pid}", headers=alice)
    assert opened.status_code == 200 and opened.json()["name"] == "Bookstore"

    # SEC-2: user B sees nothing and gets 404 (never 403) on every route of A's project.
    assert client.get(BASE, headers=bob).json() == []
    env_body = {"environment_name": "dev", "base_url": "https://api.example.com"}
    auth_body = {"auth_type": "bearer", "token": "stolen-token-123"}
    cross_user_calls = [
        ("GET", f"{BASE}/{pid}", None),
        ("PUT", f"{BASE}/{pid}/environment", env_body),
        ("PUT", f"{BASE}/{pid}/auth", auth_body),
        ("GET", f"{BASE}/{pid}/auth", None),
    ]
    for method, url, body in cross_user_calls:
        response = client.request(method, url, json=body, headers=bob)
        assert response.status_code == 404, (method, url)
        assert response.json() == {"detail": "Project not found"}
    # A non-existent project gives the same 404 as another user's project.
    assert client.get(f"{BASE}/999999", headers=alice).status_code == 404
    # B's attempted writes changed nothing.
    assert client.get(f"{BASE}/{pid}/auth", headers=alice).json()["auth_type"] == "none"
    assert client.get(f"{BASE}/{pid}", headers=alice).json()["base_url"] is None

    # Exception: unauthenticated -> 401 on every project route.
    unauthenticated_calls = [
        ("GET", BASE, None),
        ("POST", BASE, {"name": "X"}),
        *cross_user_calls,
    ]
    for method, url, body in unauthenticated_calls:
        assert client.request(method, url, json=body).status_code == 401, (method, url)


@pytest.mark.fr("FR3.2")
def test_ATC_10_project_name_unique_per_user(client: TestClient, auth_headers) -> None:
    alice = auth_headers("alice@example.com")
    bob = auth_headers("bob@example.com")

    assert client.post(BASE, json={"name": "Orders API"}, headers=alice).status_code == 201

    # Negative: duplicate for the same user, exact and different case/whitespace -> 409.
    for duplicate in ("Orders API", "orders api", "  ORDERS API  "):
        response = client.post(BASE, json={"name": duplicate}, headers=alice)
        assert response.status_code == 409, duplicate
        assert response.json() == {"detail": "A project with this name already exists"}

    # Positive: another user may use the same name.
    assert client.post(BASE, json={"name": "Orders API"}, headers=bob).status_code == 201

    # Boundary / negative: name length 1-100 after trimming; description max 500.
    for bad in ("", "   ", "x" * 101):
        assert client.post(BASE, json={"name": bad}, headers=alice).status_code == 422
    assert client.post(BASE, json={}, headers=alice).status_code == 422
    assert client.post(BASE, json={"name": "y" * 100}, headers=alice).status_code == 201
    assert client.post(BASE, json={"name": "z"}, headers=alice).status_code == 201
    long_desc = {"name": "Desc", "description": "d" * 501}
    assert client.post(BASE, json=long_desc, headers=alice).status_code == 422
    ok_desc = {"name": "Desc", "description": "d" * 500}
    assert client.post(BASE, json=ok_desc, headers=alice).status_code == 201

    assert len(client.get(BASE, headers=alice).json()) == 4
    assert len(client.get(BASE, headers=bob).json()) == 1


@pytest.mark.fr("FR3.2")
def test_ATC_43_project_rename_with_patch(client: TestClient, auth_headers) -> None:
    alice = auth_headers("alice@example.com")
    bob = auth_headers("bob@example.com")
    first = client.post(BASE, json={"name": "Orders API"}, headers=alice).json()
    client.post(BASE, json={"name": "Payments API"}, headers=alice)
    url = f"{BASE}/{first['id']}"

    # Positive: trimmed new name, other fields unchanged; changing only the case is allowed.
    renamed = client.patch(url, json={"name": "  Orders v2 "}, headers=alice)
    assert renamed.status_code == 200
    assert renamed.json() == {**first, "name": "Orders v2"}
    assert client.patch(url, json={"name": "ORDERS V2"}, headers=alice).status_code == 200

    # Negative: the owner's other project already has this name (case-insensitive).
    clash = client.patch(url, json={"name": "payments api"}, headers=alice)
    assert clash.status_code == 409
    assert clash.json() == {"detail": "A project with this name already exists"}

    # Boundary / negative: name length 1-100 after trimming.
    assert client.patch(url, json={"name": "x" * 100}, headers=alice).status_code == 200
    for bad in ("", "   ", "x" * 101):
        assert client.patch(url, json={"name": bad}, headers=alice).status_code == 422

    # Exception: another user gets 404 (SEC-2); no token gets 401.
    assert client.patch(url, json={"name": "Stolen"}, headers=bob).status_code == 404
    assert client.patch(url, json={"name": "Stolen"}).status_code == 401
