"""Specification aggregate: spec, operations, parameters, dependencies (FR4.x, FR5.x)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import DependencyKind, ParamLocation, SpecFormat, enum_column_type

if TYPE_CHECKING:
    from app.models.project import Project


class Specification(TimestampMixin, Base):
    """An uploaded OpenAPI 3.x / Swagger 2.0 document (FR4.1, FR4.2, FR17.1)."""

    __tablename__ = "specifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    spec_format: Mapped[SpecFormat] = mapped_column(
        enum_column_type(SpecFormat, "spec_format"),
        nullable=False,
        default=SpecFormat.UNKNOWN,
        server_default=SpecFormat.UNKNOWN.value,
    )
    raw_content: Mapped[str] = mapped_column(Text, nullable=False)
    normalized: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    is_valid: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    errors: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    paths_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    operations_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    uploaded_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    project: Mapped[Project] = relationship(back_populates="specifications")
    operations: Mapped[list[Operation]] = relationship(
        back_populates="specification", cascade="all, delete-orphan", passive_deletes=True
    )
    dependencies: Mapped[list[Dependency]] = relationship(
        back_populates="specification", cascade="all, delete-orphan", passive_deletes=True
    )


class Operation(TimestampMixin, Base):
    """One HTTP operation extracted from a specification, e.g. "POST /books"."""

    __tablename__ = "operations"
    __table_args__ = (UniqueConstraint("specification_id", "operation_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    specification_id: Mapped[int] = mapped_column(
        ForeignKey("specifications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    operation_key: Mapped[str] = mapped_column(String(2100), nullable=False)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(2048), nullable=False)
    operation_id_text: Mapped[str | None] = mapped_column(String(255))
    summary: Mapped[str | None] = mapped_column(Text)
    tags: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    security: Mapped[list[Any] | None] = mapped_column(JSON)
    request_body_schema: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    responses: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    specification: Mapped[Specification] = relationship(back_populates="operations")
    parameters: Mapped[list[Parameter]] = relationship(
        back_populates="operation", cascade="all, delete-orphan", passive_deletes=True
    )


class Parameter(TimestampMixin, Base):
    """A parameter of an operation (path/query/header/cookie/body)."""

    __tablename__ = "parameters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    operation_id: Mapped[int] = mapped_column(
        ForeignKey("operations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[ParamLocation] = mapped_column(
        enum_column_type(ParamLocation, "location"), nullable=False
    )
    required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # Attribute `schema_` maps to column "schema" (avoids shadowing BaseModel-style names).
    schema_: Mapped[dict[str, Any] | None] = mapped_column("schema", JSON)

    operation: Mapped[Operation] = relationship(back_populates="parameters")


class Dependency(TimestampMixin, Base):
    """A producer -> consumer edge of the Operation Dependency Graph (FR5.1, FR5.2)."""

    __tablename__ = "dependencies"
    __table_args__ = (
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence_range"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    specification_id: Mapped[int] = mapped_column(
        ForeignKey("specifications.id", ondelete="CASCADE"), nullable=False, index=True
    )
    producer_operation_id: Mapped[int] = mapped_column(
        ForeignKey("operations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    consumer_operation_id: Mapped[int] = mapped_column(
        ForeignKey("operations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    producer_field: Mapped[str | None] = mapped_column(String(255))
    consumer_field: Mapped[str | None] = mapped_column(String(255))
    consumer_location: Mapped[ParamLocation | None] = mapped_column(
        enum_column_type(ParamLocation, "consumer_location")
    )
    kind: Mapped[DependencyKind] = mapped_column(
        enum_column_type(DependencyKind, "kind"), nullable=False
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    # True when this edge was removed to break a cycle (FR5.3).
    is_broken: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )

    specification: Mapped[Specification] = relationship(back_populates="dependencies")
    producer: Mapped[Operation] = relationship(foreign_keys=[producer_operation_id])
    consumer: Mapped[Operation] = relationship(foreign_keys=[consumer_operation_id])
