"""Demo target API: a tiny bookstore/orders service with six PLANTED BUGS.

The hand-written ``openapi.yaml`` next to this file is the CONTRACT. This implementation
follows it exactly, except in the six places marked ``# PLANTED BUG-0n`` (see README.md and
docs/CONTEXT.md "Planted bugs"). Everything is in memory; ``POST /__reset`` restores the
seed data. Test values only: alice / alice-pass-1 and bob / bob-pass-2.

Run:  uvicorn app:app --port 8001   (from this directory)
"""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi import Path as PathParam
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

SPEC_PATH = Path(__file__).resolve().parent / "openapi.yaml"

Genre = Literal["fiction", "science", "history"]

# --- in-memory store ---------------------------------------------------------------------

USERS: dict[str, str] = {"alice": "alice-pass-1", "bob": "bob-pass-2"}
# Non-expiring tokens, created once at startup (demo only). /__reset does not rotate them.
TOKENS: dict[str, str] = {secrets.token_hex(16): name for name in USERS}
TOKEN_OF: dict[str, str] = {name: tok for tok, name in TOKENS.items()}

SEED_BOOKS: list[dict[str, Any]] = [
    {"title": "The Silent Orbit", "author": "Mara Quinn", "price": 12.99,
     "genre": "fiction", "stock": 20},
    {"title": "Paper Lanterns", "author": "Ivo Hart", "price": 9.5,
     "genre": "fiction", "stock": 8},
    {"title": "A Short Tour of Cells", "author": "Lena Ortiz", "price": 24.0,
     "genre": "science", "stock": 15},
    {"title": "Numbers in Motion", "author": "Sam Patel", "price": 31.25,
     "genre": "science", "stock": 5},
    {"title": "Roads of the Silk Age", "author": "Omar Reyes", "price": 18.75,
     "genre": "history", "stock": 12},
]

# PLANTED BUG-05 (part 1): bulk-discount table with 100 slots, indexes 0..99. The documented
# maximum quantity is 100, so DISCOUNTS[100] raises IndexError -> 500 (off-by-one).
DISCOUNTS: list[float] = [0.0] * 100


class Store:
    """In-memory books and orders."""

    def __init__(self) -> None:
        self.books: dict[int, dict[str, Any]] = {}
        self.orders: dict[int, dict[str, Any]] = {}
        self.next_book_id = 1
        self.next_order_id = 1
        self.seed()

    def seed(self) -> None:
        """Restore the 5 seed books and drop all orders."""
        self.books = {i: {"id": i, **b} for i, b in enumerate(SEED_BOOKS, start=1)}
        self.orders = {}
        self.next_book_id = len(SEED_BOOKS) + 1
        self.next_order_id = 1


store = Store()

# --- schemas (bodies are strict: no "12" -> 12 coercion, as the contract demands) ---------


class StrictBody(BaseModel):
    """Base for request bodies: strict types, extra properties ignored."""

    model_config = ConfigDict(strict=True)


class LoginRequest(StrictBody):
    username: str
    password: str


class BookCreate(StrictBody):
    # PLANTED BUG-01 (part 1): the contract says minLength 1, but min_length is missing here.
    title: str = Field(max_length=100)
    author: str = Field(min_length=1, max_length=60)
    price: float = Field(ge=0.01, le=1000)
    genre: Genre
    stock: int = Field(default=0, ge=0, le=500)


class OrderCreate(StrictBody):
    bookId: int = Field(ge=1)
    quantity: int = Field(ge=1, le=100)


# --- app -------------------------------------------------------------------------------

