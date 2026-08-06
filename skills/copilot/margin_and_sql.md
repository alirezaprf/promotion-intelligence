---
name: margin_and_sql
description: Safe query examples and explicitly assumed margin, profit, and ROI scenarios.
---
# SQL and margin scenarios

Use `from copilot_runtime import query, save_chart` inside `execute_python`.
Always aggregate in PostgreSQL and request only needed columns.

```python
from copilot_runtime import query

top = query("""
SELECT product_media_episode_id, product_id,
       forecasted_incremental_revenue, incremental_revenue_lower,
       incremental_revenue_upper, confidence_status
FROM analytics.model_media_episode_scorecards
WHERE rank_eligible
ORDER BY incremental_revenue_rank
LIMIT 10
""")
print(top.to_string(index=False))
```

Margins in `copilot_subcommodity_margins` initially equal 10% and have status
`PLACEHOLDER_NOT_ACTUAL_COGS`. They are scenario assumptions, not observed COGS.

```text
scenario_incremental_margin = estimated_incremental_revenue × margin_pct
scenario_profit = scenario_incremental_margin − assumed_campaign_cost
scenario_roi = scenario_profit / assumed_campaign_cost
```

ROI requires a positive campaign cost. If cost is absent or zero, return null
and say why. Always show margin percentage, assumption status, source, and any
user-supplied campaign cost next to scenario economics. Never overwrite the
reviewed null profit/ROI fields in the scorecard.

For one episode's lift and economics availability:

```python
from copilot_runtime import query

episode = query("""
SELECT score.product_media_episode_id, score.actual_sales,
       score.counterfactual_sales, score.forecasted_incremental_revenue,
       score.incremental_margin, score.campaign_cost,
       score.incremental_profit, score.roi, score.economics_status,
       margin.margin_pct, margin.assumption_status, margin.source
FROM analytics.model_media_episode_scorecards AS score
LEFT JOIN analytics.copilot_subcommodity_margins AS margin
  ON margin.department = score.department
 AND margin.commodity_desc = score.commodity_desc
 AND margin.sub_commodity_desc = score.sub_commodity_desc
WHERE score.product_media_episode_id = %(episode)s
""", {"episode": "930118:MEDIA:68"})
print(episode.to_string(index=False))
```
