"""0001_initial_schema: the 10 domain tables of TestPilot AI (Prompt 02, INFRA).

Generated with `alembic revision --autogenerate` against an empty database, then reviewed.
In-scope tables only: no findings, load results, reports, recommendations, admin,
bandit state or code-coverage tables (see docs/CONTEXT.md).

Revision ID: 0001
Revises: (none)
Create Date: 2026-12-09 23:48:47.946887
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration."""
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("failed_login_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("email = lower(email)", name=op.f("ck_users_email_lowercase")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )
    op.create_table(
        "projects",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("environment_name", sa.String(length=60), nullable=True),
        sa.Column("base_url", sa.String(length=2048), nullable=True),
        sa.Column(
            "auth_type",
            sa.Enum(
                "none",
                "bearer",
                "api_key",
                "basic",
                name="auth_type",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="none",
            nullable=False,
        ),
        sa.Column(
            "auth_location",
            sa.Enum(
                "header",
                "query",
                name="auth_location",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column("auth_param_name", sa.String(length=120), nullable=True),
        sa.Column("auth_secret_encrypted", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name=op.f("fk_projects_owner_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_projects")),
        sa.UniqueConstraint("owner_id", "name", name=op.f("uq_projects_owner_id_name")),
    )
    op.create_index(op.f("ix_projects_owner_id"), "projects", ["owner_id"], unique=False)
    op.create_table(
        "specifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column(
            "spec_format",
            sa.Enum(
                "openapi3",
                "swagger2",
                "unknown",
                name="spec_format",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="unknown",
            nullable=False,
        ),
        sa.Column("raw_content", sa.Text(), nullable=False),
        sa.Column("normalized", sa.JSON(), nullable=True),
        sa.Column("is_valid", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("errors", sa.JSON(), nullable=False),
        sa.Column("paths_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("operations_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("uploaded_by", sa.Integer(), nullable=True),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_specifications_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["users.id"],
            name=op.f("fk_specifications_uploaded_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_specifications")),
    )
    op.create_index(
        op.f("ix_specifications_project_id"), "specifications", ["project_id"], unique=False
    )
    op.create_index(
        op.f("ix_specifications_uploaded_by"), "specifications", ["uploaded_by"], unique=False
    )
    op.create_table(
        "operations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("specification_id", sa.Integer(), nullable=False),
        sa.Column("operation_key", sa.String(length=2100), nullable=False),
        sa.Column("method", sa.String(length=10), nullable=False),
        sa.Column("path", sa.String(length=2048), nullable=False),
        sa.Column("operation_id_text", sa.String(length=255), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("security", sa.JSON(), nullable=True),
        sa.Column("request_body_schema", sa.JSON(), nullable=True),
        sa.Column("responses", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["specification_id"],
            ["specifications.id"],
            name=op.f("fk_operations_specification_id_specifications"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_operations")),
        sa.UniqueConstraint(
            "specification_id",
            "operation_key",
            name=op.f("uq_operations_specification_id_operation_key"),
        ),
    )
    op.create_index(
        op.f("ix_operations_specification_id"), "operations", ["specification_id"], unique=False
    )
    op.create_table(
        "test_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("specification_id", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
                "ready",
                "running",
                "completed",
                "failed",
                name="status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            server_default="ready",
            nullable=False,
        ),
        sa.Column("scope", sa.JSON(), nullable=False),
        sa.Column("categories", sa.JSON(), nullable=False),
        sa.Column("strategies", sa.JSON(), nullable=False),
        sa.Column("authorization_confirmed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("authorization_confirmed_by", sa.Integer(), nullable=True),
        sa.Column("authorization_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("execution_log", sa.JSON(), nullable=False),
        sa.Column("resource_pool", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["authorization_confirmed_by"],
            ["users.id"],
            name=op.f("fk_test_sessions_authorization_confirmed_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_test_sessions_created_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name=op.f("fk_test_sessions_project_id_projects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["specification_id"],
            ["specifications.id"],
            name=op.f("fk_test_sessions_specification_id_specifications"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_test_sessions")),
    )
    op.create_index(
        op.f("ix_test_sessions_authorization_confirmed_by"),
        "test_sessions",
        ["authorization_confirmed_by"],
        unique=False,
    )
    op.create_index(
        op.f("ix_test_sessions_created_by"), "test_sessions", ["created_by"], unique=False
    )
    op.create_index(
        op.f("ix_test_sessions_project_id"), "test_sessions", ["project_id"], unique=False
    )
    op.create_index(
        op.f("ix_test_sessions_specification_id"),
        "test_sessions",
        ["specification_id"],
        unique=False,
    )
    op.create_table(
        "dependencies",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("specification_id", sa.Integer(), nullable=False),
        sa.Column("producer_operation_id", sa.Integer(), nullable=False),
        sa.Column("consumer_operation_id", sa.Integer(), nullable=False),
        sa.Column("producer_field", sa.String(length=255), nullable=True),
        sa.Column("consumer_field", sa.String(length=255), nullable=True),
        sa.Column(
            "consumer_location",
            sa.Enum(
                "path",
                "query",
                "header",
                "cookie",
                "body",
                name="consumer_location",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=True,
        ),
        sa.Column(
            "kind",
            sa.Enum(
                "data", "auth", name="kind", native_enum=False, create_constraint=True, length=32
            ),
            nullable=False,
        ),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("is_broken", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "confidence >= 0 AND confidence <= 1", name=op.f("ck_dependencies_confidence_range")
        ),
        sa.ForeignKeyConstraint(
            ["consumer_operation_id"],
            ["operations.id"],
            name=op.f("fk_dependencies_consumer_operation_id_operations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["producer_operation_id"],
            ["operations.id"],
            name=op.f("fk_dependencies_producer_operation_id_operations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["specification_id"],
            ["specifications.id"],
            name=op.f("fk_dependencies_specification_id_specifications"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dependencies")),
    )
    op.create_index(
        op.f("ix_dependencies_consumer_operation_id"),
        "dependencies",
        ["consumer_operation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_dependencies_producer_operation_id"),
        "dependencies",
        ["producer_operation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_dependencies_specification_id"), "dependencies", ["specification_id"], unique=False
    )
    op.create_table(
        "parameters",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("operation_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column(
            "location",
            sa.Enum(
                "path",
                "query",
                "header",
                "cookie",
                "body",
                name="location",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("required", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("schema", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["operation_id"],
            ["operations.id"],
            name=op.f("fk_parameters_operation_id_operations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parameters")),
    )
    op.create_index(
        op.f("ix_parameters_operation_id"), "parameters", ["operation_id"], unique=False
    )
    op.create_table(
        "test_cases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("operation_id", sa.Integer(), nullable=False),
        sa.Column(
            "category",
            sa.Enum(
                "positive",
                "negative",
                "boundary",
                "multi_step",
                name="category",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("rule", sa.Text(), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("request", sa.JSON(), nullable=False),
        sa.Column("steps", sa.JSON(), nullable=True),
        sa.Column("expected", sa.JSON(), nullable=False),
        sa.Column("partitions", sa.JSON(), nullable=False),
        sa.Column("strategy", sa.String(length=40), server_default="schema_rules", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["operation_id"],
            ["operations.id"],
            name=op.f("fk_test_cases_operation_id_operations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["test_sessions.id"],
            name=op.f("fk_test_cases_session_id_test_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_test_cases")),
    )
    op.create_index(
        op.f("ix_test_cases_operation_id"), "test_cases", ["operation_id"], unique=False
    )
    op.create_index(op.f("ix_test_cases_session_id"), "test_cases", ["session_id"], unique=False)
    op.create_table(
        "execution_results",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("test_case_id", sa.Integer(), nullable=False),
        sa.Column("operation_id", sa.Integer(), nullable=False),
        sa.Column("step_index", sa.Integer(), server_default="0", nullable=False),
        sa.Column("request", sa.JSON(), nullable=False),
        sa.Column("response", sa.JSON(), nullable=True),
        sa.Column("assertions", sa.JSON(), nullable=False),
        sa.Column(
            "verdict",
            sa.Enum(
                "PASS",
                "FAIL",
                "NO_RESPONSE",
                name="verdict",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("verdict_reason", sa.Text(), nullable=True),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["operation_id"],
            ["operations.id"],
            name=op.f("fk_execution_results_operation_id_operations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["test_sessions.id"],
            name=op.f("fk_execution_results_session_id_test_sessions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["test_case_id"],
            ["test_cases.id"],
            name=op.f("fk_execution_results_test_case_id_test_cases"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_execution_results")),
    )
    op.create_index(
        op.f("ix_execution_results_operation_id"),
        "execution_results",
        ["operation_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_execution_results_session_id"), "execution_results", ["session_id"], unique=False
    )
    op.create_index(
        op.f("ix_execution_results_test_case_id"),
        "execution_results",
        ["test_case_id"],
        unique=False,
    )
    op.create_table(
        "dataset_records",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("execution_result_id", sa.Integer(), nullable=False),
        sa.Column("operation_key", sa.String(length=2100), nullable=False),
        sa.Column("features", sa.JSON(), nullable=False),
        sa.Column(
            "label",
            sa.Enum(
                "2xx",
                "4xx",
                "5xx",
                name="label",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["execution_result_id"],
            ["execution_results.id"],
            name=op.f("fk_dataset_records_execution_result_id_execution_results"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["test_sessions.id"],
            name=op.f("fk_dataset_records_session_id_test_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dataset_records")),
    )
    op.create_index(
        op.f("ix_dataset_records_execution_result_id"),
        "dataset_records",
        ["execution_result_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_dataset_records_session_id"), "dataset_records", ["session_id"], unique=False
    )


def downgrade() -> None:
    """Revert this migration."""
    op.drop_index(op.f("ix_dataset_records_session_id"), table_name="dataset_records")
    op.drop_index(op.f("ix_dataset_records_execution_result_id"), table_name="dataset_records")
    op.drop_table("dataset_records")
    op.drop_index(op.f("ix_execution_results_test_case_id"), table_name="execution_results")
    op.drop_index(op.f("ix_execution_results_session_id"), table_name="execution_results")
    op.drop_index(op.f("ix_execution_results_operation_id"), table_name="execution_results")
    op.drop_table("execution_results")
    op.drop_index(op.f("ix_test_cases_session_id"), table_name="test_cases")
    op.drop_index(op.f("ix_test_cases_operation_id"), table_name="test_cases")
    op.drop_table("test_cases")
    op.drop_index(op.f("ix_parameters_operation_id"), table_name="parameters")
    op.drop_table("parameters")
    op.drop_index(op.f("ix_dependencies_specification_id"), table_name="dependencies")
    op.drop_index(op.f("ix_dependencies_producer_operation_id"), table_name="dependencies")
    op.drop_index(op.f("ix_dependencies_consumer_operation_id"), table_name="dependencies")
    op.drop_table("dependencies")
    op.drop_index(op.f("ix_test_sessions_specification_id"), table_name="test_sessions")
    op.drop_index(op.f("ix_test_sessions_project_id"), table_name="test_sessions")
    op.drop_index(op.f("ix_test_sessions_created_by"), table_name="test_sessions")
    op.drop_index(op.f("ix_test_sessions_authorization_confirmed_by"), table_name="test_sessions")
    op.drop_table("test_sessions")
    op.drop_index(op.f("ix_operations_specification_id"), table_name="operations")
    op.drop_table("operations")
    op.drop_index(op.f("ix_specifications_uploaded_by"), table_name="specifications")
    op.drop_index(op.f("ix_specifications_project_id"), table_name="specifications")
    op.drop_table("specifications")
    op.drop_index(op.f("ix_projects_owner_id"), table_name="projects")
    op.drop_table("projects")
    op.drop_table("users")
