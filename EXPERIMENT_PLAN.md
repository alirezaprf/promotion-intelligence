# Experiment Plan

## Objective

Select a counterfactual approach that predicts untreated demand accurately and produces stable, economically meaningful campaign-effect estimates.

## Experimental sequence

### E0 — Data audit

Deliverable: validated canonical panel and campaign eligibility table.

### E1 — Simple baselines

| Model | Purpose |
|---|---|
| Previous period | Sanity check |
| Seasonal naïve | Main benchmark |
| Rolling mean/median | Stable local baseline |

### E2 — Global boosting models

| Model | Objectives to test |
|---|---|
| CatBoost | MAE, RMSE |
| LightGBM | L1, Poisson, Tweedie |
| XGBoost | MAE/RMSE if time permits |

Use one shared model across products with product/category features.

### E3 — Uncertainty

- Quantile boosting at 0.1, 0.5, 0.9
- Residual bootstrap by campaign or time block
- Check empirical interval coverage

### E4 — Causal robustness

When suitable controls exist:

- Difference-in-Differences
- Event study
- Synthetic control for selected high-value campaigns
- Placebo dates and placebo products

### E5 — Cannibalization

- Category net-lift baseline
- Related-product residual losses
- Cross-price elasticity regression when price variation is sufficient

### E6 — Recommendation simulation

- Candidate discounts
- Candidate durations
- Candidate products/categories
- Expected incremental profit
- Downside interval
- Constraints

## Feature-set ablation

Train progressively:

```text
F0 calendar only
F1 + sales lags and rolling statistics
F2 + product/category metadata
F3 + price history
F4 + portfolio/category context
F5 + availability and external events
```

This shows which information creates value and identifies leakage or unstable features.

## Split design

### Primary

Rolling-origin campaign backtest.

Example:

```text
Fold 1: Train Jan–Mar | Validate Apr
Fold 2: Train Jan–Apr | Validate May
Fold 3: Train Jan–May | Validate Jun
Final:  Train Jan–Jun | Test Jul
```

Adapt dates to the released dataset.

### Split constraints

- Campaign remains entirely in one split.
- Washout remains with its campaign.
- Feature computation is cutoff-aware.
- Hyperparameters are selected without seeing final-test campaigns.

## Promotion exclusion strategies

Compare:

| Strategy | Description |
|---|---|
| P0 | Exclude promotion dates only |
| P1 | Exclude promotion + 1-week washout |
| P2 | Exclude promotion + 2-week washout |
| P3 | Exclude promotion + purchase-cycle washout |

Select based on validation and effect stability, not only forecast accuracy.

## Targets

Prioritized:

1. Units
2. Revenue
3. Gross margin, if directly available

Units are usually the cleanest demand target. Convert predictions to economics using contemporaneous no-promotion assumptions carefully.

## Metrics

### Forecast selection

| Metric | Role |
|---|---|
| WAPE | Main scale-aware metric |
| MAE | Robust absolute error |
| Bias | Detect systematic over/underprediction |
| RMSE | Penalize large misses |
| Pinball loss | Quantile quality |
| Interval coverage | Uncertainty calibration |

### Campaign effect stability

- Lift sign consistency across models
- Lift sensitivity to washout
- Placebo false-positive rate
- Pre-period residual quality
- Confidence interval width

### Business selection

- Incremental profit
- ROI
- Net category profit after cannibalization
- Downside profit at lower confidence bound

## Model selection scorecard

Do not select on one metric alone.

Example weighted score:

```text
30% forecast WAPE
20% low bias
15% interval calibration
15% placebo robustness
20% business-effect stability
```

Weights are configurable and should be explained.

## Hyperparameter budget

Under hackathon time pressure:

- Start with defaults plus 10–30 Optuna trials.
- Limit tree depth and use early stopping.
- Optimize one primary objective.
- Save every experiment result.
- Stop tuning when gains are small relative to uncertainty.

## Required experiment table

| Run | Features | Model | Loss | Train dates | Washout | WAPE | Bias | Coverage | Placebo FP | Runtime |
|---|---|---|---|---|---|---:|---:|---:|---:|---:|

## Acceptance thresholds

Set after inspecting naïve performance. Minimum qualitative requirements:

- Beats seasonal naïve on aggregate WAPE
- Does not have severe systematic bias
- Performs acceptably on major revenue categories
- Produces reasonable pre-period counterfactuals
- Does not show frequent large placebo effects
- Generates effect estimates stable enough for business interpretation

## Failure modes to investigate

- High aggregate accuracy but poor campaign-period accuracy
- Strong model performance caused by promotion leakage
- Underprediction before every campaign, creating artificial lift
- Overlapping campaigns contaminating controls
- Stock-outs appearing as negative cannibalization
- Revenue growth caused only by price, not unit demand
- Short promotions with insufficient signal
- New products with no valid baseline
- ROI driven by missing or misinterpreted campaign cost

## Final experiment recommendation

The likely final comparison should be:

```text
Seasonal naïve
vs
Global CatBoost/LightGBM counterfactual
vs
DiD or synthetic control on eligible campaigns
```

Use the global boosting model for broad coverage and a causal estimator as a credibility check on high-value eligible campaigns.