app = FastAPI(
    title="Demo Bookstore API",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

bearer = HTTPBearer(auto_error=False)


@app.exception_handler(RequestValidationError)
async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Return 422 with the contract's Error shape ``{detail: string}``."""
    parts = []
    for err in exc.errors():
        loc = ".".join(str(p) for p in err.get("loc", ()))
        parts.append(f"{loc}: {err.get('msg', 'invalid')}")
    return JSONResponse(status_code=422, content={"detail": "; ".join(parts)})


def current_user(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    """Resolve the bearer token to a username, else 401."""
    if creds is None or creds.credentials not in TOKENS:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return TOKENS[creds.credentials]


User = Annotated[str, Depends(current_user)]


def _order_out(order: dict[str, Any]) -> dict[str, Any]:
    return dict(order)


# --- fixture-only endpoints (not in the spec) --------------------------------------------


@app.get("/__health", include_in_schema=False)
def health() -> dict[str, str]:
    """Liveness probe for test fixtures."""
    return {"status": "ok"}


@app.post("/__reset", include_in_schema=False)
def reset() -> dict[str, str]:
    """Restore the seed data (tokens are kept)."""
    store.seed()
    return {"status": "reset"}


@app.get("/openapi.yaml", include_in_schema=False)
def openapi_yaml() -> FileResponse:
    """Serve the hand-written contract."""
    return FileResponse(SPEC_PATH, media_type="application/yaml")


# --- contract endpoints --------------------------------------------------------------------


@app.post("/auth/login")
def login(body: LoginRequest) -> dict[str, str]:
    """Exchange username/password for the user's non-expiring bearer token."""
    if USERS.get(body.username) != body.password:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    return {"access_token": TOKEN_OF[body.username], "token_type": "bearer"}


@app.get("/books")
def list_books(
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    genre: Genre | None = None,
) -> list[dict[str, Any]]:
    """List books, optionally filtered by genre."""
    books = [b for b in store.books.values() if genre is None or b["genre"] == genre]
    return books[:limit]


@app.post("/books", status_code=201)
def create_book(body: BookCreate, _user: User) -> dict[str, Any]:
    """Create a book."""
    # PLANTED BUG-01 (part 2): "normalise capitalisation" reads title[0] before any emptiness
    # check, so title "" raises IndexError -> 500 instead of the contract's 422.
    title = body.title[0].upper() + body.title[1:]
    book = {
        "id": store.next_book_id,
        "title": title,
        "author": body.author,
        "price": body.price,
        "genre": body.genre,
        "stock": body.stock,
    }
    store.books[book["id"]] = book
    store.next_book_id += 1
    return book


@app.get("/books/{bookId}")
def get_book(bookId: Annotated[int, PathParam(ge=1)]) -> dict[str, Any]:
    """Return one book."""
    book = store.books.get(bookId)
    if book is None:
        # PLANTED BUG-02: unknown id returns 200 {} instead of the contract's 404.
        return {}
    return book


# PLANTED BUG-03: success returns 200 instead of the contract's 201.
@app.post("/orders", status_code=200)
def create_order(body: OrderCreate, user: User) -> dict[str, Any]:
    """Place an order for a book."""
    book = store.books.get(body.bookId)
    if book is None:
        raise HTTPException(status_code=404, detail="Book not found")
    # PLANTED BUG-05 (part 2): DISCOUNTS has 100 slots (0..99); quantity 100 -> IndexError.
    discount = DISCOUNTS[body.quantity]
    total = round(book["price"] * body.quantity * (1 - discount), 2)
    order = {
        "id": store.next_order_id,
        "bookId": body.bookId,
        "quantity": body.quantity,
        "total": total,
        "status": "placed",
        "owner": user,
    }
    store.orders[order["id"]] = order
    store.next_order_id += 1
    return _order_out(order)


@app.get("/orders/{orderId}")
def get_order(orderId: Annotated[int, PathParam(ge=1)], user: User) -> dict[str, Any]:
    """Return one order."""
    order = store.orders.get(orderId)
    # PLANTED BUG-06: no ownership check (order["owner"] == user is never tested), so any
    # authenticated user can read another user's order. Authorization fault; Module 5 only.
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    out = _order_out(order)
    # PLANTED BUG-04: total is serialised as a string ("25.98") although the schema says number.
    out["total"] = f"{order['total']:.2f}"
    return out


@app.delete("/orders/{orderId}", status_code=204)
def cancel_order(orderId: Annotated[int, PathParam(ge=1)], user: User) -> Response:
    """Cancel the caller's own order (idempotent)."""
    order = store.orders.get(orderId)
    if order is None or order["owner"] != user:
        raise HTTPException(status_code=404, detail="Order not found")
    order["status"] = "cancelled"
    return Response(status_code=204)
