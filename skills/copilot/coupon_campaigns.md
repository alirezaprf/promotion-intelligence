---
name: coupon_campaigns
description: Household coupon campaign targeting, reach, eligible purchase, redemption, and attribution-quality questions.
---
# Household coupon campaign funnel

`analytics.copilot_coupon_campaign_summary` has one row per official household
coupon campaign. It is separate from store display/mailer activity.

## Stages

| Stage | Column | Meaning |
|---|---|---|
| Targeted | `targeted_households` | households assigned to the campaign |
| Reached | `reached_households` | targeted households with any transaction during the window |
| Eligible purchase | `eligible_product_purchasing_households` | targeted households buying a coupon-eligible product |
| Redeemed | `confidently_redeeming_households` | households with a confidently matched redemption |

The view also contains campaign metadata, duration, coupon/product counts,
three rates, redemption-event counts, `funnel_status`, and `analysis_status`.

`ambiguous_redemption_events` and `unmatched_redemption_events` are preserved.
An ambiguous event has candidate transaction contexts but no unique confident
match. An unmatched event has no supported candidate transaction context in
the reviewed matching data. This does **not** mean the household was untargeted.
Do not hide these events or add them to confident redemptions.

## Query pattern

```python
from copilot_runtime import query

result = query("""
SELECT campaign, campaign_desc, campaign_type, start_day, end_day,
       targeted_households, reached_households,
       eligible_product_purchasing_households,
       confidently_redeeming_households,
       reached_household_rate, eligible_purchase_household_rate,
       confident_redemption_household_rate,
       ambiguous_redemption_events, unmatched_redemption_events,
       funnel_status
FROM analytics.copilot_coupon_campaign_summary
WHERE campaign = %(campaign)s
""", {"campaign": 1})
print(result.to_string(index=False))
```

These are descriptive participation rates. They do not measure incremental
sales, campaign causality, profit, ROI, or coupon effectiveness.
