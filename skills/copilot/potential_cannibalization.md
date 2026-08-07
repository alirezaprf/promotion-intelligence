---
name: potential_cannibalization
description: Potential same-sub-commodity sales offset during a recorded-media episode, with strict eligibility statuses and non-causal interpretation.
---
# Potential cannibalization

Use `analytics.copilot_potential_cannibalization`. One row represents one
recorded-media episode for one promoted product.

## What the diagnostic compares

The product and its full sub-commodity each receive an independent WMA-8
without-media forecast over the same episode weeks.

```text
product incremental = product actual - product counterfactual
category incremental = sub-category actual - sub-category counterfactual
other-products residual = category incremental - product incremental
potential cannibalized sales = max(product incremental - category incremental, 0)
potential rate = potential cannibalized sales / product incremental
```

The value is available only for status
`ESTIMABLE_POTENTIAL_CANNIBALIZATION`. This requires:

- full product counterfactual coverage;
- full sub-category counterfactual coverage;
- no other promoted product in the same sub-category during the episode;
- positive forecasted product incremental sales value.

## Status translation

| Status | Say this simply |
|---|---|
| `ESTIMABLE_POTENTIAL_CANNIBALIZATION` | The diagnostic is comparable; report the potential amount/rate |
| `INSUFFICIENT_PRODUCT_COVERAGE` | The promoted product lacks forecasts for every episode week |
| `INSUFFICIENT_CATEGORY_COVERAGE` | The sub-category lacks forecasts for every episode week |
| `OVERLAPPING_SUBCOMMODITY_PROMOTIONS` | Another product was also promoted, so the offset cannot be isolated |
| `NO_POSITIVE_PRODUCT_LIFT` | Actual product sales did not exceed its without-media forecast, so cannibalization is not calculated |
| `MISSING_PRODUCT_HIERARCHY` | The required sub-category mapping is unavailable |

## Query

```python
from copilot_runtime import query

result = query("""
SELECT media_episode_id, product_id, department, commodity_desc,
       sub_commodity_desc, episode_start_week, episode_end_week,
       compared_weeks, product_actual_sales, product_counterfactual_sales,
       product_incremental_sales_value, category_actual_sales,
       category_counterfactual_sales, category_incremental_sales_value,
       other_products_net_residual, potential_cannibalized_sales_value,
       potential_cannibalization_rate, cannibalization_status,
       has_overlapping_subcommodity_promotions, analysis_status
FROM analytics.copilot_potential_cannibalization
WHERE media_episode_id = %(episode)s
""", {"episode": "930118:MEDIA_OBS:68"})
print(result.to_string(index=False))
```

Lead with whether the diagnostic is estimable. If it is estimable, show the
product and category actual/counterfactual/difference in a table, format every
monetary value with `US$`, and explain the subtraction in ordinary language.
Always say **potential cannibalization**, never “proved cannibalization” or
“customers switched.” Independent forecast error, availability, and
unobserved inventory can create the same pattern.

Only interpret product/category residuals when status is
`ESTIMABLE_POTENTIAL_CANNIBALIZATION`. For every other status, report only the
status and the documented eligibility reason. Do not show or interpret the raw
residual/category values because they are confounded or incomplete.
