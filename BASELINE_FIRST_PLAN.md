# Baseline-First Implementation Plan

This document defines the **first implementation milestone**. Coding agents must complete it before adding boosting, causal ML, deep forecasting, optimization, or dashboard polish.

## Objective

Create simple, leakage-safe demand baselines so the team can quickly understand:

- Whether demand is predictable at all
- Which products are sparse, volatile, seasonal, or trending
- How much improvement advanced models must provide
- Whether promotion lift estimates are sensitive to baseline choice
- Whether the data pipeline, splits, and metrics are trustworthy

The first milestone is not to build the best model. It is to create a transparent benchmark ladder.

## Required execution order

```text
Load + validate data
        ↓
Create complete product-date panel
        ↓
Label promotion / washout / stock-out periods
        ↓
Create time-based evaluation folds
        ↓
Run simple baseline ladder
        ↓
Produce predictions + metrics + diagnostic charts
        ↓
Review failure modes
        ↓
Only then add ML models
```

## Phase 0 — Data audit

Before fitting anything, produce:

- Dataset date range and grain
- Number of products, categories, stores, and campaigns
- Missing dates and duplicate product-date rows
- Zero-sales rate per product
- Promotion-day percentage per product
- Stock-out or availability coverage, if present
- Product history length
- Median and mean daily sales per product
- Products with too little history for each lag/window

Save machine-readable results to:

```text
artifacts/metrics/data_audit.json
artifacts/metrics/product_profiles.parquet
```

## Phase 1 — Mandatory baseline ladder

Implement every baseline below behind a common interface.

### B0 — Zero baseline

```text
prediction(t) = 0
```

Purpose: sanity check for sparse SKUs. A useful model must beat this where appropriate.

### B1 — Global mean

```text
prediction(product, t) = mean of past valid observations for that product
```

Use past observations only. Keep mainly as a weak reference.

### B2 — Last observed day

```text
prediction(t) = sales(t - 1)
```

Required because it is the simplest persistence model.

### B3 — Same weekday last week

```text
prediction(t) = sales(t - 7)
```

This is usually a stronger basic baseline for daily retail data with weekly seasonality.

### B4 — Seasonal median

```text
prediction(t) = median(sales[t-7], sales[t-14], sales[t-21], sales[t-28])
```

Use only available, valid historical values. This is the primary robust seasonal baseline.

### B5 — Shifted rolling mean

Test windows:

```text
7, 14, 28, 56 days
```

Implementation must use:

```python
series.shift(1).rolling(window).mean()
```

### B6 — Shifted rolling median

Test windows:

```text
7, 14, 28, 56 days
```

Primary default for noisy product series:

```text
28-day shifted non-promotion median
```

### B7 — Exponentially weighted mean

Test spans:

```text
7, 14, 28
```

Must be computed using only information available before the forecast date.

### B8 — Simple ensemble

Test at least:

```text
median(last-week, seasonal-median, rolling-28-median)
```

Simple ensembles are often more stable than one individual heuristic.

## Valid-history rules

Support two explicit modes and report both:

### Mode A — Observed-history baseline

Use all past valid demand, including historical promotions.

Purpose: general forecast benchmark.

### Mode B — Normal-demand baseline

Exclude from rolling/reference history where possible:

- Promotion days
- Configured washout days
- Stock-out days
- Confirmed data errors

Purpose: promotion counterfactual estimation.

Do not silently mix the two modes.

## Default feature/window preset

Use this as the first standard preset:

```yaml
frequency: daily
lags: [1, 7, 14, 21, 28, 56]
rolling_windows: [7, 14, 28, 56]
rolling_stats: [mean, median, std]
ewm_spans: [7, 14, 28]
seasonal_median_lags: [7, 14, 21, 28]
minimum_history_days: 28
washout_days: 7
```

For sparse products, also test weekly aggregation:

```yaml
frequency: weekly
lags: [1, 2, 4, 8, 13]
rolling_windows: [4, 8, 13]
```

## Scaling rules

Do not divide by an all-time average that includes future rows or promotion-contaminated data.

For cross-product diagnostics, use one of:

```text
MASE scale = mean absolute seasonal difference in the training period
```

