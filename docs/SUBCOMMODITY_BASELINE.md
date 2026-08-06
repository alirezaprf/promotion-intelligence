# Sub-commodity-week baseline

## Purpose

This is an independent category-level forecasted counterfactual for the later
copilot and portfolio diagnostics. It does not replace or refine product-week
predictions.

## Grain and population

```text
department × commodity × sub-commodity × week
```

Revenue is summed across observed rows from reporting stores whose media state
is known. The full hierarchy path is the entity key because a sub-commodity
label alone is not guaranteed to be unique. Absent entity-weeks are unknown and
are not filled with zero.

## Leakage controls

- Only fully normal two-week-washout history enters each median.
- Every rolling window ends at `week - 1`.
- Selection uses validation weeks 71–90 only.
- Weeks 91–101 exist for later frozen-model reporting but cannot select the
  window or thresholds.
- Product/media/current-week values are not model inputs.

## Result

The 13-week median was the only candidate that passed the predeclared 80%
coverage, 0.90 WAPE, and 0.25 absolute-bias gates in both folds. Its WAPE was
0.295/0.343, coverage 93.1%/84.6%, and bias 0.152/-0.025.

The 4-week candidate had the lowest pooled WAPE among its covered rows but was
rejected because coverage fell to 74.1%/56.9%. This prevents selecting a model
that looks accurate only after omitting difficult rows.

## Reproduction

```powershell
$env:PGPASSWORD = "<database password>"
$env:PYTHONPATH = "src"
python -m promo_intelligence.build_subcommodity_baseline
```

The command creates:

- `analytics.model_subcommodity_week`
- `analytics.model_subcommodity_predictions`
- `analytics.model_subcommodity_metrics`
- `analytics.model_subcommodity_selection`
- `analytics.model_subcommodity_validation`

Run metadata, SQL hashes, metrics, scope, and missing-data policy are written to
`artifacts/model_recovery/subcommodity/runs/<run-id>/run.json`.
