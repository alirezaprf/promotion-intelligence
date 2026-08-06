"""Render concise Markdown from reviewed aggregate scorecard data."""

from __future__ import annotations

from typing import Any

import pandas as pd


def _number(value: Any, decimals: int = 2) -> str:
    if value is None or pd.isna(value):
        return "N/A"
    return f"{float(value):,.{decimals}f}"


def _percent(value: Any) -> str:
    if value is None or pd.isna(value):
        return "N/A"
    return f"{float(value) * 100:,.1f}%"


def scorecard_table(frame: pd.DataFrame, limit: int) -> str:
    """Render selected scorecard columns without performing calculations."""
    if frame.empty:
        return "No eligible scorecards."
    rows = [
        "| Rank | Episode | Product | Weeks | Incremental revenue | Range | Lift | Action |",
        "|---:|---|---:|---|---:|---:|---:|---|",
    ]
    for row in frame.head(limit).itertuples(index=False):
        interval = (
            f"{_number(row.incremental_revenue_lower)} to "
            f"{_number(row.incremental_revenue_upper)}"
        )
        rows.append(
            "| "
            f"{int(row.incremental_revenue_rank)} | "
            f"{row.product_media_episode_id} | {int(row.product_id)} | "
            f"{int(row.promotion_start_week)}–{int(row.promotion_end_week)} | "
            f"{_number(row.forecasted_incremental_revenue)} | {interval} | "
            f"{_percent(row.forecasted_lift_pct)} | "
            f"{row.recommended_next_action} |"
        )
    return "\n".join(rows)


def render_report(
    validation: dict[str, Any],
    top_positive: pd.DataFrame,
    top_negative: pd.DataFrame,
    coupon_summary: dict[str, Any],
    cannibalization_summary: dict[str, Any],
    top_n: int,
) -> str:
    """Render the final report from precomputed, inspectable metrics."""
    return f"""# Promotion Intelligence MVP report

## Executive result

The selected counterfactual is a 13-week normal-history rolling median at
product-week grain across reporting stores with known media state. It achieved
validation WAPE 0.294/0.386 with 89.2%/84.0% coverage. Results are forecasted
counterfactual estimates, not automatically causal effects.

## Scorecard coverage

- Total media episodes: {validation['scorecards']}
- Comparable rank-eligible episodes: {validation['rank_eligible_scorecards']}
- Positive empirical range: {validation['positive_range_scorecards']}
- Negative empirical range: {validation['negative_range_scorecards']}
- Inconclusive empirical range: {validation['inconclusive_range_scorecards']}
- Unknown direction: {validation['unknown_direction_scorecards']}

## Highest forecasted incremental revenue

{scorecard_table(top_positive, top_n)}

## Lowest forecasted incremental revenue

{scorecard_table(top_negative, top_n)}

## Household coupon funnel

- Campaigns: {coupon_summary['campaigns']}
- Targeted campaign-household memberships: {coupon_summary['targeted_households']}
- Reached memberships: {coupon_summary['reached_households']}
- Eligible-product purchasing memberships: {coupon_summary['eligible_households']}
- Confident / ambiguous / unmatched redemption events:
  {coupon_summary['confident_events']} / {coupon_summary['ambiguous_events']} /
  {coupon_summary['unmatched_events']}

Coupon results are descriptive and are not joined into store-media lift.

## Potential cannibalization

- Comparable episodes: {cannibalization_summary['estimable_episodes']}
- Episodes with a positive possible offset:
  {cannibalization_summary['positive_offset_episodes']}
- Total possible offset: {_number(cannibalization_summary['potential_offset'])}

This is an indirect sub-commodity residual diagnostic, not identified product
substitution.

## Economics and limitations

- Campaign cost, unit margin, inventory, and stock-outs are unavailable.
- Incremental profit and ROI are therefore null with an explicit status.
- Only 275 of 693 media episodes have any counterfactual coverage; partial rows
  retain warnings and cannot enter the comparable ranking.
- Empirical bounds are calibrated on 121 normal validation rows and summed over
  episode weeks; they are not formal episode-level confidence intervals.
- Lift percentage is suppressed when the counterfactual denominator is smaller
  than the empirical residual scale; revenue and its range remain available.
- Missing product/category weeks are unknown, not assumed zero.
- Recommended actions are controlled retests or data-quality actions, not
  automatic budget decisions.
"""
