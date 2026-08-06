# Household coupon campaign diagnostics

## Purpose

Coupon campaigns and store media are different treatment systems. This workflow
describes household coupon reach and redemption attribution without merging it
with the media counterfactual or claiming causal lift.

## Funnel

```text
targeted household → active-window transaction → eligible-product purchase
                                                   ↘
separately recorded redemption event → candidate matching → attribution
                                                   ↙
                                  confident / ambiguous / unmatched
```

Definitions:

- **Targeted:** household appears in the campaign assignment table.
- **Reached:** targeted household has a transaction during the official window.
- **Eligible purchase:** reached household buys a product supported by a campaign
  coupon during the window.
- **Recorded redemption:** independent event from the redemption source; it may
  have no observable eligible transaction candidate.
- **Confident redemption:** one candidate transaction line, or exactly one
  discounted candidate line.
- **Ambiguous redemption:** candidates exist but the event cannot be assigned to
  one line confidently.
- **Unmatched redemption:** the event has no candidate transaction context.

Ambiguous and unmatched events are never silently promoted to confident.

## Result

| Measure | Count |
|---|---:|
| Campaigns | 30 |
| Targeted households across campaigns | 7,208 |
| Reached households across campaigns | 7,056 |
| Eligible-product purchasing households | 5,581 |
| Redemption events | 2,318 |
| Confident events | 1,570 |
| Ambiguous events | 433 |
| Unmatched events | 315 |
| Confidently redeeming households | 723 |

Summed household counts are campaign-household memberships, not globally unique
people. A household assigned to multiple campaigns can contribute once to each.

## Reproduction

```powershell
$env:PGPASSWORD = "<database password>"
$env:PYTHONPATH = "src"
python -m promo_intelligence.build_coupon_diagnostics
```

Outputs:

- `analytics.model_coupon_redemption_events`
- `analytics.model_coupon_campaign_funnel`
- `analytics.model_coupon_diagnostic_validation`
- `artifacts/coupon_diagnostics/runs/<run-id>/run.json`
