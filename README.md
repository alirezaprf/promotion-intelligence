# Sales & Promotion Intelligence Copilot

A hackathon MVP for measuring the **true incremental effect of sales promotions** and recommending better future campaigns.

## Problem

Sales growth during a promotion is not automatically caused by the promotion. It may come from seasonality, changing prices, distribution, customers buying earlier than usual, or sales shifting away from other products.

This project estimates:

- What sales would likely have been without a promotion
- Incremental units, revenue, margin, profit, and ROI
- Cannibalization across products or categories
- Which past campaigns were effective, weak, or loss-making
- Which campaign scenarios should be tested next

## Required MVP outputs

1. Compare sales before, during, and after each promotion.
2. Estimate a no-promotion baseline.
3. Calculate incremental sales and revenue.
4. Calculate campaign profit and ROI.
5. Detect product or category cannibalization.
6. Rank historical campaigns.
7. Recommend a future campaign scenario.
8. Explain uncertainty, assumptions, and data limitations.

## Core workflow

```text
Raw files
   ↓
Schema inspection and data audit
   ↓
Cleaning, aggregation, and calendar completion
   ↓
Promotion, pre-period, post-period, and washout labels
   ↓
Leakage-safe feature engineering
   ↓
Time-based backtesting
   ↓
Counterfactual baseline model
   ↓
Causal and placebo validation
   ↓
Incremental profit + cannibalization
   ↓
Campaign ranking and scenario recommendation
   ↓
Dashboard and 10-minute demo
```

## Suggested project structure

```text
promotion-intelligence/
├── data/
│   ├── raw/                 # Original files; never modify
│   ├── interim/             # Normalized and joined tables
│   ├── processed/           # Model-ready datasets
│   └── external/            # Holidays or optional public data
├── notebooks/
│   ├── 01_data_audit.ipynb
│   ├── 02_eda.ipynb
│   ├── 03_baselines.ipynb
│   ├── 04_causal_checks.ipynb
│   └── 05_demo_figures.ipynb
├── src/promo_intelligence/
│   ├── __init__.py
│   ├── config.py
│   ├── schemas.py
│   ├── io.py
│   ├── cleaning.py
│   ├── periods.py
│   ├── features.py
│   ├── splits.py
│   ├── baselines.py
│   ├── causal.py
│   ├── cannibalization.py
│   ├── economics.py
│   ├── evaluation.py
│   ├── recommendations.py
│   ├── reporting.py
│   └── pipeline.py
├── tests/
├── configs/
│   ├── default.yaml
│   └── column_map.example.yaml
├── artifacts/
│   ├── models/
│   ├── predictions/
│   ├── metrics/
│   └── figures/
├── app.py
├── AGENTS.md
├── PROJECT_STRATEGY.md
├── DATA_CONTRACT.md
├── EXPERIMENT_PLAN.md
├── DEMO_CHECKLIST.md
├── pyproject.toml
└── README.md
```

## Environment

```bash
uv sync
uv run jupyter lab
uv run streamlit run app.py
uv run python -m promo_intelligence.pipeline --config configs/default.yaml
uv run pytest
```

## PostgreSQL transaction enrichment

Build the reusable, memory-bounded enriched transaction layer from `raw.*`:

```powershell
$env:PGPASSWORD = "<database password>"
uv run python -m promo_intelligence.build_enriched_transactions
```

The workflow is defined in `sql/enrichment/`, runs large joins entirely inside
PostgreSQL, and creates `analytics.transactions_enriched`,
`analytics.counterfactual_weekly_panel`, plus the one-row
`analytics.enrichment_validation` audit. See
`docs/TRANSACTION_ENRICHMENT.md` for field definitions and safety guarantees.

Do not depend on a GPU. The primary path should run on a normal laptop.

## Counterfactual modeling panel

Build the scoped weekly panel without training a model:

```powershell
$env:PGPASSWORD = "<database password>"
uv run python -m promo_intelligence.build_modeling_panel
```

Defaults are configured in `configs/modeling_panel.json`. Large scans and weekly
completion remain inside PostgreSQL; Python fetches only a one-row audit. See
`docs/MODELING_PANEL.md` for scope rules and column definitions.

The same workflow also creates `analytics.modeling_panel_labeled` with media
episodes and leakage-safe one/two-week washout flags. See
`docs/PERIOD_LABELS.md`. It still does not train a model.

Chronological fold definitions and media-episode integrity assignments are
documented in `docs/BACKTEST_FOLDS.md`.

Past-only entity and hierarchical fallback features are documented in
`docs/HISTORICAL_FEATURES.md`. The explicit database feature catalog prevents
current outcomes and treatment labels from becoming counterfactual inputs.

The transparent weekly baseline ladder is documented in `docs/BASELINES.md`.
It creates deterministic evaluation predictions without training an ML model.

Validation-only baseline selection and aggregate report export are documented in
`docs/BASELINE_EVALUATION.md`.

