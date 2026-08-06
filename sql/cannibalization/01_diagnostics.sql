CREATE MATERIALIZED VIEW analytics.model_product_hierarchy AS
SELECT
    feature.product_id,
    min(feature.category_key) AS sub_commodity_key,
    min(feature.department_category) AS department,
    min(feature.commodity_category) AS commodity_desc,
    min(feature.sub_commodity_category) AS sub_commodity_desc,
    count(DISTINCT feature.category_key)::integer AS hierarchy_versions
FROM analytics.model_features_weekly AS feature
CROSS JOIN analytics.modeling_panel_config AS cfg
WHERE feature.week_no BETWEEN cfg.min_week AND cfg.ranking_end_week
GROUP BY feature.product_id;

CREATE UNIQUE INDEX model_product_hierarchy_key
    ON analytics.model_product_hierarchy (product_id);

CREATE MATERIALIZED VIEW analytics.model_subcommodity_counterfactuals AS
SELECT
    cfg.category_grain AS grain,
    concat('rolling_median_', selection.window_weeks,
           '_sub_commodity_week') AS method,
    current.sub_commodity_key,
    current.department,
    current.commodity_desc,
    current.sub_commodity_desc,
    current.week_no,
    current.target_sales AS actual_sales,
    current.observed_products,
    current.reporting_known_media_stores,
    current.has_media_promotion,
    current.promoted_products,
    current.washout_rows,
    history.predicted_sales AS counterfactual_sales,
    history.available_history,
    history.history_max_week,
    history.available_history >= subcfg.minimum_history
        AND history.predicted_sales IS NOT NULL AS has_sufficient_history
FROM analytics.model_subcommodity_week AS current
CROSS JOIN analytics.model_cannibalization_config AS cfg
CROSS JOIN analytics.model_subcommodity_config AS subcfg
JOIN analytics.model_subcommodity_selection AS selection
  ON selection.is_selected
LEFT JOIN LATERAL (
    SELECT
        count(*)::integer AS available_history,
        percentile_cont(0.5) WITHIN GROUP (
            ORDER BY prior.target_sales
        )::double precision AS predicted_sales,
        max(prior.week_no)::integer AS history_max_week
    FROM analytics.model_subcommodity_week AS prior
    WHERE prior.sub_commodity_key = current.sub_commodity_key
      AND prior.week_no BETWEEN
          current.week_no - selection.window_weeks AND current.week_no - 1
      AND prior.is_fully_normal
      AND prior.target_sales IS NOT NULL
) AS history ON true;

CREATE UNIQUE INDEX model_subcommodity_counterfactual_key
    ON analytics.model_subcommodity_counterfactuals (
        sub_commodity_key, week_no
    );

