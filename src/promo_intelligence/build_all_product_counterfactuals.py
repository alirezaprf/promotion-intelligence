"""Build all-product WMA-8 counterfactuals for recorded media weeks."""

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
    expected = [
        "00_drop_previous.sql",
        "01_periods.sql",
        "02_predictions.sql",
        "03_diagnostics.sql",
        "03_validate.sql",
    ]
    if [file.name for file in files] != expected:
        raise ValueError("Unexpected all-product counterfactual SQL file set or order")
    return files


def load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    expected = {
        "build_name": "all_product_media_wma8_counterfactuals",
        "target_scope": "all_recorded_media_product_weeks_with_observed_sales_context",
        "history_window_observations": 8,
        "minimum_wma_history": 2,
        "washout_weeks": 2,
        "history_rule": (
            "prior_observed_nonpromotion_nonwashout_product_weeks_with_"
            "positive_sales_only"
        ),
        "promotion_rule": (
            "any_recorded_media_coupon_or_transaction_discount_signal"
        ),
        "wma_rule": "linear_weights_oldest_1_to_newest_n",
        "sparse_history_fallback": (
            "mean_of_available_positive_normal_history_when_exactly_one_exists"
        ),
        "zero_policy": (
            "exclude_zero_negative_and_missing_sales_from_counterfactual_history"
        ),
        "causal_claim": False,
    }
    for key, value in expected.items():
        if config.get(key) != value:
            raise ValueError(f"Unexpected all-product setting: {key}")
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
        "application_name": "promo_intelligence_all_product_counterfactuals",
    }


def create_config(connection: Any, config: dict[str, Any]) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE TEMP TABLE all_product_wma8_config (
                build_name text NOT NULL,
                target_scope text NOT NULL,
                history_window_observations integer NOT NULL,
                minimum_wma_history integer NOT NULL,
                washout_weeks integer NOT NULL,
                history_rule text NOT NULL,
                promotion_rule text NOT NULL,
                wma_rule text NOT NULL,
                sparse_history_fallback text NOT NULL,
                zero_policy text NOT NULL,
                causal_claim boolean NOT NULL
            ) ON COMMIT DROP
            """
        )
        cursor.execute(
            "INSERT INTO all_product_wma8_config VALUES "
            "(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            tuple(config.values()),
        )


def stable_hash(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def build(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config(args.config)
    files = sql_files(args.sql_dir)
    if args.dry_run:
        return {"config": config, "sql_files": [str(file.resolve()) for file in files]}

    started = time.perf_counter()
    connection = psycopg2.connect(**connection_kwargs(args))
    connection.autocommit = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '10s'")
            cursor.execute("SET LOCAL statement_timeout = 0")
            cursor.execute("SET LOCAL work_mem = '32MB'")
            cursor.execute(files[0].read_text(encoding="utf-8"))
        create_config(connection, config)
        with connection.cursor() as cursor:
            for file in files[1:]:
                cursor.execute(file.read_text(encoding="utf-8"))
        connection.commit()
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute("SELECT * FROM analytics.model_all_product_wma8_validation")
            validation = dict(cursor.fetchone())
            cursor.execute(
                "SELECT * FROM analytics.model_all_product_wma8_summary "
                "ORDER BY estimate_status"
            )
            status_summary = [dict(row) for row in cursor.fetchall()]
            cursor.execute(
                "SELECT cannibalization_status, count(*) AS episodes, "
                "count(potential_cannibalized_sales_value) AS estimated "
                "FROM analytics.model_all_product_episode_cannibalization "
                "GROUP BY cannibalization_status ORDER BY cannibalization_status"
            )
            cannibalization_summary = [dict(row) for row in cursor.fetchall()]
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    metadata = {
        "config": config,
        "validation": validation,
        "status_summary": status_summary,
        "cannibalization_summary": cannibalization_summary,
        "sql_sha256": {file.name: stable_hash(file.read_text()) for file in files},
        "method_label": "forecasted counterfactual",
        "causal_claim": False,
    }
    run_id = datetime.now(UTC).strftime("all-product-wma8-%Y%m%dT%H%M%SZ-")
    run_id += stable_hash(metadata)[:10]
    result = {
        "run_id": run_id,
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
        default=root / "configs" / "all_product_wma8_counterfactuals.json",
    )
    parser.add_argument(
        "--sql-dir",
        type=Path,
        default=root / "sql" / "all_product_counterfactuals",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=root / "artifacts" / "all_product_counterfactuals",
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
                "status_summary": result.get("status_summary"),
                "elapsed_seconds": result.get("elapsed_seconds"),
            },
            indent=2,
            default=str,
        )
    )


if __name__ == "__main__":
    main()
