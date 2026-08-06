"""Build the PostgreSQL transaction-enrichment layer without loading facts locally.

The SQL files are executed in filename order inside one database transaction.
Only the final one-row validation result is fetched into Python.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import RealDictCursor


MEMORY_SETTING = re.compile(r"^[1-9][0-9]*(kB|MB|GB)$", re.IGNORECASE)


def default_sql_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "sql" / "enrichment"


def sql_files(sql_dir: Path) -> list[Path]:
    files = sorted(sql_dir.glob("*.sql"))
    if not files:
        raise FileNotFoundError(f"No SQL files found in {sql_dir}")
    return files


def connection_kwargs(args: argparse.Namespace) -> dict[str, Any]:
    if args.dsn:
        return {"dsn": args.dsn}
    return {
        "host": args.host,
        "port": args.port,
        "dbname": args.database,
        "user": args.user,
        "password": os.getenv("PGPASSWORD"),
        "application_name": "promo_intelligence_enrichment",
    }


def build(args: argparse.Namespace) -> dict[str, Any]:
    if not MEMORY_SETTING.fullmatch(args.work_mem):
        raise ValueError("--work-mem must look like 64MB, 512MB, or 1GB")
    files = sql_files(args.sql_dir)
    if args.dry_run:
        return {"sql_files": [str(path.resolve()) for path in files]}

    started = time.perf_counter()
    connection = psycopg2.connect(**connection_kwargs(args))
    connection.autocommit = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '10s'")
            cursor.execute("SET LOCAL statement_timeout = 0")
            cursor.execute("SET LOCAL max_parallel_workers_per_gather = 0")
            cursor.execute(f"SET LOCAL work_mem = '{args.work_mem}'")
            for path in files:
                step_started = time.perf_counter()
                print(f"Running {path.name}...", flush=True)
                cursor.execute(path.read_text(encoding="utf-8"))
                print(f"  completed in {time.perf_counter() - step_started:,.1f}s", flush=True)
        connection.commit()

        # Fetch one audit row only; no fact data is transferred to Python.
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute("SELECT * FROM analytics.enrichment_validation")
            audit = dict(cursor.fetchone())
        audit["elapsed_seconds"] = round(time.perf_counter() - started, 2)
        return audit
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dsn", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PGPORT", "5432")))
    parser.add_argument("--database", default=os.getenv("PGDATABASE", "dunnhumby"))
    parser.add_argument("--user", default=os.getenv("PGUSER", "admin"))
    parser.add_argument("--work-mem", default="16MB")
    parser.add_argument("--sql-dir", type=Path, default=default_sql_dir())
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        result = build(args)
    except Exception as error:
        print(f"Enrichment failed and was rolled back: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
