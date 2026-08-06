# Product-week promotion effects

## Estimand

The workflow estimates observed weekly product revenue minus a forecasted
no-promotion baseline across reporting stores with known media state.

```text
forecasted incremental revenue = actual revenue - counterfactual revenue
```

This is not automatically a causal estimate. Store exposure may be partial,
inventory is unavailable, and absent product-weeks are not assumed to be zero.

## Baseline and periods

- Baseline: median of fully normal product totals in the prior 13 calendar weeks
- Minimum history: two observations
- Promotion: at least one known-media store has display or mailer media
- Washout: up to two weeks after a contiguous product-level media episode
- Target: all reporting known-media stores, including untreated stores
- Partial exposure: always flagged when promoted stores are fewer than reporting
  known-media stores

## Empirical uncertainty

Normal validation residuals from weeks 71–90 calibrate a pooled 5th/95th
residual range. The 121 calibration rows produced residual bounds of -60 and
+40 sales-value units and 92.6% empirical row coverage.

For a promotion row:

```text
counterfactual interval = prediction + residual bounds, floored at zero
incremental interval    = actual - reversed counterfactual bounds
```

Episode bounds sum the week-level bounds. They are transparent sensitivity
ranges, not independently calibrated episode-level confidence intervals.

## Coverage result

| Status | Episodes | Interpretation |
|---|---:|---|
| `FULL_COVERAGE` | 241 | Every promotion/washout target row is estimable |
| `PARTIAL_COVERAGE` | 34 | Some rows are missing valid history |
| `NOT_ESTIMABLE` | 418 | No numerical effect should be reported |

Only the first two groups may enter numerical scorecards, and partial coverage
must remain visible. Incremental revenue across those groups is 42,462.31 in
dataset sales-value units; it must not be presented as profit.

## Unavailable economics

The dataset does not provide trustworthy campaign cost, unit margin, or unit
cost for this workflow. Therefore incremental profit and ROI are unavailable.
The episode table returns null `incremental_margin`, `campaign_cost`,
`incremental_profit`, and `roi` fields with status
`UNAVAILABLE_MISSING_MARGIN_AND_CAMPAIGN_COST`. No placeholder or guessed value
is substituted.

## Reproduction

```powershell
$env:PGPASSWORD = "<database password>"
$env:PYTHONPATH = "src"
python -m promo_intelligence.build_promotion_effects
```

The workflow creates:

- `analytics.model_product_week_counterfactuals`
- `analytics.model_product_week_residual_calibration`
- `analytics.model_product_media_episodes`
- `analytics.model_product_week_effects`
- `analytics.model_product_media_episode_effects`
- `analytics.model_promotion_effect_validation`

Run metadata records configuration, SQL hashes, calibration, coverage statuses,
available economics, and unavailable economics under
`artifacts/promotion_effects/runs/<run-id>/run.json`.
