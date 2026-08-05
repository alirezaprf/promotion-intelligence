# Data Contract and Audit Guide

## Purpose

This document defines the expected data concepts, canonical schema, validation checks, and fallback behavior when the released dataset is incomplete.

## Expected source concepts

The hackathon brief indicates anonymized historical data related to:

- Sales
- Base and selling prices
- Discounts, promotions, and campaigns
- Campaign start/end dates
- Products, categories, and attributes
- Campaign cost and margin when available

The actual files, columns, and grain must be discovered at runtime.

## Possible table design

### Sales fact

| Canonical field | Required | Description |
|---|---:|---|
| `date` | Yes | Business date or period |
| `product_id` | Yes | Stable anonymized product key |
| `store_id` | No | Store/location key |
| `channel_id` | No | Sales channel |
| `units` | Preferably | Net units sold |
| `revenue` | Preferably | Net sales revenue |
| `returns_units` | No | Returned/cancelled units |

At least one target—units or revenue—must exist.

### Product dimension

| Field | Required | Description |
|---|---:|---|
| `product_id` | Yes | Join key |
| `category_id` | Recommended | Cannibalization grouping |
| `brand_id` | No | Brand grouping |
| `attributes` | No | Product characteristics |
| `unit_cost` | No | Cost of goods |
| `unit_margin` | No | Per-unit gross margin |

### Price fact

| Field | Required | Description |
|---|---:|---|
| `date` | Yes | Effective date |
| `product_id` | Yes | Product key |
| `regular_price` | Recommended | Base/list price |
| `selling_price` | Recommended | Actual selling price |

### Promotion fact

| Field | Required | Description |
|---|---:|---|
| `promotion_id` | Yes | Campaign key |
| `product_id` | Recommended | Treated product |
| `promotion_start` | Yes | Inclusive start |
| `promotion_end` | Yes | Inclusive end |
| `promotion_type` | No | Discount/bundle/etc. |
| `discount_pct` | No | Discount depth |
| `campaign_cost` | No | Execution/marketing cost |
| `store_id` / `channel_id` | No | Treatment scope |

## First-hour audit outputs

Generate:

```text
artifacts/metrics/data_profile.json
artifacts/metrics/data_quality.csv
artifacts/figures/date_coverage.png
artifacts/figures/missingness.png
artifacts/figures/promotion_timeline.png
```

The audit should answer:

- What is the row grain?
- Is the supposed key unique?
- Are all dates represented?
- Are sales gross or net of returns?
- Are prices transaction-level, daily, or campaign-level?
- Can one product have overlapping promotions?
- Are costs campaign-level or product-level?
- Is margin per unit, percentage, or total?
- Are there stock/inventory signals?

## Validation rules

### Hard failures

- Unparseable dates above an agreed threshold
- Promotion end before start
- Missing product key on core sales rows
- No target variable
- No usable historical dates
- Duplicate canonical keys with no aggregation rule

### Warnings

- Negative units/revenue
- Selling price above regular price
- Discount outside plausible range
- Campaign with no sales coverage
- Product with insufficient pre-period history
- Large reporting gaps
- Missing campaign cost or margin
- Overlapping campaigns
- New product launched during promotion

## Canonical derivations

```text
discount_amount = regular_price - selling_price
discount_pct = discount_amount / regular_price
unit_revenue = revenue / units
is_promotion = date between promotion_start and promotion_end
```

Guard all divisions against zero and missing values.

## Promotion overlap taxonomy

Flag:

- Same product, same date, multiple campaigns
- Same category, multiple promoted products
- Same campaign across stores/channels
- Promotion overlapping holidays or known external events

Do not automatically discard overlaps. Preserve flags for modeling and interpretation.

## Missing-data fallback matrix

| Missing data | Fallback | Limitation to report |
|---|---|---|
| Campaign cost | Report incremental margin, not ROI | Full profitability unknown |
| Margin/cost of goods | Report units and revenue lift | Revenue lift is not profit |
| Product category | Use similarity/correlation clusters | Cannibalization grouping is inferred |
| Store/channel | Model at product-time grain | Cannot identify channel heterogeneity |
| Inventory | Flag unexplained low-sales periods | Stock-outs may bias baseline/effect |
| Untreated controls | Use forecast counterfactual | Causal identification is weaker |
| Long history | Use pooled/global model | Product-specific seasonality may be weak |
| Regular price | Infer modal historical price cautiously | Discount depth may be noisy |

## Minimum history eligibility

Initial configurable rule:

- At least 8 weeks before campaign
- At least one full seasonal cycle when available
- At least 70% non-missing observations in pre-period
- At least 2 comparable historical windows for product-level modeling

Campaigns failing eligibility should still appear in reports with a low-confidence status.

## Data confidentiality

- Do not commit raw data.
- Add `data/raw/**` to `.gitignore`.
- Avoid displaying identifiable information.
- Store only derived aggregate demo outputs when allowed.
