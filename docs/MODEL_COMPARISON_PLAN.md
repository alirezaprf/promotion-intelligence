# Advanced model comparison — step 8

## Question

Can a global Ridge, XGBoost, or CatBoost model predict normal weekly revenue
more accurately than the selected `rolling_median_13` baseline?

## Candidates

| Candidate | Inputs | Fold-local preparation |
|---|---|---|
| Ridge | 27 manifest features | signed-log target; median imputation, missing indicators, one-hot categories, scaling |
| XGBoost | 27 manifest features | raw revenue with Tweedie loss; median imputation, missing indicators, one-hot categories |
| CatBoost | 27 manifest features | raw revenue with Tweedie loss; native categories and numerical null handling |
| Rolling median | existing selected prediction | no retraining; comparison benchmark |

Ridge predicts the signed-`log1p` revenue target. The two boosted candidates use
Tweedie loss on raw nonnegative revenue because product-store demand is
zero-heavy. Every prediction is evaluated in raw revenue units. A Tweedie run
fails explicitly if a training fold contains negative revenue; raw data is never
silently modified.

## Leakage barriers

- Train only where `training_eligible` is true.
- Fit every encoder, imputer, scaler, and model separately inside each fold.
- Use only columns in `analytics.model_ml_feature_manifest`.
- Never use treatment labels, current sales, baseline predictions, or future
  weeks as features.
- Use fixed model settings; do not early-stop or tune on the final test.
- Select using normal-demand rows from `validation_1` and `validation_2` only.
- Freeze the winning model family before reading final-test metrics.

## Fair comparison

Report two validation views:

1. Full ML coverage on all eligible normal validation targets.
2. Common-row metrics where the selected rolling-median baseline also has a
   prediction.

The winner is the simplest candidate with credible fold stability and the best
common-row validation WAPE. Prefer an ML model only when it beats the baseline
without materially worse bias or major segment failures. The baseline may win.

## Safety stop

Stop before final-test reporting if a candidate produces non-finite values,
large negative-prediction rates, extreme prediction scale, near-zero coverage,
or clearly nonsensical aggregate errors. Do not silently clip or hide failures.

## Execution order

```text
implement + synthetic tests
        ↓
taskcheck → commit
        ↓
train Ridge / XGBoost / CatBoost on validation folds
        ↓
sanity audit + validation-only selection
        ↓
taskcheck → commit
        ↓
train frozen winner on weeks 10–90
        ↓
evaluate once on weeks 91–101
        ↓
taskcheck → commit
```
