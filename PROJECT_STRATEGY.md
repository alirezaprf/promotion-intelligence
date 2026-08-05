# Project Strategy

## 1. Goal

Build a decision-support copilot that separates **promotion-caused performance** from normal business variation.

The solution should answer:

1. What would have happened without the campaign?
2. What incremental units, revenue, and profit did it create?
3. Did it shift sales away from other products?
4. Which campaign patterns worked best?
5. What should the business test next?

## 2. Non-goals

For the hackathon, avoid spending excessive time on:

- A production-grade distributed architecture
- Deep-learning models before strong baselines exist
- A conversational agent that performs unsupported calculations
- Beautiful UI before the analytical pipeline is correct
- Fully automated budget allocation without reliable causal evidence

## 3. Analytical unit

Choose the finest reliable grain supported by the data, usually:

```text
date × product × store/channel
```

Fallback order:

```text
daily SKU-store → daily SKU → weekly SKU → weekly category
```

Aggregate only when the finer grain is too sparse or inconsistent.

## 4. Data preparation

### 4.1 Audit immediately

Report:

- Table names, row counts, and date coverage
- Unique products, campaigns, stores, and channels
- Data grain and duplicate keys
- Missingness by column
- Negative or impossible values
- Promotion coverage and overlap
- Number of campaigns with enough pre/post history
- Availability of cost, margin, inventory, and control candidates

### 4.2 Cleaning rules

- Preserve raw files unchanged.
- Normalize dates, identifiers, currencies, and units.
- Aggregate duplicate rows only after identifying their meaning.
- Distinguish missing observations from genuine zero sales.
- Reindex complete calendars per modeling entity.
- Model or exclude returns consistently.
- Flag stock-outs rather than interpreting them as low demand.
- Flag impossible prices, negative quantity errors, and extreme data-entry anomalies.
- Preserve genuine promotional spikes.

## 5. Promotion period design

For each campaign-product entity, create:

```text
pre-period → promotion → washout/post-period → normal period
```

Recommended starting defaults:

| Period | Initial rule |
|---|---|
| Pre-period | 8 weeks before campaign |
| Promotion | Exact official start/end dates |
| Washout | 1–2 purchase cycles after campaign |
| Post-period | Period after washout for persistence checks |

Use sensitivity tests for multiple washout lengths. Purchase acceleration may cause a post-promotion dip; counting that dip is necessary for a net effect estimate.

Exclude promotion and washout observations from ordinary-demand training unless the model explicitly receives treatment variables and is used for a different task.

## 6. Feature engineering

All features must be computable using information available at prediction time.

### Sales history

- Lags: 1, 2, 3, 7, 14, 28, 56 periods
- Rolling mean, median, minimum, maximum
- Rolling standard deviation and coefficient of variation
- Recent trend and growth rate
- Same weekday/week in prior periods
- Zero-sales frequency

### Price and promotion

- Regular price and selling price
- Discount amount and percentage
- Relative price versus historical median
- Relative price versus category median
- Promotion type
- Promotion duration
- Campaign day index
- Days since previous promotion
- Promotion frequency and historical depth
- Overlapping campaign count

### Calendar

- Weekday, week number, month, quarter
- Weekend and holiday flags
- Month start/end
- Seasonal or event windows

### Product and channel

- Product/category/brand encodings
- Price tier and margin tier
- Store/channel/region
- Product age or cold-start flag

### Portfolio context

- Category demand excluding the promoted SKU
- Sales of candidate substitutes and complements
- Category share
- Number of simultaneously promoted products
- Category promotion intensity

### Availability

- Inventory and in-stock flag
- Distribution/store coverage
- Stock-out days

## 7. Data splitting

Never use a random train/test split.

### Recommended design

```text
Fold 1: train ───── validate
Fold 2: train ───────── validate
Fold 3: train ───────────── validate
Final:  train + validation ───── test
```

Rules:

- Keep complete campaigns within one fold.
- Test on the newest campaigns.
- Use rolling-origin evaluation.
- Ensure features are generated separately per fold.
- Fit encoders, imputers, and scalers only on training data.
- Report performance by campaign, SKU, category, and sales volume.

## 8. Models to test

### Tier 0: sanity baselines

1. Last-period value
2. Seasonal naïve
3. Rolling average
4. Historical same-weekday average

A complex model must beat these.

### Tier 1: statistical forecasting

