"""Build indirect sub-commodity cannibalization diagnostics in PostgreSQL."""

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
    expected = ["00_drop_previous.sql", "01_diagnostics.sql", "02_validate.sql"]
    if [file.name for file in files] != expected:
        raise ValueError("Unexpected cannibalization SQL file set or order")
    return files


def load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    required_true = (
        "require_full_product_coverage",
        "require_full_category_coverage",
        "require_single_promoted_product",
        "include_media_washout",
    )
    if config.get("product_grain") != "product_week_known_media":
        raise ValueError("Unexpected product grain")
    if config.get("category_grain") != "sub_commodity_week_known_media":
        raise ValueError("Unexpected category grain")
    if config.get("analysis_label") != "potential_cannibalization":
        raise ValueError("Cannibalization label must remain qualified")
    if not all(config.get(key) is True for key in required_true):
        raise ValueError("MVP cannibalization safeguards must remain enabled")
    return config


def connection_kwargs(args: argparse.Namespace) -> dict[str, Any]:
    if args.dsn:
        return {"dsn": args.dsn}
    return {
        "host": args.host,
        "port": args.port,
        "dbname": args.database,
        "user": args.user,
        "password": os.getenv("PGPASSWORD"),
        "application_name": "promo_intelligence_cannibalization",
    }


def _create_config(connection: Any, config: dict[str, Any]) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE TABLE analytics.model_cannibalization_config (
                product_grain text NOT NULL,
                category_grain text NOT NULL,
                require_full_product_coverage boolean NOT NULL,
                require_full_category_coverage boolean NOT NULL,
                require_single_promoted_product boolean NOT NULL,
                include_media_washout boolean NOT NULL,
                analysis_label text NOT NULL
            )
            """
        )
        cursor.execute(
            "INSERT INTO analytics.model_cannibalization_config "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                config["product_grain"],
                config["category_grain"],
                config["require_full_product_coverage"],
                config["require_full_category_coverage"],
                config["require_single_promoted_product"],
                config["include_media_washout"],
                config["analysis_label"],
            ),
        )


def _hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()


def build(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config(args.config)
    files = sql_files(args.sql_dir)
    if args.dry_run:
        return {"config": config, "sql_files": [str(f.resolve()) for f in files]}
    started = time.perf_counter()
    connection = psycopg2.connect(**connection_kwargs(args))
    connection.autocommit = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '10s'")
            cursor.execute("SET LOCAL statement_timeout = 0")
            cursor.execute("SET LOCAL max_parallel_workers_per_gather = 0")
            cursor.execute("SET LOCAL work_mem = '8MB'")
            cursor.execute(files[0].read_text(encoding="utf-8"))
        _create_config(connection, config)
        with connection.cursor() as cursor:
            for file in files[1:]:
                cursor.execute(file.read_text(encoding="utf-8"))
        connection.commit()
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute("SELECT * FROM analytics.model_cannibalization_validation")
            validation = dict(cursor.fetchone())
            cursor.execute(
                """
                SELECT cannibalization_status, count(*) AS episodes,
                       sum(potential_cannibalized_revenue)
                           AS potential_cannibalized_revenue
                FROM analytics.model_cannibalization_episode_diagnostics
                GROUP BY cannibalization_status
                ORDER BY cannibalization_status
                """
            )
            status_summary = [dict(row) for row in cursor.fetchall()]
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    metadata = {
        "config": config,
        "validation": validation,
        "status_summary": status_summary,
        "sql_sha256": {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
        "causal_claim": False,
        "interpretation": (
            "difference between promoted-product residual and net sub-commodity "
            "residual; may reflect model mismatch or availability, not substitution"
        ),
    }
    run_id = datetime.now(UTC).strftime("cannibalization-%Y%m%dT%H%M%SZ-")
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
        "--config", type=Path, default=root / "configs" / "cannibalization.json"
    )
    parser.add_argument(
        "--sql-dir", type=Path, default=root / "sql" / "cannibalization"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=root / "artifacts" / "cannibalization",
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
