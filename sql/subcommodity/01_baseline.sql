CREATE MATERIALIZED VIEW analytics.model_subcommodity_week AS
SELECT
    concat_ws(
        ' > ',
        coalesce(panel.department, 'UNKNOWN'),
        coalesce(panel.commodity_desc, 'UNKNOWN'),
        coalesce(panel.sub_commodity_desc, 'UNKNOWN')
    ) AS sub_commodity_key,
    coalesce(panel.department, 'UNKNOWN') AS department,
    coalesce(panel.commodity_desc, 'UNKNOWN') AS commodity_desc,
    coalesce(panel.sub_commodity_desc, 'UNKNOWN') AS sub_commodity_desc,
    panel.week_no,
    count(DISTINCT panel.product_id)::integer AS observed_products,
    count(DISTINCT panel.store_id)::integer AS reporting_known_media_stores,
    sum(panel.sales)::double precision AS target_sales,
    bool_and(panel.normal_demand_eligible_2w) AS is_fully_normal,
    bool_or(panel.media_state = 'MEDIA_PROMO') AS has_media_promotion,
    count(DISTINCT panel.product_id) FILTER (
        WHERE panel.media_state = 'MEDIA_PROMO'
    )::integer AS promoted_products,
    count(*) FILTER (
        WHERE panel.period_label_2w = 'WASHOUT'
    )::integer AS washout_rows
FROM analytics.modeling_panel_labeled AS panel
WHERE panel.store_observed_this_week
  AND panel.media_state <> 'UNKNOWN'
  AND panel.sales IS NOT NULL
GROUP BY 1, 2, 3, 4, panel.week_no;

CREATE UNIQUE INDEX model_subcommodity_week_key
    ON analytics.model_subcommodity_week (sub_commodity_key, week_no);

CREATE MATERIALIZED VIEW analytics.model_subcommodity_predictions AS
SELECT
    cfg.grain,
    assignment.fold_id,
    current.sub_commodity_key,
    current.department,
    current.commodity_desc,
    current.sub_commodity_desc,
    current.week_no,
    candidate.window_weeks,
    current.target_sales AS actual_sales,
    history.predicted_sales,
    history.available_history,
    history.history_max_week,
    history.available_history >= cfg.minimum_history
        AND history.predicted_sales IS NOT NULL AS has_sufficient_history
FROM analytics.model_subcommodity_week AS current
CROSS JOIN analytics.model_subcommodity_config AS cfg
CROSS JOIN LATERAL unnest(cfg.candidate_windows) AS candidate(window_weeks)
JOIN analytics.model_week_fold_assignments AS assignment
  ON assignment.week_no = current.week_no
 AND assignment.split_role = 'EVALUATION'
JOIN analytics.model_backtest_folds AS fold
  ON fold.fold_id = assignment.fold_id
 AND fold.evaluation_role = 'VALIDATION'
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
          current.week_no - candidate.window_weeks AND current.week_no - 1
      AND prior.is_fully_normal
      AND prior.target_sales IS NOT NULL
) AS history ON true
WHERE current.is_fully_normal;

CREATE UNIQUE INDEX model_subcommodity_prediction_key
    ON analytics.model_subcommodity_predictions (
        fold_id, sub_commodity_key, week_no, window_weeks
    );

CREATE MATERIALIZED VIEW analytics.model_subcommodity_metrics AS
SELECT
    prediction.grain,
    prediction.fold_id,
    prediction.window_weeks,
    count(*)::integer AS target_rows,
    count(*) FILTER (
        WHERE prediction.has_sufficient_history
    )::integer AS predicted_rows,
    count(*) FILTER (
        WHERE prediction.has_sufficient_history
    )::double precision / nullif(count(*), 0) AS coverage,
    avg(abs(prediction.predicted_sales - prediction.actual_sales)) FILTER (
        WHERE prediction.has_sufficient_history
    ) AS mae,
    sum(abs(prediction.predicted_sales - prediction.actual_sales)) FILTER (
        WHERE prediction.has_sufficient_history
    ) / nullif(
        sum(abs(prediction.actual_sales)) FILTER (
            WHERE prediction.has_sufficient_history
        ),
        0
    ) AS wape,
    sum(prediction.predicted_sales - prediction.actual_sales) FILTER (
        WHERE prediction.has_sufficient_history
    ) / nullif(
        sum(prediction.actual_sales) FILTER (
            WHERE prediction.has_sufficient_history
        ),
        0
    ) AS bias,
    sum(abs(prediction.predicted_sales - prediction.actual_sales)) FILTER (
        WHERE prediction.has_sufficient_history
    ) AS absolute_error_sum,
    sum(abs(prediction.actual_sales)) FILTER (
        WHERE prediction.has_sufficient_history
    ) AS absolute_actual_sum
FROM analytics.model_subcommodity_predictions AS prediction
GROUP BY prediction.grain, prediction.fold_id, prediction.window_weeks;

CREATE UNIQUE INDEX model_subcommodity_metrics_key
    ON analytics.model_subcommodity_metrics (fold_id, window_weeks);

CREATE MATERIALIZED VIEW analytics.model_subcommodity_selection AS
WITH candidate AS (
    SELECT
        metric.grain,
        metric.window_weeks,
        count(*) AS fold_count,
        bool_and(
            metric.coverage >= cfg.minimum_coverage
            AND metric.wape <= cfg.maximum_wape
            AND abs(metric.bias) <= cfg.maximum_absolute_bias
        ) AS passes_all_folds,
        sum(metric.absolute_error_sum) / nullif(
            sum(metric.absolute_actual_sum), 0
        ) AS pooled_wape
    FROM analytics.model_subcommodity_metrics AS metric
    CROSS JOIN analytics.model_subcommodity_config AS cfg
    GROUP BY metric.grain, metric.window_weeks
), ranked AS (
    SELECT
        candidate.*,
        row_number() OVER (
            ORDER BY candidate.passes_all_folds DESC,
                     candidate.pooled_wape,
                     candidate.window_weeks
        ) AS candidate_rank
    FROM candidate
    CROSS JOIN analytics.model_subcommodity_config AS cfg
    WHERE candidate.fold_count = cardinality(cfg.validation_folds)
)
SELECT
    grain,
    window_weeks,
    fold_count,
    passes_all_folds,
    pooled_wape,
    candidate_rank,
    passes_all_folds AND candidate_rank = 1 AS is_selected
FROM ranked;
