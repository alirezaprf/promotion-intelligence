"""Media Episode Analysis — before/during/after comparisons for recorded media."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from promo_intelligence.dashboard_db import query_df
from promo_intelligence.dashboard_ui import apply_dashboard_theme, sidebar_navigation

apply_dashboard_theme()
sidebar_navigation()

st.title("📣 Media Episode Analysis")
st.caption("Compare observed sales before, during, and after recorded display/mailer episodes. Descriptive only — not causal or incremental.")

# ── Load summaries ───────────────────────────────────────────────────────────
try:
    episodes = query_df("""
        SELECT
            media_episode_id,
            product_id,
            department,
            commodity_desc,
            sub_commodity_desc,
            episode_start_week,
            episode_end_week,
            episode_weeks,
            maximum_recorded_media_stores,
            has_display,
            has_mailer,
            before_observed_weeks,
            before_sales_value_per_week,
            during_sales_value_per_week,
            after_sales_value_per_week,
            observed_weekly_sales_change_value,
            observed_weekly_sales_change_pct,
            before_coverage_status,
            after_coverage_status,
            interpretation
        FROM analytics.copilot_media_episode_summary
        ORDER BY during_sales_value_per_week DESC NULLS LAST
    """)
except Exception as exc:
    st.error(f"Could not load media episodes: {exc}")
    st.stop()

if episodes.empty:
    st.warning("No media episodes found.")
    st.stop()

# ── Filters ──────────────────────────────────────────────────────────────────
col1, col2, col3 = st.columns(3)
with col1:
    media_types = ["All", "Display Only", "Mailer Only", "Both"]
    media_filter = st.selectbox("Media Type", media_types)
with col2:
    coverage_options = ["All", "Full 4-Week Before + 2-Week After", "Partial Coverage", "No Observed Before/After"]
    coverage_filter = st.selectbox("Coverage", coverage_options)
with col3:
    sort_episodes = st.selectbox(
        "Sort by",
        ["During Sales (Highest)", "During Sales (Lowest)", "Greatest Observed Change", "Longest Episodes"],
    )

# ── Apply filters ────────────────────────────────────────────────────────────
df = episodes.copy()

if media_filter == "Display Only":
    df = df[df["has_display"] & ~df["has_mailer"]]
elif media_filter == "Mailer Only":
    df = df[df["has_mailer"] & ~df["has_display"]]
elif media_filter == "Both":
    df = df[df["has_display"] & df["has_mailer"]]

if coverage_filter == "Full 4-Week Before + 2-Week After":
    df = df[(df["before_coverage_status"] == "FULL_4_WEEK_COVERAGE") & (df["after_coverage_status"] == "FULL_2_WEEK_COVERAGE")]
elif coverage_filter == "Partial Coverage":
    df = df[
        (df["before_coverage_status"].isin(["FULL_4_WEEK_COVERAGE", "PARTIAL_COVERAGE"]))
        & (df["after_coverage_status"].isin(["FULL_2_WEEK_COVERAGE", "PARTIAL_COVERAGE"]))
    ]
elif coverage_filter == "No Observed Before/After":
    df = df[(df["before_observed_weeks"] == 0) | (df["after_observed_weeks"] == 0)]

sort_map = {
    "During Sales (Highest)": "during_sales_value_per_week",
    "During Sales (Lowest)": "during_sales_value_per_week",
    "Greatest Observed Change": "observed_weekly_sales_change_value",
    "Longest Episodes": "episode_weeks",
}
ascending = sort_episodes == "During Sales (Lowest)"
df = df.sort_values(sort_map[sort_episodes], ascending=ascending)

# ── Summary metrics ──────────────────────────────────────────────────────────
col1, col2, col3, col4 = st.columns(4)
col1.metric("Total Episodes", len(df))
col2.metric("With Display", int(df["has_display"].sum()))
col3.metric("With Mailer", int(df["has_mailer"].sum()))
col4.metric("Full Coverage", int((df["before_coverage_status"] == "FULL_4_WEEK_COVERAGE").sum()))

st.divider()

# ── Top episodes chart ───────────────────────────────────────────────────────
st.subheader("📊 Before / During / After — Sales Comparison")

top_n = min(15, len(df))
chart_data = df.head(top_n).copy()
chart_data["label"] = chart_data.apply(
    lambda r: f"{r['media_episode_id'][:30]}… ({int(r['episode_weeks'])}w)", axis=1
)

fig = go.Figure()
fig.add_trace(go.Bar(
    y=chart_data["label"][::-1], x=chart_data["before_sales_value_per_week"][::-1],
    name="Before (4wk avg)", orientation="h", marker_color="#6baed6",
))
fig.add_trace(go.Bar(
    y=chart_data["label"][::-1], x=chart_data["during_sales_value_per_week"][::-1],
    name="During", orientation="h", marker_color="#3182bd",
))
fig.add_trace(go.Bar(
    y=chart_data["label"][::-1], x=chart_data["after_sales_value_per_week"][::-1],
    name="After (2wk avg)", orientation="h", marker_color="#9ecae1",
))
fig.update_layout(
    barmode="group",
    height=max(400, 22 * top_n),
    legend=dict(orientation="h", yanchor="bottom", y=1.02),
    xaxis_title="Weekly Sales Value",
    yaxis_title="",
)
st.plotly_chart(fig, use_container_width=True)

st.caption("⚠️ These are observed sales comparisons. Differences are descriptive and do not imply the media caused the change. Multiple overlapping factors may be present.")

st.divider()

# ── Episode detail ───────────────────────────────────────────────────────────
st.subheader("🔍 Episode Detail")
episode_options = df["media_episode_id"].head(50).tolist()
selected_episode = st.selectbox("Select an episode", episode_options)

try:
    weeks_df = query_df("""
        SELECT week_no, total_product_sales_value, total_product_units
        FROM analytics.copilot_media_episode_weeks
        WHERE media_episode_id = %(episode_id)s
        ORDER BY week_no
    """, {"episode_id": selected_episode})

    episode_row = df[df["media_episode_id"] == selected_episode].iloc[0]

    if not weeks_df.empty:
        fig = px.bar(
            weeks_df, x="week_no", y="total_product_sales_value",
            title=f"Episode {selected_episode} — Weekly Sales",
            labels={"week_no": "Week", "total_product_sales_value": "Sales Value"},
        )
        # Highlight episode weeks
        for w in weeks_df["week_no"]:
            fig.add_vrect(
                x0=w - 0.4, x1=w + 0.4,
                fillcolor="#3182bd", opacity=0.3, layer="below", line_width=0,
            )
        fig.update_layout(height=350)
        st.plotly_chart(fig, use_container_width=True)

        # Metrics
        col1, col2, col3, col4 = st.columns(4)
        change = episode_row.get("observed_weekly_sales_change_value")
        change_pct = episode_row.get("observed_weekly_sales_change_pct")
        col1.metric("During Weekly Avg", f"{episode_row['during_sales_value_per_week']:,.0f}")
        col2.metric("Before Weekly Avg", f"{episode_row['before_sales_value_per_week']:,.0f}")
        col3.metric(
            "Observed Change",
            f"{change:+,.0f}" if pd.notna(change) else "N/A",
            delta=f"{change_pct*100:+.1f}%" if pd.notna(change_pct) else None,
        )
        col4.metric("Episode Weeks", f"{episode_row['episode_weeks']}")
except Exception as exc:
    st.warning(f"Could not load episode weeks: {exc}")

st.caption("Data source: `analytics.copilot_media_episode_summary` and `analytics.copilot_media_episode_weeks`.")
