"""Cached PostgreSQL connection and query helpers for the Streamlit dashboard."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pandas as pd
import psycopg2
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = ROOT / ".env"


def _load_env() -> None:
    """Load simple KEY=VALUE settings without overwriting process environment."""
    if not ENV_PATH.exists():
        return
    for raw_line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _conn_kwargs() -> dict[str, Any]:
    _load_env()
    return {
        "host": os.getenv("ADMIN_DB_HOST", "localhost"),
        "port": int(os.getenv("ADMIN_DB_PORT", "5432")),
        "dbname": os.getenv("ADMIN_DB_NAME", "dunnhumby"),
        "user": os.getenv("ADMIN_DB_USER", "admin"),
        "password": os.getenv("ADMIN_DB_PASSWORD", os.getenv("PGPASSWORD", "")),
        "application_name": "promo_dashboard",
    }


@st.cache_resource
def get_connection() -> psycopg2.extensions.connection:
    """Return a cached psycopg2 connection for dashboard queries."""
    return psycopg2.connect(**_conn_kwargs())


@st.cache_data(ttl=300)
def query_df(query: str, params: tuple | None = None) -> pd.DataFrame:
    """Run a read-only query and return results as a DataFrame.

    Results are cached for 5 minutes to avoid repeated DB hits for the same filters.
    """
    try:
        conn = get_connection()
        return pd.read_sql_query(query, conn, params=params)
    except Exception:
        get_connection.clear()
        conn = get_connection()
        return pd.read_sql_query(query, conn, params=params)


def get_week_range() -> tuple[int, int] | None:
    """Return (min_week, max_week) from the copilot data overview, or None."""
    try:
        df = query_df("SELECT first_week, last_week FROM analytics.copilot_data_overview")
    except Exception:
        return None
    if df.empty:
        return None
    return int(df.iloc[0]["first_week"]), int(df.iloc[0]["last_week"])
