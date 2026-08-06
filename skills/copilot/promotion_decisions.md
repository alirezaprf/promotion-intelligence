---
name: promotion_decisions
description: Promotion lifecycle, lift, uncertainty, ranking, recommendations, and cannibalization caveats.
---
# Promotion decisions

`copilot_promotion_lifecycle` compares:

- **before:** up to four preceding normal, non-media/non-washout weeks;
- **during:** the media episode weeks;
- **post:** the configured two-week media washout.

Compare per-week actual sales for lifecycle shape. Use totals only with their
period lengths. Check `pre_status`, `during_status`, `post_status`, and
`has_partial_exposure` before interpreting differences.
`has_partial_exposure` means some reporting stores did not share the recorded
media exposure; it does not describe campaign duration or missing weeks.

`model_media_episode_scorecards` supplies the reviewed during-promotion
counterfactual, incremental revenue, empirical lower/upper range, effect
direction, ranking eligibility, and recommended next action. Rank only rows
where `rank_eligible` is true. Recommendations mean controlled retest,
redesign, or data collection—not automatic budget allocation.

`model_cannibalization_episode_diagnostics` measures whether the rest of the
sub-commodity has a negative residual while a promoted product has positive
lift. Call this **potential cannibalization** only. It is not identified product
switching and `causal_claim` is always false.

Use these exact query shapes and print the returned DataFrame:

```python
from copilot_runtime import query

# One episode's lifecycle
life = query("""
SELECT product_media_episode_id, pre_actual_sales_per_week, pre_status,
       during_actual_sales_per_week, during_status, has_partial_exposure,
       post_actual_sales_per_week, post_status
FROM analytics.copilot_promotion_lifecycle
WHERE product_media_episode_id = %(episode)s
""", {"episode": "930118:MEDIA:68"})
print(life.to_string(index=False))

# Positive potential offsets
offsets = query("""
SELECT product_media_episode_id, potential_cannibalized_revenue,
       potential_cannibalization_rate, cannibalization_status
FROM analytics.model_cannibalization_episode_diagnostics
WHERE potential_cannibalized_revenue > 0
ORDER BY potential_cannibalized_revenue DESC
LIMIT 5
""")
print(offsets.to_string(index=False))

# Comparable ranking and next action
ranked = query("""
SELECT incremental_revenue_rank, product_media_episode_id,
       forecasted_incremental_revenue, incremental_revenue_lower,
       incremental_revenue_upper, recommended_next_action, economics_status
FROM analytics.model_media_episode_scorecards
WHERE rank_eligible
ORDER BY incremental_revenue_rank
LIMIT 5
""")
print(ranked.to_string(index=False))

# Strongest and weakest comparable episodes for next-action questions
actions = query("""
SELECT * FROM (
  (SELECT 'strongest' AS position, product_media_episode_id,
          forecasted_incremental_revenue, incremental_revenue_lower,
          incremental_revenue_upper, confidence_status,
          recommended_next_action
   FROM analytics.model_media_episode_scorecards
   WHERE rank_eligible
   ORDER BY incremental_revenue_rank
   LIMIT 1)
  UNION ALL
  (SELECT 'weakest' AS position, product_media_episode_id,
          forecasted_incremental_revenue, incremental_revenue_lower,
          incremental_revenue_upper, confidence_status,
          recommended_next_action
   FROM analytics.model_media_episode_scorecards
   WHERE rank_eligible
   ORDER BY incremental_revenue_rank DESC
   LIMIT 1)
) AS comparison
ORDER BY position
""")
print(actions.to_string(index=False))
```
