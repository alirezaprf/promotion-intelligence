"""Customer Demographics — compare sales across segments (income, age, etc.)."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from promo_intelligence.dashboard_db import get_week_range, query_df
from promo_intelligence.dashboard_ui import apply_dashboard_theme, sidebar_navigation

apply_dashboard_theme()
sidebar_navigation()

st.title("👥 Customer Demographics")
st.caption("Compare observed sales across anonymized demographic segments. ⚠️ Demographic coverage is partial (~32% of households).")

# ── Filters ──────────────────────────────────────────────────────────────────
min_week, max_week = get_week_range()

col1, col2, col3 = st.columns(3)
with col1:
    week_from = st.number_input("Week from", min_value=min_week, max_value=max_week, value=min_week)
with col2:
    week_to = st.number_input("Week to", min_value=min_week, max_value=max_week, value=max_week)
with col3:
    segment_types = [
        "income", "age", "household_composition", "homeowner", "marital_status",
        "household_size", "children",
    ]
    segment_labels = {
        "income": "Income",
        "age": "Age",
        "household_composition": "Household Composition",
        "homeowner": "Homeowner Status",
        "marital_status": "Marital Status",
        "household_size": "Household Size",
        "children": "Kids Category",
    }
    selected_segment = st.selectbox(
        "Segment",
        segment_types,
        format_func=lambda s: segment_labels.get(s, s),
    )

if week_from > week_to:
    st.error("Week 'from' must be ≤ week 'to'.")
    st.stop()

# ── Query ────────────────────────────────────────────────────────────────────
try:
    df = query_df("""
        SELECT
            segment_value,
            SUM(sales_value) AS total_sales,
            SUM(units) AS total_units,
            SUM(transaction_lines) AS total_lines,
            SUM(households) AS total_households,
            COUNT(DISTINCT week_no) AS active_weeks
        FROM analytics.copilot_demographic_week_sales
        WHERE segment_type = %(segment_type)s
          AND week_no BETWEEN %(week_from)s AND %(week_to)s
        GROUP BY segment_value
        ORDER BY total_sales DESC
    """, {"segment_type": selected_segment, "week_from": week_from, "week_to": week_to})
except Exception as exc:
    st.error(f"Query failed: {exc}")
    st.stop()

if df.empty:
    st.warning(f"No demographic data found for {segment_labels[selected_segment]} in weeks {week_from}–{week_to}.")
    st.info("Demographic data covers only ~32% of transacting households. Some segments may have no data.")
    st.stop()

# ── Metrics ──────────────────────────────────────────────────────────────────
col1, col2, col3 = st.columns(3)
col1.metric("Segments Found", len(df))
col2.metric("Total Sales", f"{df['total_sales'].sum():,.0f}")
col3.metric("Total Households", f"{df['total_households'].sum():,}")

st.divider()

# ── Charts ───────────────────────────────────────────────────────────────────
st.subheader(f"📊 Sales by {segment_labels[selected_segment]}")

chart_col1, chart_col2 = st.columns([3, 2])

with chart_col1:
    # Bar chart
    fig = px.bar(
        df.iloc[::-1],
        y="segment_value", x="total_sales",
        orientation="h",
        color="total_sales",
        color_continuous_scale="blues",
        labels={"segment_value": "", "total_sales": "Sales Value"},
        text_auto=".2s",
        title=f"Sales Value by {segment_labels[selected_segment]}",
    )
    fig.update_layout(height=max(300, 30 * len(df)), showlegend=False)
    st.plotly_chart(fig, use_container_width=True)

with chart_col2:
    # Pie chart
    fig = px.pie(
        df, values="total_sales", names="segment_value",
        title="Sales Share",
        color_discrete_sequence=px.colors.sequential.Blues_r,
    )
    fig.update_layout(height=350)
    st.plotly_chart(fig, use_container_width=True)

# ── Sales vs Units comparison ────────────────────────────────────────────────
st.subheader("📈 Sales vs Units / Household")
fig = px.scatter(
    df, x="total_sales", y="total_units",
    size="total_households", text="segment_value",
    labels={
        "total_sales": "Sales Value",
        "total_units": "Units",
        "total_households": "Households",
    },
    title=f"{segment_labels[selected_segment]} — Sales vs Units",
)
fig.update_traces(textposition="top center")
fig.update_layout(height=400)
st.plotly_chart(fig, use_container_width=True)

# ── Weekly trend ─────────────────────────────────────────────────────────────
st.subheader("📈 Weekly Trend by Segment")

try:
    weekly = query_df("""
        SELECT week_no, segment_value, SUM(sales_value) AS sales_value
        FROM analytics.copilot_demographic_week_sales
        WHERE segment_type = %(segment_type)s
          AND week_no BETWEEN %(week_from)s AND %(week_to)s
        GROUP BY week_no, segment_value
        ORDER BY week_no, segment_value
    """, {"segment_type": selected_segment, "week_from": week_from, "week_to": week_to})

    if not weekly.empty:
        fig = px.line(
            weekly, x="week_no", y="sales_value", color="segment_value",
            title=f"Weekly Sales by {segment_labels[selected_segment]}",
            labels={"week_no": "Week", "sales_value": "Sales Value", "segment_value": segment_labels[selected_segment]},
        )
        fig.update_layout(height=400)
        st.plotly_chart(fig, use_container_width=True)
except Exception as exc:
    st.warning(f"Could not load weekly trend: {exc}")

# ── Data table ───────────────────────────────────────────────────────────────
with st.expander("📋 Segment Data Table", expanded=False):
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

# ── Coverage warning ─────────────────────────────────────────────────────────
st.warning(
    "⚠️ **Coverage note:** Demographic attributes are available for only ~800 of the ~2,500 "
    "transacting households (~32%). All segment comparisons exclude households without "
    "demographic data. Do not assume these segments represent the full customer base."
)

st.caption("Data source: `analytics.copilot_demographic_week_sales` — observed sales by anonymized demographic segment.")
