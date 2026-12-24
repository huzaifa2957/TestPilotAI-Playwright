"""Export all ML dataset records to JSON Lines (FR17.5, Module 10).

Usage (from the repo root, with the venv active):
    python scripts/export_dataset.py [--out ml/data/dataset.jsonl] [--project-id N ...]

Reads DATABASE_URL from the repo-root .env. Credentials are masked in every record.
"""

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.db.session import SessionLocal  # noqa: E402
from app.services.executor.dataset import export_dataset  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, export the dataset and print the record count."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "ml" / "data" / "dataset.jsonl")
    parser.add_argument("--project-id", type=int, action="append", dest="project_ids",
                        help="export only this project's records (repeatable)")
    args = parser.parse_args(argv)
    with SessionLocal() as db:
        count = export_dataset(db, args.out, project_ids=args.project_ids)
    print(f"wrote {count} records to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
