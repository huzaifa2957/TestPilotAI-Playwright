"""Project aggregate: workspace entry plus target-API configuration (FR3.x, FR4.3, FR4.4)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.enums import AuthLocation, AuthType, enum_column_type

if TYPE_CHECKING:
    from app.models.specification import Specification
    from app.models.test_session import TestSession
    from app.models.user import User


class Project(TimestampMixin, Base):
    """A user's project; each user sees only their own projects (SEC-2)."""

    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("owner_id", "name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    environment_name: Mapped[str | None] = mapped_column(String(60))
    base_url: Mapped[str | None] = mapped_column(String(2048))
    auth_type: Mapped[AuthType] = mapped_column(
        enum_column_type(AuthType, "auth_type"),
        nullable=False,
        default=AuthType.NONE,
        server_default=AuthType.NONE.value,
    )
    auth_location: Mapped[AuthLocation | None] = mapped_column(
        enum_column_type(AuthLocation, "auth_location")
    )
    auth_param_name: Mapped[str | None] = mapped_column(String(120))
    # Fernet ciphertext only, never plaintext (CON-9, SEC-4).
    auth_secret_encrypted: Mapped[str | None] = mapped_column(Text)

    owner: Mapped[User] = relationship(back_populates="projects")
    specifications: Mapped[list[Specification]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    test_sessions: Mapped[list[TestSession]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )


# FR3.2: project names are unique per user, case-insensitively (functional unique index).
Index(
    "uq_projects_owner_id_lower_name",
    Project.owner_id,
    func.lower(Project.name),
    unique=True,
)
