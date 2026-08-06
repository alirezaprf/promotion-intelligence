"""Create the small copilot contracts and its read-only database role."""

from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg2
from psycopg2 import sql

from promo_intelligence.copilot import load_env

ROOT = Path(__file__).resolve().parents[2]
APPROVED_RELATIONS = (
    "copilot_data_overview",
    "copilot_product_catalog",
    "copilot_product_week_sales",
    "copilot_store_week_sales",
    "copilot_hierarchy_week_sales",
    "copilot_media_product_week",
    "copilot_media_episode_weeks",
    "copilot_media_episode_summary",
    "copilot_coupon_campaign_summary",
    "copilot_demographic_week_sales",
)


def required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value or value.startswith("your_"):
        raise RuntimeError(f"Set {name} in .env")
    return value


def main() -> None:
    load_env()
    role = required("COPILOT_DB_USER")
    if role != "copilot_readonly":
        raise RuntimeError("COPILOT_DB_USER must be copilot_readonly for this MVP")
    connection = psycopg2.connect(
        host=required("ADMIN_DB_HOST"),
        port=int(required("ADMIN_DB_PORT")),
        dbname=required("ADMIN_DB_NAME"),
        user=required("ADMIN_DB_USER"),
        password=required("ADMIN_DB_PASSWORD"),
        application_name="promotion_copilot_setup",
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL lock_timeout = '10s'")
            cursor.execute("SET LOCAL work_mem = '8MB'")
            cursor.execute((ROOT / "sql/copilot/01_contracts.sql").read_text())
            cursor.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
            role_exists = cursor.fetchone() is not None
            command = "ALTER ROLE {}" if role_exists else "CREATE ROLE {}"
            cursor.execute(
                sql.SQL(command + " LOGIN PASSWORD %s NOSUPERUSER NOCREATEDB "
                        "NOCREATEROLE NOINHERIT NOBYPASSRLS").format(
                    sql.Identifier(role)
                ),
                (required("COPILOT_DB_PASSWORD"),),
            )
            cursor.execute(
                sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(
                    sql.Identifier(role)
                )
            )
            cursor.execute(
                sql.SQL("ALTER ROLE {} SET statement_timeout = '15s'").format(
                    sql.Identifier(role)
                )
            )
            cursor.execute(
                sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(required("ADMIN_DB_NAME")), sql.Identifier(role)
                )
            )
            cursor.execute(
                sql.SQL("GRANT USAGE ON SCHEMA analytics TO {}").format(
                    sql.Identifier(role)
                )
            )
            cursor.execute(
                sql.SQL("REVOKE ALL ON SCHEMA raw FROM {}").format(
                    sql.Identifier(role)
                )
            )
            cursor.execute(
                sql.SQL(
                    "REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA analytics "
                    "FROM {}"
                ).format(sql.Identifier(role))
            )
            for relation in APPROVED_RELATIONS:
                cursor.execute(
                    sql.SQL("GRANT SELECT ON analytics.{} TO {}").format(
                        sql.Identifier(relation), sql.Identifier(role)
                    )
                )
            cursor.execute("SELECT * FROM analytics.copilot_data_overview")
            overview = cursor.fetchone()
            columns = [column.name for column in cursor.description]
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    print(json.dumps(dict(zip(columns, overview, strict=True)), default=str))


if __name__ == "__main__":
    main()