The fold-aware, transformed but untrained ML dataset is documented in
`docs/ML_DATASET.md`.

The leakage-safe Ridge, XGBoost, and CatBoost comparison contract is documented
in `docs/MODEL_COMPARISON_PLAN.md`.

Run validation-only model training with:

```powershell
$env:PGPASSWORD = "<database password>"
$env:PYTHONPATH = "src"
python -m promo_intelligence.train_model_comparison --phase validation
```

The command loads one fold at a time and writes models, row predictions,
metrics, and the validation-only selection under `artifacts/model_comparison/`.

Render the selected validation run without retraining:

```powershell
python -m promo_intelligence.report_model_comparison
```

The reviewed recovery experiments after the weak store-level result are defined
in `docs/MODEL_RECOVERY_PLAN.md`.

Build the candidate-grain diagnostics without loading fact rows into Python:

```powershell
$env:PGPASSWORD = "<database password>"
$env:PYTHONPATH = "src"
python -m promo_intelligence.build_recovery_diagnostics
```

Build and test the past-only active-pair hurdle candidate:

```powershell
python -m promo_intelligence.build_store_recovery_features
python -m promo_intelligence.train_store_hurdle
```

Build and compare the bounded product-week recovery candidates:

```powershell
python -m promo_intelligence.build_product_week_features
python -m promo_intelligence.train_product_week_models
```

The selected recovery MVP is `rolling_median_13_product_week`. Its complete run
metadata is written under `artifacts/model_recovery/product_week/runs/<run-id>/run.json`.
It predicts at product-week grain for reporting stores with known media state;
it is not a store-level model.

Evaluate the separate positive-observed-sales SMA/WMA/EMA grid at product-week
and product-store-week grains:

```powershell
$env:PGPASSWORD = "<database password>"
$env:PYTHONPATH = "src"
python -m promo_intelligence.evaluate_observed_averages
```

Build the all-product WMA-8 counterfactual table for every recorded media
product-week with observed sales context (including explicit sparse/no-history
statuses):

```powershell
python -m promo_intelligence.build_all_product_counterfactuals
```

See `docs/ALL_PRODUCT_WMA8_COUNTERFACTUALS.md` for the exact fallback and flag
contract.

This experiment treats zero/missing weeks as unknown and predicts sales amount
conditional on a positive observed sale. See
`docs/OBSERVED_SALES_AVERAGE_EVALUATION.md`; it does not automatically replace
the frozen product-week baseline.

Build the independent sub-commodity-week rolling-median baseline:

```powershell
python -m promo_intelligence.build_subcommodity_baseline
```

The selected 13-week median is stored in
`analytics.model_subcommodity_selection`. It is only for full
department/commodity/sub-commodity predictions and portfolio diagnostics.

Build frozen product-week promotion effects and empirical intervals:

```powershell
python -m promo_intelligence.build_promotion_effects
```

Outputs are materialized in `analytics.model_product_week_effects` and
`analytics.model_product_media_episode_effects`. They are labeled forecasted
counterfactual effects; unavailable margin/cost means profit and ROI are null
with an explicit economics status.

Build the separate household coupon funnel:

```powershell
python -m promo_intelligence.build_coupon_diagnostics
```

Use `analytics.model_coupon_campaign_funnel` for targeted, reached, eligible,
and redemption counts. Ambiguous and unmatched redemptions remain separate;
this table is descriptive and is never joined into media-effect estimates.

Build the conservative sub-commodity cannibalization diagnostic:

```powershell
python -m promo_intelligence.build_cannibalization
```

`analytics.model_cannibalization_episode_diagnostics` returns a numerical
potential offset only for fully covered, single-promotion, positive-lift cases.
All other episodes retain a reason status and a null value.

Rebuild every reviewed final stage in dependency-safe order:

```powershell
$env:PGPASSWORD = "<database password>"
$env:PYTHONPATH = "src"
python -m promo_intelligence.pipeline --config configs/default.yaml
```

Then open the cached-output viewer:

```powershell
python -m streamlit run app.py
```

The pipeline writes the final Markdown report, media scorecard CSV, coupon
funnel CSV, stage metadata, and pipeline metadata under `artifacts/`. It does
not load raw transaction or causal fact tables into Python.

## Retail campaign copilot

The local hackathon copilot uses OpenRouter through the OpenAI Agents SDK. It
answers questions about observed sales, products, stores, product hierarchies,
recorded media activity, coupon funnels, customer segments, forecasted
recorded-media performance, and potential cannibalization. Campaign cost and
margin are absent, so profit and ROI remain unavailable.

It has two tools: lazy-loaded Markdown skills and bounded Python execution in a
reusable Docker container. PostgreSQL access is restricted to reviewed
`analytics.copilot_*` views through a read-only role.

After copying `.env.example` to `.env` and adding the OpenRouter key, follow
[the one-time setup and campaign demo](docs/COPILOT_DEMO.md).

