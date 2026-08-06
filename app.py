"""Retail Promotion Intelligence — Streamlit Dashboard.

Multi-page dashboards for observed sales, products, campaigns, media episodes,
stores, category hierarchies, and customer demographics.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from promo_intelligence.dashboard_db import query_df

st.set_page_config(
    page_title="Promotion Intelligence",
    page_icon="📊",
    layout="wide",
)

# ── Sidebar ──────────────────────────────────────────────────────────────────
st.sidebar.title("📊 Promotion Intelligence")
st.sidebar.caption("Descriptive retail analytics dashboard")
st.sidebar.divider()
st.sidebar.info(
    "⚠️ This dashboard shows **observed sales data only**. "
    "It does not estimate counterfactuals, incremental lift, profit, or ROI."
)

# ── Header ───────────────────────────────────────────────────────────────────
st.title("📊 Retail Data Overview")
st.caption("Observed transaction coverage and descriptive program counts — week-level aggregation from the enriched transaction layer.")

# ── Dataset Overview ─────────────────────────────────────────────────────────
try:
    overview = query_df("SELECT * FROM analytics.copilot_data_overview")
except Exception as exc:
    st.error(f"Could not connect to PostgreSQL or the copilot views are not built.\n\n`{exc}`")
    st.info(
        "Run the SQL contracts to create the descriptive views:\n\n"
        "```bash\n"
        "$env:PGPASSWORD = '<password>'\n"
        "uv run python -m promo_intelligence.setup_copilot_db\n"
        "```"
    )
    st.stop()

if overview.empty:
    st.error("No data found in `analytics.copilot_data_overview`. Build the copilot views first.")
    st.stop()

row = overview.iloc[0]

# ── KPI row ──────────────────────────────────────────────────────────────────
col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Transaction Lines", f"{int(row.get('transaction_lines', 0)):,}")
col2.metric("Products Sold", f"{int(row.get('products_sold', 0)):,}")
col3.metric("Stores", f"{int(row.get('stores', 0)):,}")
col4.metric("Households", f"{int(row.get('households', 0)):,}")
col5.metric("Baskets", f"{int(row.get('baskets', 0)):,}")

col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Period", f"Week {row.get('first_week', '?')}–{row.get('last_week', '?')}")
col2.metric("Day Range", f"{row.get('first_day', '?')}–{row.get('last_day', '?')}")
col3.metric("Total Sales Value", f"{float(row.get('sales_value', 0)):,.0f}")
col4.metric("Total Units", f"{float(row.get('units', 0)):,.0f}")
tx_lines = int(row.get('transaction_lines', 0))
col5.metric("Avg Sales / Line", f"{(float(row.get('sales_value', 0)) / tx_lines):,.2f}" if tx_lines else "N/A")

st.divider()

# ── Catalog & Programs ───────────────────────────────────────────────────────
st.subheader("📦 Product Catalog & Marketing Programs")

col1, col2, col3, col4 = st.columns(4)
col1.metric("Catalog Products", f"{int(row.get('catalog_products', 0)):,}")
col2.metric("Departments", f"{int(row.get('departments', 0)):,}")
col3.metric("Commodities", f"{int(row.get('commodities', 0)):,}")
col4.metric("Sub-Commodity Paths", f"{int(row.get('sub_commodity_paths', 0)):,}")

col1, col2, col3, col4 = st.columns(4)
col1.metric("Recorded Media Product-Weeks", f"{int(row.get('recorded_media_product_weeks', 0)):,}")
col2.metric("Products with Recorded Media", f"{int(row.get('products_with_recorded_media', 0)):,}")
col3.metric("Recorded Media Episodes", f"{int(row.get('recorded_media_episodes', 0)):,}")
col4.metric("Coupon Campaigns", f"{int(row.get('coupon_campaigns', 0)):,}")

st.divider()

# ── Weekly Sales Trend ───────────────────────────────────────────────────────
st.subheader("📈 Weekly Sales Trend")

try:
    weekly = query_df("""
        SELECT week_no, SUM(sales_value) AS total_sales, SUM(units) AS total_units
        FROM analytics.copilot_product_week_sales
        GROUP BY week_no
        ORDER BY week_no
    """)
    if not weekly.empty:
        tab1, tab2 = st.tabs(["Sales Value", "Units"])
        with tab1:
            fig = px.line(
                weekly, x="week_no", y="total_sales",
                title="Weekly Sales Value",
                labels={"week_no": "Week", "total_sales": "Sales Value"},
            )
            fig.update_layout(height=350)
            st.plotly_chart(fig, use_container_width=True)
        with tab2:
            fig = px.line(
                weekly, x="week_no", y="total_units",
                title="Weekly Units",
                labels={"week_no": "Week", "total_units": "Units"},
            )
            fig.update_layout(height=350)
            st.plotly_chart(fig, use_container_width=True)
except Exception as exc:
    st.warning(f"Could not load weekly trend: {exc}")

st.divider()

# ── Data Quality ─────────────────────────────────────────────────────────────
st.subheader("⚠️ Data Quality Flags")

quality_items: list[str] = []
if row.get("lines_missing_product_hierarchy", 0) > 0:
    quality_items.append(
        f"**{row['lines_missing_product_hierarchy']:,}** transaction lines are missing product hierarchy information."
    )
if row.get("lines_missing_demographics", 0) > 0:
    quality_items.append(
        f"**{row['lines_missing_demographics']:,}** transaction lines are missing demographic data."
    )

if quality_items:
    for item in quality_items:
        st.warning(item)
else:
    st.success("No data quality issues detected in the enriched transaction layer.")

# ── Status ───────────────────────────────────────────────────────────────────
if "analysis_status" in overview.columns:
    st.caption(f"Analysis status: `{row.get('analysis_status', 'N/A')}`")
