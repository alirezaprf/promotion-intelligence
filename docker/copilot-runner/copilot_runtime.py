"""Small helper available to model-generated code inside the runner."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import pandas as pd
import psycopg2

APPROVED_RELATIONS = {
    "copilot_coupon_campaign_summary",
    "copilot_campaign_performance",
    "copilot_data_overview",
    "copilot_demographic_week_sales",
    "copilot_hierarchy_week_sales",
    "copilot_media_episode_summary",
    "copilot_media_episode_weeks",
    "copilot_media_product_week",
    "copilot_product_catalog",
    "copilot_product_week_sales",
    "copilot_potential_cannibalization",
    "copilot_store_week_sales",
}


def _validate_sql(statement: str) -> None:
    normalized = statement.strip().rstrip(";").strip()
    if not re.match(r"^(select|with)\b", normalized, flags=re.IGNORECASE):
        raise ValueError("Only SELECT or WITH queries are allowed")
    if ";" in normalized:
        raise ValueError("Only one SQL statement is allowed")
    relations = {
        match.lower()
        for match in re.findall(
            r"\banalytics\.([a-zA-Z_][a-zA-Z0-9_]*)\b", normalized
        )
    }
    if not relations or not relations.issubset(APPROVED_RELATIONS):
        raise ValueError(
            "Use only fully qualified approved names such as "
            "analytics.copilot_data_overview; do not query information_schema "
            "or use an unqualified view name"
        )


def query(
    statement: str,
    params: dict[str, Any] | tuple[Any, ...] | None = None,
    max_rows: int | None = None,
) -> pd.DataFrame:
    """Run one bounded read-only query and return a DataFrame."""
    _validate_sql(statement)
    configured_max = int(os.environ.get("CODE_MAX_ROWS", "5000"))
    limit = min(max_rows or configured_max, configured_max)
    if limit < 1:
        raise ValueError("max_rows must be positive")
    connection = psycopg2.connect(
        host=os.environ["COPILOT_DB_HOST"],
        port=int(os.environ["COPILOT_DB_PORT"]),
        dbname=os.environ["COPILOT_DB_NAME"],
        user=os.environ["COPILOT_DB_USER"],
        password=os.environ["COPILOT_DB_PASSWORD"],
        application_name="promotion_copilot_code",
    )
    try:
        connection.set_session(readonly=True, autocommit=False)
        with connection.cursor() as control:
            control.execute("SET LOCAL statement_timeout = '15s'")
        with connection.cursor(name="copilot_result") as cursor:
            cursor.itersize = min(limit + 1, 1000)
            cursor.execute(statement, params)
            rows = cursor.fetchmany(limit + 1)
            columns = [column.name for column in cursor.description]
        if len(rows) > limit:
            raise ValueError(
                f"Query exceeds {limit} rows; aggregate or add a smaller LIMIT"
            )
        return pd.DataFrame.from_records(rows, columns=columns)
    finally:
        connection.rollback()
        connection.close()


def save_chart(filename: str = "chart.png") -> str:
    """Save the current Matplotlib figure as one declared PNG artifact."""
    name = Path(filename).name
    if name != filename or Path(name).suffix.lower() != ".png":
        raise ValueError("Chart filename must be a plain .png name")
    directory = Path(os.environ["COPILOT_ARTIFACT_DIR"])
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / name
    plt.savefig(output, bbox_inches="tight")
    return str(output)
