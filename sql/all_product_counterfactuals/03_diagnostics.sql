-- Consecutive recorded-media weeks form one media episode. The ID matches the
-- descriptive copilot episode ID so observed and counterfactual views can join.
CREATE MATERIALIZED VIEW analytics.model_all_product_media_episode_weeks AS
WITH ordered AS (
    SELECT
        counterfactual.*,
        CASE
            WHEN lag(counterfactual.week_no) OVER (
                PARTITION BY counterfactual.product_id
                ORDER BY counterfactual.week_no
            ) = counterfactual.week_no - 1
            THEN 0 ELSE 1
        END AS starts_episode
    FROM analytics.model_all_product_wma8_counterfactuals AS counterfactual
), identified AS (
    SELECT
        ordered.*,
        sum(ordered.starts_episode) OVER (
            PARTITION BY ordered.product_id
            ORDER BY ordered.week_no
        ) AS episode_number
    FROM ordered
), bounded AS (
    SELECT
        identified.*,
        min(identified.week_no) OVER (
            PARTITION BY identified.product_id, identified.episode_number
        )::integer AS episode_start_week,
        max(identified.week_no) OVER (
            PARTITION BY identified.product_id, identified.episode_number
        )::integer AS episode_end_week
    FROM identified
)
SELECT
    concat(
        bounded.product_id, ':MEDIA_OBS:', bounded.episode_start_week
    )::text AS media_episode_id,
    bounded.*
FROM bounded;

CREATE UNIQUE INDEX model_all_product_media_episode_weeks_key
    ON analytics.model_all_product_media_episode_weeks
    (media_episode_id, week_no);

CREATE MATERIALIZED VIEW analytics.model_all_product_media_episode_performance AS
WITH episode AS (
    SELECT
        week.media_episode_id,
        max(week.product_id) AS product_id,
        max(week.department) AS department,
        max(week.commodity_desc) AS commodity_desc,
        max(week.sub_commodity_desc) AS sub_commodity_desc,
        min(week.episode_start_week)::integer AS episode_start_week,
        max(week.episode_end_week)::integer AS episode_end_week,
        count(*)::integer AS episode_weeks,
        count(week.counterfactual_sales)::integer AS estimated_weeks,
        sum(week.actual_sales)::double precision AS actual_sales_all_weeks,
        sum(week.actual_sales) FILTER (
            WHERE week.counterfactual_sales IS NOT NULL
        )::double precision AS actual_sales_comparable_weeks,
        sum(week.counterfactual_sales)::double precision
            AS counterfactual_sales_comparable_weeks,
        bool_or(week.has_display) AS has_display,
        bool_or(week.has_mailer) AS has_mailer,
        bool_or(week.has_no_normal_week_in_observed_data)
            AS has_no_normal_week_in_observed_data,
        count(*) FILTER (
            WHERE week.estimate_status = 'SPARSE_HISTORY_FALLBACK'
        )::integer AS sparse_fallback_weeks
    FROM analytics.model_all_product_media_episode_weeks AS week
    GROUP BY week.media_episode_id
), measured AS (
    SELECT
        episode.*,
        episode.estimated_weeks::double precision
            / NULLIF(episode.episode_weeks, 0) AS estimate_coverage_rate,
        episode.actual_sales_comparable_weeks
            - episode.counterfactual_sales_comparable_weeks
            AS comparable_incremental_sales_value,
        (
            episode.actual_sales_comparable_weeks
            - episode.counterfactual_sales_comparable_weeks
        ) / NULLIF(
            episode.counterfactual_sales_comparable_weeks, 0
        ) AS comparable_lift_pct,
        CASE
            WHEN episode.estimated_weeks = episode.episode_weeks
                THEN 'FULL_COVERAGE'
            WHEN episode.estimated_weeks = 0 THEN 'NO_COVERAGE'
            ELSE 'PARTIAL_COVERAGE'
        END::text AS estimate_coverage_status
    FROM episode
)
SELECT
    measured.*,
    CASE
        WHEN measured.estimate_coverage_status = 'FULL_COVERAGE'
            THEN measured.comparable_incremental_sales_value
    END::double precision AS full_episode_incremental_sales_value,
    CASE
        WHEN measured.estimate_coverage_status <> 'FULL_COVERAGE'
            THEN 'NOT_ENOUGH_COVERAGE_FOR_EPISODE_VERDICT'
        WHEN measured.comparable_incremental_sales_value > 0
            THEN 'MORE_SALES_THAN_FORECAST_WITHOUT_MEDIA'
        WHEN measured.comparable_incremental_sales_value < 0
            THEN 'LESS_SALES_THAN_FORECAST_WITHOUT_MEDIA'
        ELSE 'SALES_MATCHED_FORECAST_WITHOUT_MEDIA'
    END::text AS sales_verdict,
    CASE
        WHEN measured.estimate_coverage_status = 'FULL_COVERAGE'
            THEN measured.comparable_incremental_sales_value < 0
    END AS sales_based_better_without_media,
    'UNAVAILABLE_NO_CAMPAIGN_COST_OR_MARGIN'::text AS profit_status,
    'FORECASTED_COUNTERFACTUAL_NOT_PROVEN_CAUSAL_EFFECT'::text
        AS analysis_status
