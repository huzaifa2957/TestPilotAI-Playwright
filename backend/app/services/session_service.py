"""Test-session domain logic: scope, categories, strategy, authorization (FR6.1, FR6.3, FR6.4, FR6.7).

Rules:
- FR6.7 / CON-8: a session cannot start without the user's confirmation of ownership of, or
  authorization to test, the target API. SEC-9: the confirmation is stored with the user and
  the time. It is checked when the session is created, again when it is run (defence in
  depth), and once more inside ``executor.service.run_session_cases``.
- FR6.4: at least one generation strategy must be enabled: ``schema_rules`` and/or ``llm``.
- FR17.4: LLM requests go through the Gemini -> Groq fallback chain (retry with back-off,
  CI-4). If every provider fails, the run continues with schema rules (also for an
  llm-only session), the session log gets the WARNING :data:`LLM_UNAVAILABLE`, and the
  session summary lists it under ``warnings`` (shown on M12). A session never stops
  because of an LLM failure.
- FR6.1: the scope is a non-empty list of known operation keys or one known call sequence.

Execution is synchronous (DECISIONS.md, Prompt 11): ``run_session`` returns when the run is
finished.
"""

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock, masking
from app.core.config import get_settings
from app.models.enums import SessionStatus
from app.models.project import Project
from app.models.specification import Specification
from app.models.test_session import TestSession
from app.models.user import User
from app.schemas.sessions import SessionCreate
from app.services.executor import service as execution_service
from app.services.generator.llm import provider as llm_provider
from app.services.generator.llm.llm_strategy import generate_llm_cases
from app.services.generator.llm.provider import LLMError
from app.services.generator.models import TestCaseSpec
from app.services.generator.persistence import save_test_cases
from app.services.generator.service import AVAILABLE_STRATEGIES, LLM, generate
from app.services.odg.sequences import CallSequence, all_sequences
from app.services.odg.service import session_dag
from app.services.parser.normalizer import NormalizedSpec
from app.services.parser.service import get_active_specification

AUTHORIZATION_NOT_CONFIRMED = "authorization_not_confirmed"
NO_VALID_SPECIFICATION = "no_valid_specification"
BASE_URL_MISSING = "base_url_missing"
EMPTY_OR_UNKNOWN_SCOPE = "empty_or_unknown_scope"
NO_GENERATION_STRATEGY = "no_generation_strategy"
LLM_UNAVAILABLE = "LLM unavailable: generation continued with schema rules"
SCHEMA_RULES = "schema_rules"

logger = logging.getLogger(__name__)


class SessionRuleError(Exception):
    """A session start rule failed (FR6.4, FR6.7, CON-8); ``reasons`` lists every failed rule."""

    def __init__(self, reasons: tuple[str, ...]) -> None:
        super().__init__(", ".join(reasons))
        self.reasons = reasons


class SessionStateError(Exception):
    """The session cannot run in its current state (already run, or a stored rule fails)."""

    def __init__(self, message: str, reasons: tuple[str, ...] = ()) -> None:
        super().__init__(message)
        self.message = message
        self.reasons = reasons


# --- Pure decision ---------------------------------------------------------------------------


def can_start_session(
    confirmed: bool,
    has_active_spec: bool,
    base_url_set: bool,
    scope_valid: bool,
    strategy_enabled: bool,
) -> tuple[bool, tuple[str, ...]]:
    """Decide whether a session may start (FR6.7, CON-8, FR6.4, FR6.1). Pure function.

    Returns ``(allowed, reasons)``, where ``reasons`` lists **every** failed rule in this
    fixed order: authorization_not_confirmed, no_valid_specification, base_url_missing,
    empty_or_unknown_scope, no_generation_strategy. The scope can only be checked against a
    specification, so ``scope_valid`` is ignored when there is no active spec.
    """
    reasons: list[str] = []
    if not confirmed:
        reasons.append(AUTHORIZATION_NOT_CONFIRMED)
    if not has_active_spec:
        reasons.append(NO_VALID_SPECIFICATION)
    if not base_url_set:
        reasons.append(BASE_URL_MISSING)
    if has_active_spec and not scope_valid:
        reasons.append(EMPTY_OR_UNKNOWN_SCOPE)
    if not strategy_enabled:
        reasons.append(NO_GENERATION_STRATEGY)
    return not reasons, tuple(reasons)


