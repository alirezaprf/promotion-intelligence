"""Retail Signal Desk — presentation-ready promotion intelligence dashboard."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Keep the documented ``uv run streamlit run app.py`` command self-contained.
SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from promo_intelligence.dashboard_db import query_df
from promo_intelligence.dashboard_ui import (
    CHART_CONFIG,
    CORAL,
    GOLD,
    GRID,
    INK,
    MINT,
    MUTED,
    apply_dashboard_theme,
    hero,
    metric_grid,
    polish_figure,
    section_header,
    sidebar_navigation,
)

st.set_page_config(page_title="Retail Signal Desk", page_icon="↗", layout="wide")
apply_dashboard_theme()
sidebar_navigation()


@st.cache_data(ttl=300)
def load_dashboard_data() -> tuple[
    pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame
]:
    overview = query_df("SELECT * FROM analytics.copilot_data_overview")
    weekly = query_df(
        """SELECT week_no, SUM(sales_value) AS total_sales, SUM(units) AS total_units
        FROM analytics.copilot_product_week_sales GROUP BY week_no ORDER BY week_no"""
    )
    scorecards = query_df(
        """SELECT * FROM analytics.model_media_episode_scorecards
        ORDER BY incremental_revenue_rank NULLS LAST"""
    )
    coupons = query_df(
        "SELECT * FROM analytics.model_coupon_campaign_funnel ORDER BY campaign"
    )
    return overview, weekly, scorecards, coupons


def compact_number(value: float, *, currency: bool = False) -> str:
    if pd.isna(value):
        return "—"
    prefix = "$" if currency else ""
    number = float(value)
    for divisor, suffix in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if abs(number) >= divisor:
            return f"{prefix}{number / divisor:,.1f}{suffix}"
    return f"{prefix}{number:,.0f}"


def pct(value: float) -> str:
    return "—" if pd.isna(value) else f"{float(value):.1%}"


with st.sidebar:
    st.markdown("**What this dashboard claims**")
    st.caption(
        "Effects are forecasted counterfactuals, not causal estimates. "
        "Cannibalization is a conservative potential offset."
    )

try:
    overview, weekly, all_scorecards, coupons = load_dashboard_data()
except Exception as exc:  # noqa: BLE001 - connection drivers expose varied errors
    hero(
        "Connection required",
        "The signal desk needs its analytics views.",
        "Connect PostgreSQL and build the dashboard contracts to load the presentation.",
    )
    st.error(f"Dashboard data is unavailable: {exc}")
    st.code(
        "$env:PGPASSWORD='<password>'\nuv run python -m promo_intelligence.pipeline",
        language="powershell",
    )
    st.stop()

if overview.empty:
    st.error("analytics.copilot_data_overview is empty.")
    st.stop()

row = overview.iloc[0]
departments = sorted(all_scorecards["department"].dropna().astype(str).unique())
with st.sidebar:
    selected_departments = st.multiselect(
        "Departments", departments, placeholder="All departments"
    )
    eligible_only = st.toggle("Comparable episodes only", value=True)
    st.divider()
    st.caption(
        f"Coverage · week {int(row['first_week'])}–{int(row['last_week'])}\n\n"
        f"Refreshes every 5 minutes"
    )

scorecards = all_scorecards.copy()
if selected_departments:
    scorecards = scorecards[scorecards["department"].isin(selected_departments)]
if eligible_only:
    scorecards = scorecards[scorecards["rank_eligible"].fillna(False)]

hero(
    "Promotion intelligence / executive readout",
    "See the sales the promotion actually moved.",
    "A decision-focused view of forecasted incremental revenue, uncertainty, and portfolio risk—built from reproducible weekly evidence.",
)

positive = scorecards[scorecards["effect_direction"].eq("POSITIVE_RANGE")]
negative = scorecards[scorecards["effect_direction"].eq("NEGATIVE_RANGE")]
total_incremental = scorecards["forecasted_incremental_revenue"].sum(min_count=1)
median_lift = scorecards.loc[
    scorecards["lift_status"].eq("AVAILABLE"), "forecasted_lift_pct"
].median()
estimable_cannibal = scorecards["potential_cannibalized_revenue"].notna().sum()

metric_grid(
    [
        (
            "Observed sales",
            compact_number(row["sales_value"], currency=True),
            "All transactions in scope",
            "",
        ),
        (
            "Comparable episodes",
            f"{len(scorecards):,}",
            "Full, rank-eligible estimates",
            "",
        ),
        (
            "Positive range",
            f"{len(positive):,}",
            f"{len(positive) / len(scorecards):.0%} of selection"
            if len(scorecards)
            else "No selection",
            "positive",
        ),
        (
            "Forecasted lift",
            compact_number(total_incremental, currency=True),
            "Sum across selected episodes",
            "positive" if total_incremental >= 0 else "risk",
        ),
        (
            "Median lift rate",
            pct(median_lift),
            f"{estimable_cannibal:,} potential-offset estimates",
            "",
        ),
    ]
)

if scorecards.empty:
    st.info(
        "No campaign episodes match the current filters. Clear a department or include non-comparable episodes."
    )
    st.stop()

section_header(
    "01 / portfolio pulse",
    "Demand is visible. Effect is estimated.",
    "Observed totals and forecasted effects are deliberately kept distinct.",
)

left, right = st.columns([1.55, 1], gap="large")
with left:
    weekly_fig = go.Figure()
    weekly_fig.add_trace(
        go.Scatter(
            x=weekly["week_no"],
            y=weekly["total_sales"],
            name="Observed sales",
            mode="lines",
            line={"color": INK, "width": 2.5, "shape": "spline"},
            fill="tozeroy",
            fillcolor="rgba(18,169,123,.10)",
            hovertemplate="Week %{x}<br>Sales $%{y:,.0f}<extra></extra>",
        )
    )
    weekly_fig.update_layout(
        title="Weekly observed sales",
        xaxis_title="Retail week",
        yaxis_title="Sales value",
    )
    weekly_fig.update_layout(showlegend=False)
    st.plotly_chart(
        polish_figure(weekly_fig, height=390, left=66),
        width="stretch",
        theme=None,
        config=CHART_CONFIG,
    )

with right:
    direction_counts = scorecards["effect_direction"].fillna("UNKNOWN").value_counts()
    direction_labels = {
        "POSITIVE_RANGE": "Positive range",
        "NEGATIVE_RANGE": "Negative range",
        "INCONCLUSIVE_RANGE": "Inconclusive",
        "UNKNOWN": "Unknown",
    }
    direction_colors = {
        "POSITIVE_RANGE": MINT,
        "NEGATIVE_RANGE": CORAL,
        "INCONCLUSIVE_RANGE": GOLD,
        "UNKNOWN": GRID,
    }
    donut = go.Figure(
        go.Pie(
            labels=[direction_labels.get(x, x.title()) for x in direction_counts.index],
            values=direction_counts.values,
            hole=0.7,
            marker_colors=[
                direction_colors.get(x, MUTED) for x in direction_counts.index
            ],
            textinfo="percent",
            hovertemplate="%{label}<br>%{value:,} episodes<extra></extra>",
        )
    )
    donut.add_annotation(
        text=f"<b>{len(scorecards):,}</b><br><span style='font-size:11px'>episodes</span>",
        showarrow=False,
    )
    donut.update_layout(title="Evidence direction", showlegend=True)
    st.plotly_chart(
        polish_figure(donut, height=390, left=28, right=28, bottom=74),
        width="stretch",
        theme=None,
        config=CHART_CONFIG,
    )

section_header(
    "02 / campaign signal",
    "Actual sales against the no-promotion forecast",
    "Intervals come from past non-promotion residuals; they are uncertainty ranges, not causal confidence intervals.",
)

episode_options = scorecards.sort_values(
    "forecasted_incremental_revenue", ascending=False
).head(100)
episode_options = episode_options.assign(
    display=lambda d: d.apply(
        lambda r: (
            f"Product {int(r.product_id)} · {r.department} · week {int(r.promotion_start_week)} · {compact_number(r.forecasted_incremental_revenue, currency=True)} lift"
        ),
        axis=1,
    )
)
selected_label = st.selectbox(
    "Campaign episode",
    episode_options["display"].tolist(),
    label_visibility="collapsed",
)
selected = episode_options.loc[episode_options["display"].eq(selected_label)].iloc[0]

episode_weeks = query_df(
    """SELECT week_no, effect_period, actual_sales, counterfactual_sales,
              counterfactual_lower, counterfactual_upper
       FROM analytics.model_product_week_effects
       WHERE product_media_episode_id = %s ORDER BY week_no""",
    (selected["product_media_episode_id"],),
)

signal_left, signal_right = st.columns([1.65, 1], gap="large")
with signal_left:
    signal = go.Figure()
    signal.add_trace(
        go.Scatter(
            x=episode_weeks["week_no"],
            y=episode_weeks["counterfactual_upper"],
            line={"width": 0},
            hoverinfo="skip",
            showlegend=False,
        )
    )
    signal.add_trace(
        go.Scatter(
            x=episode_weeks["week_no"],
            y=episode_weeks["counterfactual_lower"],
            line={"width": 0},
            fill="tonexty",
            fillcolor="rgba(105,115,134,.14)",
            name="Forecast interval",
            hoverinfo="skip",
        )
    )
    signal.add_trace(
        go.Scatter(
            x=episode_weeks["week_no"],
            y=episode_weeks["counterfactual_sales"],
            mode="lines+markers",
            name="Counterfactual",
            line={"color": MUTED, "width": 2, "dash": "dot"},
            hovertemplate="Week %{x}<br>Forecast $%{y:,.2f}<extra></extra>",
        )
    )
    signal.add_trace(
        go.Scatter(
            x=episode_weeks["week_no"],
            y=episode_weeks["actual_sales"],
            mode="lines+markers",
            name="Actual",
            line={"color": MINT, "width": 3},
            marker={"size": 7, "line": {"color": "white", "width": 2}},
            hovertemplate="Week %{x}<br>Actual $%{y:,.2f}<extra></extra>",
        )
    )
    promo = episode_weeks[episode_weeks["effect_period"].eq("PROMOTION")]
    if not promo.empty:
        signal.add_vrect(
            x0=promo["week_no"].min() - 0.45,
            x1=promo["week_no"].max() + 0.45,
            fillcolor="rgba(18,169,123,.08)",
            line_width=0,
            annotation_text="PROMOTION",
            annotation_position="top left",
        )
    signal.update_layout(
        title="Campaign evidence trace",
        xaxis_title="Retail week",
        yaxis_title="Sales value",
    )
    st.plotly_chart(
        polish_figure(signal, height=410, left=64, bottom=82),
        width="stretch",
        theme=None,
        config=CHART_CONFIG,
    )

with signal_right:
    action = str(selected["recommended_next_action"]).replace("_", " ").title()
    st.markdown(
        f"""<div class="decision-card"><span class="status-chip">Decision cue</span>
        <h3>{action}</h3><p>Observed sales were <strong>{compact_number(selected["actual_sales"], currency=True)}</strong>
        versus a <strong>{compact_number(selected["counterfactual_sales"], currency=True)}</strong> forecast.
        The estimated incremental range is <strong>{compact_number(selected["incremental_revenue_lower"], currency=True)}</strong>
        to <strong>{compact_number(selected["incremental_revenue_upper"], currency=True)}</strong>.</p>
        <p class="metric-note">Profit and ROI remain unavailable because margin and campaign cost are missing.</p></div>""",
        unsafe_allow_html=True,
    )
    metric_grid(
        [
            (
                "Incremental revenue",
                compact_number(
                    selected["forecasted_incremental_revenue"], currency=True
                ),
                "Forecasted, not causal",
                "positive"
                if selected["forecasted_incremental_revenue"] >= 0
                else "risk",
            ),
            (
                "Lift rate",
                pct(selected["forecasted_lift_pct"]),
                str(selected["lift_status"]).replace("_", " ").title(),
                "",
            ),
            (
                "Confidence",
                str(selected["confidence_status"]).split("_")[0].title(),
                "Empirical forecast interval confidence",
                "",
            ),
            (
                "Portfolio offset",
                compact_number(
                    selected["potential_cannibalized_revenue"], currency=True
                ),
                str(selected["cannibalization_status"]).replace("_", " ").title(),
                "risk"
                if pd.notna(selected["potential_cannibalized_revenue"])
                and selected["potential_cannibalized_revenue"] > 0
                else "",
            ),
        ],
        columns=2,
    )

section_header(
    "03 / rank & risk",
    "Where the strongest signals sit",
    "Rankings compare only eligible forecasted-counterfactual episodes.",
)

rank_left, rank_right = st.columns([1.35, 1], gap="large")
with rank_left:
    ranked = (
        pd.concat(
            [
                scorecards.nlargest(7, "forecasted_incremental_revenue"),
                scorecards.nsmallest(5, "forecasted_incremental_revenue"),
            ]
        )
        .drop_duplicates("product_media_episode_id")
        .sort_values("forecasted_incremental_revenue")
    )
    ranked["label"] = ranked.apply(
        lambda r: (
            f"{int(r.product_id)} · {str(r.sub_commodity_desc)[:14]}"
            f" · W{int(r.promotion_start_week)}"
        ),
        axis=1,
    )
    bar_colors = np.where(ranked["forecasted_incremental_revenue"] >= 0, MINT, CORAL)
    ranking = go.Figure(
        go.Bar(
            x=ranked["forecasted_incremental_revenue"],
            y=ranked["label"],
            orientation="h",
            marker_color=bar_colors,
            text=ranked["forecasted_incremental_revenue"].map(lambda x: f"${x:,.0f}"),
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{y}<br>Incremental revenue $%{x:,.2f}<extra></extra>",
        )
    )
    ranking.add_vline(x=0, line_color=INK, line_width=1)
    ranking.update_layout(
        title="Best and weakest campaign signals",
        xaxis_title="Forecasted incremental revenue",
        yaxis_title="",
    )
    st.plotly_chart(
        polish_figure(ranking, height=520, left=180, right=48, bottom=58),
        width="stretch",
        theme=None,
        config=CHART_CONFIG,
    )

with rank_right:
    scatter = go.Figure()
    for direction, color, label in [
        ("POSITIVE_RANGE", MINT, "Positive range"),
        ("NEGATIVE_RANGE", CORAL, "Negative range"),
        ("INCONCLUSIVE_RANGE", GOLD, "Inconclusive"),
    ]:
        part = scorecards[scorecards["effect_direction"].eq(direction)]
        scatter.add_trace(
            go.Scatter(
                x=part["counterfactual_sales"],
                y=part["forecasted_incremental_revenue"],
                mode="markers",
                name=label,
                marker={
                    "color": color,
                    "size": 8,
                    "opacity": 0.72,
                    "line": {"color": "white", "width": 1},
                },
                customdata=np.stack([part["product_id"], part["department"]], axis=-1)
                if not part.empty
                else None,
                hovertemplate="Product %{customdata[0]}<br>%{customdata[1]}<br>Baseline $%{x:,.0f}<br>Lift $%{y:,.0f}<extra></extra>",
            )
        )
    scatter.add_hline(y=0, line_color=GRID)
    scatter.update_layout(
        title="Scale versus incremental signal",
        xaxis_title="Counterfactual sales",
        yaxis_title="Forecasted incremental revenue",
    )
    st.plotly_chart(
        polish_figure(scatter, height=480, left=76, bottom=88),
        width="stretch",
        theme=None,
        config=CHART_CONFIG,
    )

section_header(
    "04 / activation funnel",
    "Reach is not redemption",
    "Coupon figures are descriptive household counts and are not joined to media-effect estimates.",
)

coupon_labels = coupons.apply(
    lambda r: f"Campaign {int(r.campaign)} · {r.campaign_type}", axis=1
).tolist()
coupon_label = st.selectbox(
    "Coupon campaign", coupon_labels, label_visibility="collapsed"
)
coupon = coupons.iloc[coupon_labels.index(coupon_label)]
funnel_values = [
    coupon["targeted_households"],
    coupon["reached_households"],
    coupon["eligible_product_purchasing_households"],
    coupon["confidently_redeeming_households"],
]
funnel = go.Figure(
    go.Funnel(
        y=["Targeted", "Reached", "Bought eligible product", "Confident redemption"],
        x=funnel_values,
        textinfo="value+percent initial",
        marker={"color": [INK, "#405477", GOLD, MINT]},
        connector={"line": {"color": GRID, "width": 1}},
        hovertemplate="%{y}<br>%{x:,} households<extra></extra>",
    )
)
funnel.update_layout(title=f"Campaign {int(coupon['campaign'])} household path")
st.plotly_chart(
    polish_figure(funnel, height=360, left=180, right=36, bottom=34),
    width="stretch",
    theme=None,
    config=CHART_CONFIG,
)

st.caption(
    "Method note · Counterfactuals use a leakage-safe 13-week product-week rolling median. "
    "Promotion and washout observations are excluded from normal-demand history. "
    "No margin or campaign-cost fields are available, so profit and ROI remain intentionally blank."
)
