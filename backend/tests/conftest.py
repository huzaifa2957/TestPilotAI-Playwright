"""Shared pytest fixtures for the TestPilot AI backend.

Database fixtures (Prompt 02):
- `migrated_engine` (session): engine on TEST_DATABASE_URL, `alembic upgrade head` run once.
- `db` (function): a Session on the test DB; all tables are truncated after each test.
- `client` (function): FastAPI TestClient whose `get_db` dependency uses the `db` session.

RTM metadata (Prompt 16): ``pytest_json_runtest_metadata`` adds ``{atc, fr}`` to every test
in the pytest-json-report output, read by ``scripts/generate_rtm.py``.

Demo target API fixtures (Prompt 06):
- `demo_api` (session): demo_target_api running under uvicorn in a subprocess.
- `demo_api_clean` (function): same, with the seed data restored before the test.
"""

import re
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app

BACKEND_DIR = Path(__file__).resolve().parents[1]

# Module 10 (Prompt 15): make the repo-root ``ml`` package importable from the tests.
# Appended (not inserted) so that the backend's ``app`` package keeps priority.
if str(BACKEND_DIR.parent) not in sys.path:
    sys.path.append(str(BACKEND_DIR.parent))

# --- No real LLM calls (Prompt 18, CLAUDE.md: LLM services are always mocked) --------------


class _UnmockedLLM:
    """Stand-in for the real provider: fails the test if an LLM is called without a mock."""

    name = "unmocked"

    def generate(self, prompt: str) -> str:
        pytest.fail("A test called the LLM provider without mocking it (no real Gemini calls)")


@pytest.fixture(autouse=True)
def _no_real_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace ``get_llm_provider`` so no test can reach the Gemini API (FR6.4)."""
    from app.services.generator.llm import provider

    monkeypatch.setattr(provider, "get_llm_provider", lambda: _UnmockedLLM())


# --- RTM metadata (Prompt 16) -------------------------------------------------------------

ATC_NAME_RE = re.compile(r"test_ATC_(\d+)")


@pytest.hookimpl(optionalhook=True)
def pytest_json_runtest_metadata(item: pytest.Item, call: pytest.CallInfo) -> dict[str, Any]:
    """Return ``{"atc": "ATC-XX", "fr": [...]}`` for the call phase (pytest-json-report hook).

    ``atc`` is parsed from the test name (``test_ATC_7_x`` -> ``ATC-07``; ``None`` if absent);
    ``fr`` lists every argument of every ``fr`` marker. Other phases add nothing.
    """
    if call.when != "call":
        return {}
    match = ATC_NAME_RE.search(item.name)
    return {
        "atc": f"ATC-{int(match.group(1)):02d}" if match else None,
        "fr": [str(arg) for marker in item.iter_markers("fr") for arg in marker.args],
    }


def _truncate_all(engine: Engine) -> None:
    """Empty every domain table and reset its identity sequence."""
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture(scope="session")
def migrated_engine() -> Iterator[Engine]:
    """Point at TEST_DATABASE_URL, run `alembic upgrade head` once, start with empty tables."""
    url = get_settings().TEST_DATABASE_URL
    db_name = make_url(url).database or ""
    if not db_name.endswith("_test"):
        # Guard: TRUNCATE must never run against a development or production database.
        pytest.exit(f"TEST_DATABASE_URL must name a *_test database, got '{db_name}'.")

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["database_url"] = url
    command.upgrade(cfg, "head")

    engine = create_engine(url, pool_pre_ping=True)
    _truncate_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db(migrated_engine: Engine) -> Iterator[Session]:
    """Yield a Session on the test database; truncate all tables afterwards (test isolation)."""
    session = sessionmaker(bind=migrated_engine, autoflush=False, expire_on_commit=False)()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
        _truncate_all(migrated_engine)


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    """TestClient with `get_db` overridden to the test-database session."""
    app = create_app()

    def _override_get_db() -> Iterator[Session]:
        yield db

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# --- Auth helpers (Prompt 03) -------------------------------------------------------------

VALID_PASSWORD = "abc12345"


@pytest.fixture
def register_user(client: TestClient):
    """Return a helper that registers a user through the API and returns the response."""

    def _register(
        email: str = "alice@example.com",
        password: str = VALID_PASSWORD,
        full_name: str = "Alice Tester",
    ):
        return client.post(
            "/api/auth/register",
            json={
                "full_name": full_name,
                "email": email,
                "password": password,
                "password_confirm": password,
            },
        )

    return _register


# --- Project helpers (Prompt 04) ----------------------------------------------------------


@pytest.fixture
def auth_headers(client: TestClient, register_user):
    """Return a helper that registers + signs in a user and returns its Bearer headers."""

    def _headers(email: str = "alice@example.com") -> dict[str, str]:
        assert register_user(email=email).status_code == 201
        login = client.post("/api/auth/login", json={"email": email, "password": VALID_PASSWORD})
        assert login.status_code == 200
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    return _headers


# --- Specification helpers (Prompt 05) ----------------------------------------------------

FIXTURES_DIR = BACKEND_DIR / "tests" / "fixtures"


@pytest.fixture
def new_project(client: TestClient):
    """Return a helper that creates a project for ``headers`` and returns its id."""

    def _create(headers: dict[str, str], name: str = "Target API") -> int:
        response = client.post("/api/projects", json={"name": name}, headers=headers)
        assert response.status_code == 201
        return response.json()["id"]

    return _create


@pytest.fixture
def upload_spec(client: TestClient):
    """Return a helper that uploads a spec (a fixture file name, or raw bytes) via the API."""

    def _upload(
        headers: dict[str, str], project_id: int, filename: str, content: bytes | None = None
    ):
        data = content if content is not None else (FIXTURES_DIR / filename).read_bytes()
        return client.post(
            f"/api/projects/{project_id}/specifications",
            files={"file": (filename, data, "application/octet-stream")},
            headers=headers,
        )

    return _upload


# --- Demo target API (Prompt 06) ----------------------------------------------------------

DEMO_API_DIR = BACKEND_DIR.parent / "demo_target_api"
DEMO_API_STARTUP_TIMEOUT_S = 15.0


def _free_port() -> int:
    """Ask the OS for a free TCP port on 127.0.0.1."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def demo_api(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, Any]]:
    """Start demo_target_api with uvicorn in a subprocess on a free port (DEMO).

    Waits for ``/__health`` (15 s timeout), yields ``{base_url, spec_path}`` and terminates
    the process at the end of the session. ``--app-dir`` keeps the demo's ``app`` module from
    clashing with the backend's ``app`` package.
    """
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    log_path = tmp_path_factory.mktemp("demo_api") / "uvicorn.log"
    log_file = log_path.open("wb")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app:app", "--app-dir", str(DEMO_API_DIR),
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        cwd=DEMO_API_DIR,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    try:
        deadline = time.monotonic() + DEMO_API_STARTUP_TIMEOUT_S
        while True:
            if proc.poll() is not None:
                pytest.fail(f"demo API exited early:\n{log_path.read_text(errors='replace')}")
            try:
                if httpx.get(f"{base_url}/__health", timeout=1.0).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() > deadline:
                pytest.fail(f"demo API not healthy in 15 s:\n{log_path.read_text(errors='replace')}")
            time.sleep(0.2)
        yield {"base_url": base_url, "spec_path": DEMO_API_DIR / "openapi.yaml"}
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        log_file.close()


