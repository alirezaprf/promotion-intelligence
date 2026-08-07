"""Evaluate positive-observed-sales SMA, WMA, and EMA counterfactual baselines."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import Json, RealDictCursor, execute_values

GRAINS = ("product_week_known_media", "product_store_week_all")
METHODS = ("sma", "wma", "ema")
WINDOWS = (4, 8, 13)
VALIDATION_FOLDS = ("validation_1", "validation_2")


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def sql_files(path: Path) -> list[Path]:
    files = sorted(path.glob("*.sql"))
    expected = [
        "00_drop_previous.sql",
        "01_predictions.sql",
        "02_metrics.sql",
        "03_validate.sql",
    ]
    if [file.name for file in files] != expected:
        raise ValueError("Unexpected observed-average SQL file set or order")
    return files


def load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    expected = {
        "experiment_name": "positive_observed_sales_averages",
        "validation_folds": list(VALIDATION_FOLDS),
        "grains": list(GRAINS),
        "methods": list(METHODS),
        "windows": list(WINDOWS),
        "minimum_history": 2,
        "history_rule": "prior_fully_normal_positive_observed_sales_only",
        "target_rule": "fully_normal_positive_observed_sales_only",
        "wma_rule": "linear_weights_oldest_1_to_newest_n",
        "ema_rule": "normalized_exponential_weights_alpha_2_over_window_plus_1",
    }
    for key, value in expected.items():
        if config.get(key) != value:
            raise ValueError(f"Unexpected observed-average setting: {key}")
    acceptance = config.get("acceptance", {})
    if not (
        0 < acceptance.get("minimum_coverage_each_fold", 0) <= 1
        and acceptance.get("maximum_wape_each_fold", 0) > 0
        and acceptance.get("maximum_absolute_bias_each_fold", 0) > 0
    ):
        raise ValueError("Invalid observed-average acceptance settings")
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
        "application_name": "promo_intelligence_observed_average_evaluation",
    }


def stable_hash(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def create_settings(connection: Any, config: dict[str, Any]) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE TEMP TABLE observed_average_config (
                experiment_name text NOT NULL,
                validation_folds text[] NOT NULL,
                minimum_history integer NOT NULL,
                history_rule text NOT NULL,
                target_rule text NOT NULL,
                wma_rule text NOT NULL,
                ema_rule text NOT NULL,
                acceptance jsonb NOT NULL
            ) ON COMMIT DROP
            """
        )
        cursor.execute(
            "INSERT INTO observed_average_config VALUES "
            "(%s, %s, %s, %s, %s, %s, %s, %s)",
            (
                config["experiment_name"],
                config["validation_folds"],
                config["minimum_history"],
                config["history_rule"],
                config["target_rule"],
                config["wma_rule"],
                config["ema_rule"],
                Json(config["acceptance"]),
            ),
        )
        cursor.execute(
            """
            CREATE TEMP TABLE observed_average_candidates (
                grain text NOT NULL,
                method text NOT NULL,
                window_weeks integer NOT NULL,
                minimum_history integer NOT NULL
            ) ON COMMIT DROP
            """
        )
        rows = [
            (grain, method, window, config["minimum_history"])
            for grain in config["grains"]
            for method in config["methods"]
            for window in config["windows"]
        ]
        execute_values(
            cursor,
            "INSERT INTO observed_average_candidates VALUES %s",
            rows,
        )


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config(args.config)
    files = sql_files(args.sql_dir)
    if args.dry_run:
        return {
            "config": config,
            "sql_files": [str(file.resolve()) for file in files],
        }
    started = time.perf_counter()
    connection = psycopg2.connect(**connection_kwargs(args))
    connection.autocommit = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '10s'")
            cursor.execute("SET LOCAL statement_timeout = 0")
            cursor.execute("SET LOCAL work_mem = '16MB'")
            cursor.execute(files[0].read_text(encoding="utf-8"))
        create_settings(connection, config)
        with connection.cursor() as cursor:
            for file in files[1:]:
                cursor.execute(file.read_text(encoding="utf-8"))
        connection.commit()
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(
                """
                SELECT * FROM analytics.exp_observed_average_metrics
                ORDER BY grain, candidate_name, fold_id
                """
            )
            fold_metrics = [dict(row) for row in cursor.fetchall()]
            cursor.execute(
                """
                SELECT * FROM analytics.exp_observed_average_pooled_metrics
                ORDER BY grain, wape, candidate_name
                """
            )
            pooled_metrics = [dict(row) for row in cursor.fetchall()]
            cursor.execute(
                """
                SELECT * FROM analytics.exp_observed_average_common_metrics
                ORDER BY grain, candidate_name, compared_model
                """
            )
            common_metrics = [dict(row) for row in cursor.fetchall()]
            cursor.execute(
                """
                SELECT * FROM analytics.exp_observed_average_selection
                ORDER BY grain, candidate_rank
                """
            )
            selection = [dict(row) for row in cursor.fetchall()]
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()

    metadata = {
        "config": config,
        "fold_metrics": fold_metrics,
        "pooled_metrics": pooled_metrics,
        "common_metrics": common_metrics,
        "selection": selection,
        "estimand": "positive weekly sales amount conditional on an observed sale",
        "zero_policy": "zero and missing sales are excluded from history and targets",
        "causal_claim": False,
        "audit_only_weeks_accessed": False,
        "sql_sha256": {file.name: stable_hash(file.read_text()) for file in files},
    }
    run_id = datetime.now(UTC).strftime("observed-averages-%Y%m%dT%H%M%SZ-")
    run_id += stable_hash(metadata)[:10]
    run_dir = args.output_dir / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    result = {
        "run_id": run_id,
        **metadata,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
    }
    (run_dir / "run.json").write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8"
    )
    write_csv(run_dir / "fold_metrics.csv", fold_metrics)
    write_csv(run_dir / "pooled_metrics.csv", pooled_metrics)
    write_csv(run_dir / "common_metrics.csv", common_metrics)
    write_csv(run_dir / "selection.csv", selection)
    return result


def parse_args() -> argparse.Namespace:
    root = project_root()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=root / "configs" / "observed_sales_averages.json",
    )
    parser.add_argument(
        "--sql-dir", type=Path, default=root / "sql" / "observed_averages"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=root / "artifacts" / "observed_sales_averages",
    )
    parser.add_argument("--dsn", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PGPORT", "5432")))
    parser.add_argument("--database", default=os.getenv("PGDATABASE", "dunnhumby"))
    parser.add_argument("--user", default=os.getenv("PGUSER", "admin"))
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> None:
    result = run(parse_args())
    winners = [row for row in result.get("selection", []) if row["is_selected"]]
    print(
        json.dumps(
            {
                "run_id": result.get("run_id"),
                "winners": winners,
                "elapsed_seconds": result.get("elapsed_seconds"),
            },
            indent=2,
            default=str,
        )
    )


if __name__ == "__main__":
    main()
