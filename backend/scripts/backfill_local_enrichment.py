#!/usr/bin/env python3
"""
Backfill structured job fields from saved descriptions (local-only, no HTTP).

Usage:
  cd backend && source venv/bin/activate
  python scripts/backfill_local_enrichment.py --dry-run
  python scripts/backfill_local_enrichment.py --dry-run --json
  python scripts/backfill_local_enrichment.py --apply   # only after reviewing dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Allow running as `python scripts/backfill_local_enrichment.py` from backend/
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.models.database import SessionLocal, init_db  # noqa: E402
from app.services.job_enrichment_service import backfill_local_enrichment  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Preview changes without writing (default)",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Persist local enrichment fills",
    )
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--source", type=str, default=None)
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print the report as JSON only on stdout (no prose prefix)",
    )
    args = parser.parse_args(argv)
    dry_run = not args.apply

    init_db()
    db = SessionLocal()
    try:
        report = backfill_local_enrichment(
            db,
            dry_run=dry_run,
            limit=args.limit,
            source=args.source,
        )
    finally:
        db.close()

    if args.json:
        # stdout must be parseable by json.load / jq — no human summary mixed in
        print(json.dumps(report, indent=2, default=str))
        return 0

    update_key = "would_update" if dry_run else "updated"
    print(
        f"mode={'dry-run' if dry_run else 'apply'} "
        f"processed={report['processed']} "
        f"{update_key}={report.get(update_key, 0)} "
        f"skipped={report.get('skipped_no_changes', 0)}"
    )
    for job in report["jobs"]:
        fields = job.get("fields_to_update") or {}
        if not fields:
            continue
        field_names = ", ".join(fields.keys())
        print(
            f"  id={job['job_id']} source={job['source']} "
            f"title={job['title']!r:.60} -> {field_names}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