# --- Scope helpers ---------------------------------------------------------------------------


def _normalized(spec: Specification) -> NormalizedSpec:
    return NormalizedSpec.model_validate(spec.normalized or {})


def _find_sequence(db: Session, spec: Specification, sequence_id: str) -> CallSequence | None:
    return next((s for s in all_sequences(session_dag(db, spec)) if s.id == sequence_id), None)


def _scope_valid(db: Session, spec: Specification, scope: dict[str, Any]) -> bool:
    """True for a non-empty list of known operation keys or a known sequence id (FR6.1)."""
    keys = scope.get("operation_keys")
    if keys is not None:
        known = {op.key for op in _normalized(spec).operations}
        return bool(keys) and set(keys) <= known
    sequence_id = scope.get("sequence_id")
    return bool(sequence_id) and _find_sequence(db, spec, sequence_id) is not None


def _usable_spec(spec: Specification | None) -> bool:
    return spec is not None and spec.is_valid and spec.normalized is not None


# --- Create / run ----------------------------------------------------------------------------


def create_session(db: Session, user: User, project: Project, body: SessionCreate) -> TestSession:
    """Validate the request against the active spec and store a ``ready`` session.

    Stores the scope, categories, enabled strategies, seed and the authorization
    confirmation with the caller and the current time (FR6.7, SEC-9).

    Raises:
        SessionRuleError: with every failed rule (see :func:`can_start_session`).
    """
    spec = get_active_specification(db, project)
    scope = body.scope.model_dump(exclude_none=True)
    has_spec = _usable_spec(spec)
    allowed, reasons = can_start_session(
        confirmed=body.authorization_confirmed,
        has_active_spec=has_spec,
        base_url_set=bool(project.base_url),
        scope_valid=has_spec and _scope_valid(db, spec, scope),
        strategy_enabled=bool(body.strategies.enabled()),
    )
    if not allowed:
        raise SessionRuleError(reasons)
    assert spec is not None  # guaranteed by has_active_spec
    session = TestSession(
        project_id=project.id,
        specification_id=spec.id,
        created_by=user.id,
        status=SessionStatus.READY,
        scope=scope,
        categories=[str(c) for c in body.categories],
        strategies=body.strategies.enabled(),
        seed=body.seed,
        authorization_confirmed=True,
        authorization_confirmed_by=user.id,
        authorization_confirmed_at=clock.utcnow(),
    )
    db.add(session)
    db.commit()
    return session


def run_session(db: Session, session: TestSession) -> dict[str, Any]:
    """Generate the scoped cases, store them and execute them synchronously (FR6.x, FR7.x).

    Defence in depth: every start rule is checked again from the **stored** row before
    anything runs. Returns the FR7.1 summary plus ``session_id`` and ``status``.

    Raises:
        SessionStateError: the session is not ``ready``, or a stored rule fails (409).
    """
    if session.status is not SessionStatus.READY:
        raise SessionStateError(f"Session is {session.status}; only a ready session can run")
    project: Project = session.project
    spec = db.get(Specification, session.specification_id)
    has_spec = _usable_spec(spec)
    scope = dict(session.scope or {})
    allowed, reasons = can_start_session(
        confirmed=bool(
            session.authorization_confirmed
            and session.authorization_confirmed_by is not None
            and session.authorization_confirmed_at is not None
        ),
        has_active_spec=has_spec,
        base_url_set=bool(project.base_url),
        scope_valid=has_spec and _scope_valid(db, spec, scope),
        strategy_enabled=bool(AVAILABLE_STRATEGIES & set(session.strategies or [])),
    )
    if not allowed:
        raise SessionStateError("Session cannot start", reasons)
    assert spec is not None

    normalized = _normalized(spec)
    if "sequence_id" in scope:
        sequence = _find_sequence(db, spec, scope["sequence_id"])
        assert sequence is not None  # checked by _scope_valid
        operations = list(dict.fromkeys(step.operation for step in sequence.steps))
        sequence_ids: list[str] | None = [sequence.id]
    else:
        operations = list(scope["operation_keys"])
        sequence_ids = None
    cases = generate(
        normalized, operations_scope=operations, categories=session.categories,
        strategies=session.strategies, seed=session.seed, sequence_ids=sequence_ids,
    )
    notices: list[tuple[str, str]] = []
    warnings: list[str] = []
    if LLM in (session.strategies or []):
        llm_cases, notices, llm_failed = _llm_cases(normalized, operations, session)
        cases.extend(llm_cases)
        if llm_failed:
            warnings.append(LLM_UNAVAILABLE)
            if SCHEMA_RULES not in (session.strategies or []):
                # FR17.4: continue generation without the LLM (llm-only session).
                cases = generate(
                    normalized, operations_scope=operations, categories=session.categories,
                    strategies=[SCHEMA_RULES], seed=session.seed, sequence_ids=sequence_ids,
                )
    session.warnings = warnings
    save_test_cases(db, session.id, cases)
    execution_service.run_session_cases(db, session.id, notices=notices)
    return {
        **execution_service.get_summary(db, session),
        "session_id": session.id,
        "status": session.status,
    }


