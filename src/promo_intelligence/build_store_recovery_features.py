"""Build past-only store-level features for the hurdle recovery experiment."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import RealDictCursor


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def sql_files(path: Path) -> list[Path]:
    files = sorted(path.glob("*.sql"))
    expected = ["00_drop_previous.sql", "01_store_features.sql", "02_validate.sql"]
    if [file.name for file in files] != expected:
        raise ValueError("Unexpected store-recovery SQL file set or order")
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
        "application_name": "promo_intelligence_store_recovery_features",
    }


def build(args: argparse.Namespace) -> dict[str, Any]:
    files = sql_files(args.sql_dir)
    if args.dry_run:
        return {"sql_files": [str(file.resolve()) for file in files]}
    started = time.perf_counter()
    connection = psycopg2.connect(**connection_kwargs(args))
    connection.autocommit = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '10s'")
            cursor.execute("SET LOCAL statement_timeout = 0")
            cursor.execute("SET LOCAL max_parallel_workers_per_gather = 0")
            cursor.execute("SET LOCAL work_mem = '8MB'")
            for file in files:
                cursor.execute(file.read_text(encoding="utf-8"))
        connection.commit()
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                "SELECT * FROM analytics.model_recovery_store_feature_validation"
            )
            audit = dict(cursor.fetchone())
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    return {**audit, "elapsed_seconds": round(time.perf_counter() - started, 3)}


def parse_args() -> argparse.Namespace:
    root = project_root()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sql-dir", type=Path, default=root / "sql" / "store_hurdle"
    )
    parser.add_argument("--dsn", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PGPORT", "5432")))
    parser.add_argument("--database", default=os.getenv("PGDATABASE", "dunnhumby"))
    parser.add_argument("--user", default=os.getenv("PGUSER", "admin"))
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> None:
    print(json.dumps(build(parse_args()), indent=2, default=str))


if __name__ == "__main__":
    main()