FROM measured;

CREATE UNIQUE INDEX model_all_product_media_episode_performance_key
    ON analytics.model_all_product_media_episode_performance (media_episode_id);

-- Category totals are built from observed rows only; missing product-weeks are
-- not filled with zero. A category normal week contains no product promotion
-- or washout signal under the same period contract as the product forecast.
CREATE MATERIALIZED VIEW analytics.model_all_product_subcommodity_week AS
SELECT
    period.department,
    period.commodity_desc,
    period.sub_commodity_desc,
    period.week_no,
    sum(period.actual_sales)::double precision AS actual_sales,
    count(DISTINCT period.product_id)::integer AS observed_products,
    count(DISTINCT period.product_id) FILTER (
        WHERE period.is_promotion
    )::integer AS promoted_products,
    count(DISTINCT period.product_id) FILTER (
        WHERE period.has_recorded_media_context
    )::integer AS media_promoted_products,
    bool_and(period.is_normal) AS is_fully_normal
FROM analytics.model_all_product_week_periods AS period
WHERE period.department IS NOT NULL
  AND period.commodity_desc IS NOT NULL
  AND period.sub_commodity_desc IS NOT NULL
GROUP BY
    period.department,
    period.commodity_desc,
    period.sub_commodity_desc,
    period.week_no;

CREATE UNIQUE INDEX model_all_product_subcommodity_week_key
    ON analytics.model_all_product_subcommodity_week
    (department, commodity_desc, sub_commodity_desc, week_no);

CREATE MATERIALIZED VIEW analytics.model_all_product_subcommodity_wma8 AS
SELECT
    current.department,
    current.commodity_desc,
    current.sub_commodity_desc,
    current.week_no,
    current.actual_sales,
    current.observed_products,
    current.promoted_products,
    current.media_promoted_products,
    history.available_history,
    history.history_max_week,
    CASE
        WHEN history.available_history >= config.minimum_wma_history
        THEN history.weighted_sales / NULLIF(history.weight_total, 0)
    END::double precision AS counterfactual_sales,
    CASE
        WHEN history.available_history >= config.minimum_wma_history
            THEN 'WMA_ESTIMATE'
        WHEN history.available_history = 1 THEN 'ONE_HISTORY_NOT_USED'
        ELSE 'NO_POSITIVE_NORMAL_HISTORY'
    END::text AS estimate_status
FROM analytics.model_all_product_subcommodity_week AS current
CROSS JOIN analytics.model_all_product_wma8_config AS config
LEFT JOIN LATERAL (
    SELECT
        count(*)::integer AS available_history,
        max(ranked.week_no)::integer AS history_max_week,
        sum(
            ranked.actual_sales
            * (ranked.history_count - ranked.recency_rank + 1)
        )::double precision AS weighted_sales,
        sum(
            ranked.history_count - ranked.recency_rank + 1
        )::double precision AS weight_total
    FROM (
        SELECT
            limited.week_no,
            limited.actual_sales,
            row_number() OVER (ORDER BY limited.week_no DESC)::integer
                AS recency_rank,
            count(*) OVER ()::integer AS history_count
        FROM (
            SELECT prior.week_no, prior.actual_sales
            FROM analytics.model_all_product_subcommodity_week AS prior
            WHERE prior.department = current.department
              AND prior.commodity_desc = current.commodity_desc
              AND prior.sub_commodity_desc = current.sub_commodity_desc
              AND prior.week_no < current.week_no
              AND prior.is_fully_normal
              AND prior.actual_sales > 0
            ORDER BY prior.week_no DESC
            LIMIT config.history_window_observations
        ) AS limited
    ) AS ranked
) AS history ON true
WHERE current.media_promoted_products > 0;

