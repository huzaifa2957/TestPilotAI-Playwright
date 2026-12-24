"""0005_test_session_warnings: user-facing run warnings on test_sessions (FR17.4).

If every LLM provider fails, the session completes with schema rules and stores the warning
"LLM unavailable: generation continued with schema rules", which M12 shows.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.add_column(
        "test_sessions",
        sa.Column("warnings", sa.JSON(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    """Revert this migration."""
    op.drop_column("test_sessions", "warnings")
