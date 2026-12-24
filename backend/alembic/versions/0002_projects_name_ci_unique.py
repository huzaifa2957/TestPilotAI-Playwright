"""0002_projects_name_ci_unique: case-insensitive project-name uniqueness per user (FR3.2).

Adds a functional unique index on (owner_id, lower(name)). The original
uq_projects_owner_id_name constraint is kept (ATC-02 checks it; it is implied by this index).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_index(
        "uq_projects_owner_id_lower_name",
        "projects",
        ["owner_id", sa.text("lower(name)")],
        unique=True,
    )


def downgrade() -> None:
    """Revert this migration."""
    op.drop_index("uq_projects_owner_id_lower_name", table_name="projects")
