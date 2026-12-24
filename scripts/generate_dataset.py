"""Generate the Module 10 labelled dataset by running full test sessions (FE-1, FR17.5).

Usage (repo root, venv active, DB migrated with `alembic upgrade head`):
    python scripts/generate_dataset.py [--seeds 30] [--demo-url http://localhost:8001]
                                       [--petstore] [--out ml/data/dataset.jsonl]

For each seed 1..N it runs a full session (all operations, all four categories, schema
rules, authorization confirmed by the script's own "dataset" user) against the demo target
API (reset via POST /__reset before every run) and, with --petstore, against the public
Petstore v3 server. The backend services are called directly (no HTTP to our backend); the
target APIs are only called by services/executor. Every executed request adds one dataset
record. Finally the dataset projects' records are exported to JSONL and counted.

Re-running appends new sessions; exact duplicate rows are dropped by ml/train_baseline.py.
Credentials: the demo bearer token is a test value; it is stored encrypted and masked in
every record (CON-9). The export is scanned for the plaintext token as a safety check.
"""

from __future__ import annotations

import argparse
import json
import secrets
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.models.enums import TestCategory  # noqa: E402
from app.models.project import Project  # noqa: E402
from app.models.user import User  # noqa: E402
from app.schemas.sessions import SessionCreate  # noqa: E402
from app.services import auth_service, project_service, session_service  # noqa: E402
from app.services.executor.dataset import export_dataset  # noqa: E402
from app.services.parser.normalizer import NormalizedSpec  # noqa: E402
from app.services.parser.service import (  # noqa: E402
    get_active_specification,
    upload_specification,
)

DATASET_EMAIL = "ml-dataset@testpilot-ai.dev"
DEMO_DIR = REPO_ROOT / "demo_target_api"
DEMO_SPEC = DEMO_DIR / "openapi.yaml"
PETSTORE_SPEC = REPO_ROOT / "backend" / "tests" / "fixtures" / "petstore_v3.json"
PETSTORE_URL = "https://petstore3.swagger.io/api/v3"
DEMO_USER = {"username": "alice", "password": "alice-pass-1"}  # demo test values only
TARGET_RECORDS = 1500


def log(message: str) -> None:
    """Print a timestamped progress line."""
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


# --- Demo target API ---------------------------------------------------------------------


def demo_healthy(base_url: str) -> bool:
    """True if the demo API answers ``/__health`` with 200."""
    try:
        return httpx.get(f"{base_url}/__health", timeout=2.0).status_code == 200
    except httpx.HTTPError:
        return False


def start_demo(base_url: str) -> subprocess.Popen[bytes]:
    """Start the demo API with uvicorn on the URL's port and wait until it is healthy."""
    parsed = urlparse(base_url)
    host = parsed.hostname or "127.0.0.1"
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app:app", "--app-dir", str(DEMO_DIR),
         "--host", "127.0.0.1" if host == "localhost" else host,
         "--port", str(parsed.port or 8001),
         "--log-level", "warning"],
        cwd=DEMO_DIR,
    )
    deadline = time.monotonic() + 20
    while not demo_healthy(base_url):
        if proc.poll() is not None or time.monotonic() > deadline:
            proc.kill()
            raise SystemExit(f"error: could not start the demo API at {base_url}")
        time.sleep(0.3)
    log(f"started the demo API at {base_url} (pid {proc.pid})")
    return proc


def demo_token(base_url: str) -> str:
    """Log in to the demo API as the demo test user and return the bearer token."""
    response = httpx.post(f"{base_url}/auth/login", json=DEMO_USER, timeout=5.0)
    response.raise_for_status()
    return response.json()["access_token"]


# --- Backend objects ----------------------------------------------------------------------


def dataset_user(db: Session) -> User:
    """Get or create the script's own user (random password, never printed or stored)."""
    user = db.scalar(select(User).where(User.email == DATASET_EMAIL))
    if user is None:
        user = auth_service.register_user(
            db, "ML dataset generator", DATASET_EMAIL, secrets.token_urlsafe(24) + "a1"
        )
        log(f"created the dataset user {DATASET_EMAIL}")
    return user


def prepare_project(
    db: Session, user: User, name: str, spec_path: Path, base_url: str, auth: dict,
) -> Project:
    """Get or create a project with the spec, base URL and auth config set (FR3.2, FR4.x)."""
    project = db.scalar(select(Project).where(Project.owner_id == user.id, Project.name == name))
    if project is None:
        summary = project_service.create_project(db, user, name, "Module 10 dataset source")
        project = db.get(Project, summary.id)
    assert project is not None
    if get_active_specification(db, project) is None:
        spec, result = upload_specification(db, project, user, spec_path.name,
                                            spec_path.read_bytes())
        if not spec.is_active:
            raise SystemExit(f"error: {spec_path.name} is not a valid spec: {result.issues}")
    project_service.set_environment(db, project, "dataset", base_url)
    project_service.set_auth_config(db, project, auth)
    return project


