"""Dataset aggregate: one labelled record per execution (FR17.5, Module 10)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.models.enums import OutcomeLabel, enum_column_type


class DatasetRecord(TimestampMixin, Base):
    """Pre-execution features plus the observed outcome label (2xx/4xx/5xx)."""

    __tablename__ = "dataset_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("test_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    execution_result_id: Mapped[int] = mapped_column(
        ForeignKey("execution_results.id", ondelete="CASCADE"), nullable=False, index=True
    )
    operation_key: Mapped[str] = mapped_column(String(2100), nullable=False)
    # Masked before storage (CON-9, SEC-5).
    features: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    label: Mapped[OutcomeLabel] = mapped_column(
        enum_column_type(OutcomeLabel, "label"), nullable=False
    )
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
