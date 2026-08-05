# Advanced Model Plan

## Purpose

This document defines the model-testing stage that begins only after the baseline pipeline is complete, validated, and producing reproducible metrics.

The objective is to identify models that materially improve forecast quality and promotion-impact estimation without adding unnecessary complexity, leakage risk, or operational fragility.

---

## Entry Criteria

Do not begin advanced modeling until all of the following are complete:

- Baselines run end-to-end from raw data to reports.
- Time-based train, validation, and test splits are fixed.
- Promotion, washout, stock-out, and invalid-data flags are implemented.
- Leakage tests pass.
- Baseline predictions are saved at row level.
- Metrics are available globally and by SKU, category, campaign, and forecast horizon.
- At least these baselines exist:
  - zero prediction
  - lag 1
  - lag 7
  - median of lags 7, 14, 21, and 28
  - rolling mean and median
  - EWMA
  - simple baseline ensemble

Advanced models must always be compared against the strongest valid baseline.

---

## Modeling Sequence

```text
Validated baselines
        ↓
LightGBM
        ↓
CatBoost
        ↓
XGBoost
        ↓
Poisson / Tweedie variants
        ↓
ETS / SARIMAX where suitable
        ↓
Causal impact models
        ↓
Deep forecasting only if justified
```

Run models in this order. Do not start deep learning until tree-based and statistical models have been evaluated.

---

## Common Feature Preset

Use a shared feature table so model comparisons remain fair.

### Demand history

```yaml
lags: [1, 2, 3, 7, 14, 21, 28, 56]
rolling_windows: [7, 14, 28, 56]
rolling_stats: [mean, median, std, min, max]
ewm_spans: [7, 14, 28]
```

All rolling features must use historical information only:

```python
series.shift(1).rolling(window)
```

### Calendar

- day of week
- weekend flag
- week of year
- month
- quarter
- holiday flag
- days to or from holiday
- payday or month-end flag, if relevant

### Commercial

- current price
- regular price
- discount percentage
- absolute discount
- price change
- relative price within category
- promotion flag
- promotion type
- campaign duration
- day within promotion
- days since previous promotion

### Product

- SKU
- category
- subcategory
- brand
- price tier
- margin
- lifecycle age
- historical sales tier

### Availability

- stock-out flag
- inventory level
- days in stock
- availability ratio

Do not silently create features from unavailable columns. Missing feature groups must be documented.

---

## Model 1: LightGBM

### Role

Primary advanced benchmark for tabular time-series forecasting.

### Variants

1. Regression with MAE objective
2. Regression with RMSE objective
3. Poisson objective
4. Tweedie objective
5. Quantile models for lower and upper prediction bounds

### Starting configuration

```yaml
objective: regression_l1
learning_rate: 0.03
n_estimators: 1000
num_leaves: 31
max_depth: -1
min_child_samples: 50
subsample: 0.8
colsample_bytree: 0.8
reg_alpha: 0.1
reg_lambda: 1.0
early_stopping_rounds: 100
```

### Initial search space

```yaml
learning_rate: [0.01, 0.03, 0.05, 0.1]
num_leaves: [15, 31, 63, 127]
max_depth: [-1, 6, 10, 14]
min_child_samples: [20, 50, 100]
subsample: [0.7, 0.85, 1.0]
colsample_bytree: [0.7, 0.85, 1.0]
reg_alpha: [0.0, 0.1, 1.0]
reg_lambda: [0.0, 1.0, 5.0]
```

Use early stopping. Avoid exhaustive search during the hackathon.

---

## Model 2: CatBoost

### Role

Strong default when SKU, category, brand, campaign type, and other categorical variables are important.

### Variants

1. MAE
2. RMSE
3. Poisson
4. Tweedie, when supported by the selected setup
5. Quantile loss for prediction intervals

### Starting configuration

```yaml
loss_function: MAE
iterations: 1200
learning_rate: 0.03
depth: 8
l2_leaf_reg: 5
random_strength: 1
subsample: 0.8
early_stopping_rounds: 100
verbose: false
```

### Initial search space

```yaml
depth: [6, 8, 10]
learning_rate: [0.02, 0.05, 0.1]
l2_leaf_reg: [3, 5, 10]
random_strength: [0.5, 1, 2]
subsample: [0.7, 0.85, 1.0]
```

Use native categorical handling where possible. Do not target-encode categories using future data.

---

## Model 3: XGBoost

### Role

Secondary boosted-tree benchmark and implementation cross-check.

### Starting configuration

