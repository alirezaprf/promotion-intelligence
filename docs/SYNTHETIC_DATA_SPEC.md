# Synthetic Data Specification

Use this before the real dataset arrives to test the pipeline end to end.

## Grain

```text
daily × product × store
```

## Required columns

```text
date, product_id, category_id, store_id,
units, regular_price, selling_price,
inventory, promotion_id, promotion_type,
promotion_start, promotion_end, campaign_cost, unit_margin
```

## Generate these behaviors

- Weekly and monthly seasonality
- Product-specific baseline demand
- Price elasticity
- Positive promotion lift for some campaigns
- Zero or negative lift for others
- Purchase acceleration and post-promotion dip
- Cannibalization between substitute products
- Complementary lift for selected pairs
- Stock-out periods
- Missing dates
- Returns/negative rows
- Overlapping promotions
- New product cold starts
- Campaigns with missing cost or margin

## Expected assertions

The pipeline should recover, approximately:

- Positive lift for known successful campaigns
- Negative profit for high-cost weak campaigns
- Net category lift lower than promoted-SKU lift when cannibalization exists
- No strong effect on placebo dates
- Wider uncertainty for sparse or new products

## Purpose

Synthetic data is not evidence of real-world performance. It is a deterministic integration test for:

- Cleaning
- Period labeling
- Feature engineering
- Splitting
- Model interfaces
- Economics
- Cannibalization
- Dashboard rendering
