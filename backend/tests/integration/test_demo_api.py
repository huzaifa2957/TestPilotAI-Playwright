"""ATC-17 [DEMO]: demo target API serves a valid contract and reproduces the six planted bugs.

Each bug sub-case asserts the WRONG behaviour (see docs/CONTEXT.md "Planted bugs"), so a
future fix to the demo API makes this test fail on purpose.
"""

from typing import Any

import httpx
import pytest

from app.models.enums import SpecFormat
from app.services.parser.pipeline import parse_specification

NEW_BOOK = {"title": "Deep Field", "author": "Ana Diaz", "price": 15.5, "genre": "science"}
BOOK_KEYS = {"id", "title", "author", "price", "genre", "stock"}
ORDER_KEYS = {"id", "bookId", "quantity", "total", "status", "owner"}


def _login(client: httpx.Client, username: str, password: str) -> dict[str, str]:
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _case_spec(c: httpx.Client) -> None:
    response = c.get("/openapi.yaml")
    assert response.status_code == 200
    result = parse_specification("openapi.yaml", response.content)
    assert result.is_valid, result.issues
    assert result.format is SpecFormat.OPENAPI3
    assert result.normalized is not None
    assert result.normalized.paths_count == 5
    assert result.normalized.operations_count == 7
    # FastAPI's auto-generated docs are disabled; the hand-written YAML is the only contract.
    assert c.get("/openapi.json").status_code == 404
    assert c.get("/docs").status_code == 404


def _case_bug01(c: httpx.Client) -> None:
    alice = _login(c, "alice", "alice-pass-1")
    response = c.post("/books", json={**NEW_BOOK, "title": ""}, headers=alice)
    assert response.status_code == 500  # contract: 422


def _case_bug02(c: httpx.Client) -> None:
    response = c.get("/books/9999")
    assert response.status_code == 200  # contract: 404
    assert response.json() == {}


def _case_bug03(c: httpx.Client) -> None:
    alice = _login(c, "alice", "alice-pass-1")
    response = c.post("/orders", json={"bookId": 1, "quantity": 2}, headers=alice)
    assert response.status_code == 200  # contract: 201
    assert set(response.json()) == ORDER_KEYS


def _case_bug04(c: httpx.Client) -> None:
    alice = _login(c, "alice", "alice-pass-1")
    order_id = c.post("/orders", json={"bookId": 1, "quantity": 2}, headers=alice).json()["id"]
    response = c.get(f"/orders/{order_id}", headers=alice)
    assert response.status_code == 200
    total = response.json()["total"]
    assert isinstance(total, str)  # contract: number
    assert total == "25.98"  # book 1 costs 12.99


def _case_bug05(c: httpx.Client) -> None:
    alice = _login(c, "alice", "alice-pass-1")
    just_below = c.post("/orders", json={"bookId": 1, "quantity": 99}, headers=alice)
    assert just_below.status_code == 200
    at_max = c.post("/orders", json={"bookId": 1, "quantity": 100}, headers=alice)
    assert at_max.status_code == 500  # contract: 100 is valid -> 201


def _case_bug06(c: httpx.Client) -> None:
    alice = _login(c, "alice", "alice-pass-1")
    bob = _login(c, "bob", "bob-pass-2")
    order_id = c.post("/orders", json={"bookId": 2, "quantity": 1}, headers=alice).json()["id"]
    response = c.get(f"/orders/{order_id}", headers=bob)
    assert response.status_code == 200  # authorization fault: bob reads alice's order
    assert response.json()["owner"] == "alice"


def _case_contract_ok(c: httpx.Client) -> None:
    response = c.get("/books", params={"limit": 5})
    assert response.status_code == 200
    books = response.json()
    assert len(books) == 5
    assert all(set(book) == BOOK_KEYS for book in books)


CASES = {
    "spec": _case_spec,
    "BUG-01": _case_bug01,
    "BUG-02": _case_bug02,
    "BUG-03": _case_bug03,
    "BUG-04": _case_bug04,
    "BUG-05": _case_bug05,
    "BUG-06": _case_bug06,
    "contract_ok": _case_contract_ok,
}


@pytest.mark.fr("DEMO")
@pytest.mark.parametrize("case", list(CASES))
def test_ATC_17_demo_api_contract_and_planted_bugs(
    demo_api_clean: dict[str, Any], case: str
) -> None:
    with httpx.Client(base_url=demo_api_clean["base_url"], timeout=5.0) as client:
        CASES[case](client)
