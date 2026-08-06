"""Cached-output viewer for the reviewed hackathon MVP."""

from pathlib import Path

import pandas as pd
import streamlit as st


ROOT = Path(__file__).resolve().parent
SCORECARD_PATH = ROOT / "artifacts" / "scorecards" / "media_episode_scorecards.csv"
COUPON_PATH = ROOT / "artifacts" / "scorecards" / "coupon_campaign_funnel.csv"

st.set_page_config(page_title="Promotion Intelligence", layout="wide")
st.title("Promotion Intelligence MVP")
st.caption("Forecasted counterfactuals — not automatically causal effects")

if not SCORECARD_PATH.exists() or not COUPON_PATH.exists():
    st.error("Cached outputs are missing. Run the scorecard build command first.")
    st.stop()

scorecards = pd.read_csv(SCORECARD_PATH)
coupons = pd.read_csv(COUPON_PATH)

eligible = scorecards.loc[scorecards["rank_eligible"] == True].copy()  # noqa: E712
col1, col2, col3 = st.columns(3)
col1.metric("Media episodes", len(scorecards))
col2.metric("Comparable episodes", len(eligible))
col3.metric("Coupon campaigns", len(coupons))

st.subheader("Comparable media episode ranking")
st.dataframe(
    eligible.sort_values("incremental_revenue_rank").loc[
        :,
        [
            "incremental_revenue_rank",
            "product_media_episode_id",
            "product_id",
            "forecasted_incremental_revenue",
            "incremental_revenue_lower",
            "incremental_revenue_upper",
            "effect_direction",
            "recommended_next_action",
        ],
    ],
    use_container_width=True,
    hide_index=True,
)

st.subheader("Household coupon funnel")
st.dataframe(
    coupons.loc[
        :,
        [
            "campaign",
            "campaign_type",
            "targeted_households",
            "reached_households",
            "eligible_product_purchasing_households",
            "confident_redemption_events",
            "ambiguous_redemption_events",
            "unmatched_redemption_events",
            "funnel_status",
        ],
    ],
    use_container_width=True,
    hide_index=True,
)

st.info(
    "Profit and ROI are unavailable because margin and campaign cost are missing. "
    "Cannibalization is an indirect potential-offset diagnostic."
)
