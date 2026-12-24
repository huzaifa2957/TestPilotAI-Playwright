"""Test-session aggregate: session, test cases, execution results (FR6.x, FR7.x)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import SessionStatus, TestCategory, Verdict, enum_column_type

if TYPE_CHECKING:
    from app.models.project import Project


class TestSession(TimestampMixin, Base):
    """A configured test run over one specification (FR6.1, FR6.7)."""

    __test__ = False  # not a pytest test class
    __tablename__ = "test_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    specification_id: Mapped[int] = mapped_column(
        ForeignKey("specifications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[SessionStatus] = mapped_column(
        enum_column_type(SessionStatus, "status"),
        nullable=False,
        default=SessionStatus.READY,
        server_default=SessionStatus.READY.value,
    )
    scope: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    categories: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    strategies: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    # Generator seed, so a run is reproducible from the stored row (FR6.4).
    seed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # Authorization confirmation with user and time (CON-8, SEC-9).
    authorization_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    authorization_confirmed_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    authorization_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    execution_log: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    # User-facing run warnings, e.g. "LLM unavailable" (FR17.4); shown on M12.
    warnings: Mapped[list[Any]] = mapped_column(
        JSON, nullable=False, default=list, server_default="[]"
    )
    # Masked snapshot of the resource pool (FR5.4, SEC-5).
    resource_pool: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    project: Mapped[Project] = relationship(back_populates="test_sessions")
    test_cases: Mapped[list[TestCase]] = relationship(
        back_populates="session", cascade="all, delete-orphan", passive_deletes=True
    )
    execution_results: Mapped[list[ExecutionResult]] = relationship(
        back_populates="session", cascade="all, delete-orphan", passive_deletes=True
    )


class TestCase(TimestampMixin, Base):
    """A generated test case for one target operation (FR6.3, FR6.4)."""

    __test__ = False  # not a pytest test class
    __tablename__ = "test_cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("test_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    operation_id: Mapped[int] = mapped_column(
        ForeignKey("operations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category: Mapped[TestCategory] = mapped_column(
        enum_column_type(TestCategory, "category"), nullable=False
    )
    rule: Mapped[str | None] = mapped_column(Text)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    request: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    steps: Mapped[list[Any] | None] = mapped_column(JSON)
    expected: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    partitions: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    strategy: Mapped[str] = mapped_column(
        String(40), nullable=False, default="schema_rules", server_default="schema_rules"
    )
    # Test-level outcome after execution (FR7.1, FR7.2); NULL until the case has run.
    verdict: Mapped[Verdict | None] = mapped_column(enum_column_type(Verdict, "verdict"))
    verdict_reason: Mapped[str | None] = mapped_column(Text)

    session: Mapped[TestSession] = relationship(back_populates="test_cases")
    execution_results: Mapped[list[ExecutionResult]] = relationship(
        back_populates="test_case", cascade="all, delete-orphan", passive_deletes=True
    )


class ExecutionResult(TimestampMixin, Base):
    """The outcome of one executed request/step with masked evidence (FR7.1-FR7.4)."""

    __tablename__ = "execution_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("test_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    test_case_id: Mapped[int] = mapped_column(
        ForeignKey("test_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    operation_id: Mapped[int] = mapped_column(
        ForeignKey("operations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    step_index: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # Masked before storage (CON-9, SEC-5).
    request: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    response: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    assertions: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    verdict: Mapped[Verdict] = mapped_column(enum_column_type(Verdict, "verdict"), nullable=False)
    verdict_reason: Mapped[str | None] = mapped_column(Text)
    status_code: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[float | None] = mapped_column(Float)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    session: Mapped[TestSession] = relationship(back_populates="execution_results")
    test_case: Mapped[TestCase] = relationship(back_populates="execution_results")