```yaml
objective: reg:absoluteerror
learning_rate: 0.03
n_estimators: 1000
max_depth: 8
min_child_weight: 5
subsample: 0.8
colsample_bytree: 0.8
reg_alpha: 0.1
reg_lambda: 1.0
early_stopping_rounds: 100
```

Test only after LightGBM and CatBoost. Keep it only if it provides a meaningful advantage.

---

## Count and Sparse-Demand Objectives

### Poisson

Use when:

- the target is non-negative count data
- variance roughly increases with demand
- zero sales are common but not dominant

### Tweedie

Use when:

- demand is non-negative
- many observations are zero
- positive values are strongly right-skewed
- large products and small products coexist

Test Tweedie variance power in a narrow range:

```yaml
tweedie_variance_power: [1.1, 1.3, 1.5, 1.7, 1.9]
```

### Log target

Also test:

```python
target_transformed = log1p(units)
prediction = expm1(prediction_transformed)
```

Clip final predictions to zero or above.

---

## Statistical Models

## ETS / Holt-Winters

Use for:

- stable products
- clear trend or weekly seasonality
- sufficiently long history
- interpretable SKU-level benchmarks

Do not fit thousands of slow per-SKU models unless runtime permits.

## SARIMAX

Use when:

- a product has enough history
- price and promotion variables are available
- residual autocorrelation remains after simple models

Suggested starting structure:

```text
SARIMAX(order=(1,1,1), seasonal_order=(1,0,1,7))
```

Treat this only as a starting point. Avoid large automated parameter searches.

---

## Global vs Local Models

### Global model

One model trained across all products.

Preferred when:

- many SKUs share demand patterns
- many individual SKUs have limited history
- product metadata is available

LightGBM and CatBoost should normally be global models.

### Local model

One model per SKU or category.

Use when:

- only a few high-volume products exist
- demand patterns differ substantially
- each series has enough history

Compare global and local approaches only for major products. Do not create hundreds of fragile local models by default.

---

## Causal Models

Forecasting estimates expected sales. It does not alone prove that a promotion caused the difference.

### Difference-in-Differences

Use when:

- promoted and untreated products or stores are available
- pre-period trends are reasonably parallel

Required checks:

- pre-trend comparison
- treatment timing
- overlapping campaigns
- placebo promotion dates
- sensitivity to control-group selection

### Synthetic Control

Use when:

- a treated product or campaign has several potential controls
- no single control is sufficiently comparable

### BSTS / CausalImpact

Use when:

- a stable pre-period exists
- suitable control time series are available
- the goal is an interpretable counterfactual with uncertainty

### Causal Forest / EconML

Use only when:

- the dataset is large
- there are many campaigns
- heterogeneous treatment effects are needed
- treatment assignment and confounders are reasonably represented

Do not make causal claims from model output without diagnostics.

---

## Cannibalization Models

Test in increasing complexity:

1. Category-level residual analysis
2. Difference-in-Differences on related non-promoted SKUs
3. Cross-price elasticity regression
4. Product relationship graph or learned substitute groups

Required output:

```text
gross promoted-product lift
− estimated lost sales in related products
= net portfolio lift
```

Cannibalization must be reported separately from direct promotion lift.

---

## Deep Forecasting Models

Consider only when:

- there are many related time series
- history is sufficiently long
- the baseline and boosted-tree pipelines are stable
- runtime and compute are available
- the model can be evaluated fairly

Candidate models:

- N-HiTS
- DeepAR
- Temporal Fusion Transformer
- PatchTST

Do not use deep learning merely for presentation value.

Reject a deep model when it:

- does not materially beat CatBoost or LightGBM
- is unstable between folds
- requires excessive runtime
- cannot produce understandable diagnostics
- complicates deployment or demo reliability

---

## Validation Design

Never use random train/test splitting.

Use rolling-origin validation:

```text
Fold 1: Train ───── Validate
Fold 2: Train ───────── Validate
Fold 3: Train ───────────── Validate
Final:  Train ───────────────── Test
```

Rules:

- Keep complete campaigns inside one split.
- Do not split a campaign between train and validation.
- Exclude washout periods from normal-demand training where appropriate.
- Preserve chronological order.
- Evaluate on several campaign windows.
- Keep the final test period untouched until model selection is complete.

---

## Metrics

### Forecast metrics

- MAE
- RMSE
- WAPE
- MASE
- RMSSE
- forecast bias
- prediction interval coverage

### Business metrics

