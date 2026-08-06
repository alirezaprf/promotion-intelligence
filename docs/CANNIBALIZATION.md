# Potential cannibalization diagnostic

## Method

For one promoted product inside a sub-commodity:

```text
other-products net residual
    = sub-commodity incremental revenue - product incremental revenue

potential cannibalized revenue
    = max(product incremental revenue - sub-commodity incremental revenue, 0)
```

The product and sub-commodity values come from separate frozen 13-week median
counterfactuals over the same promotion and media-washout weeks.

## Eligibility

A numerical value is produced only when:

- every product effect row has sufficient normal history;
- every sub-commodity effect row has sufficient normal history;
- the product has one stable full hierarchy path;
- no other product in the sub-commodity is promoted during the comparison;
- the promoted product has positive forecasted incremental revenue.

Otherwise `potential_cannibalized_revenue` is null and
`cannibalization_status` explains why.

## Result

| Status | Episodes |
|---|---:|
| `ESTIMABLE_POTENTIAL_CANNIBALIZATION` | 113 |
| `INSUFFICIENT_PRODUCT_COVERAGE` | 452 |
| `INSUFFICIENT_CATEGORY_COVERAGE` | 71 |
| `OVERLAPPING_CATEGORY_PROMOTIONS` | 16 |
| `NO_POSITIVE_PRODUCT_LIFT` | 41 |

Only 3 of 113 comparable episodes had a positive possible offset. Their total
was 91.33 sales-value units; the other 110 were zero. This does not prove that
specific products substituted for one another. Independent baseline error,
changing availability, and unobserved inventory may also explain the gap.

Every row therefore has:

```text
analysis_label = potential_cannibalization
causal_claim   = false
```

## Reproduction

```powershell
$env:PGPASSWORD = "<database password>"
$env:PYTHONPATH = "src"
python -m promo_intelligence.build_cannibalization
```

Outputs:

- `analytics.model_product_hierarchy`
- `analytics.model_subcommodity_counterfactuals`
- `analytics.model_cannibalization_episode_diagnostics`
- `analytics.model_cannibalization_validation`
- `artifacts/cannibalization/runs/<run-id>/run.json`