CREATE MATERIALIZED VIEW analytics.model_cannibalization_episode_diagnostics AS
WITH joined AS (
    SELECT
        effect.product_media_episode_id,
        effect.product_id,
        hierarchy.sub_commodity_key,
        hierarchy.department,
        hierarchy.commodity_desc,
        hierarchy.sub_commodity_desc,
        hierarchy.hierarchy_versions,
        effect.week_no,
        effect.effect_period,
        effect.has_sufficient_history AS product_has_history,
        effect.forecasted_incremental_revenue AS product_incremental_revenue,
        coalesce(category.has_sufficient_history, false) AS category_has_history,
        category.actual_sales - category.counterfactual_sales
            AS category_incremental_revenue,
        coalesce((
            effect.effect_period = 'PROMOTION'
            AND category.promoted_products > 1
        ) OR (
            effect.effect_period = 'MEDIA_WASHOUT'
            AND category.has_media_promotion
        ), false) AS has_overlapping_category_promotion
    FROM analytics.model_product_week_effects AS effect
    LEFT JOIN analytics.model_product_hierarchy AS hierarchy USING (product_id)
    LEFT JOIN analytics.model_subcommodity_counterfactuals AS category
      ON category.sub_commodity_key = hierarchy.sub_commodity_key
     AND category.week_no = effect.week_no
    CROSS JOIN analytics.model_cannibalization_config AS cfg
    WHERE cfg.include_media_washout
       OR effect.effect_period = 'PROMOTION'
), episode AS (
    SELECT
        joined.product_media_episode_id,
        max(joined.product_id) AS product_id,
        max(joined.sub_commodity_key) AS sub_commodity_key,
        max(joined.department) AS department,
        max(joined.commodity_desc) AS commodity_desc,
        max(joined.sub_commodity_desc) AS sub_commodity_desc,
        max(joined.hierarchy_versions) AS hierarchy_versions,
        min(joined.week_no) FILTER (
            WHERE joined.effect_period = 'PROMOTION'
        ) AS promotion_start_week,
        max(joined.week_no) FILTER (
            WHERE joined.effect_period = 'PROMOTION'
        ) AS promotion_end_week,
        count(*)::integer AS compared_weeks,
        bool_and(joined.product_has_history) AS full_product_coverage,
        bool_and(joined.category_has_history) AS full_category_coverage,
        bool_or(joined.has_overlapping_category_promotion)
            AS has_overlapping_category_promotion,
        sum(joined.product_incremental_revenue) FILTER (
            WHERE joined.product_has_history
        ) AS product_incremental_revenue,
        sum(joined.category_incremental_revenue) FILTER (
            WHERE joined.category_has_history
        ) AS category_incremental_revenue,
        sum(joined.product_incremental_revenue) FILTER (
            WHERE joined.effect_period = 'PROMOTION'
              AND joined.product_has_history
        ) AS product_promotion_incremental_revenue,
        sum(joined.category_incremental_revenue) FILTER (
            WHERE joined.effect_period = 'PROMOTION'
              AND joined.category_has_history
        ) AS category_promotion_incremental_revenue
    FROM joined
    GROUP BY joined.product_media_episode_id
), classified AS (
    SELECT
        episode.*,
        CASE
            WHEN episode.sub_commodity_key IS NULL
                THEN 'MISSING_PRODUCT_HIERARCHY'
            WHEN cfg.require_full_product_coverage
             AND NOT episode.full_product_coverage
                THEN 'INSUFFICIENT_PRODUCT_COVERAGE'
            WHEN cfg.require_full_category_coverage
             AND NOT episode.full_category_coverage
                THEN 'INSUFFICIENT_CATEGORY_COVERAGE'
            WHEN episode.hierarchy_versions <> 1
                THEN 'UNSTABLE_PRODUCT_HIERARCHY'
            WHEN cfg.require_single_promoted_product
             AND episode.has_overlapping_category_promotion
                THEN 'OVERLAPPING_CATEGORY_PROMOTIONS'
            WHEN episode.product_incremental_revenue <= 0
                THEN 'NO_POSITIVE_PRODUCT_LIFT'
            ELSE 'ESTIMABLE_POTENTIAL_CANNIBALIZATION'
        END AS cannibalization_status
    FROM episode
    CROSS JOIN analytics.model_cannibalization_config AS cfg
)
SELECT
    classified.*,
    classified.category_incremental_revenue
        - classified.product_incremental_revenue AS other_products_net_residual,
    CASE
        WHEN classified.cannibalization_status
             = 'ESTIMABLE_POTENTIAL_CANNIBALIZATION'
        THEN greatest(
            classified.product_incremental_revenue
                - classified.category_incremental_revenue,
            0
        )
    END AS potential_cannibalized_revenue,
    CASE
        WHEN classified.cannibalization_status
             = 'ESTIMABLE_POTENTIAL_CANNIBALIZATION'
         AND classified.product_incremental_revenue > 0
        THEN greatest(
            classified.product_incremental_revenue
                - classified.category_incremental_revenue,
            0
        ) / classified.product_incremental_revenue
    END AS potential_cannibalization_rate,
    cfg.analysis_label,
    false AS causal_claim
FROM classified
CROSS JOIN analytics.model_cannibalization_config AS cfg;

CREATE UNIQUE INDEX model_cannibalization_episode_key
    ON analytics.model_cannibalization_episode_diagnostics (
        product_media_episode_id
    );