- Exponential smoothing / ETS
- SARIMAX when the number of series is small
- Prophet only as a convenience baseline, not the default winner

### Tier 2: global tabular forecasting

Primary candidates:

- CatBoost
- LightGBM
- XGBoost

Recommended first choice: **CatBoost** for mixed categorical and numerical data, or **LightGBM** for speed and broad control.

Train one global model across many products when practical. It generally shares statistical strength better than one independent model per sparse product.

### Tier 3: causal estimators

Use only when identification assumptions are plausible:

- Difference-in-Differences
- Event-study regression
- Synthetic control
- Bayesian structural time series
- Doubly robust learner
- Causal Forest for heterogeneous treatment effects

Forecasting estimates a counterfactual; causal methods test whether it is defensible.

## 9. Loss functions

| Data behavior | Candidate objective |
|---|---|
| General robust forecast | MAE / L1 |
| Large misses are expensive | RMSE / L2 |
| Count-like nonnegative demand | Poisson |
| Zero-heavy continuous demand | Tweedie |
| Uncertainty intervals | Quantile / pinball loss |
| High-value products matter more | Revenue- or margin-weighted MAE |

Primary recommendation:

- Optimize MAE, Poisson, or Tweedie depending on target distribution.
- Select models using WAPE, bias, and business-weighted errors.
- Train quantile models for lower/median/upper counterfactuals.

Avoid MAPE when actual sales can be zero.

## 10. Evaluation

### Forecast quality

- MAE
- WAPE
- RMSE
- Mean error / bias
- Pinball loss and interval coverage

### Causal credibility

- Pre-period fit
- Parallel-trend diagnostics for DiD
- Placebo campaign dates
- Placebo products
- Sensitivity to washout length
- Sensitivity to control pool
- Effect confidence intervals

### Business metrics

- Incremental units
- Incremental revenue
- Incremental gross margin
- Incremental profit
- ROI
- Cannibalized units and margin
- Net category effect

### Segment checks

Report errors/effects by:

- Category
- Product velocity
- Discount depth
- Promotion type
- Duration
- Store/channel
- Cold-start status

## 11. Cannibalization

Start with a transparent hierarchy:

1. Identify related products in the same category.
2. Exclude products under overlapping promotions where possible.
3. Predict their no-promotion sales.
4. Measure negative residuals during and after the promoted campaign.
5. Compare category-level net lift.
6. Validate using historical correlations and price responses.

```text
Promoted SKU lift
- estimated losses in substitutes
+ estimated gains in complements
= net portfolio effect
```

Label results as “potential cannibalization” unless causal identification is strong.

## 12. Recommendation engine

Do not begin with reinforcement learning.

Use constrained scenario simulation:

1. Generate allowed combinations of product, discount, timing, channel, and duration.
2. Predict expected incremental sales and uncertainty.
3. Convert lift to incremental profit.
4. Apply constraints:
   - Budget
   - Minimum margin
   - Inventory
   - Discount limits
   - Campaign overlap
5. Rank by expected profit, downside risk, and confidence.

The final recommendation must include:

- Suggested action
- Expected lift and profit range
- Main assumptions
- Risk factors
- Similar historical campaigns

## 13. Explainability

Use:

- Actual-versus-counterfactual chart
- Feature importance or SHAP for the forecast model
- Historical analog campaigns
- Sensitivity results
- Plain-language explanation generated from structured metrics

The LLM may explain results but must not invent calculations or causal claims.

## 14. Final outputs

### Campaign scorecard

- Campaign metadata
- Actual sales
- Counterfactual sales
- Incremental lift and interval
- Incremental revenue/profit
- ROI
- Cannibalization estimate
- Confidence/reliability label

### Portfolio dashboard

- Campaign ranking
- Profit versus lift scatterplot
- Effective discount ranges
- Best periods/categories/channels
- Loss-making campaigns

### Recommendation view

- Recommended scenario
- Expected outcome range
- Constraints
- Comparable campaigns
- “Do not run” warning when evidence is weak or predicted profit is negative

## 15. Priority order under time pressure

```text
P0 Data audit
P0 Seasonal naïve baseline
P0 One global boosting model
P0 Campaign lift + economics
P0 Actual vs counterfactual chart
P1 Backtesting + intervals
P1 Cannibalization estimate
P1 Campaign ranking
P2 Causal robustness tests
P2 Scenario recommendation
P3 LLM explanation and UI polish
```