@pytest.fixture
def demo_api_clean(demo_api: dict[str, Any]) -> dict[str, Any]:
    """The running demo API with its seed data restored via ``POST /__reset``."""
    response = httpx.post(f"{demo_api['base_url']}/__reset", timeout=5.0)
    assert response.status_code == 200
    return demo_api


# --- Executor helpers (Prompt 10) ---------------------------------------------------------


def demo_token(base_url: str, username: str = "alice", password: str = "alice-pass-1") -> str:
    """Log in to the demo target API and return the user's bearer token (test values only)."""
    response = httpx.post(f"{base_url}/auth/login",
                          json={"username": username, "password": password}, timeout=5.0)
    assert response.status_code == 200
    return response.json()["access_token"]


@pytest.fixture
def make_demo_project(client: TestClient, auth_headers, new_project, upload_spec):
    """Return a helper that prepares a demo project through the API.

    ``_make(base_url, auth, email=...)`` registers ``email``, creates a project, uploads the
    demo contract, sets the base URL and the auth config ``auth`` (body of ``PUT /auth``).
    Returns ``(project_id, user_headers)``.
    """

    def _make(
        base_url: str, auth: dict[str, Any], email: str = "alice@example.com",
    ) -> tuple[int, dict[str, str]]:
        headers = auth_headers(email)
        project_id = new_project(headers)
        spec_bytes = (DEMO_API_DIR / "openapi.yaml").read_bytes()
        assert upload_spec(headers, project_id, "openapi.yaml", spec_bytes).status_code == 201
        env = client.put(f"/api/projects/{project_id}/environment",
                         json={"environment_name": "demo", "base_url": base_url}, headers=headers)
        assert env.status_code == 200, env.text
        assert client.put(f"/api/projects/{project_id}/auth", json=auth,
                          headers=headers).status_code == 200
        return project_id, headers

    return _make


@pytest.fixture
def make_demo_session(db: Session, make_demo_project):
    """Return a helper that prepares a test session with generated cases for the demo spec.

    ``_make(base_url, auth, categories=None, email=...)`` prepares a project with
    ``make_demo_project``, creates a confirmed ``test_sessions`` row directly (bypassing the
    Prompt 11 session API) and stores the schema-rule cases. Returns
    ``(session_id, user_headers)``.
    """
    from app.core import clock
    from app.models.specification import Specification
    from app.models.test_session import TestSession
    from app.models.user import User
    from app.services.generator.persistence import save_test_cases
    from app.services.generator.service import generate
    from app.services.parser.normalizer import NormalizedSpec

    def _make(
        base_url: str, auth: dict[str, Any], categories: list[str] | None = None,
        email: str = "alice@example.com",
    ) -> tuple[int, dict[str, str]]:
        project_id, headers = make_demo_project(base_url, auth, email)
        user = db.query(User).filter(User.email == email).one()
        spec = db.query(Specification).filter(
            Specification.project_id == project_id, Specification.is_active.is_(True)
        ).one()
        session = TestSession(
            project_id=project_id, specification_id=spec.id, created_by=user.id,
            categories=categories or [], strategies=["schema_rules"],
            authorization_confirmed=True, authorization_confirmed_by=user.id,
            authorization_confirmed_at=clock.utcnow(),
        )
        db.add(session)
        db.commit()
        cases = generate(NormalizedSpec.model_validate(spec.normalized), categories=categories)
        save_test_cases(db, session.id, cases)
        return session.id, headers

    return _make
