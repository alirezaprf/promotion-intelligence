CREATE MATERIALIZED VIEW analytics.model_recovery_baseline_predictions AS
WITH selected_store AS (
    SELECT
        'product_store_week_all'::text AS grain,
        prediction.fold_id,
        prediction.product_id,
        prediction.store_id::text AS entity_suffix,
        prediction.week_no,
        prediction.actual_sales,
        prediction.predicted_sales,
        prediction.has_sufficient_history,
        NULL::integer AS history_max_week
    FROM analytics.model_baseline_predictions AS prediction
    JOIN analytics.model_baseline_selection AS selection
      USING (baseline_name, history_mode)
    JOIN analytics.model_backtest_folds AS fold USING (fold_id)
    WHERE selection.is_selected
      AND fold.evaluation_role = 'VALIDATION'
      AND prediction.period_label_2w = 'NORMAL'
), active_store AS (
    SELECT
        'product_store_week_active_8'::text AS grain,
        prediction.fold_id,
        prediction.product_id,
        prediction.entity_suffix,
        prediction.week_no,
        prediction.actual_sales,
        prediction.predicted_sales,
        prediction.has_sufficient_history,
        prediction.history_max_week
    FROM selected_store AS prediction
    JOIN analytics.model_recovery_eligible_store_entities AS eligible
      ON eligible.product_id = prediction.product_id
     AND eligible.store_id::text = prediction.entity_suffix
), product_week AS (
    SELECT
        'product_week_known_media'::text AS grain,
        assignment.fold_id,
        current.product_id,
        'ALL_KNOWN_MEDIA_STORES'::text AS entity_suffix,
        current.week_no,
        current.target_sales AS actual_sales,
        CASE
            WHEN history.available_history >= 2
                THEN greatest(history.predicted_sales, 0)
            ELSE NULL
        END AS predicted_sales,
        history.available_history >= 2
            AND history.predicted_sales IS NOT NULL AS has_sufficient_history,
        history.history_max_week
    FROM analytics.model_recovery_product_week AS current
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
            ) AS predicted_sales,
            max(prior.week_no)::integer AS history_max_week
        FROM analytics.model_recovery_product_week AS prior
        WHERE prior.product_id = current.product_id
          AND prior.week_no BETWEEN current.week_no - 13 AND current.week_no - 1
          AND prior.is_fully_normal
          AND prior.target_sales IS NOT NULL
    ) AS history ON true
    WHERE current.is_fully_normal
)
SELECT * FROM selected_store
UNION ALL
SELECT * FROM active_store
UNION ALL
SELECT * FROM product_week;

CREATE INDEX model_recovery_baseline_prediction_lookup
    ON analytics.model_recovery_baseline_predictions (grain, fold_id, week_no);

CREATE MATERIALIZED VIEW analytics.model_recovery_baseline_metrics AS
WITH segmented AS (
    SELECT prediction.*, 'ALL'::text AS segment
    FROM analytics.model_recovery_baseline_predictions AS prediction
    UNION ALL
    SELECT
        prediction.*,
        CASE WHEN prediction.actual_sales = 0 THEN 'ZERO' ELSE 'POSITIVE' END
    FROM analytics.model_recovery_baseline_predictions AS prediction
)
SELECT
    grain,
    fold_id,
    segment,
    count(*) AS target_rows,
    count(*) FILTER (WHERE has_sufficient_history) AS predicted_rows,
    count(*) FILTER (WHERE has_sufficient_history)::numeric
        / nullif(count(*), 0) AS coverage,
    avg((actual_sales = 0)::integer)::double precision AS target_zero_rate,
    avg(abs(predicted_sales - actual_sales)) FILTER (
        WHERE has_sufficient_history
    ) AS mae,
    sum(abs(predicted_sales - actual_sales)) FILTER (
        WHERE has_sufficient_history
    ) / nullif(
        sum(abs(actual_sales)) FILTER (WHERE has_sufficient_history), 0
    ) AS wape,
    sum(predicted_sales - actual_sales) FILTER (
        WHERE has_sufficient_history
    ) / nullif(
        sum(actual_sales) FILTER (WHERE has_sufficient_history), 0
    ) AS bias
FROM segmented
GROUP BY grain, fold_id, segment;

CREATE UNIQUE INDEX model_recovery_baseline_metrics_key
    ON analytics.model_recovery_baseline_metrics (grain, fold_id, segment);
