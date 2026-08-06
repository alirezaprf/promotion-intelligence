---
name: counterfactual_analysis
description: How to use product and sub-commodity baselines without leakage or causal overclaiming.
---
# Counterfactual models

The product model is a 13-week rolling median of prior normal-demand weeks at
product-week grain across reporting stores with known media state. Validation
WAPE was 0.294/0.386 with 89.2%/84.0% coverage.

The independent sub-commodity model is also a 13-week prior normal-history
median at department × commodity × sub-commodity × week grain. Validation WAPE
was 0.295/0.343 with 93.1%/84.6% coverage.

Important rules:

- Features use prior weeks only; no current/future target leakage.
- Promotion and two-week washout rows are excluded from normal-history training.
- A null counterfactual means insufficient eligible history, not zero demand.
- Use `estimate_status`, `has_sufficient_history`, and `available_history`.
- Results are forecasted counterfactuals. Incremental revenue is actual minus
  counterfactual; it is not automatically a causal effect.
- Do not retrain or choose a different model during chat.

For one media episode's actual, baseline, lift, and empirical range, query the
reviewed scorecard directly:

```python
from copilot_runtime import query

effect = query("""
SELECT product_media_episode_id, actual_sales, counterfactual_sales,
       forecasted_incremental_revenue, incremental_revenue_lower,
       incremental_revenue_upper, estimate_status, has_partial_exposure
FROM analytics.model_media_episode_scorecards
WHERE product_media_episode_id = %(episode)s
""", {"episode": "930118:MEDIA:68"})
print(effect.to_string(index=False))
```
