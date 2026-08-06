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
    "model_media_episode_scorecards",
    "model_product_week_counterfactuals",
    "model_subcommodity_counterfactuals",
    "model_coupon_campaign_funnel",
    "model_coupon_redemption_events",
    "model_cannibalization_episode_diagnostics",
    "copilot_promotion_lifecycle",
    "copilot_subcommodity_margins",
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
            for relation in APPROVED_RELATIONS:
                cursor.execute(
                    sql.SQL("GRANT SELECT ON analytics.{} TO {}").format(
                        sql.Identifier(relation), sql.Identifier(role)
                    )
                )
            cursor.execute("SELECT count(*) FROM analytics.copilot_promotion_lifecycle")
            lifecycle_rows = cursor.fetchone()[0]
            cursor.execute("SELECT count(*) FROM analytics.copilot_subcommodity_margins")
            margin_rows = cursor.fetchone()[0]
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    print(json.dumps({"lifecycle_rows": lifecycle_rows, "margin_rows": margin_rows}))


if __name__ == "__main__":
    main()
