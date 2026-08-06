"""Build and select the independent sub-commodity-week median baseline."""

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
    expected = ["00_drop_previous.sql", "01_baseline.sql", "02_validate.sql"]
    if [file.name for file in files] != expected:
        raise ValueError("Unexpected sub-commodity SQL file set or order")
    return files


def load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    if config.get("grain") != "sub_commodity_week_known_media":
        raise ValueError("Sub-commodity grain must remain explicit")
    if config.get("validation_folds") != ["validation_1", "validation_2"]:
        raise ValueError("Sub-commodity selection must use validation folds only")
    windows = config.get("candidate_windows")
    if windows != [4, 8, 13] or config.get("minimum_history") != 2:
        raise ValueError("Unexpected sub-commodity baseline candidates")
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
        "application_name": "promo_intelligence_subcommodity_baseline",
    }


def _create_config(connection: Any, config: dict[str, Any]) -> None:
    acceptance = config["acceptance"]
    with connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE TABLE analytics.model_subcommodity_config (
                grain text NOT NULL,
                candidate_windows integer[] NOT NULL,
                minimum_history integer NOT NULL,
                validation_folds text[] NOT NULL,
                minimum_coverage double precision NOT NULL,
                maximum_wape double precision NOT NULL,
                maximum_absolute_bias double precision NOT NULL
            )
            """
        )
        cursor.execute(
            """
            INSERT INTO analytics.model_subcommodity_config VALUES (
                %s, %s, %s, %s, %s, %s, %s
            )
            """,
            (
                config["grain"],
                config["candidate_windows"],
                config["minimum_history"],
                config["validation_folds"],
                acceptance["minimum_coverage"],
                acceptance["maximum_wape"],
                acceptance["maximum_absolute_bias"],
            ),
        )


def _hash_payload(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config(args.config)
    files = sql_files(args.sql_dir)
    if args.dry_run:
        return {
            "config": config,
            "sql_files": [str(file.resolve()) for file in files],
            "audit_only_weeks_used_for_selection": False,
        }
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
            cursor.execute("SELECT * FROM analytics.model_subcommodity_validation")
            validation = dict(cursor.fetchone())
            cursor.execute(
                "SELECT * FROM analytics.model_subcommodity_selection ORDER BY candidate_rank"
            )
            selection = [dict(row) for row in cursor.fetchall()]
            cursor.execute(
                "SELECT * FROM analytics.model_subcommodity_metrics "
                "ORDER BY fold_id, window_weeks"
            )
            metrics = [dict(row) for row in cursor.fetchall()]
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    metadata = {
        "config": config,
        "validation": validation,
        "selection": selection,
        "metrics": metrics,
        "sql_sha256": {
            file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in files
        },
        "audit_only_weeks_used_for_selection": False,
        "target": "weekly sub-commodity revenue across reporting known-media stores",
        "missing_policy": "absent sub-commodity weeks are excluded, not zero",
        "method": "forecasted counterfactual baseline",
    }
    run_id = datetime.now(UTC).strftime("subcommodity-%Y%m%dT%H%M%SZ-")
    run_id += _hash_payload(metadata)[:10]
    result = {
        "run_id": run_id,
        "dataset_version": _hash_payload(
            {"validation": validation, "metrics": metrics}
        ),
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
        "--config",
        type=Path,
        default=root / "configs" / "subcommodity_baseline.json",
    )
    parser.add_argument(
        "--sql-dir", type=Path, default=root / "sql" / "subcommodity"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=root / "artifacts" / "model_recovery" / "subcommodity",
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
    selected = next(
        (row for row in result.get("selection", []) if row["is_selected"]), None
    )
    print(
        json.dumps(
            {
                "run_id": result.get("run_id"),
                "selected_window": selected["window_weeks"] if selected else None,
                "elapsed_seconds": result.get("elapsed_seconds"),
                "audit_only_weeks_used_for_selection": result[
                    "audit_only_weeks_used_for_selection"
                ],
            },
            indent=2,
            default=str,
        )
    )


if __name__ == "__main__":
    main()
