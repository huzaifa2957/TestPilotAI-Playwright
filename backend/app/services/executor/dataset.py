"""Labelled ML dataset records and JSONL export (FR17.5, Module 10).

Every executed request that got a response adds one record: pre-execution features plus the
label (status class 2xx/4xx/5xx of the actual status). NO_RESPONSE results get no record.
Rule (FR17.5): credentials are masked before records are stored or exported.
"""

import json
from collections.abc import Collection
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import masking
from app.models.dataset import DatasetRecord
from app.models.enums import OutcomeLabel
from app.models.test_session import TestSession


def label_for(status: int | None) -> OutcomeLabel | None:
    """``2xx`` / ``4xx`` / ``5xx`` for a status; ``None`` (no record) for anything else."""
    if status is None:
        return None
    try:
        return OutcomeLabel(f"{status // 100}xx")
    except ValueError:
        return None


def export_dataset(
    db: Session, out_path: Path, project_ids: Collection[int] | None = None,
) -> int:
    """Write dataset records to ``out_path`` as JSON Lines; return the record count.

    ``project_ids`` limits the export to those projects' sessions (Module 10 generator);
    ``None`` exports every record. Each row carries its ``project_id`` (the record's source).
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    query = (
        select(DatasetRecord, TestSession.project_id)
        .join(TestSession, TestSession.id == DatasetRecord.session_id)
        .order_by(DatasetRecord.id)
    )
    if project_ids is not None:
        query = query.where(TestSession.project_id.in_(list(project_ids)))
    count = 0
    with out_path.open("w", encoding="utf-8", newline="\n") as fh:
        for rec, project_id in db.execute(query):
            row = {
                "id": rec.id,
                "session_id": rec.session_id,
                "project_id": project_id,
                "execution_result_id": rec.execution_result_id,
                "operation_key": rec.operation_key,
                "features": masking.mask_mapping(rec.features),
                "label": str(rec.label),
                "status_code": rec.status_code,
                "created_at": rec.created_at.isoformat() if rec.created_at else None,
            }
            fh.write(json.dumps(row, sort_keys=True) + "\n")
            count += 1
    return count
