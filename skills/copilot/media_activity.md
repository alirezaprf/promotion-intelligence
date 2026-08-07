---
name: media_activity
description: Recorded display/mailer activity and descriptive before/during/after context; use campaign_performance for the counterfactual comparison.
---
# Recorded media activity

Media means recorded store display and/or mailer codes. A media episode is a
run of consecutive recorded-media weeks for one product. It is not necessarily
an official campaign ID.

## Weekly media view

`analytics.copilot_media_product_week` has one row per product × recorded-media
week. Columns include:

- product hierarchy and `week_no`;
- `recorded_media_stores`, `has_display`, `has_mailer`, `active_media_codes`;
- `total_product_sales_value`, `total_product_units`, `total_stores_with_sales`;
- sales and units in the stores with recorded media;
- `coverage_status` and `analysis_status`.

Coverage is restricted to recorded media contexts that also have an observed
sales key. Do not imply that missing media rows prove no activity.

## Episode week view

`analytics.copilot_media_episode_weeks` has one row per episode × week. The key
is `(media_episode_id, week_no)`. IDs look like
`930118:MEDIA_OBS:68`: product 930118, descriptive media episode, starting week
68.

## Episode summary

`analytics.copilot_media_episode_summary` has one row per episode:

| Columns | Meaning |
|---|---|
| `episode_start_week`, `episode_end_week`, `episode_weeks` | recorded-media duration |
| `during_sales_value`, `during_sales_value_per_week` | observed product sales during media weeks |
| `before_*` | observed product sales in up to four calendar weeks before |
| `after_*` | observed product sales in up to two calendar weeks after |
| `observed_weekly_sales_change_value/pct` | during weekly average minus before weekly average |
| `before_coverage_status`, `after_coverage_status` | whether product sales rows exist for every comparison week; not a general data-quality score |
| `before/after_has_other_recorded_media` | comparison-window contamination warning |

The change is descriptive. Never call it lift, incremental sales, impact,
effectiveness, or sales caused by media.

If the user asks whether the episode worked, its incremental sales, or whether
sales were better without it, load `campaign_performance` instead of this skill.

## One-episode query

```python
from copilot_runtime import query

result = query("""
SELECT media_episode_id, product_id, episode_start_week, episode_end_week,
       episode_weeks, before_observed_weeks, before_sales_value_per_week,
       during_sales_value_per_week, after_observed_weeks,
       after_sales_value_per_week, observed_weekly_sales_change_pct,
       before_coverage_status, after_coverage_status,
       before_has_other_recorded_media, after_has_other_recorded_media,
       interpretation
FROM analytics.copilot_media_episode_summary
WHERE media_episode_id = %(episode)s
""", {"episode": "930118:MEDIA_OBS:68"})
print(result.to_string(index=False))
```

Explain simply: “Sales were X before and Y during, a Z% observed difference.
This does not prove media caused the difference.”

Format sales values as US dollars with `US$`.