```powershell
$env:PYTHONPATH = "src"
.\.copilot-venv\Scripts\python.exe copilot_app.py
```

The agent can also compare actual episode sales with the reviewed WMA-8
without-media forecast, explain the arithmetic and coverage, and report a
strictly eligible same-sub-category potential-cannibalization diagnostic.
Forecast differences are never presented as proven promotion-caused sales.

## Data exploration

Understand the raw files before modeling (all commands are read-only):

```bash
uv run python -m promo_intelligence.data_analysis --data-dir data --output-dir artifacts
uv run python -m promo_intelligence.relationships --data-dir data --output-dir artifacts
uv run python explore_data.py --data-dir data --output-dir artifacts   # profile + joins in one go
```

Outputs under `artifacts/`:

- `reports/data_analysis.md` — per-table profile (rows, columns, missingness, ranges)
- `reports/relationships.md` — join keys, overlap/coverage, cardinality, composite-grain check, Mermaid ERD
- `reports/data_dictionary.md` — column-by-column dictionary with descriptions
- `metrics/data_profile.json` — machine-readable profile

`DATA_GUIDE.md` explains every table, its columns, and how the tables connect.

## Sales grouped by product hierarchy

Export sales by your choice of product level (read-only):

```bash
uv run python sales_by_group.py --level sub_commodity   # default
uv run python sales_by_group.py --level commodity
uv run python sales_by_group.py --level commodity --output artifacts/sales_by_commodity.xlsx
```

Joins `data/transaction_data.csv` to `data/product.csv` on `PRODUCT_ID` and groups
by `COMMODITY_DESC` or `SUB_COMMODITY_DESC`. Writes `artifacts/sales_by_<level>.xlsx`
(full table, top 20, notes sheet) and prints the top groups to the console.
Metrics: net revenue (`SALES_VALUE`), gross revenue (discounts added back),
retailer discount spend, units (with a fuel-department exclusion), and
hierarchy-context counts (commodities/sub-commodities/departments per group).

## Configuration-first design

The released column names are not known in advance. Do not hard-code them throughout the codebase.

Use a mapping file:

```yaml
columns:
  date: transaction_date
  product_id: sku_id
  units: quantity
  revenue: net_sales
  regular_price: list_price
  selling_price: final_price
  promotion_id: campaign_id
  promotion_start: start_date
  promotion_end: end_date
  campaign_cost: marketing_cost
  unit_margin: gross_margin_per_unit
```

## Minimal modeling stack

### Always include

- Seasonal naïve baseline
- Rolling mean baseline
- CatBoost or LightGBM counterfactual model
- Time-based rolling backtests
- Promotion lift, profit, and ROI calculations
- Prediction intervals or bootstrap uncertainty
- Placebo-date tests

### Add when supported by the data

- Difference-in-Differences with untreated controls
- Synthetic control or Bayesian structural time series
- Causal Forest for heterogeneous treatment effects
- Cross-product cannibalization analysis
- Scenario optimization under budget, margin, and inventory constraints

## Primary formulas

```text
counterfactual_sales = predicted sales without promotion
incremental_units    = actual_units - counterfactual_units
incremental_revenue  = actual_revenue - counterfactual_revenue
incremental_margin   = incremental_units × unit_margin
incremental_profit   = incremental_margin - campaign_cost
ROI                  = incremental_profit / campaign_cost
```

Use explicit fallbacks when margin or campaign cost is unavailable. Never silently invent missing economics.

## Definition of done

The project is ready for submission when it can:

- Load a new dataset through configuration
- Produce an auditable data-quality report
- Train at least one simple and one machine-learning baseline
- Backtest without random splitting or time leakage
- Estimate campaign-level lift and uncertainty
- Calculate profit and ROI when inputs exist
- Identify possible cannibalization with evidence
- Rank campaigns using transparent metrics
- Produce one defensible recommendation
- Run the dashboard and pipeline from documented commands
- Reproduce the final results from a clean environment

## Documentation map

| File | Purpose |
|---|---|
| `PROJECT_STRATEGY.md` | Goals, modeling strategy, features, evaluation, outputs |
| `AGENTS.md` | Rules and priorities for coding agents |
| `DATA_CONTRACT.md` | Expected tables, validation rules, missing-data fallbacks |
| `BASELINE_FIRST_PLAN.md` | Mandatory simple-baseline milestone and agent acceptance criteria |
| `EXPERIMENT_PLAN.md` | Model matrix, splits, losses, metrics, ablations |
| `DEMO_CHECKLIST.md` | Hackathon execution and final presentation checklist |
| `DATA_GUIDE.md` | Data dictionary: every table, column meaning, and how tables join |

## Key principle

> A promotion is successful only when its estimated incremental profit is positive after campaign cost and cannibalization, and the conclusion is robust to reasonable counterfactual assumptions.
