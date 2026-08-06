# Promotion episodes and washout — step 2

## Output

`analytics.modeling_panel_labeled` extends the Step 1 panel without changing its
product-store-week grain. No model is trained.

## Media episodes

Consecutive `MEDIA_PROMO` weeks for the same product-store pair form one media
episode. A one-week gap starts a new episode. Each promoted row receives:

- `media_episode_id`;
- `media_episode_start_week`;
- `media_episode_end_week`;
- `media_episode_duration_weeks`.

The later splitting step must keep complete episodes within one evaluation fold.

## Washout

Washout is calculated from prior weeks only:

```text
promotion week → washout week 1 → washout week 2 → normal candidate
```

Separate flags identify media and household-coupon contamination. Combined
one- and two-week flags support the required sensitivity comparison. A row under
a new promotion is promotion, not washout, even if another episode just ended.

Entity calendars extend two weeks beyond their final sale/media activity, capped
at week 101. An extension row is retained only when the store was observed that
week (or another media event exists), so boundary promotions keep observable
washout periods without fabricating targets for absent store-weeks.

The primary baseline filter is `normal_demand_eligible_2w`. It requires:

- an observed store-week target;
- known media scope with no display/mailer promotion;
- no active coupon campaign for the product-week;
- no recorded transaction discount;
- no media or campaign activity in the prior two weeks.

Transaction discounts are contamination filters, not counterfactual features.

## Period labels

`period_label_2w` has mutually exclusive values:

| Label | Meaning |
|---|---|
| `UNOBSERVED_TARGET` | Store has no panel transaction that week; target is null |
| `UNKNOWN_MEDIA` | Media absence cannot be interpreted safely |
| `MEDIA_PROMO` | Display or mailer exposure exists |
| `COUPON_CAMPAIGN_CONTAMINATION` | Product belongs to an active targeted-coupon campaign |
| `DISCOUNT_CONTAMINATION` | Observed transaction carried a discount |
| `WASHOUT` | Within two weeks after media/campaign activity |
| `NORMAL` | Eligible normal-demand row |
| `OTHER_EXCLUDED` | Reserved defensive fallback |
