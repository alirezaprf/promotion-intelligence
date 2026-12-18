# Measuring a promotion

[Overview](../README.md) · [Run the example](../demo/replay.sql) · [Database setup](SETUP.md)

## One transaction can match several records

A basket line can match multiple coupon definitions and several display records. A direct join can turn one sale into several. The [enrichment stage](../sql/enrichment/) first reduces those records to the keys needed for each join. It retains ambiguous coupon matches as candidates. It then checks source and enriched row counts, quantities and revenue before aggregating by product, store and week.

The replay deliberately inserts two identical display records for the same coffee in the same store. If the join multiplies that row, the reconciliation check fails before a forecast reaches the report.

## Why keep two forecasting paths?

The hackathon had two different questions. Which baseline holds up on a fixed sample? How much of the catalog can we cover when shoppers buy some products only occasionally?

| | Original scorecards | All-product forecast |
| --- | --- | --- |
| Scope | [Bounded product panel](MODELING_PANEL.md) | [Observed weeks with recorded media](ALL_PRODUCT_WMA8_COUNTERFACTUALS.md) |
| History | Median of normal sales in a 13-week window | Up to eight earlier, positive, normal observations |
| Output | [Episode scorecards](FINAL_MVP.md) and empirical ranges | [Campaign performance](../sql/copilot/01_contracts.sql) and coverage flags |
| Missing history | Report how much of each episode is covered | One observation gets a fallback label, none gets a null estimate |

The [archived comparison](OBSERVED_SALES_AVERAGE_EVALUATION.md) illustrates the trade-off. The weighted average produced **127 forecasts out of 128** positive validation targets. The median produced **113**. On the 112 cases both could predict, weighted absolute percentage error was **30.63% for the median** and **31.46% for the weighted average**. Lower is better. Comparing errors over different rows would have reversed the ranking.

Those figures describe the original validation experiment. They have not been recomputed on the source dataset for this release.

## Following one sale

```mermaid
sequenceDiagram
    participant H as Sales history
    participant F as Forecast
    participant E as Episode report
    H->>F: Weeks 1–8, normal sales of 100 each
    F->>E: Week 9 forecast 100, observed 140
    H->>F: Weeks 10–11, washout after promotion
    F->>E: Week 12 forecast still 100, observed 120
    Note over H,E: Week 13 cannot enter either forecast
```

The [history query](../sql/all_product_counterfactuals/02_predictions.sql) takes the most recent eligible observations strictly before the target week. For eight observations, the oldest gets weight 1 and the newest gets 8. The sum of the weights is 36. A later sale can change whole-history metadata but cannot change a prior estimate.

**First-promotion regression.** Before the first promotion, the previous promotion week is null. Comparing that null with a cutoff produced an unknown washout flag, so the SQL silently discarded valid normal history. The [period classifier](../sql/all_product_counterfactuals/01_periods.sql) now checks whether a prior promotion exists. The replay verifies both the first promotion and the next one after washout.

## What the $30 means

The promoted coffee beats its forecast by $40. The entire subcategory beats its own forecast by $10. The [diagnostic](../sql/all_product_counterfactuals/03_diagnostics.sql) calculates the positive part of the difference, here $30. It withholds that figure for incomplete histories, missing product hierarchy, simultaneous promotions in the same subcategory or a nonpositive product gap.

An independent category forecast need not equal the sum of product forecasts. In this example the histories are flat, so they agree. Stockouts, competitor pricing and ordinary forecast error could also explain a gap. Establishing substitution would require additional evidence.

Household coupons follow a [separate redemption funnel](COUPON_DIAGNOSTICS.md). A household receiving a coupon and a store putting a product on display represent different exposures.
