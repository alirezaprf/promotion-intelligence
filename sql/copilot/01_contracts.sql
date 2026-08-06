DROP MATERIALIZED VIEW IF EXISTS analytics.copilot_promotion_lifecycle;

CREATE TABLE IF NOT EXISTS analytics.copilot_subcommodity_margins (
    sub_commodity_key text PRIMARY KEY,
    department text NOT NULL,
    commodity_desc text NOT NULL,
    sub_commodity_desc text NOT NULL,
    margin_pct numeric(6, 5) NOT NULL CHECK (margin_pct BETWEEN 0 AND 1),
    assumption_status text NOT NULL,
    source text NOT NULL,
    source_url text,
    notes text,
    updated_at timestamptz NOT NULL DEFAULT now()
);

INSERT INTO analytics.copilot_subcommodity_margins (
    sub_commodity_key,
    department,
    commodity_desc,
    sub_commodity_desc,
    margin_pct,
    assumption_status,
    source,
    notes
)
SELECT DISTINCT
    sub_commodity_key,
    department,
    commodity_desc,
    sub_commodity_desc,
    0.10,
    'PLACEHOLDER_NOT_ACTUAL_COGS',
    'HACKATHON_DEFAULT',
    'Replace after external margin research; never present as measured profit.'
FROM analytics.model_product_hierarchy
ON CONFLICT (sub_commodity_key) DO NOTHING;

