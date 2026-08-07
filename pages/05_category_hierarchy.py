"""Category Hierarchy Explorer — drill-down through department > commodity > sub-commodity."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from promo_intelligence.dashboard_db import get_week_range, query_df
from promo_intelligence.dashboard_ui import apply_dashboard_theme, sidebar_navigation

apply_dashboard_theme()
sidebar_navigation()

st.title("🗂️ Category Hierarchy Explorer")
st.caption("Drill down through the product hierarchy: Department → Commodity → Sub-Commodity. Compare observed sales across levels.")

# ── Filters ──────────────────────────────────────────────────────────────────
min_week, max_week = get_week_range()

col1, col2 = st.columns(2)
with col1:
    week_from = st.number_input("Week from", min_value=min_week, max_value=max_week, value=min_week)
with col2:
    week_to = st.number_input("Week to", min_value=min_week, max_value=max_week, value=max_week)

hierarchy_level = st.radio(
    "Hierarchy Level",
    ["Department", "Commodity (within Dept)", "Sub-Commodity (within Commodity)"],
    horizontal=True,
)

if week_from > week_to:
    st.error("Week 'from' must be ≤ week 'to'.")
    st.stop()

params = {"week_from": week_from, "week_to": week_to}
selected_dept: str | None = None
selected_comm: str | None = None

# ── Query based on level ─────────────────────────────────────────────────────
if hierarchy_level == "Department":
    query = """
        SELECT
            department,
            SUM(sales_value) AS total_sales,
            SUM(units) AS total_units,
            SUM(transaction_lines) AS total_lines,
            COUNT(DISTINCT commodity_desc) AS commodities,
            COUNT(DISTINCT sub_commodity_desc) AS sub_commodities,
            COUNT(DISTINCT products_sold) AS products_sold,
            SUM(households) AS total_households
        FROM analytics.copilot_hierarchy_week_sales
        WHERE week_no BETWEEN %(week_from)s AND %(week_to)s
          AND department IS NOT NULL
        GROUP BY department
        ORDER BY total_sales DESC
    """
    group_col = "department"
elif hierarchy_level == "Commodity (within Dept)":
    departments = query_df("""
        SELECT DISTINCT department FROM analytics.copilot_hierarchy_week_sales
        WHERE department IS NOT NULL ORDER BY department
    """)
    selected_dept = st.selectbox("Select Department", departments["department"].tolist())
    params["dept"] = selected_dept
    query = """
        SELECT
            department,
            commodity_desc,
            SUM(sales_value) AS total_sales,
            SUM(units) AS total_units,
            SUM(transaction_lines) AS total_lines,
            COUNT(DISTINCT sub_commodity_desc) AS sub_commodities,
            COUNT(DISTINCT products_sold) AS products_sold,
            SUM(households) AS total_households
        FROM analytics.copilot_hierarchy_week_sales
        WHERE week_no BETWEEN %(week_from)s AND %(week_to)s
          AND department = %(dept)s
          AND commodity_desc IS NOT NULL
        GROUP BY department, commodity_desc
        ORDER BY total_sales DESC
    """
    group_col = "commodity_desc"
else:
    departments = query_df("""
        SELECT DISTINCT department FROM analytics.copilot_hierarchy_week_sales
        WHERE department IS NOT NULL ORDER BY department
    """)
    selected_dept = st.selectbox("Select Department", departments["department"].tolist())

    commodities = query_df("""
        SELECT DISTINCT commodity_desc FROM analytics.copilot_hierarchy_week_sales
        WHERE department = %(dept)s AND commodity_desc IS NOT NULL
        ORDER BY commodity_desc
    """, {"dept": selected_dept})
    selected_comm = st.selectbox("Select Commodity", commodities["commodity_desc"].tolist())

    params["dept"] = selected_dept
    params["comm"] = selected_comm
    query = """
        SELECT
            department,
            commodity_desc,
            sub_commodity_desc,
            SUM(sales_value) AS total_sales,
            SUM(units) AS total_units,
            SUM(transaction_lines) AS total_lines,
            COUNT(DISTINCT products_sold) AS products_sold,
            SUM(households) AS total_households
        FROM analytics.copilot_hierarchy_week_sales
        WHERE week_no BETWEEN %(week_from)s AND %(week_to)s
          AND department = %(dept)s
          AND commodity_desc = %(comm)s
          AND sub_commodity_desc IS NOT NULL
        GROUP BY department, commodity_desc, sub_commodity_desc
        ORDER BY total_sales DESC
    """
    group_col = "sub_commodity_desc"

try:
    df = query_df(query, params)
except Exception as exc:
    st.error(f"Query failed: {exc}")
    st.stop()

if df.empty:
    st.warning("No data found for the selected hierarchy level and week range.")
    st.stop()

# ── Metrics ──────────────────────────────────────────────────────────────────
col1, col2, col3, col4 = st.columns(4)
col1.metric("Groups Found", len(df))
col2.metric("Total Sales", f"{df['total_sales'].sum():,.0f}")
col3.metric("Avg Sales / Group", f"{df['total_sales'].mean():,.0f}")
col4.metric("Total Units", f"{df['total_units'].sum():,.0f}")

st.divider()

# ── Treemap ──────────────────────────────────────────────────────────────────
st.subheader("🗺️ Hierarchy Treemap")

path_cols = [c for c in ["department", "commodity_desc", "sub_commodity_desc"] if c in df.columns]
fig = px.treemap(
    df.head(100),
    path=path_cols,
    values="total_sales",
    color="total_sales",
    color_continuous_scale="blues",
    title=f"Sales Distribution — {hierarchy_level}",
)
fig.update_layout(height=500)
st.plotly_chart(fig, use_container_width=True)

# ── Bar chart ────────────────────────────────────────────────────────────────
st.subheader("📊 Rankings")

top_n_chart = min(30, len(df))
chart_df = df.head(top_n_chart).copy()
chart_df["label"] = chart_df[group_col].str[:40]

fig = px.bar(
    chart_df.iloc[::-1],
    y="label", x="total_sales",
    orientation="h",
    color="total_sales",
    color_continuous_scale="blues",
    labels={"label": "", "total_sales": "Sales Value"},
    text_auto=".2s",
)
fig.update_layout(height=max(400, 20 * top_n_chart), showlegend=False)
st.plotly_chart(fig, use_container_width=True)

# ── Weekly trend ─────────────────────────────────────────────────────────────
st.subheader("📈 Weekly Trend")
selected_group = st.selectbox(
    f"Select a {group_col.replace('_', ' ').title()} to view weekly trend",
    df[group_col].head(20).tolist(),
)

trend_params = {"week_from": week_from, "week_to": week_to, "group_val": selected_group}
if hierarchy_level == "Department":
    trend_query = """
        SELECT week_no, SUM(sales_value) AS sales_value, SUM(units) AS units
        FROM analytics.copilot_hierarchy_week_sales
        WHERE week_no BETWEEN %(week_from)s AND %(week_to)s
          AND department = %(group_val)s
        GROUP BY week_no ORDER BY week_no
    """
elif hierarchy_level == "Commodity (within Dept)":
    trend_params["dept"] = selected_dept
    trend_query = """
        SELECT week_no, SUM(sales_value) AS sales_value, SUM(units) AS units
        FROM analytics.copilot_hierarchy_week_sales
        WHERE week_no BETWEEN %(week_from)s AND %(week_to)s
          AND department = %(dept)s AND commodity_desc = %(group_val)s
        GROUP BY week_no ORDER BY week_no
    """
else:
    trend_params["dept"] = selected_dept
    trend_params["comm"] = selected_comm
    trend_query = """
        SELECT week_no, SUM(sales_value) AS sales_value, SUM(units) AS units
        FROM analytics.copilot_hierarchy_week_sales
        WHERE week_no BETWEEN %(week_from)s AND %(week_to)s
          AND department = %(dept)s AND commodity_desc = %(comm)s
          AND sub_commodity_desc = %(group_val)s
        GROUP BY week_no ORDER BY week_no
    """

try:
    trend = query_df(trend_query, trend_params)
    if not trend.empty:
        fig = px.bar(
            trend, x="week_no", y="sales_value",
            title=f"{selected_group} — Weekly Sales",
            labels={"week_no": "Week", "sales_value": "Sales Value"},
        )
        fig.update_layout(height=350)
        st.plotly_chart(fig, use_container_width=True)
except Exception as exc:
    st.warning(f"Could not load trend: {exc}")

# ── Full table ───────────────────────────────────────────────────────────────
with st.expander("📋 Full Table", expanded=False):
    st.dataframe(
        df.style.format({
            "total_sales": "{:,.0f}",
            "total_units": "{:,.0f}",
            "total_lines": "{:,}",
            "total_households": "{:,}",
            "products_sold": "{:,}",
        }),
        use_container_width=True,
        hide_index=True,
    )

st.caption("Data source: `analytics.copilot_hierarchy_week_sales` — observed transaction sales aggregated by product hierarchy level.")
