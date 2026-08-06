"""Build frozen product-week promotion effects and empirical intervals."""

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
        "01_counterfactuals.sql",
        "02_effects.sql",
        "03_validate.sql",
    ]
    if [file.name for file in files] != expected:
        raise ValueError("Unexpected promotion-effect SQL file set or order")
    return files


def load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    expected = {
        "grain": "product_week_known_media",
        "method": "rolling_median_13_product_week",
        "history_window_weeks": 13,
        "minimum_history": 2,
        "calibration_folds": ["validation_1", "validation_2"],
        "washout_weeks": 2,
    }
    for key, value in expected.items():
        if config.get(key) != value:
            raise ValueError(f"Unexpected promotion-effect setting: {key}")
    lower = config.get("residual_lower_quantile")
    upper = config.get("residual_upper_quantile")
    if not 0 < lower < upper < 1:
        raise ValueError("Residual quantiles must be ordered inside (0, 1)")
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
        "application_name": "promo_intelligence_promotion_effects",
    }


def _create_config(connection: Any, config: dict[str, Any]) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE TABLE analytics.model_promotion_effect_config (
                grain text NOT NULL,
                method text NOT NULL,
                history_window_weeks integer NOT NULL,
                minimum_history integer NOT NULL,
                residual_lower_quantile double precision NOT NULL,
                residual_upper_quantile double precision NOT NULL,
                calibration_folds text[] NOT NULL,
                washout_weeks integer NOT NULL
            )
            """
        )
        cursor.execute(
            "INSERT INTO analytics.model_promotion_effect_config "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (
                config["grain"],
                config["method"],
                config["history_window_weeks"],
                config["minimum_history"],
                config["residual_lower_quantile"],
                config["residual_upper_quantile"],
                config["calibration_folds"],
                config["washout_weeks"],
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
            cursor.execute("SELECT * FROM analytics.model_promotion_effect_validation")
            validation = dict(cursor.fetchone())
            cursor.execute(
                "SELECT * FROM analytics.model_product_week_residual_calibration"
            )
            calibration = dict(cursor.fetchone())
            cursor.execute(
                """
                SELECT estimate_status, count(*) AS episodes,
                       sum(forecasted_incremental_revenue)
                           AS forecasted_incremental_revenue
                FROM analytics.model_product_media_episode_effects
                GROUP BY estimate_status
                ORDER BY estimate_status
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
        "calibration": calibration,
        "status_summary": status_summary,
        "sql_sha256": {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
        "method_label": "forecasted counterfactual",
        "causal_claim": False,
        "economics_available": ["incremental_revenue"],
        "economics_unavailable": [
            "unit_margin",
            "campaign_cost",
            "incremental_profit",
            "roi",
        ],
    }
    run_id = datetime.now(UTC).strftime("promotion-effects-%Y%m%dT%H%M%SZ-")
    run_id += _hash(metadata)[:10]
    result = {
        "run_id": run_id,
        "dataset_version": _hash(
            {"validation": validation, "calibration": calibration}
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
        "--config", type=Path, default=root / "configs" / "promotion_effects.json"
    )
    parser.add_argument("--sql-dir", type=Path, default=root / "sql" / "effects")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=root / "artifacts" / "promotion_effects",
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
