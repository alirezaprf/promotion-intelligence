"""Best Campaigns — coupon campaign funnel and performance rankings."""

from __future__ import annotations

import plotly.express as px
import streamlit as st

from promo_intelligence.dashboard_db import query_df
from promo_intelligence.dashboard_ui import apply_dashboard_theme, sidebar_navigation

apply_dashboard_theme()
sidebar_navigation()

st.title("🎟️ Coupon Campaign Performance")
st.caption("Descriptive household coupon campaign funnel — targeting, reach, eligible purchases, and redemptions.")

# ── Load data ────────────────────────────────────────────────────────────────
try:
    campaigns = query_df("""
        SELECT
            campaign,
            campaign_desc,
            campaign_type,
            start_day,
            end_day,
            duration_days,
            targeted_households,
            coupons,
            coupon_eligible_products,
            reached_households,
            eligible_product_purchasing_households,
            redemption_events,
            confident_redemption_events,
            ambiguous_redemption_events,
            unmatched_redemption_events,
            reached_household_rate,
            eligible_purchase_household_rate,
            confident_redemption_household_rate,
            funnel_status
        FROM analytics.copilot_coupon_campaign_summary
        ORDER BY campaign
    """)
except Exception as exc:
    st.error(f"Could not load campaign data: {exc}")
    st.info("Build the copilot views first with `uv run python -m promo_intelligence.setup_copilot_db`")
    st.stop()

if campaigns.empty:
    st.warning("No coupon campaigns found.")
    st.stop()

# ── Filters ──────────────────────────────────────────────────────────────────
col1, col2 = st.columns(2)
with col1:
    campaign_types = ["All"] + sorted(campaigns["campaign_type"].dropna().unique().tolist())
    selected_type = st.selectbox("Campaign Type", campaign_types)
with col2:
    sort_by = st.selectbox(
        "Sort by",
        ["Redemption Events", "Reach Rate", "Redemption Rate", "Targeted Households"],
    )

# ── Filter ───────────────────────────────────────────────────────────────────
df = campaigns.copy()
if selected_type != "All":
    df = df[df["campaign_type"] == selected_type]

sort_map = {
    "Redemption Events": "confident_redemption_events",
    "Reach Rate": "reached_household_rate",
    "Redemption Rate": "confident_redemption_household_rate",
    "Targeted Households": "targeted_households",
}
df = df.sort_values(sort_map[sort_by], ascending=False)

# ── Summary metrics ──────────────────────────────────────────────────────────
col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Total Campaigns", len(df))
col2.metric("Total Targeted Households", f"{df['targeted_households'].sum():,}")
col3.metric("Total Redemptions", f"{df['confident_redemption_events'].sum():,}")
col4.metric("Avg Reach Rate", f"{df['reached_household_rate'].mean() * 100:.1f}%")
col5.metric("Avg Redemption Rate", f"{df['confident_redemption_household_rate'].mean() * 100:.1f}%")

st.divider()

# ── Funnel visualization ─────────────────────────────────────────────────────
st.subheader("📊 Campaign Funnel Comparison")

funnel_data = df.head(10).copy()
funnel_data["campaign_label"] = funnel_data.apply(
    lambda r: f"Campaign {r['campaign']} ({r['campaign_type']})", axis=1
)

# Build funnel chart
fig = px.bar(
    funnel_data,
    y="campaign_label",
    x=["targeted_households", "reached_households", "eligible_product_purchasing_households", "confident_redemption_events"],
    orientation="h",
    barmode="group",
    labels={
        "campaign_label": "",
        "value": "Households / Events",
        "variable": "Funnel Stage",
    },
    title="Top 10 Campaign Funnels",
)
fig.update_layout(height=400, legend=dict(orientation="h", yanchor="bottom", y=1.02))
st.plotly_chart(fig, use_container_width=True)

# ── Campaign detail ──────────────────────────────────────────────────────────
st.subheader("🔍 Campaign Detail")
selected_campaign = st.selectbox(
    "Select a campaign to inspect",
    df["campaign"].tolist(),
    format_func=lambda c: f"Campaign {c} — {df[df['campaign']==c]['campaign_type'].iloc[0]} ({df[df['campaign']==c]['campaign_desc'].iloc[0]})",
)

campaign_row = df[df["campaign"] == selected_campaign].iloc[0]

col1, col2, col3, col4 = st.columns(4)
col1.metric("Duration", f"{campaign_row['duration_days']} days")
col2.metric("Coupons Issued", f"{campaign_row['coupons']:,}")
col3.metric("Eligible Products", f"{campaign_row['coupon_eligible_products']:,}")
col4.metric("Funnel Status", campaign_row["funnel_status"])

st.divider()

# ── Funnel steps ─────────────────────────────────────────────────────────────
st.subheader("Funnel Steps")
funnel_cols = st.columns(5)
stages = [
    ("🎯 Targeted", campaign_row["targeted_households"], "Households assigned to campaign"),
    ("📣 Reached", campaign_row["reached_households"], f"{campaign_row['reached_household_rate']*100:.1f}% of targeted"),
    ("🛒 Eligible Purchase", campaign_row["eligible_product_purchasing_households"], f"{campaign_row['eligible_purchase_household_rate']*100:.1f}% of targeted"),
    ("✅ Confident Redemptions", campaign_row["confident_redemption_events"], f"{campaign_row['confident_redemption_household_rate']*100:.1f}% of targeted"),
    ("⚠️ Ambiguous/Unmatched", campaign_row["ambiguous_redemption_events"] + campaign_row["unmatched_redemption_events"], "May not be accurately matched"),
]
for i, (label, value, help_text) in enumerate(stages):
    with funnel_cols[i]:
        st.metric(label, f"{value:,}" if value == int(value) else f"{value}", help=help_text)

st.divider()

# ── Full table ───────────────────────────────────────────────────────────────
with st.expander("📋 All Campaigns Table", expanded=False):
    display_cols = [
        "campaign", "campaign_type", "duration_days",
        "targeted_households", "reached_households",
        "eligible_product_purchasing_households",
        "confident_redemption_events", "reached_household_rate",
        "confident_redemption_household_rate", "funnel_status",
    ]
    st.dataframe(
        df[display_cols].style.format({
            "reached_household_rate": "{:.1%}",
            "confident_redemption_household_rate": "{:.1%}",
        }),
        use_container_width=True,
        hide_index=True,
    )

st.caption("Data source: `analytics.copilot_coupon_campaign_summary` — descriptive coupon funnel, not causal.")
