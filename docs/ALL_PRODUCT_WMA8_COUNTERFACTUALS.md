# All-product WMA-8 counterfactuals

This disposable-MVP build targets every product-week with recorded display or
mailer activity and an observed sales context. It is no longer limited to the
100 modeling products.

## Simple rule

| Prior positive normal weeks | Output | Status |
|---:|---|---|
| 2 or more | WMA over the latest 8 observations | `WMA_ESTIMATE` |
| Exactly 1 | Mean of the available history (that one value) | `SPARSE_HISTORY_FALLBACK` |
| 0; no prior normal week | No estimate | `NO_PRIOR_NORMAL_WEEK` |
| 0; prior normal rows exist | No estimate | `NO_POSITIVE_PRIOR_NORMAL_SALES` |

“Normal” means no recorded promotion signal and not within the following
two-week washout. Only strictly earlier positive observed product-weeks enter
the estimate. Missing weeks are not interpreted as zero.

Two flags deliberately answer different questions:

- `has_no_prior_normal_week`: no usable normal week existed before this target.
- `has_no_normal_week_in_observed_data`: the product has no normal week anywhere
  in the complete observed dataset. This is metadata only and never enters the
  prediction, because later weeks would leak future information.

The output is a **forecasted counterfactual**, not a proven causal effect. A
counterfactual is deliberately left null when there is no positive history;
the build never invents a fallback value from another product.

## Build and inspect

```powershell
python -m promo_intelligence.build_all_product_counterfactuals
```

Primary views:

- `analytics.model_all_product_wma8_counterfactuals`: one row per target
- `analytics.model_all_product_wma8_history`: auditable input observations
- `analytics.model_all_product_history_flags`: one all-history row per product
- `analytics.model_all_product_wma8_summary`: status-level coverage
- `analytics.model_all_product_wma8_validation`: build checks and counts
- `analytics.model_all_product_media_episode_performance`: actual versus
  forecasted-without-media episode results and coverage-aware sales verdict
- `analytics.model_all_product_episode_cannibalization`: strictly eligible
  potential same-sub-category sales offset; never a proven switching claim
