"""ATC-15 [FR17.1]: an invalid specification never replaces the last valid one."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.specification import Operation, Specification


def _operations(db: Session, spec_id: int) -> list[tuple[int, str]]:
    db.expire_all()
    return list(
        db.execute(
            select(Operation.id, Operation.operation_key)
            .where(Operation.specification_id == spec_id)
            .order_by(Operation.id)
        ).all()
    )


@pytest.mark.fr("FR17.1")
@pytest.mark.parametrize(
    ("existing", "new_file", "new_is_valid", "active_after", "explorer_status"),
    [
        pytest.param(None, "mini_openapi3.yaml", True, "new", 200, id="none+valid->new_active"),
        pytest.param(None, "invalid_missing_info.yaml", False, None, 409, id="none+invalid->none"),
        pytest.param(
            "petstore_v3.json", "mini_openapi3.yaml", True, "new", 200,
            id="valid+valid->new_active_old_inactive",
        ),
        pytest.param(
            "petstore_v3.json", "invalid_bad_ref.yaml", False, "old", 200,
            id="valid+invalid->old_still_active",
        ),
    ],
)
def test_ATC_15_invalid_spec_never_replaces_valid(
    client: TestClient,
    db: Session,
    auth_headers,
    new_project,
    upload_spec,
    existing: str | None,
    new_file: str,
    new_is_valid: bool,
    active_after: str | None,
    explorer_status: int,
) -> None:
    headers = auth_headers()
    pid = new_project(headers)

    old_id: int | None = None
    old_ops: list[tuple[int, str]] = []
    if existing:
        first = upload_spec(headers, pid, existing)
        assert first.status_code == 201
        old_id = first.json()["specification_id"]
        old_ops = _operations(db, old_id)

    response = upload_spec(headers, pid, new_file)
    assert response.status_code == (201 if new_is_valid else 422)

    db.expire_all()
    specs = db.scalars(
        select(Specification).where(Specification.project_id == pid).order_by(Specification.id)
    ).all()
    new_spec = specs[-1]
    assert new_spec.is_valid is new_is_valid  # every upload is stored
    active = [s.id for s in specs if s.is_active]

    if active_after == "new":
        assert active == [new_spec.id]
    elif active_after == "old":
        assert active == [old_id]
    else:
        assert active == []

    if old_id is not None:
        # The old spec's operations are never deleted or changed by a later upload.
        assert _operations(db, old_id) == old_ops
    if not new_is_valid:
        assert _operations(db, new_spec.id) == []

    explorer = client.get(f"/api/projects/{pid}/explorer", headers=headers)
    assert explorer.status_code == explorer_status
    if explorer_status == 409:
        assert explorer.json() == {"detail": "No valid specification"}
    else:
        expected_id = new_spec.id if active_after == "new" else old_id
        assert explorer.json()["specification_id"] == expected_id

    project = client.get(f"/api/projects/{pid}", headers=headers).json()
    assert project["status"] == ("no_spec" if active_after is None else "spec_valid")
