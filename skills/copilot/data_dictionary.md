---
name: data_dictionary
description: Approved PostgreSQL views, their grains, keys, and safe usage.
---
# Approved data contracts

Use only these `analytics` relations:

| Relation | Grain / key | Purpose |
|---|---|---|
| `copilot_promotion_lifecycle` | one product media episode | before/during/post comparison |
| `model_media_episode_scorecards` | one product media episode | lift, bounds, ranking, action |
| `model_product_week_counterfactuals` | product × week | product baseline |
| `model_subcommodity_counterfactuals` | hierarchy path × week | sub-commodity baseline only |
| `model_coupon_campaign_funnel` | household coupon campaign | descriptive funnel |
| `model_coupon_redemption_events` | recorded redemption event | attribution diagnostics |
| `model_cannibalization_episode_diagnostics` | product media episode | potential offset |
| `copilot_subcommodity_margins` | sub-commodity hierarchy path | assumed margin scenario |

Weeks 10–101 are the stable modeling window. Missing rows are unknown unless a
reviewed contract explicitly says zero. Never query `raw.*` or silently join
coupon campaigns to store-media episodes.

Revenue and incremental-revenue fields are sales-value measures, but the source
currency is unspecified. Report “sales-value units”; never invent a currency.

Product counterfactuals answer product questions. Sub-commodity
counterfactuals answer sub-commodity questions; never substitute their grains.
