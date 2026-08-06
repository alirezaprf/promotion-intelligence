# ML-ready dataset — step 7

## Output

`analytics.model_ml_dataset` is a fold-aware, transformed dataset prepared for a
future global model. This step does not instantiate, fit, tune, or save a model.

`analytics.model_ml_feature_manifest` is the only allowed ML input list. It maps
each output feature to the reviewed Step 4 source feature and transformation.

## Rows and eligibility

Each product-store-week may appear in multiple folds because expanding training
windows are explicit. The unique key is:

```text
fold_id × product_id × store_id × week_no
```

- `training_eligible`: training split, normal-demand row, non-null target.
- `forecast_evaluation_eligible`: evaluation split with an observed target.
- `promotion_effect_eligible`: evaluation media row in a complete episode whose
  full two-week washout fits in the fold.
- `is_final_test_evaluation`: locked final-test evaluation row.

## Transformations

- Categories remain strings; missing values are the explicit `UNKNOWN` level.
- Revenue-derived targets and mean histories use signed `log1p`:
  `sign(x) * ln(1 + abs(x))`. This preserves zero and valid negative returns.
- Nonnegative history lengths, counts, support, and volatility use `log1p`.
- Time index and zero-rate features remain unscaled.
- Missing numerical history remains SQL null. `log1p(NULL)` remains null.
- Raw and signed-`log1p` revenue targets are retained, but neither is a feature.

Treatment labels and the selected simple-baseline prediction are audit/scoring
columns only and do not appear in the feature manifest.

## Memory contract

The dataset stays in PostgreSQL. A future trainer must query one fold and split
at a time and select columns from the manifest; it must not load raw facts or all
folds into memory simultaneously.
