"""0003_test_case_verdict: test-level verdict on test_cases (FR7.1, FR7.2).

A multi-step test has one execution_results row per step; its overall verdict (FAIL if any
step failed, reason of the first failing step) is stored on the test case.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.add_column("test_cases", sa.Column("verdict", sa.String(32), nullable=True))
    op.add_column("test_cases", sa.Column("verdict_reason", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_test_cases_verdict", "test_cases",
        "verdict IN ('PASS', 'FAIL', 'NO_RESPONSE')",
    )


def downgrade() -> None:
    """Revert this migration."""
    op.drop_constraint("ck_test_cases_verdict", "test_cases", type_="check")
    op.drop_column("test_cases", "verdict_reason")
    op.drop_column("test_cases", "verdict")
