CREATE MATERIALIZED VIEW analytics.model_product_media_episodes AS
WITH ordered AS (
    SELECT
        counterfactual.*,
        lag(counterfactual.week_no) OVER product_time AS previous_week,
        lag(counterfactual.has_media_promotion) OVER product_time
            AS previous_was_promotion
    FROM analytics.model_product_week_counterfactuals AS counterfactual
    WINDOW product_time AS (
        PARTITION BY counterfactual.product_id
        ORDER BY counterfactual.week_no
    )
), marked AS (
    SELECT
        ordered.*,
        (
            ordered.has_media_promotion
            AND (
                ordered.previous_week IS NULL
                OR ordered.previous_week <> ordered.week_no - 1
                OR NOT coalesce(ordered.previous_was_promotion, false)
            )
        )::integer AS episode_start
    FROM ordered
), grouped AS (
    SELECT
        marked.*,
        sum(marked.episode_start) OVER (
            PARTITION BY marked.product_id
            ORDER BY marked.week_no
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS episode_number
    FROM marked
)
SELECT
    concat(
        grouped.product_id,
        ':MEDIA:',
        min(grouped.week_no)
    ) AS product_media_episode_id,
    grouped.product_id,
    min(grouped.week_no)::integer AS promotion_start_week,
    max(grouped.week_no)::integer AS promotion_end_week,
    count(*)::integer AS promotion_weeks,
    max(grouped.promoted_store_count)::integer AS maximum_promoted_stores,
    max(grouped.reporting_known_media_stores)::integer
        AS maximum_reporting_known_media_stores
FROM grouped
WHERE grouped.has_media_promotion
GROUP BY grouped.product_id, grouped.episode_number;

CREATE UNIQUE INDEX model_product_media_episode_key
    ON analytics.model_product_media_episodes (product_media_episode_id);

CREATE MATERIALIZED VIEW analytics.model_product_week_effects AS
WITH period_rows AS (
    SELECT
        episode.product_media_episode_id,
        counterfactual.*,
        'PROMOTION'::text AS effect_period
    FROM analytics.model_product_week_counterfactuals AS counterfactual
    JOIN analytics.model_product_media_episodes AS episode
      ON episode.product_id = counterfactual.product_id
     AND counterfactual.week_no BETWEEN
         episode.promotion_start_week AND episode.promotion_end_week
    WHERE counterfactual.has_media_promotion
    UNION ALL
    SELECT
        episode.product_media_episode_id,
        counterfactual.*,
        'MEDIA_WASHOUT'::text AS effect_period
    FROM analytics.model_product_week_counterfactuals AS counterfactual
    CROSS JOIN analytics.model_promotion_effect_config AS cfg
    JOIN LATERAL (
        SELECT prior.*
        FROM analytics.model_product_media_episodes AS prior
        WHERE prior.product_id = counterfactual.product_id
          AND prior.promotion_end_week < counterfactual.week_no
          AND counterfactual.week_no
              <= prior.promotion_end_week + cfg.washout_weeks
        ORDER BY prior.promotion_end_week DESC
        LIMIT 1
    ) AS episode ON true
    WHERE counterfactual.has_media_washout
      AND NOT counterfactual.has_media_promotion
), bounded AS (
    SELECT
        period.*,
        CASE WHEN period.has_sufficient_history
            THEN greatest(
                period.counterfactual_sales + calibration.residual_lower, 0
            )
        END AS counterfactual_lower,
        CASE WHEN period.has_sufficient_history
            THEN greatest(
                period.counterfactual_sales + calibration.residual_upper,
                greatest(
                    period.counterfactual_sales + calibration.residual_lower, 0
                )
            )
        END AS counterfactual_upper,
        calibration.calibration_rows,
        calibration.empirical_coverage
    FROM period_rows AS period
    CROSS JOIN analytics.model_product_week_residual_calibration AS calibration
)
SELECT
    bounded.product_media_episode_id,
    bounded.grain,
    bounded.method,
    bounded.product_id,
    bounded.week_no,
    bounded.effect_period,
    bounded.actual_sales,
    bounded.counterfactual_sales,
    bounded.counterfactual_lower,
    bounded.counterfactual_upper,
    CASE WHEN bounded.has_sufficient_history
        THEN bounded.actual_sales - bounded.counterfactual_sales
    END AS forecasted_incremental_revenue,
    CASE WHEN bounded.has_sufficient_history
        THEN bounded.actual_sales - bounded.counterfactual_upper
    END AS incremental_revenue_lower,
    CASE WHEN bounded.has_sufficient_history
        THEN bounded.actual_sales - bounded.counterfactual_lower
    END AS incremental_revenue_upper,
    CASE
        WHEN bounded.has_sufficient_history
         AND bounded.counterfactual_sales > 0
        THEN (bounded.actual_sales - bounded.counterfactual_sales)
             / bounded.counterfactual_sales
    END AS forecasted_lift_pct,
    bounded.reporting_known_media_stores,
    bounded.promoted_store_count,
    bounded.media_washout_store_count,
    bounded.available_history,
    bounded.history_max_week,
    bounded.has_sufficient_history,
    bounded.estimate_status,
    bounded.calibration_rows,
    bounded.empirical_coverage,
    CASE
        WHEN NOT bounded.has_sufficient_history THEN 'LOW_NO_HISTORY'
        WHEN bounded.effect_period = 'PROMOTION'
         AND bounded.promoted_store_count
             < bounded.reporting_known_media_stores THEN 'MEDIUM_PARTIAL_EXPOSURE'
        ELSE 'MEDIUM_EMPIRICAL_INTERVAL'
    END AS confidence_status
FROM bounded;

CREATE UNIQUE INDEX model_product_week_effect_key
    ON analytics.model_product_week_effects (
        product_media_episode_id, week_no, effect_period
    );

CREATE MATERIALIZED VIEW analytics.model_product_media_episode_effects AS
SELECT
    effect.product_media_episode_id,
    max(effect.product_id) AS product_id,
    min(effect.week_no) FILTER (
        WHERE effect.effect_period = 'PROMOTION'
    ) AS promotion_start_week,
    max(effect.week_no) FILTER (
        WHERE effect.effect_period = 'PROMOTION'
    ) AS promotion_end_week,
    count(*) FILTER (
        WHERE effect.effect_period = 'PROMOTION'
    )::integer AS promotion_weeks,
    count(*) FILTER (
        WHERE effect.effect_period = 'MEDIA_WASHOUT'
    )::integer AS washout_weeks,
    count(*)::integer AS target_rows,
    count(*) FILTER (
        WHERE effect.has_sufficient_history
    )::integer AS estimable_rows,
    sum(effect.actual_sales) FILTER (
        WHERE effect.has_sufficient_history
    ) AS actual_sales,
    sum(effect.counterfactual_sales) FILTER (
        WHERE effect.has_sufficient_history
    ) AS counterfactual_sales,
    sum(effect.forecasted_incremental_revenue) AS forecasted_incremental_revenue,
    sum(effect.incremental_revenue_lower) AS incremental_revenue_lower,
    sum(effect.incremental_revenue_upper) AS incremental_revenue_upper,
    NULL::double precision AS incremental_margin,
    NULL::double precision AS campaign_cost,
    NULL::double precision AS incremental_profit,
    NULL::double precision AS roi,
    'UNAVAILABLE_MISSING_MARGIN_AND_CAMPAIGN_COST'::text AS economics_status,
    CASE
        WHEN count(*) FILTER (WHERE effect.has_sufficient_history) = count(*)
            THEN 'FULL_COVERAGE'
        WHEN count(*) FILTER (WHERE effect.has_sufficient_history) > 0
            THEN 'PARTIAL_COVERAGE'
        ELSE 'NOT_ESTIMABLE'
    END AS estimate_status,
    bool_or(
        effect.promoted_store_count < effect.reporting_known_media_stores
    ) FILTER (WHERE effect.effect_period = 'PROMOTION') AS has_partial_exposure
FROM analytics.model_product_week_effects AS effect
GROUP BY effect.product_media_episode_id;

CREATE UNIQUE INDEX model_product_media_episode_effect_key
    ON analytics.model_product_media_episode_effects (product_media_episode_id);
