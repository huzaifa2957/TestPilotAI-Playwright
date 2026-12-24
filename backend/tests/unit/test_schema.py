"""ATC-02 [INFRA]: initial Alembic migration creates exactly the 10 domain tables."""

import pytest
from sqlalchemy import Engine, inspect

EXPECTED_TABLES = {
    "users",
    "projects",
    "specifications",
    "operations",
    "parameters",
    "dependencies",
    "test_sessions",
    "test_cases",
    "execution_results",
    "dataset_records",
}


@pytest.mark.fr("INFRA")
def test_ATC_02_migration_creates_all_tables(migrated_engine: Engine) -> None:
    inspector = inspect(migrated_engine)

    # Exactly the 10 domain tables plus Alembic's bookkeeping table; no out-of-scope tables.
    assert set(inspector.get_table_names()) == EXPECTED_TABLES | {"alembic_version"}

    user_uniques = [uc["column_names"] for uc in inspector.get_unique_constraints("users")]
    assert ["email"] in user_uniques

    project_uniques = [
        sorted(uc["column_names"]) for uc in inspector.get_unique_constraints("projects")
    ]
    assert sorted(["owner_id", "name"]) in project_uniques