CREATE UNIQUE INDEX model_all_product_subcommodity_wma8_key
    ON analytics.model_all_product_subcommodity_wma8
    (department, commodity_desc, sub_commodity_desc, week_no);

CREATE MATERIALIZED VIEW analytics.model_all_product_episode_cannibalization AS
WITH episode AS (
    SELECT
        week.media_episode_id,
        max(week.product_id) AS product_id,
        max(week.department) AS department,
        max(week.commodity_desc) AS commodity_desc,
        max(week.sub_commodity_desc) AS sub_commodity_desc,
        min(week.episode_start_week)::integer AS episode_start_week,
        max(week.episode_end_week)::integer AS episode_end_week,
        count(*)::integer AS compared_weeks,
        bool_and(week.counterfactual_sales IS NOT NULL)
            AS full_product_coverage,
        bool_and(category.counterfactual_sales IS NOT NULL)
            AS full_category_coverage,
        bool_or(category.promoted_products > 1)
            AS has_overlapping_subcommodity_promotions,
        sum(week.actual_sales)::double precision AS product_actual_sales,
        sum(week.counterfactual_sales)::double precision
            AS product_counterfactual_sales,
        sum(category.actual_sales)::double precision AS category_actual_sales,
        sum(category.counterfactual_sales)::double precision
            AS category_counterfactual_sales,
        max(category.history_max_week)::integer AS category_history_max_week
    FROM analytics.model_all_product_media_episode_weeks AS week
    LEFT JOIN analytics.model_all_product_subcommodity_wma8 AS category
      ON category.department = week.department
     AND category.commodity_desc = week.commodity_desc
     AND category.sub_commodity_desc = week.sub_commodity_desc
     AND category.week_no = week.week_no
    GROUP BY week.media_episode_id
), measured AS (
    SELECT
        episode.*,
        episode.product_actual_sales - episode.product_counterfactual_sales
            AS product_incremental_sales_value,
        episode.category_actual_sales - episode.category_counterfactual_sales
            AS category_incremental_sales_value
    FROM episode
), classified AS (
    SELECT
        measured.*,
        CASE
            WHEN measured.department IS NULL
              OR measured.commodity_desc IS NULL
              OR measured.sub_commodity_desc IS NULL
                THEN 'MISSING_PRODUCT_HIERARCHY'
            WHEN NOT measured.full_product_coverage
                THEN 'INSUFFICIENT_PRODUCT_COVERAGE'
            WHEN NOT measured.full_category_coverage
                THEN 'INSUFFICIENT_CATEGORY_COVERAGE'
            WHEN measured.has_overlapping_subcommodity_promotions
                THEN 'OVERLAPPING_SUBCOMMODITY_PROMOTIONS'
            WHEN measured.product_incremental_sales_value <= 0
                THEN 'NO_POSITIVE_PRODUCT_LIFT'
            ELSE 'ESTIMABLE_POTENTIAL_CANNIBALIZATION'
        END::text AS cannibalization_status
    FROM measured
)
SELECT
    classified.*,
    classified.category_incremental_sales_value
        - classified.product_incremental_sales_value
        AS other_products_net_residual,
    CASE
        WHEN classified.cannibalization_status
            = 'ESTIMABLE_POTENTIAL_CANNIBALIZATION'
        THEN greatest(
            classified.product_incremental_sales_value
                - classified.category_incremental_sales_value,
            0
        )
    END::double precision AS potential_cannibalized_sales_value,
    CASE
        WHEN classified.cannibalization_status
            = 'ESTIMABLE_POTENTIAL_CANNIBALIZATION'
        THEN greatest(
            classified.product_incremental_sales_value
                - classified.category_incremental_sales_value,
            0
        ) / NULLIF(classified.product_incremental_sales_value, 0)
    END::double precision AS potential_cannibalization_rate,
    false AS causal_claim,
    'POTENTIAL_CANNIBALIZATION_FROM_INDEPENDENT_WMA8_BASELINES'::text
        AS analysis_status
FROM classified;

CREATE UNIQUE INDEX model_all_product_episode_cannibalization_key
    ON analytics.model_all_product_episode_cannibalization (media_episode_id);