- incremental units
- incremental revenue
- incremental gross margin
- campaign cost
- incremental profit
- ROI
- cannibalization-adjusted lift

### Segment-level reporting

Always report metrics by:

- overall portfolio
- SKU
- category
- sales-volume tier
- campaign type
- discount band
- forecast horizon
- promotion vs non-promotion period

Use both:

- micro metrics weighted by units or revenue
- macro metrics averaging across products

---

## Model Acceptance Rules

A complex model may replace the best baseline only when it satisfies all required conditions:

1. Improves WAPE or MASE consistently across rolling folds.
2. Does not introduce materially worse bias.
3. Improves or preserves performance on promotion periods.
4. Does not fail badly on major SKUs or categories.
5. Produces non-negative, plausible predictions.
6. Passes leakage and reproducibility tests.
7. Has acceptable runtime for the hackathon demo.
8. Can be explained to judges.

Suggested threshold:

```text
Preferred: at least 5% relative improvement over the best baseline
Strong: at least 10% relative improvement
```

A smaller improvement may be accepted only if it materially improves business metrics, uncertainty estimates, or causal credibility.

---

## Rejection Rules

Reject or demote a model when:

- improvement appears in only one fold
- performance collapses on the final period
- it systematically over-forecasts or under-forecasts
- it relies on unavailable future information
- it is highly sensitive to small parameter changes
- runtime is impractical
- outputs are hard to reproduce
- it performs worse than a seasonal median baseline on major segments
- complexity provides no clear business benefit

---

## Hyperparameter Tuning Strategy

Use a staged approach:

```text
default configuration
        ↓
small manual search
        ↓
Optuna with limited trials
        ↓
final rolling validation
```

Recommended limits during the hackathon:

```yaml
manual_configs_per_model: 3-6
optuna_trials: 20-50
timeout_minutes: 15-30
```

Tune only after the feature pipeline and validation logic are trusted.

---

## Explainability

For the selected tree model, produce:

- global feature importance
- SHAP summary
- SHAP dependence for price and discount
- local explanation for selected campaigns
- actual vs predicted chart
- residuals by date and product
- error by product scale
- error by promotion status

Do not interpret feature importance as causal evidence.

---

## Uncertainty

Preferred approaches:

1. Quantile LightGBM or CatBoost
2. Residual-based conformal intervals
3. Bootstrap confidence intervals
4. BSTS credible intervals for causal analysis

Report:

- point estimate
- lower bound
- upper bound
- interval coverage on validation data

---

## Experiment Registry

Every experiment must save:

```yaml
experiment_id:
model_name:
dataset_version:
feature_version:
split_version:
target:
objective:
parameters:
random_seed:
training_time:
validation_metrics:
test_metrics:
artifact_paths:
notes:
```

Required artifacts:

- configuration file
- trained model
- row-level predictions
- metrics table
- feature list
- plots
- logs

---

## Required Comparison Table

```text
| Model | Objective | WAPE | MASE | Bias | Promo WAPE | Runtime | Accepted |
|------|-----------|------|------|------|------------|---------|----------|
```

Sort by validation performance, not test performance.

---

## Recommended First Advanced Experiments

```text
A1  LightGBM + MAE
A2  LightGBM + Poisson
A3  LightGBM + Tweedie
A4  LightGBM + quantile intervals

B1  CatBoost + MAE
B2  CatBoost + RMSE
B3  CatBoost + Poisson
B4  CatBoost + quantile intervals

C1  XGBoost + MAE
S1  ETS on high-volume SKUs
S2  SARIMAX on selected stable SKUs
```

Use the same feature set and rolling folds for A, B, and C experiments.

---

## Recommended Default Candidate

```yaml
model: CatBoost_or_LightGBM
target: units
lags: [1, 2, 3, 7, 14, 21, 28, 56]
rolling_windows: [7, 14, 28, 56]
rolling_stats: [mean, median, std]
ewm_spans: [7, 28]
objectives_to_test: [mae, poisson, tweedie]
validation: rolling_origin
metrics: [WAPE, MASE, bias, promo_WAPE]
prediction_intervals: quantile_or_conformal
```

---

## Final Selection Logic

```text
Does it beat the strongest baseline consistently?
        ├── No → keep the baseline
        └── Yes
             ↓
Is improvement meaningful for business metrics?
        ├── No → prefer simpler model
        └── Yes
             ↓
Is it stable, explainable, and demo-safe?
        ├── No → use simpler accepted model
        └── Yes → promote to final candidate
```

The final solution should use the simplest model that provides a reliable and defensible improvement.