def _llm_cases(
    spec: NormalizedSpec, operations: list[str], session: TestSession,
) -> tuple[list[TestCaseSpec], list[tuple[str, str]], bool]:
    """LLM-assisted cases via the fallback chain (FR6.4, FR17.4).

    Returns ``(cases, log notices, failed)``. The notices are the chain's provider-switch
    events (INFO) and, when every provider failed, the :data:`LLM_UNAVAILABLE` WARNING. On a
    failure no LLM case is kept and ``failed`` is True; the caller continues with schema rules.
    """
    settings = get_settings()
    secrets = (settings.GEMINI_API_KEY, settings.GROQ_API_KEY)
    provider = llm_provider.get_llm_provider()
    cases: list[TestCaseSpec] = []
    failed = False
    try:
        cases = generate_llm_cases(
            spec, operations, session.categories, provider, seed=session.seed,
        )
    except LLMError as exc:
        failed = True
        logger.warning(
            "Session %s: LLM generation failed, continuing with schema-rule cases only: %s",
            session.id, masking.redact_secrets(str(exc), secrets),
        )
    notices: list[tuple[str, str]] = [
        ("INFO", masking.redact_secrets(event, secrets))
        for event in getattr(provider, "events", [])
    ]
    used = getattr(provider, "used", None)
    if used and not failed:
        notices.append(("INFO", f"LLM cases generated by {used}"))
    if failed:
        notices.append(("WARNING", LLM_UNAVAILABLE))
    return cases, notices, failed


# --- Reading ---------------------------------------------------------------------------------


def list_sessions(db: Session, project: Project) -> list[dict[str, Any]]:
    """The project's sessions, newest first, with their FR7.1 totals."""
    sessions = db.scalars(
        select(TestSession).where(TestSession.project_id == project.id)
        .order_by(TestSession.id.desc())
    )
    return [
        {
            "id": s.id, "status": s.status, "created_at": s.created_at,
            "totals": execution_service.get_summary(db, s),
        }
        for s in sessions
    ]


def session_detail(db: Session, session: TestSession) -> dict[str, Any]:
    """Scope, categories, strategies, confirmation user/time and totals (FR6.x, SEC-9)."""
    return {
        "id": session.id,
        "project_id": session.project_id,
        "specification_id": session.specification_id,
        "status": session.status,
        "scope": session.scope,
        "categories": session.categories,
        "strategies": session.strategies,
        "seed": session.seed,
        "authorization_confirmed": session.authorization_confirmed,
        "authorization_confirmed_by": session.authorization_confirmed_by,
        "authorization_confirmed_at": session.authorization_confirmed_at,
        "created_by": session.created_by,
        "created_at": session.created_at,
        "started_at": session.started_at,
        "finished_at": session.finished_at,
        "totals": execution_service.get_summary(db, session),
    }


def resource_pool(session: TestSession) -> dict[str, Any]:
    """Masked resource-pool snapshot stored by the last run (FR5.4, SEC-5); empty before."""
    return {"entries": list((session.resource_pool or {}).get("entries", []))}
