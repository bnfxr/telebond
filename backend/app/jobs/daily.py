"""Daily ingestion entrypoint.

Usage:
    python -m app.jobs.daily --source fixtures
    python -m app.jobs.daily --source ecb
    python -m app.jobs.daily --source official
    python -m app.jobs.daily --source official --since 2001-01-01
"""

from __future__ import annotations

import argparse
from datetime import date

from ..config import settings
from ..db import SessionLocal, init_db
from ..seed import seed_demo
from ..sources import ecb, official


def run(
    source: str | None = None,
    reset: bool = False,
    months: int | None = None,
    since: date | None = None,
) -> int:
    source = (source or settings.data_source).lower()
    init_db()
    with SessionLocal() as db:
        if source == "fixtures":
            stats = seed_demo(db, reset=reset)
            return stats.get("quotes", 0) + stats.get("curve_points", 0)

        if source == "ecb":
            return ecb.run(db, months=months or 24)

        if source == "official":
            return official.run(db, months=months or 15, start_date=since)

        raise ValueError(f"Unknown source: {source}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run TeleBond daily ingestion")
    parser.add_argument(
        "--source", default=None, help="fixtures | ecb | official"
    )
    parser.add_argument("--reset", action="store_true", help="reset fixtures first")
    parser.add_argument(
        "--months",
        type=int,
        default=None,
        help="trailing months to ingest (default: 15 for official, 24 for ecb)",
    )
    parser.add_argument(
        "--since",
        type=str,
        default=None,
        help="ISO start date for historical backfill (e.g. 2001-01-01)",
    )
    args = parser.parse_args()
    since_date = date.fromisoformat(args.since) if args.since else None
    rows = run(
        source=args.source,
        reset=args.reset,
        months=args.months,
        since=since_date,
    )
    print(f"ingestion complete: {rows} rows")


if __name__ == "__main__":
    main()
