"""Build the scoped weekly modeling panel without training a model.

Large scans and calendar completion run inside PostgreSQL. Python fetches only
the final one-row audit summary.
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
CONFIG_FIELDS = (
    "min_week",
    "max_week",
    "ranking_end_week",
    "validation_1_start_week",
    "validation_1_end_week",
    "validation_2_start_week",
    "validation_2_end_week",
    "final_test_start_week",
    "final_test_end_week",
    "top_products",
)


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def default_sql_dir() -> Path:
    return project_root() / "sql" / "modeling"


def default_config_path() -> Path:
    return project_root() / "configs" / "modeling_panel.json"


def sql_files(sql_dir: Path) -> list[Path]:
    files = sorted(sql_dir.glob("*.sql"))
    if not files:
        raise FileNotFoundError(f"No SQL files found in {sql_dir}")
    return files


def load_settings(path: Path) -> dict[str, int]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    missing = [field for field in CONFIG_FIELDS if field not in raw]
    extra = sorted(set(raw) - set(CONFIG_FIELDS))
    if missing or extra:
        raise ValueError(f"Invalid modeling config; missing={missing}, extra={extra}")
    if any(
        isinstance(raw[field], bool) or not isinstance(raw[field], int)
        for field in CONFIG_FIELDS
    ):
        raise ValueError("All modeling config values must be integers")
    settings = {field: raw[field] for field in CONFIG_FIELDS}
    if (
        settings["min_week"] < 1
        or settings["max_week"] < settings["min_week"]
        or not settings["min_week"]
        <= settings["ranking_end_week"]
        <= settings["max_week"]
        or settings["validation_1_start_week"] != settings["ranking_end_week"] + 1
        or settings["validation_1_end_week"] < settings["validation_1_start_week"]
        or settings["validation_2_start_week"]
        != settings["validation_1_end_week"] + 1
        or settings["validation_2_end_week"] < settings["validation_2_start_week"]
        or settings["final_test_start_week"]
        != settings["validation_2_end_week"] + 1
        or settings["final_test_end_week"] != settings["max_week"]
        or settings["final_test_end_week"] < settings["final_test_start_week"]
        or settings["top_products"] < 1
    ):
        raise ValueError("Invalid modeling config ranges")
    return settings


def connection_kwargs(args: argparse.Namespace) -> dict[str, Any]:
    if args.dsn:
        return {"dsn": args.dsn}
    return {
        "host": args.host,
        "port": args.port,
        "dbname": args.database,
        "user": args.user,
        "password": os.getenv("PGPASSWORD"),
        "application_name": "promo_intelligence_modeling_panel",
    }


def build(args: argparse.Namespace) -> dict[str, Any]:
    if not MEMORY_SETTING.fullmatch(args.work_mem):
        raise ValueError("--work-mem must look like 8MB, 512MB, or 1GB")
    settings = load_settings(args.config)
    files = sql_files(args.sql_dir)
    if args.dry_run:
        return {"settings": settings, "sql_files": [str(path.resolve()) for path in files]}

    started = time.perf_counter()
    connection = psycopg2.connect(**connection_kwargs(args))
    connection.autocommit = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '10s'")
            cursor.execute("SET LOCAL statement_timeout = 0")
            cursor.execute("SET LOCAL max_parallel_workers_per_gather = 0")
            cursor.execute(f"SET LOCAL work_mem = '{args.work_mem}'")
            cursor.execute(
                """
                CREATE TEMP TABLE modeling_settings (
                    singleton boolean NOT NULL DEFAULT true CHECK (singleton),
                    min_week integer NOT NULL,
                    max_week integer NOT NULL,
                    ranking_end_week integer NOT NULL,
                    validation_1_start_week integer NOT NULL,
                    validation_1_end_week integer NOT NULL,
                    validation_2_start_week integer NOT NULL,
                    validation_2_end_week integer NOT NULL,
                    final_test_start_week integer NOT NULL,
                    final_test_end_week integer NOT NULL,
                    top_products integer NOT NULL
                ) ON COMMIT DROP
                """
            )
            cursor.execute(
                """
                INSERT INTO modeling_settings
                    (
                        min_week,
                        max_week,
                        ranking_end_week,
                        validation_1_start_week,
                        validation_1_end_week,
                        validation_2_start_week,
                        validation_2_end_week,
                        final_test_start_week,
                        final_test_end_week,
                        top_products
                    )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                tuple(settings[field] for field in CONFIG_FIELDS),
            )
            for path in files:
                step_started = time.perf_counter()
                print(f"Running {path.name}...", flush=True)
                cursor.execute(path.read_text(encoding="utf-8"))
                print(f"  completed in {time.perf_counter() - step_started:,.1f}s", flush=True)
        connection.commit()

        with connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute("SELECT * FROM analytics.modeling_panel_validation")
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
    parser.add_argument("--config", type=Path, default=default_config_path())
    parser.add_argument("--sql-dir", type=Path, default=default_sql_dir())
    parser.add_argument("--dsn", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PGPORT", "5432")))
    parser.add_argument("--database", default=os.getenv("PGDATABASE", "dunnhumby"))
    parser.add_argument("--user", default=os.getenv("PGUSER", "admin"))
    parser.add_argument("--work-mem", default="8MB")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        result = build(args)
    except Exception as error:
        print(f"Modeling panel build failed and was rolled back: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
