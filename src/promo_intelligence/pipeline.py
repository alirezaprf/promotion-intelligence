"""Run the reviewed final analytical stages in dependency-safe order."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg2


EXPECTED_MODULES = [
    "promo_intelligence.build_subcommodity_baseline",
    "promo_intelligence.build_promotion_effects",
    "promo_intelligence.build_coupon_diagnostics",
    "promo_intelligence.build_cannibalization",
    "promo_intelligence.build_scorecards",
]
REQUIRED_UPSTREAM_RELATIONS = [
    "analytics.modeling_panel_labeled",
    "analytics.model_features_weekly",
    "analytics.model_recovery_product_week",
    "analytics.model_recovery_baseline_predictions",
    "analytics.model_week_fold_assignments",
    "analytics.model_backtest_folds",
    "analytics.enrich_campaign_households",
    "analytics.enrich_campaign_coupon_products",
    "analytics.enrich_active_campaign_matches",
    "analytics.enrich_coupon_campaign_matches",
    "analytics.enrich_redemption_event_candidates",
]


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_config(path: Path, root: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    if config.get("pipeline_name") != "promotion_intelligence_mvp":
        raise ValueError("Unexpected pipeline name")
    if config.get("modules") != EXPECTED_MODULES:
        raise ValueError("Final pipeline modules or order changed")
    output = Path(config["metadata_json"])
    if output.is_absolute() or ".." in output.parts:
        raise ValueError("Pipeline metadata must remain inside the project")
    config["metadata_json"] = root / output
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
        "application_name": "promo_intelligence_final_pipeline",
    }


def cleanup(connection: Any, sql_path: Path) -> None:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '10s'")
            cursor.execute(sql_path.read_text(encoding="utf-8"))
        connection.commit()
    except Exception:
        connection.rollback()
        raise


def validate_upstream(connection: Any) -> None:
    """Fail before cleanup when the prepared analytical foundation is missing."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT required.relation "
            "FROM unnest(%s::text[]) AS required(relation) "
            "WHERE to_regclass(required.relation) IS NULL "
            "ORDER BY required.relation",
            (REQUIRED_UPSTREAM_RELATIONS,),
        )
        missing = [row[0] for row in cursor.fetchall()]
    if missing:
        raise RuntimeError(f"Missing required upstream relations: {missing}")


def run(args: argparse.Namespace) -> dict[str, Any]:
    root = project_root()
    config = load_config(args.config, root)
    cleanup_sql = root / "sql" / "final_pipeline" / "00_drop_downstream.sql"
    if args.dry_run:
        return {
            "pipeline_name": config["pipeline_name"],
            "cleanup_sql": str(cleanup_sql.resolve()),
            "modules": config["modules"],
            "dry_run": True,
        }
    started = time.perf_counter()
    stages = []
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(root / "src")
    current_stage = "preflight_cleanup"
    try:
        connection = psycopg2.connect(**connection_kwargs(args))
        try:
            validate_upstream(connection)
            cleanup(connection, cleanup_sql)
        finally:
            connection.close()
        for module in config["modules"]:
            current_stage = module
            stage_started = time.perf_counter()
            command = [sys.executable, "-m", module]
            if args.dsn:
                environment["DATABASE_URL"] = args.dsn
            else:
                command.extend(
                    [
                        "--host",
                        args.host,
                        "--port",
                        str(args.port),
                        "--database",
                        args.database,
                        "--user",
                        args.user,
                    ]
                )
            completed = subprocess.run(
                command,
                cwd=root,
                env=environment,
                check=True,
                capture_output=True,
                text=True,
            )
            stages.append(
                {
                    "module": module,
                    "runtime_seconds": round(
                        time.perf_counter() - stage_started, 3
                    ),
                    "stdout": completed.stdout.strip(),
                }
            )
    except Exception as exc:
        failed = {
            "pipeline_name": config["pipeline_name"],
            "status": "FAILED",
            "created_at": datetime.now(UTC).isoformat(),
            "failed_stage": current_stage,
            "completed_stages": stages,
            "error_type": type(exc).__name__,
            "recovery": "Fix the reported stage and rerun the same pipeline command",
            "elapsed_seconds": round(time.perf_counter() - started, 3),
            "raw_data_loaded_into_python": False,
        }
        config["metadata_json"].parent.mkdir(parents=True, exist_ok=True)
        config["metadata_json"].write_text(
            json.dumps(failed, indent=2), encoding="utf-8"
        )
        raise RuntimeError(
            f"Final pipeline failed at {current_stage}; see pipeline metadata"
        ) from exc
    metadata = {
        "pipeline_name": config["pipeline_name"],
        "status": "COMPLETE",
        "created_at": datetime.now(UTC).isoformat(),
        "cleanup_sql": str(cleanup_sql.resolve()),
        "cleanup_sql_sha256": hashlib.sha256(cleanup_sql.read_bytes()).hexdigest(),
        "stages": stages,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "raw_data_loaded_into_python": False,
    }
    config["metadata_json"].parent.mkdir(parents=True, exist_ok=True)
    config["metadata_json"].write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    return metadata


def parse_args() -> argparse.Namespace:
    root = project_root()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=root / "configs" / "default.yaml")
    parser.add_argument("--dsn", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PGPORT", "5432")))
    parser.add_argument("--database", default=os.getenv("PGDATABASE", "dunnhumby"))
    parser.add_argument("--user", default=os.getenv("PGUSER", "admin"))
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> None:
    print(json.dumps(run(parse_args()), indent=2, default=str))


if __name__ == "__main__":
    main()