or:

```text
recent scale = shifted 28–56 day non-promotion median
```

Keep predictions and business outputs in original units.

## Evaluation protocol

Never use a random split.

Use at least three rolling-origin folds when history permits:

```text
Fold 1: train ── validate
Fold 2:      train ── validate
Fold 3:           train ── validate
```

Keep complete promotions inside a single fold. Report metrics separately for:

1. All eligible days
2. Non-promotion days
3. Promotion days
4. High-volume products
5. Sparse products
6. Categories

## Required metrics

Calculate:

- MAE
- WAPE
- MASE
- Forecast bias
- RMSE as a secondary metric
- Coverage rate: percentage of rows where the baseline has enough history

Definitions:

```text
bias = sum(prediction - actual) / sum(actual)
WAPE = sum(abs(actual - prediction)) / sum(abs(actual))
```

Handle zero denominators explicitly.

Report both:

- **Micro metrics:** weighted by total observations/volume
- **Macro metrics:** average of product-level metrics

## Required diagnostic outputs

Save:

```text
artifacts/predictions/baseline_predictions.parquet
artifacts/metrics/baseline_summary.csv
artifacts/metrics/baseline_by_product.csv
artifacts/metrics/baseline_by_category.csv
artifacts/figures/baseline_leaderboard.png
artifacts/figures/example_series_<product>.png
artifacts/reports/baseline_report.md
```

The report must answer:

- Which simple baseline wins overall?
- Which wins on promotion days?
- Which wins for sparse versus high-volume products?
- Where does lag-1 fail?
- Is weekly seasonality visible?
- How much history is needed before coverage stabilizes?
- Which products are not forecastable with these methods?

## Model interface

All baselines should expose a consistent API similar to:

```python
class BaselineModel(Protocol):
    name: str

    def fit(self, train_df, config): ...
    def predict(self, history_df, forecast_df): ...
```

Prediction output must contain at least:

```text
date
product_id
actual
prediction
model_name
fold_id
is_promotion
is_washout
has_sufficient_history
```

## Configuration

Place defaults in:

```text
configs/baselines.yaml
```

Suggested structure:

```yaml
baselines:
  zero:
    enabled: true
  last_value:
    enabled: true
    lag: 1
  seasonal_naive:
    enabled: true
    lag: 7
  seasonal_median:
    enabled: true
    lags: [7, 14, 21, 28]
  rolling_mean:
    enabled: true
    windows: [7, 14, 28, 56]
  rolling_median:
    enabled: true
    windows: [7, 14, 28, 56]
  ewma:
    enabled: true
    spans: [7, 14, 28]

history_modes:
  - observed
  - normal_demand
```

## Required command

The coding agent must preserve or add:

```bash
uv run python -m promo_intelligence.pipeline baseline \
  --config configs/default.yaml \
  --baseline-config configs/baselines.yaml
```

A separate report command is acceptable, but one command should run the complete baseline milestone.

## Tests required before completion

- Lag-1 uses the previous row, never the current row
- Lag-7 respects product boundaries
- Rolling features call `shift(1)` before rolling
- Normal-demand mode excludes promotion and washout history correctly
- No data from validation/test is used to compute training statistics
- Products with insufficient history receive a flag, not fabricated predictions
- Metric edge cases handle all-zero products
- Rolling folds are chronologically ordered
- Predictions retain original product/date keys
- Pipeline smoke test succeeds on synthetic data

## Exit criteria

Do not begin advanced modeling until all are true:

- Every mandatory baseline runs end-to-end
- Baseline predictions are saved at row level
- At least three chronological folds are evaluated, when data permits
- Metrics exist overall and by product/category
- Promotion-day performance is reported separately
- Leakage tests pass
- A baseline report identifies the best simple benchmark
- At least three representative product charts are generated
- The team can explain why each baseline succeeds or fails

## Next phase

After baseline review, add models in this order:

```text
Poisson/Tweedie GLM
        ↓
LightGBM
        ↓
CatBoost
        ↓
SARIMAX / causal methods only when justified
```

Every advanced model must beat the selected simple baseline consistently across multiple folds, not merely on one aggregate score.