CREATE MATERIALIZED VIEW analytics.copilot_promotion_lifecycle AS
WITH episodes AS (
    SELECT
        episode.product_media_episode_id,
        episode.product_id,
        hierarchy.department,
        hierarchy.commodity_desc,
        hierarchy.sub_commodity_desc,
        episode.promotion_start_week,
        episode.promotion_end_week,
        episode.promotion_weeks,
        LEAST(4, GREATEST(episode.promotion_start_week - 10, 0))
            AS pre_target_weeks
    FROM analytics.model_product_media_episodes AS episode
    LEFT JOIN analytics.model_product_hierarchy AS hierarchy USING (product_id)
), pre_period AS (
    SELECT
        episode.product_media_episode_id,
        count(counterfactual.week_no) FILTER (
            WHERE NOT counterfactual.has_media_promotion
              AND NOT counterfactual.has_media_washout
        ) AS pre_normal_weeks,
        count(counterfactual.counterfactual_sales) FILTER (
            WHERE NOT counterfactual.has_media_promotion
              AND NOT counterfactual.has_media_washout
        ) AS pre_estimable_weeks,
        sum(counterfactual.actual_sales) FILTER (
            WHERE NOT counterfactual.has_media_promotion
              AND NOT counterfactual.has_media_washout
        ) AS pre_actual_sales,
        sum(counterfactual.counterfactual_sales) FILTER (
            WHERE NOT counterfactual.has_media_promotion
              AND NOT counterfactual.has_media_washout
        ) AS pre_counterfactual_sales
    FROM episodes AS episode
    LEFT JOIN analytics.model_product_week_counterfactuals AS counterfactual
      ON counterfactual.product_id = episode.product_id
     AND counterfactual.week_no BETWEEN episode.promotion_start_week - 4
                                    AND episode.promotion_start_week - 1
    GROUP BY episode.product_media_episode_id
), effects AS (
    SELECT
        effect.product_media_episode_id,
        count(*) FILTER (
            WHERE effect.effect_period = 'PROMOTION'
        ) AS during_target_weeks,
        count(effect.counterfactual_sales) FILTER (
            WHERE effect.effect_period = 'PROMOTION'
        ) AS during_estimable_weeks,
        sum(effect.actual_sales) FILTER (
            WHERE effect.effect_period = 'PROMOTION'
        ) AS during_actual_sales,
        sum(effect.counterfactual_sales) FILTER (
            WHERE effect.effect_period = 'PROMOTION'
        ) AS during_counterfactual_sales,
        sum(effect.forecasted_incremental_revenue) FILTER (
            WHERE effect.effect_period = 'PROMOTION'
        ) AS during_forecasted_incremental_revenue,
        sum(effect.incremental_revenue_lower) FILTER (
            WHERE effect.effect_period = 'PROMOTION'
        ) AS during_incremental_revenue_lower,
        sum(effect.incremental_revenue_upper) FILTER (
            WHERE effect.effect_period = 'PROMOTION'
        ) AS during_incremental_revenue_upper,
        count(*) FILTER (
            WHERE effect.effect_period = 'WASHOUT'
        ) AS post_target_weeks,
        count(effect.counterfactual_sales) FILTER (
            WHERE effect.effect_period = 'WASHOUT'
        ) AS post_estimable_weeks,
        sum(effect.actual_sales) FILTER (
            WHERE effect.effect_period = 'WASHOUT'
        ) AS post_actual_sales,
        sum(effect.counterfactual_sales) FILTER (
            WHERE effect.effect_period = 'WASHOUT'
        ) AS post_counterfactual_sales,
        sum(effect.forecasted_incremental_revenue) FILTER (
            WHERE effect.effect_period = 'WASHOUT'
        ) AS post_forecasted_incremental_revenue,
        sum(effect.incremental_revenue_lower) FILTER (
            WHERE effect.effect_period = 'WASHOUT'
        ) AS post_incremental_revenue_lower,
        sum(effect.incremental_revenue_upper) FILTER (
            WHERE effect.effect_period = 'WASHOUT'
        ) AS post_incremental_revenue_upper
    FROM analytics.model_product_week_effects AS effect
    GROUP BY effect.product_media_episode_id
)
SELECT
    episode.*,
    pre.pre_normal_weeks,
    pre.pre_estimable_weeks,
    pre.pre_actual_sales,
    pre.pre_counterfactual_sales,
    pre.pre_actual_sales / NULLIF(pre.pre_normal_weeks, 0)
        AS pre_actual_sales_per_week,
    CASE
        WHEN episode.pre_target_weeks = 0 THEN 'NOT_AVAILABLE_BOUNDARY'
        WHEN pre.pre_estimable_weeks = episode.pre_target_weeks
            THEN 'FULL_COVERAGE'
        WHEN pre.pre_estimable_weeks > 0 THEN 'PARTIAL_COVERAGE'
        ELSE 'NOT_ESTIMABLE'
    END AS pre_status,
    effect.during_target_weeks,
    effect.during_estimable_weeks,
    effect.during_actual_sales,
    effect.during_counterfactual_sales,
    effect.during_forecasted_incremental_revenue,
    effect.during_incremental_revenue_lower,
    effect.during_incremental_revenue_upper,
    effect.during_actual_sales / NULLIF(effect.during_target_weeks, 0)
        AS during_actual_sales_per_week,
    CASE
        WHEN effect.during_estimable_weeks = effect.during_target_weeks
            THEN 'FULL_COVERAGE'
        WHEN effect.during_estimable_weeks > 0 THEN 'PARTIAL_COVERAGE'
        ELSE 'NOT_ESTIMABLE'
    END AS during_week_coverage_status,
    episode_effect.estimate_status AS during_status,
    episode_effect.has_partial_exposure,
    effect.post_target_weeks,
    effect.post_estimable_weeks,
    effect.post_actual_sales,
    effect.post_counterfactual_sales,
    effect.post_forecasted_incremental_revenue,
    effect.post_incremental_revenue_lower,
    effect.post_incremental_revenue_upper,
    effect.post_actual_sales / NULLIF(effect.post_target_weeks, 0)
        AS post_actual_sales_per_week,
    CASE
        WHEN effect.post_target_weeks = 0 THEN 'NOT_AVAILABLE'
        WHEN effect.post_estimable_weeks = effect.post_target_weeks
            THEN 'FULL_COVERAGE'
        WHEN effect.post_estimable_weeks > 0 THEN 'PARTIAL_COVERAGE'
        ELSE 'NOT_ESTIMABLE'
    END AS post_status,
    'PRE_4_NORMAL_WEEKS__PROMOTION__POST_2_WEEK_WASHOUT'::text
        AS lifecycle_definition,
    'forecasted_counterfactual_not_causal'::text AS analysis_method,
    false AS estimated_causal_effect
FROM episodes AS episode
LEFT JOIN pre_period AS pre USING (product_media_episode_id)
LEFT JOIN effects AS effect USING (product_media_episode_id)
LEFT JOIN analytics.model_product_media_episode_effects AS episode_effect
  USING (product_media_episode_id);

CREATE UNIQUE INDEX copilot_promotion_lifecycle_key
    ON analytics.copilot_promotion_lifecycle (product_media_episode_id);

DO $$
BEGIN
    IF (SELECT count(*) FROM analytics.copilot_promotion_lifecycle)
       <> (SELECT count(*) FROM analytics.model_product_media_episodes) THEN
        RAISE EXCEPTION 'Copilot lifecycle dropped or duplicated episodes';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.copilot_promotion_lifecycle
        WHERE estimated_causal_effect
           OR analysis_method <> 'forecasted_counterfactual_not_causal'
           OR during_estimable_weeks > during_target_weeks
           OR post_estimable_weeks > post_target_weeks
           OR pre_estimable_weeks > pre_normal_weeks
    ) THEN
        RAISE EXCEPTION 'Copilot lifecycle contract failed';
    END IF;
END $$;

ANALYZE analytics.copilot_promotion_lifecycle;