def run_full_session(db: Session, user: User, project: Project, seed: int) -> dict:
    """Create and run one full session: all operations, all categories, schema rules."""
    spec = get_active_specification(db, project)
    assert spec is not None
    keys = [op.key for op in NormalizedSpec.model_validate(spec.normalized).operations]
    body = SessionCreate(
        scope={"operation_keys": keys},
        categories=list(TestCategory),
        strategies={"schema_rules": True},
        authorization_confirmed=True,  # the script user owns this dataset run (FR6.7)
        seed=seed,
    )
    session = session_service.create_session(db, user, project, body)
    return session_service.run_session(db, session)


# --- Main ---------------------------------------------------------------------------------


def print_counts(out: Path, names: dict[int, str]) -> int:
    """Print counts per label, per source and per source x label; return the total."""
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line]
    by_label = Counter(r["label"] for r in rows)
    by_source = Counter(names.get(r["project_id"], str(r["project_id"])) for r in rows)
    pairs = Counter((names.get(r["project_id"], "?"), r["label"]) for r in rows)
    print(f"\nTotal records: {len(rows)}")
    print("Per label:  " + ", ".join(f"{k}={by_label[k]}" for k in sorted(by_label)))
    print("Per source: " + ", ".join(f"{k}={v}" for k, v in sorted(by_source.items())))
    for (source, label), n in sorted(pairs.items()):
        print(f"  {source:<28} {label}: {n}")
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, run the sessions, export and count the dataset."""
    parser = argparse.ArgumentParser(description="Generate the Module 10 dataset.")
    parser.add_argument("--seeds", type=int, default=30)
    parser.add_argument("--demo-url", default="http://localhost:8001")
    parser.add_argument("--petstore", action="store_true", help="also run the public Petstore")
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "ml" / "data" / "dataset.jsonl")
    args = parser.parse_args(argv)
    demo_url = args.demo_url.rstrip("/")

    proc = None if demo_healthy(demo_url) else start_demo(demo_url)
    token = ""
    try:
        token = demo_token(demo_url)
        with SessionLocal() as db:
            user = dataset_user(db)
            projects = {"demo": prepare_project(
                db, user, "ML dataset - demo API", DEMO_SPEC, demo_url,
                {"auth_type": "bearer", "token": token},
            )}
            if args.petstore:
                projects["petstore"] = prepare_project(
                    db, user, "ML dataset - Petstore v3", PETSTORE_SPEC, PETSTORE_URL,
                    {"auth_type": "none"},
                )
            failures: list[str] = []
            for seed in range(1, args.seeds + 1):
                httpx.post(f"{demo_url}/__reset", timeout=5.0).raise_for_status()
                s = run_full_session(db, user, projects["demo"], seed)
                log(f"seed {seed:>2} demo     : {s['total']} tests, {s['passed']} passed, "
                    f"{s['failed']} failed, {s['no_response']} no response")
                if "petstore" in projects:
                    try:
                        s = run_full_session(db, user, projects["petstore"], seed)
                        log(f"seed {seed:>2} petstore : {s['total']} tests, {s['passed']} "
                            f"passed, {s['failed']} failed, {s['no_response']} no response")
                    except Exception as exc:  # live public server: tolerate and log
                        db.rollback()
                        failures.append(f"seed {seed}: {type(exc).__name__}: {exc}")
                        log(f"seed {seed:>2} petstore : FAILED ({type(exc).__name__}: {exc})")
            ids = {p.id: p.name for p in projects.values()}
            count = export_dataset(db, args.out, project_ids=list(ids))
        log(f"wrote {count} records to {args.out}")
        total = print_counts(args.out, ids)
        if failures:
            print(f"\nPetstore failures tolerated: {len(failures)}")
            for line in failures:
                print(f"  {line}")
        if total < TARGET_RECORDS:
            print(f"\nWARNING: {total} records, below the target of {TARGET_RECORDS}.")
    finally:
        if proc is not None:
            proc.terminate()
            proc.wait(timeout=10)

    # CON-9 safety check: the plaintext credential must never appear in the dataset.
    if token and token in args.out.read_text(encoding="utf-8"):
        print("error: the plaintext demo token was found in the dataset", file=sys.stderr)
        return 1
    print("credential check: no plaintext token in the dataset")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
