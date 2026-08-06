"""Build copilot-ready scorecards and export the cached hackathon report."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import psycopg2
from psycopg2.extras import RealDictCursor

from promo_intelligence.reporting import render_report


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def sql_files(path: Path) -> list[Path]:
    files = sorted(path.glob("*.sql"))
    expected = ["00_drop_previous.sql", "01_scorecards.sql", "02_validate.sql"]
    if [file.name for file in files] != expected:
        raise ValueError("Unexpected scorecard SQL file set or order")
    return files


def load_config(path: Path, root: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(config.get("top_n"), int) or not 1 <= config["top_n"] <= 50:
        raise ValueError("top_n must be between 1 and 50")
    for key in ("scorecard_csv", "coupon_csv", "report_markdown", "metadata_json"):
        value = Path(config[key])
        if value.is_absolute() or ".." in value.parts:
            raise ValueError(f"{key} must remain inside the project")
        config[key] = root / value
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
        "application_name": "promo_intelligence_scorecards",
    }


def _hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()


def _fetch_frame(connection: Any, query: str) -> pd.DataFrame:
    with connection.cursor() as cursor:
        cursor.execute(query)
        columns = [description.name for description in cursor.description]
        return pd.DataFrame.from_records(cursor.fetchall(), columns=columns)


def build(args: argparse.Namespace) -> dict[str, Any]:
    root = project_root()
    config = load_config(args.config, root)
    files = sql_files(args.sql_dir)
    if args.dry_run:
        return {
            "sql_files": [str(file.resolve()) for file in files],
            "top_n": config["top_n"],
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
            for file in files:
                cursor.execute(file.read_text(encoding="utf-8"))
        connection.commit()
        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute("SELECT * FROM analytics.model_scorecard_validation")
            validation = dict(cursor.fetchone())
            cursor.execute(
                """
                SELECT count(*) AS campaigns,
                       sum(targeted_households) AS targeted_households,
                       sum(reached_households) AS reached_households,
                       sum(eligible_product_purchasing_households)
                           AS eligible_households,
                       sum(confident_redemption_events) AS confident_events,
                       sum(ambiguous_redemption_events) AS ambiguous_events,
                       sum(unmatched_redemption_events) AS unmatched_events
                FROM analytics.model_coupon_campaign_funnel
                """
            )
            coupon_summary = dict(cursor.fetchone())
            cursor.execute(
                """
                SELECT count(*) FILTER (
                           WHERE cannibalization_status
                               = 'ESTIMABLE_POTENTIAL_CANNIBALIZATION'
                       ) AS estimable_episodes,
                       count(*) FILTER (
                           WHERE potential_cannibalized_revenue > 0
                       ) AS positive_offset_episodes,
                       sum(potential_cannibalized_revenue)
                           AS potential_offset
                FROM analytics.model_cannibalization_episode_diagnostics
                """
            )
            cannibalization_summary = dict(cursor.fetchone())
        scorecards = _fetch_frame(
            connection,
            "SELECT * FROM analytics.model_media_episode_scorecards "
            "ORDER BY product_media_episode_id",
        )
        coupon_frame = _fetch_frame(
            connection,
            "SELECT * FROM analytics.model_coupon_campaign_funnel ORDER BY campaign",
        )
    finally:
        connection.close()
    eligible = scorecards.loc[scorecards["rank_eligible"]].copy()
    top_positive = eligible.sort_values(
        "forecasted_incremental_revenue", ascending=False
    )
    top_negative = eligible.sort_values(
        "forecasted_incremental_revenue", ascending=True
    )
    report = render_report(
        validation,
        top_positive,
        top_negative,
        coupon_summary,
        cannibalization_summary,
        config["top_n"],
    )
    config["scorecard_csv"].parent.mkdir(parents=True, exist_ok=True)
    config["coupon_csv"].parent.mkdir(parents=True, exist_ok=True)
    config["report_markdown"].parent.mkdir(parents=True, exist_ok=True)
    scorecards.to_csv(config["scorecard_csv"], index=False)
    coupon_frame.to_csv(config["coupon_csv"], index=False)
    config["report_markdown"].write_text(report, encoding="utf-8")
    metadata = {
        "validation": validation,
        "coupon_summary": coupon_summary,
        "cannibalization_summary": cannibalization_summary,
        "config": {
            "top_n": config["top_n"],
            "scorecard_csv": str(config["scorecard_csv"].resolve()),
            "coupon_csv": str(config["coupon_csv"].resolve()),
            "report_markdown": str(config["report_markdown"].resolve()),
        },
        "sql_sha256": {f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in files},
        "causal_claim": False,
        "profit_roi_available": False,
    }
    run_id = datetime.now(UTC).strftime("scorecards-%Y%m%dT%H%M%SZ-")
    run_id += _hash(metadata)[:10]
    result = {
        "run_id": run_id,
        "dataset_version": _hash(validation),
        **metadata,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
    }
    config["metadata_json"].parent.mkdir(parents=True, exist_ok=True)
    config["metadata_json"].write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8"
    )
    return result


def parse_args() -> argparse.Namespace:
    root = project_root()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=root / "configs" / "scorecards.json"
    )
    parser.add_argument("--sql-dir", type=Path, default=root / "sql" / "scorecards")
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
