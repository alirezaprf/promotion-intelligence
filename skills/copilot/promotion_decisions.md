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

`model_media_episode_scorecards` supplies the reviewed during-promotion
counterfactual, incremental revenue, empirical lower/upper range, effect
direction, ranking eligibility, and recommended next action. Rank only rows
where `rank_eligible` is true. Recommendations mean controlled retest,
redesign, or data collection—not automatic budget allocation.

`model_cannibalization_episode_diagnostics` measures whether the rest of the
sub-commodity has a negative residual while a promoted product has positive
lift. Call this **potential cannibalization** only. It is not identified product
switching and `causal_claim` is always false.
