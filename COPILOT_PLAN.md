# Retail campaign copilot — disposable MVP

## Goal

Give non-technical users simple, verifiable answers to observed-data questions,
forecasted recorded-media performance, and potential cannibalization. Numerical
decisions must come from reviewed SQL views; explanations must show the facts,
calculation, coverage, and limitation in plain language.

## Explicit exclusions

The copilot cannot prove causal effects or customer switching and has no margin,
campaign cost, profit, ROI, or future optimization contract. Counterfactual and
potential-cannibalization values are available only through the two reviewed
WMA-8 diagnostic views.

## Approved semantic layer

| View | Grain |
|---|---|
| `copilot_data_overview` | entire dataset |
| `copilot_product_catalog` | product |
| `copilot_product_week_sales` | product × week |
| `copilot_store_week_sales` | store × week |
| `copilot_hierarchy_week_sales` | hierarchy path × week |
| `copilot_media_product_week` | product × recorded-media week |
| `copilot_media_episode_weeks` | recorded-media episode × week |
| `copilot_media_episode_summary` | recorded-media episode |
| `copilot_coupon_campaign_summary` | household coupon campaign |
| `copilot_demographic_week_sales` | demographic segment × week |
| `copilot_campaign_performance` | recorded-media episode |
| `copilot_potential_cannibalization` | recorded-media episode |

The PostgreSQL role and runtime SQL allowlist expose only these relations.

## Skills

- `data_dictionary`: routing, grains, joins, common meanings, limitations
- `sales_analysis`: product/store trends, rankings, units and discounts
- `product_hierarchy`: catalog and category-path analysis
- `media_activity`: recorded media and observed before/during/after comparison
- `coupon_campaigns`: targeting, reach, eligible purchase and redemption
- `customer_segments`: anonymized demographic comparisons
- `sql_guidance`: safe SQL and simple answer presentation
- `campaign_performance`: without-media forecast, incremental sales value, coverage,
  sales verdict, and calculation explanation
- `potential_cannibalization`: strict same-sub-category offset diagnostic

## Answer contract

1. Query data for numerical claims.
2. Lead with the plain-language answer.
3. Use a Markdown table for comparisons, rankings, or three or more values.
4. Use 2–5 purposeful emojis, not decoration on every sentence.
5. State the time window and grain.
6. Explain status codes and limitations in ordinary language.
7. Never turn correlation, a forecast, or before/during change into proven
   causal impact.
8. Say when a requested fact is unsupported and offer the closest descriptive
   fact instead.
9. Treat every monetary sales, discount, counterfactual, incremental-value, and
   potential-cannibalization field as US dollars and display it with `US$`.

## Verification

- SQL contracts validate one-row overview and media episode boundaries.
- The read-only role receives only reviewed `copilot_*` contracts, including
  coverage-aware campaign performance and potential cannibalization.
- Unit tests check the allowlist, skill catalog, prompt rules, and evaluation
  question set.
- The live evaluation covers overview, products, hierarchy, stores, media,
  coupons, segments, campaign performance, potential cannibalization, and
  refusal of unsupported profit/ROI claims.
