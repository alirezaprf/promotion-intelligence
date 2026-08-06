---
name: coupon_campaigns
description: Household targeting, purchasing, redemption attribution, and funnel limitations.
---
# Household coupon campaigns

Use `model_coupon_campaign_funnel` for targeted, reached, eligible-product
purchasing, and redeeming households. Rates are descriptive funnel metrics.

Use `model_coupon_redemption_events.attribution_status` when the user asks about
redemption quality:

- confident events have a defensible campaign/product context;
- ambiguous events have multiple candidates;
- unmatched events are preserved but cannot be confidently attributed.

Coupon campaigns target households. Store display/mailer episodes target
product-store-week contexts. Do not merge their effects or claim coupon lift
from the media counterfactual model.
