CREATE MATERIALIZED VIEW analytics.model_product_week_counterfactuals AS
WITH media_scope AS (
    SELECT
        panel.product_id,
        panel.week_no,
        count(DISTINCT panel.store_id)::integer AS reporting_known_media_stores,
        count(DISTINCT panel.store_id) FILTER (
            WHERE panel.media_state = 'MEDIA_PROMO'
        )::integer AS promoted_store_count,
        count(DISTINCT panel.store_id) FILTER (
            WHERE panel.is_media_washout_2w
              AND panel.media_state <> 'MEDIA_PROMO'
        )::integer AS media_washout_store_count,
        bool_or(panel.media_state = 'MEDIA_PROMO') AS has_media_promotion,
        bool_or(
            panel.is_media_washout_2w
            AND panel.media_state <> 'MEDIA_PROMO'
        ) AS has_media_washout
    FROM analytics.modeling_panel_labeled AS panel
    WHERE panel.store_observed_this_week
      AND panel.media_state <> 'UNKNOWN'
      AND panel.sales IS NOT NULL
    GROUP BY panel.product_id, panel.week_no
)
SELECT
    cfg.grain,
    cfg.method,
    current.product_id,
    current.week_no,
    current.target_sales AS actual_sales,
    current.reporting_known_media_stores,
    media.promoted_store_count,
    media.media_washout_store_count,
    media.has_media_promotion,
    media.has_media_washout,
    history.predicted_sales AS counterfactual_sales,
    history.available_history,
    history.history_max_week,
    history.available_history >= cfg.minimum_history
        AND history.predicted_sales IS NOT NULL AS has_sufficient_history,
    CASE
        WHEN history.available_history >= cfg.minimum_history
         AND history.predicted_sales IS NOT NULL THEN 'ESTIMABLE'
        ELSE 'INSUFFICIENT_NORMAL_HISTORY'
    END AS estimate_status
FROM analytics.model_recovery_product_week AS current
CROSS JOIN analytics.model_promotion_effect_config AS cfg
JOIN media_scope AS media USING (product_id, week_no)
LEFT JOIN LATERAL (
    SELECT
        count(*)::integer AS available_history,
        percentile_cont(0.5) WITHIN GROUP (
            ORDER BY prior.target_sales
        )::double precision AS predicted_sales,
        max(prior.week_no)::integer AS history_max_week
    FROM analytics.model_recovery_product_week AS prior
    WHERE prior.product_id = current.product_id
      AND prior.week_no BETWEEN
          current.week_no - cfg.history_window_weeks AND current.week_no - 1
      AND prior.is_fully_normal
      AND prior.target_sales IS NOT NULL
) AS history ON true;

CREATE UNIQUE INDEX model_product_week_counterfactual_key
    ON analytics.model_product_week_counterfactuals (product_id, week_no);

CREATE MATERIALIZED VIEW analytics.model_product_week_residual_calibration AS
WITH residual AS (
    SELECT
        prediction.actual_sales - prediction.predicted_sales AS residual
    FROM analytics.model_recovery_baseline_predictions AS prediction
    CROSS JOIN analytics.model_promotion_effect_config AS cfg
    WHERE prediction.grain = cfg.grain
      AND prediction.fold_id = ANY(cfg.calibration_folds)
      AND prediction.has_sufficient_history
      AND prediction.predicted_sales IS NOT NULL
), quantiles AS (
    SELECT
        count(*)::integer AS calibration_rows,
        percentile_cont(cfg.residual_lower_quantile) WITHIN GROUP (
            ORDER BY residual.residual
        )::double precision AS residual_lower,
        percentile_cont(cfg.residual_upper_quantile) WITHIN GROUP (
            ORDER BY residual.residual
        )::double precision AS residual_upper
    FROM residual
    CROSS JOIN analytics.model_promotion_effect_config AS cfg
    GROUP BY cfg.residual_lower_quantile, cfg.residual_upper_quantile
)
SELECT
    quantiles.*,
    avg(
        (residual.residual BETWEEN quantiles.residual_lower
         AND quantiles.residual_upper)::integer
    )::double precision AS empirical_coverage
FROM quantiles
CROSS JOIN residual
GROUP BY
    quantiles.calibration_rows,
    quantiles.residual_lower,
    quantiles.residual_upper;
