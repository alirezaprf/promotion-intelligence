"""Build the descriptive household coupon campaign funnel in PostgreSQL."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import RealDictCursor


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def sql_files(path: Path) -> list[Path]:
    files = sorted(path.glob("*.sql"))
    expected = ["00_drop_previous.sql", "01_funnel.sql", "02_validate.sql"]
    if [file.name for file in files] != expected:
        raise ValueError("Unexpected coupon-diagnostic SQL file set or order")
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
        "application_name": "promo_intelligence_coupon_diagnostics",
    }


def _hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()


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
            cursor.execute("SELECT * FROM analytics.model_coupon_diagnostic_validation")
            validation = dict(cursor.fetchone())
            cursor.execute(
                """
                SELECT funnel_status, count(*) AS campaigns,
                       sum(targeted_households) AS targeted_households,
                       sum(confident_redemption_events) AS confident_events
                FROM analytics.model_coupon_campaign_funnel
                GROUP BY funnel_status
                ORDER BY funnel_status
                """
            )
            status_summary = [dict(row) for row in cursor.fetchall()]
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    metadata = {
        "validation": validation,
        "status_summary": status_summary,
        "sql_sha256": {
            file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in files
        },
        "analysis_status": "descriptive coupon funnel; not causal lift",
        "redemption_policy": (
            "confident only for a single candidate line or a single discounted "
            "candidate line; ambiguous and unmatched remain separate"
        ),
        "media_effects_joined": False,
    }
    run_id = datetime.now(UTC).strftime("coupon-funnel-%Y%m%dT%H%M%SZ-")
    run_id += _hash(metadata)[:10]
    result = {
        "run_id": run_id,
        "dataset_version": _hash(validation),
        **metadata,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
    }
    run_dir = args.output_dir / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "run.json").write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8"
    )
    return result


def parse_args() -> argparse.Namespace:
    root = project_root()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sql-dir", type=Path, default=root / "sql" / "coupon_diagnostics"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=root / "artifacts" / "coupon_diagnostics",
    )
    parser.add_argument("--dsn", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PGPORT", "5432")))
    parser.add_argument("--database", default=os.getenv("PGDATABASE", "dunnhumby"))
    parser.add_argument("--user", default=os.getenv("PGUSER", "admin"))
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> None:
    result = build(parse_args())
    print(
        json.dumps(
            {
                "run_id": result.get("run_id"),
                "validation": result.get("validation"),
                "elapsed_seconds": result.get("elapsed_seconds"),
            },
            indent=2,
            default=str,
        )
    )


if __name__ == "__main__":
    main()
