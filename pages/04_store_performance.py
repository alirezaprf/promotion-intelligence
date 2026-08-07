"""Store Performance — rankings, trends, and comparisons across stores."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from promo_intelligence.dashboard_db import get_week_range, query_df
from promo_intelligence.dashboard_ui import apply_dashboard_theme, sidebar_navigation

apply_dashboard_theme()
sidebar_navigation()

st.title("🏬 Store Performance")
st.caption("Compare observed sales, units, products, and households across stores.")

# ── Filters ──────────────────────────────────────────────────────────────────
min_week, max_week = get_week_range()

col1, col2, col3 = st.columns(3)
with col1:
    week_from = st.number_input("Week from", min_value=min_week, max_value=max_week, value=min_week)
with col2:
    week_to = st.number_input("Week to", min_value=min_week, max_value=max_week, value=max_week)
with col3:
    top_n = st.slider("Top N Stores", min_value=5, max_value=100, value=25, step=5)

if week_from > week_to:
    st.error("Week 'from' must be ≤ week 'to'.")
    st.stop()

# ── Query ────────────────────────────────────────────────────────────────────
try:
    stores = query_df("""
        SELECT
            store_id,
            SUM(sales_value) AS total_sales,
            SUM(units) AS total_units,
            SUM(retail_discount_value) AS total_retail_discount,
            SUM(transaction_lines) AS total_lines,
            SUM(households) AS total_households,
            SUM(baskets) AS total_baskets,
            SUM(products_sold) AS total_products_sold,
            COUNT(DISTINCT week_no) AS active_weeks
        FROM analytics.copilot_store_week_sales
        WHERE week_no BETWEEN %(week_from)s AND %(week_to)s
        GROUP BY store_id
        ORDER BY total_sales DESC
        LIMIT %(top_n)s
    """, {"week_from": week_from, "week_to": week_to, "top_n": top_n})
except Exception as exc:
    st.error(f"Query failed: {exc}")
    st.stop()

if stores.empty:
    st.warning("No store data found.")
    st.stop()

stores["store_id"] = stores["store_id"].astype(str)

# ── Metrics ──────────────────────────────────────────────────────────────────
col1, col2, col3, col4 = st.columns(4)
col1.metric("Stores Shown", len(stores))
col2.metric("Total Sales", f"{stores['total_sales'].sum():,.0f}")
col3.metric("Avg Sales / Store", f"{stores['total_sales'].mean():,.0f}")
col4.metric("Median Sales / Store", f"{stores['total_sales'].median():,.0f}")

st.divider()

# ── Rankings chart ───────────────────────────────────────────────────────────
st.subheader("📊 Store Sales Rankings")

fig = px.bar(
    stores.iloc[::-1],
    y=stores["store_id"].iloc[::-1],
    x=stores["total_sales"].iloc[::-1],
    orientation="h",
    color=stores["total_sales"].iloc[::-1],
    color_continuous_scale="blues",
    labels={"y": "Store ID", "x": "Total Sales Value"},
    text_auto=".2s",
)
fig.update_layout(height=max(400, 20 * min(top_n, len(stores))), showlegend=False)
st.plotly_chart(fig, use_container_width=True)

# ── Scatter: Sales vs Products ───────────────────────────────────────────────
st.subheader("📈 Sales vs. Products Sold")
fig = px.scatter(
    stores, x="total_products_sold", y="total_sales", size="total_baskets",
    hover_data=["store_id"],
    labels={
        "total_products_sold": "Distinct Products Sold",
        "total_sales": "Total Sales Value",
        "total_baskets": "Baskets",
    },
    color="total_retail_discount",
    color_continuous_scale="blues",
)
fig.update_layout(height=400)
st.plotly_chart(fig, use_container_width=True)

# ── Store detail ─────────────────────────────────────────────────────────────
st.subheader("🔍 Store Weekly Trend")
selected_store = st.selectbox(
    "Select a store to view weekly trend",
    stores["store_id"].tolist(),
    format_func=lambda s: f"Store {s}",
)

try:
    trend = query_df("""
        SELECT week_no, sales_value, units, transaction_lines, products_sold
        FROM analytics.copilot_store_week_sales
        WHERE store_id = %(store_id)s
        ORDER BY week_no
    """, {"store_id": selected_store})

    if not trend.empty:
        tab1, tab2 = st.tabs(["Sales Value", "Units & Lines"])

        with tab1:
            fig = px.bar(
                trend, x="week_no", y="sales_value",
                title=f"Store {selected_store} — Weekly Sales",
                labels={"week_no": "Week", "sales_value": "Sales Value"},
            )
            avg = trend["sales_value"].mean()
            fig.add_hline(y=avg, line_dash="dash", line_color="red", annotation_text=f"Avg: {avg:,.0f}")
            fig.update_layout(height=350)
            st.plotly_chart(fig, use_container_width=True)

        with tab2:
            fig = px.line(
                trend, x="week_no", y=["units", "transaction_lines"],
                title=f"Store {selected_store} — Units & Lines",
                labels={"week_no": "Week", "value": "Count", "variable": "Metric"},
            )
            fig.update_layout(height=350)
            st.plotly_chart(fig, use_container_width=True)
except Exception as exc:
    st.warning(f"Could not load trend: {exc}")

# ── Full table ───────────────────────────────────────────────────────────────
with st.expander("📋 Full Store Table", expanded=False):
    st.dataframe(
        stores.style.format({
            "total_sales": "{:,.0f}",
            "total_units": "{:,.0f}",
            "total_retail_discount": "{:,.0f}",
            "total_lines": "{:,}",
            "total_households": "{:,}",
            "total_baskets": "{:,}",
            "total_products_sold": "{:,}",
        }),
        use_container_width=True,
        hide_index=True,
    )

st.caption("Data source: `analytics.copilot_store_week_sales` — observed transaction sales only.")
