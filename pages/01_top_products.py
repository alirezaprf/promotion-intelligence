"""Top Products by Sales — ranking, trends, and filters."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from promo_intelligence.dashboard_db import get_week_range, query_df
from promo_intelligence.dashboard_ui import apply_dashboard_theme, sidebar_navigation

apply_dashboard_theme()
sidebar_navigation()

st.title("🏆 Top Products by Sales")
st.caption("Rank observed products by sales value and units. Filter by week range and category.")

# ── Filters ──────────────────────────────────────────────────────────────────
min_week, max_week = get_week_range()

col1, col2, col3, col4 = st.columns(4)
with col1:
    week_from = st.number_input("Week from", min_value=min_week, max_value=max_week, value=min_week)
with col2:
    week_to = st.number_input("Week to", min_value=min_week, max_value=max_week, value=max_week)
with col3:
    try:
        depts = query_df("SELECT DISTINCT department FROM analytics.copilot_product_catalog WHERE department IS NOT NULL ORDER BY department")
        dept_options = ["All"] + list(depts["department"])
    except Exception:
        dept_options = ["All"]
    department = st.selectbox("Department", dept_options)
with col4:
    top_n = st.slider("Top N", min_value=5, max_value=100, value=20, step=5)

if week_from > week_to:
    st.error("Week 'from' must be ≤ week 'to'.")
    st.stop()

# ── Query ────────────────────────────────────────────────────────────────────
dept_filter = "AND cp.department = %(dept)s" if department != "All" else ""
params: dict = {"week_from": week_from, "week_to": week_to}
if department != "All":
    params["dept"] = department

query = f"""
    SELECT
        cp.product_id,
        cp.department,
        cp.commodity_desc,
        cp.sub_commodity_desc,
        cp.brand,
        SUM(s.sales_value) AS total_sales,
        SUM(s.units) AS total_units,
        COUNT(DISTINCT s.week_no) AS active_weeks,
        SUM(s.transaction_lines) AS total_lines,
        SUM(s.households) AS total_households
    FROM analytics.copilot_product_week_sales s
    JOIN analytics.copilot_product_catalog cp USING (product_id)
    WHERE s.week_no BETWEEN %(week_from)s AND %(week_to)s
      {dept_filter}
    GROUP BY cp.product_id, cp.department, cp.commodity_desc, cp.sub_commodity_desc, cp.brand
    ORDER BY total_sales DESC
    LIMIT %(top_n)s
"""

try:
    df = query_df(query, {**params, "top_n": top_n})
except Exception as exc:
    st.error(f"Query failed: {exc}")
    st.stop()

if df.empty:
    st.warning("No products found for the selected filters.")
    st.stop()

# ── Metrics bar ──────────────────────────────────────────────────────────────
col1, col2, col3 = st.columns(3)
col1.metric("Products Shown", len(df))
col2.metric("Total Sales (Selection)", f"{df['total_sales'].sum():,.0f}")
col3.metric("Avg Sales / Product", f"{df['total_sales'].mean():,.0f}")

# ── Bar chart ────────────────────────────────────────────────────────────────
st.subheader("📊 Top Products by Sales Value")
df_display = df.head(top_n).copy()
df_display["label"] = [
    f"#{i} — {row['product_id']} ({str(row['sub_commodity_desc'])[:25]})"
    for i, (_, row) in enumerate(df_display.iterrows(), start=1)
]
fig = px.bar(
    df_display.iloc[::-1],
    y="label", x="total_sales",
    orientation="h",
    color="total_sales",
    color_continuous_scale="blues",
    labels={"label": "", "total_sales": "Sales Value"},
    text_auto=".2s",
)
fig.update_layout(height=max(400, 25 * top_n), showlegend=False)
st.plotly_chart(fig, use_container_width=True)

# ── Details table ────────────────────────────────────────────────────────────
with st.expander("📋 Full Product Table", expanded=False):
    st.dataframe(
        df.style.format({
            "total_sales": "{:,.0f}",
            "total_units": "{:,.0f}",
            "total_lines": "{:,}",
            "total_households": "{:,}",
        }),
        use_container_width=True,
        hide_index=True,
    )

# ── Weekly trend for selected product ────────────────────────────────────────
st.subheader("📈 Product Weekly Trend")
selected_product = st.selectbox(
    "Select a product to view weekly trend",
    df["product_id"].head(20).tolist(),
    format_func=lambda p: f"Product {p}",
)

try:
    trend = query_df("""
        SELECT week_no, sales_value, units
        FROM analytics.copilot_product_week_sales
        WHERE product_id = %(product_id)s
        ORDER BY week_no
    """, {"product_id": selected_product})

    if not trend.empty:
        col1, col2 = st.columns(2)
        with col1:
            fig = px.bar(
                trend, x="week_no", y="sales_value",
                title=f"Product {selected_product} — Weekly Sales",
                labels={"week_no": "Week", "sales_value": "Sales Value"},
            )
            fig.update_layout(height=300)
            st.plotly_chart(fig, use_container_width=True)
        with col2:
            fig = px.bar(
                trend, x="week_no", y="units",
                title=f"Product {selected_product} — Weekly Units",
                labels={"week_no": "Week", "units": "Units"},
            )
            fig.update_layout(height=300)
            st.plotly_chart(fig, use_container_width=True)
except Exception as exc:
    st.warning(f"Could not load trend: {exc}")

st.caption("Data source: `analytics.copilot_product_week_sales` — observed transaction sales only.")
