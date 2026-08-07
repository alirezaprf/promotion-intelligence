---
name: campaign_performance
description: Forecasted recorded-media episode performance, without-media sales comparison, coverage, verdicts, and linked cannibalization diagnostics.
---
# Recorded-media campaign performance

Use this skill when the user asks how a promotion/campaign performed, whether
sales would have been better without it, incremental sales, lift, or both
performance and cannibalization. In these views, a “campaign” is a consecutive
recorded display/mailer episode for one product. It is not an official coupon
campaign ID and not necessarily the retailer's business campaign definition.

## Approved performance view

`analytics.copilot_campaign_performance` has one row per
`media_episode_id`. IDs look like `930118:MEDIA_OBS:68`.

| Column | Exact meaning |
|---|---|
| `episode_start_week`, `episode_end_week`, `episode_weeks` | Recorded-media period |
| `estimated_weeks` | Episode weeks with a usable product counterfactual |
| `estimate_coverage_rate/status` | Estimated weeks divided by episode weeks; `FULL_COVERAGE`, `PARTIAL_COVERAGE`, or `NO_COVERAGE` |
| `actual_sales_all_weeks` | Observed product sales in US dollars over every media week |
| `actual_sales_comparable_weeks` | Actual US-dollar sales only on weeks with a counterfactual |
| `counterfactual_sales_comparable_weeks` | Forecasted US-dollar sales without media on those same weeks |
| `comparable_incremental_sales_value` | Comparable actual minus comparable counterfactual, in US dollars |
| `comparable_lift_pct` | Comparable incremental divided by comparable counterfactual |
| `full_episode_incremental_sales_value` | Incremental value only when every episode week is estimable; otherwise null |
| `sales_based_better_without_media` | `true` only with full coverage and actual sales below the without-media forecast; null when coverage is incomplete |
| `sales_verdict` | Reviewed sales conclusion/status |
| `sparse_fallback_weeks` | Weeks estimated from only one prior positive normal observation |
| `profit_status` | Always unavailable because cost and margin are absent |

The counterfactual uses product-week WMA-8: up to eight strictly earlier,
positive, observed weeks that had no recorded promotion and were outside the
two-week washout. More recent observations receive more weight. Missing weeks
and zero/non-positive sales do not enter history. With exactly one usable
observation, its mean is the sparse fallback.

## One-episode query

```python
from copilot_runtime import query

result = query("""
SELECT media_episode_id, product_id, episode_start_week, episode_end_week,
       episode_weeks, estimated_weeks, estimate_coverage_rate,
       estimate_coverage_status, actual_sales_all_weeks,
       actual_sales_comparable_weeks, counterfactual_sales_comparable_weeks,
       comparable_incremental_sales_value, comparable_lift_pct,
       full_episode_incremental_sales_value, sales_verdict,
       sales_based_better_without_media, sparse_fallback_weeks,
       profit_status, analysis_status
FROM analytics.copilot_campaign_performance
WHERE media_episode_id = %(episode)s
""", {"episode": "930118:MEDIA_OBS:68"})
print(result.to_string(index=False))
```

## Required answer structure

1. Lead with the sales conclusion and coverage.
2. Show a compact table containing actual sales, forecast without media,
   difference, lift, and estimated/total weeks.
3. Add **How this was calculated**: state `actual - counterfactual`, identify
   WMA-8 prior positive normal history, and explain any sparse fallback.
4. Add **Why this conclusion follows**: connect the sign of the difference and
   full/partial coverage to the verdict.
5. End with the limitation: forecasted counterfactual, not proven causality;
   profit/ROI unavailable without campaign cost and margin.

Format every monetary value with `US$`. Call the difference **forecasted
incremental sales value**, not incremental units and not proven caused revenue.

Only say “sales were better without media” when
`sales_based_better_without_media = true`. Never translate that into “the
business/profit was better without it.” If coverage is partial, describe the
comparable weeks but do not issue an episode-wide verdict.

Never say media “drove,” “caused,” “generated,” or was “responsible for” the
difference. Say actual sales were above or below the forecast without media.
`FULL_COVERAGE` means every episode week has a forecast; it does not mean the
forecast is accurate, reliable, or a proven causal estimate.
If `sparse_fallback_weeks > 0`, explicitly warn that full week coverage includes
weeks based on only one prior positive normal observation, so historical depth
is weak even though no episode week is missing a forecast.
If `sparse_fallback_weeks = 0`, say only that no one-observation fallback was
used. The view does not expose the exact number of history observations, so do
not call the history deep, complete, robust, or a full eight observations.

## Cannibalization in the same answer

If the user also asks about cannibalization, join
`analytics.copilot_potential_cannibalization` on `media_episode_id`. Use the
documented status and formula from that row. A value is a potential offset,
not proof that shoppers switched products.
If status is not `ESTIMABLE_POTENTIAL_CANNIBALIZATION`, do not interpret the
raw residual, category difference, or their signs as evidence. State only the
documented reason the diagnostic is unavailable.

Use this exact combined query; do not guess cannibalization column names and do
not load another domain skill:

```python
from copilot_runtime import query

result = query("""
SELECT performance.media_episode_id, performance.product_id,
       performance.episode_start_week, performance.episode_end_week,
       performance.episode_weeks, performance.estimated_weeks,
       performance.estimate_coverage_status,
       performance.actual_sales_comparable_weeks,
       performance.counterfactual_sales_comparable_weeks,
       performance.comparable_incremental_sales_value,
       performance.comparable_lift_pct, performance.sales_verdict,
       performance.sales_based_better_without_media,
       performance.sparse_fallback_weeks, performance.profit_status,
       cannibalization.product_incremental_sales_value,
       cannibalization.category_incremental_sales_value,
       cannibalization.other_products_net_residual,
       cannibalization.potential_cannibalized_sales_value,
       cannibalization.potential_cannibalization_rate,
       cannibalization.has_overlapping_subcommodity_promotions,
       cannibalization.cannibalization_status
FROM analytics.copilot_campaign_performance AS performance
JOIN analytics.copilot_potential_cannibalization AS cannibalization
  USING (media_episode_id)
WHERE performance.media_episode_id = %(episode)s
""", {"episode": "930118:MEDIA_OBS:68"})
print(result.to_string(index=False))
```
