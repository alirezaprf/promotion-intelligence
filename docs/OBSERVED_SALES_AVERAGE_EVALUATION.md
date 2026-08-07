# Positive-observed-sales moving-average evaluation

## Question

Can simple averages improve sparse counterfactual prediction if zero and missing
weeks are treated as unknown and only prior positive, fully normal sales are
used?

## Grid

- Grains: product-week and product-store-week
- Methods: SMA, linear WMA, normalized EMA
- Observation windows: last 4, 8, and 13 positive normal observations
- Minimum history: 2 observations
- Validation: chronological weeks 71–80 and 81–90
- Audit-only weeks 91–101 were not accessed

This predicts **sales amount conditional on a positive observed sale**. It does
not predict whether a product will sell in a week. Missing and zero weeks are
not converted into demand observations.

## Best new preset by grain

| Grain | Winner | Coverage | MAE | RMSE | WAPE | Bias |
|---|---|---:|---:|---:|---:|---:|
| Product-week | WMA-8 | 99.22% | 18.92 | 29.50 | 30.44% | +1.06% |
| Product-store-week | SMA-13 | 88.98% | 1.60 | 4.17 | 41.14% | -5.88% |

Both passed the predeclared per-fold coverage, WAPE, and bias gates.

## Current-baseline comparison

The current product-week baseline remains the 13-calendar-week rolling median,
which can include observed zeros. On positive validation targets it achieved:

| Model | Coverage | MAE | RMSE | WAPE | Bias |
|---|---:|---:|---:|---:|---:|
| Current rolling median-13 | 88.28% | 19.93 | 32.08 | 31.72% | +2.42% |
| New WMA-8 | 99.22% | 18.92 | 29.50 | 30.44% | +1.06% |

The new WMA-8 covers 127 of 128 targets, versus 113 for the current baseline.
However, on the exact 112 rows predicted by both models:

| Model on common rows | MAE | RMSE | WAPE | Bias |
|---|---:|---:|---:|---:|
| Current rolling median-13 | 19.11 | 30.44 | 30.63% | +4.06% |
| New WMA-8 | 19.62 | 30.44 | 31.46% | +2.38% |

Therefore WMA-8 is the best new product-week preset and improves coverage, but
it is not a proven accuracy replacement on common rows. The defensible MVP is
to keep the current median where available and test WMA-8 as a clearly labelled
positive-history fallback.

At product-store-week grain, SMA-13 materially beat the current median on common
positive rows (40.69% versus 77.67% WAPE). It still cannot be summed across all
stores as a total demand forecast because sale occurrence is not modeled.

## Reproduce

```powershell
$env:PGPASSWORD = "<database password>"
$env:PYTHONPATH = "src"
python -m promo_intelligence.evaluate_observed_averages
```

The run writes JSON and CSV artifacts under
`artifacts/observed_sales_averages/runs/<run-id>/` and creates inspectable
`analytics.exp_observed_average_*` experiment views.
