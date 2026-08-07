---
name: data_dictionary
description: Route questions to reviewed observed, campaign-performance, and potential-cannibalization views while preserving grain.
---
# Approved data contracts

Most views expose observed facts. Two reviewed views expose forecasted
counterfactual campaign performance and potential cannibalization. Neither
proves causality. Profit, ROI, and future recommendations remain unavailable.

## View routing

| View | One row represents | Use it for |
|---|---|---|
| `copilot_data_overview` | entire dataset | coverage, totals, date/week range, entity counts |
| `copilot_product_catalog` | one product | product lookup and hierarchy attributes |
| `copilot_product_week_sales` | product × week | product trends, rankings and discounts |
| `copilot_store_week_sales` | store × week | store trends and comparisons |
| `copilot_hierarchy_week_sales` | full hierarchy path × week | department, commodity and sub-commodity analysis |
| `copilot_media_product_week` | product × recorded-media week | observed sales and media coverage in one week |
| `copilot_media_episode_weeks` | episode × week | week-by-week recorded media activity |
| `copilot_media_episode_summary` | one consecutive recorded-media episode | observed before/during/after comparison |
| `copilot_coupon_campaign_summary` | one household coupon campaign | targeting, reach, eligible purchase and redemption funnel |
| `copilot_demographic_week_sales` | demographic segment × week | observed sales by age, income and household descriptors |
| `copilot_campaign_performance` | one recorded-media episode | actual versus forecasted-without-media sales, coverage, lift and sales verdict |
| `copilot_potential_cannibalization` | one recorded-media episode | potential same-sub-category sales offset and eligibility status |

The system prompt contains the exact complete column manifest for every view.
Do not query a view merely to discover its columns. Prefer explicit columns;
`SELECT *` is acceptable for a genuinely needed, tightly bounded complete row.

## Shared meanings

- `sales_value` is net observed sales from transactions in **US dollars
  (USD)**. Format monetary answers with the `US$` prefix, for example
  `US$1,234.56`. The same rule applies to discount, counterfactual,
  incremental-sales-value, and potential-cannibalization-value fields.
- `units` is net transaction quantity. It can include returns and non-standard
  retail items, so do not automatically label it physical “units sold.” It is
  never a US-dollar measure.
- Discount-value columns reverse the raw discount sign so ordinary discount
  spend is positive. Net reversals/returns can still make a result negative.
- `households`, `baskets`, and `stores_with_sales` are distinct counts within
  the row. Never add distinct counts across rows unless the groups cannot
  overlap. Re-query at the required grain instead.
- A missing product-week row is unknown/no observed transaction row. Do not
  automatically call it zero sales.
- Week and day fields are numeric dataset indices, not calendar dates.

## Dataset overview query

Use the fully qualified name exactly as shown:

```python
from copilot_runtime import query

result = query("""
SELECT transaction_lines, products_sold, stores, households, baskets,
       first_day, last_day, first_week, last_week, sales_value, units,
       catalog_products, departments, commodities, sub_commodity_paths,
       products_with_recorded_media, recorded_media_episodes, coupon_campaigns
FROM analytics.copilot_data_overview
""")
print(result.to_string(index=False))
```

## Safe joins

- Join product sales to the catalog on `product_id` only.
- Join media episode summary to episode weeks on `media_episode_id`.
- Join campaign performance to potential cannibalization on `media_episode_id`.
- Join media product-week to product sales on `(product_id, week_no)`.
- Do not join coupon campaigns to media episodes: they represent different
  programs and treatment populations.
- Prefer filtering hierarchy columns already present in the sales views instead
  of joining the catalog.

## Unsupported questions

State plainly that the available data cannot establish:

- proven sales caused by a promotion (the reviewed value is forecast-based);
- true cannibalization or customer-level product switching;
- profit, margin, ROI, or campaign cost;
- the best future promotion or automatic budget recommendation.

For recorded-media performance, use `copilot_campaign_performance`, not a
before/during subtraction. For coupon campaigns, only the descriptive coupon
funnel is available; do not apply the media counterfactual to coupon programs.
