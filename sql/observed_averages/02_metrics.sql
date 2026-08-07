CREATE MATERIALIZED VIEW analytics.exp_observed_average_metrics AS
SELECT
    prediction.grain,
    prediction.fold_id,
    prediction.candidate_name,
    max(prediction.method) AS method,
    max(prediction.window_weeks) AS window_weeks,
    max(prediction.history_policy) AS history_policy,
    count(*)::integer AS target_rows,
    count(prediction.predicted_sales)::integer AS predicted_rows,
    count(prediction.predicted_sales)::double precision
        / NULLIF(count(*), 0) AS coverage,
    avg(abs(prediction.predicted_sales - prediction.actual_sales))
        FILTER (WHERE prediction.predicted_sales IS NOT NULL) AS mae,
    sqrt(
        avg(power(prediction.predicted_sales - prediction.actual_sales, 2))
            FILTER (WHERE prediction.predicted_sales IS NOT NULL)
    ) AS rmse,
    sum(abs(prediction.predicted_sales - prediction.actual_sales))
        FILTER (WHERE prediction.predicted_sales IS NOT NULL)
        / NULLIF(
            sum(abs(prediction.actual_sales))
                FILTER (WHERE prediction.predicted_sales IS NOT NULL),
            0
        ) AS wape,
    sum(prediction.predicted_sales - prediction.actual_sales)
        FILTER (WHERE prediction.predicted_sales IS NOT NULL)
        / NULLIF(
            sum(prediction.actual_sales)
                FILTER (WHERE prediction.predicted_sales IS NOT NULL),
            0
        ) AS bias,
    sum(abs(prediction.predicted_sales - prediction.actual_sales))
        FILTER (WHERE prediction.predicted_sales IS NOT NULL)
        AS absolute_error_sum,
    sum(abs(prediction.actual_sales))
        FILTER (WHERE prediction.predicted_sales IS NOT NULL)
        AS absolute_actual_sum,
    sum(power(prediction.predicted_sales - prediction.actual_sales, 2))
        FILTER (WHERE prediction.predicted_sales IS NOT NULL)
        AS squared_error_sum
FROM analytics.exp_observed_average_predictions AS prediction
GROUP BY prediction.grain, prediction.fold_id, prediction.candidate_name;

CREATE UNIQUE INDEX exp_observed_average_metric_key
    ON analytics.exp_observed_average_metrics (grain, fold_id, candidate_name);

CREATE MATERIALIZED VIEW analytics.exp_observed_average_pooled_metrics AS
SELECT
    metric.grain,
    metric.candidate_name,
    max(metric.method) AS method,
    max(metric.window_weeks) AS window_weeks,
    max(metric.history_policy) AS history_policy,
    sum(metric.target_rows)::integer AS target_rows,
    sum(metric.predicted_rows)::integer AS predicted_rows,
    sum(metric.predicted_rows)::double precision
        / NULLIF(sum(metric.target_rows), 0) AS coverage,
    sum(metric.absolute_error_sum) / NULLIF(sum(metric.predicted_rows), 0) AS mae,
    sqrt(
        sum(metric.squared_error_sum) / NULLIF(sum(metric.predicted_rows), 0)
    ) AS rmse,
    sum(metric.absolute_error_sum) / NULLIF(sum(metric.absolute_actual_sum), 0)
        AS wape,
    sum(fold_prediction.predicted_minus_actual)
        / NULLIF(sum(fold_prediction.actual_sum), 0) AS bias,
    max(metric.wape) AS maximum_fold_wape,
    max(abs(metric.bias)) AS maximum_absolute_fold_bias,
    min(metric.coverage) AS minimum_fold_coverage,
    count(*)::integer AS fold_count
FROM analytics.exp_observed_average_metrics AS metric
JOIN (
    SELECT
        grain,
        fold_id,
        candidate_name,
        sum(predicted_sales - actual_sales) FILTER (
            WHERE predicted_sales IS NOT NULL
        ) AS predicted_minus_actual,
        sum(actual_sales) FILTER (
            WHERE predicted_sales IS NOT NULL
        ) AS actual_sum
    FROM analytics.exp_observed_average_predictions
    GROUP BY grain, fold_id, candidate_name
) AS fold_prediction
  USING (grain, fold_id, candidate_name)
GROUP BY metric.grain, metric.candidate_name;

CREATE UNIQUE INDEX exp_observed_average_pooled_metric_key
    ON analytics.exp_observed_average_pooled_metrics (grain, candidate_name);

-- Compare every positive-history candidate with the current baseline on the
-- exact same predictable rows. This prevents a coverage difference from being
-- mistaken for an accuracy improvement.
CREATE MATERIALIZED VIEW analytics.exp_observed_average_common_metrics AS
WITH common AS (
    SELECT
        candidate.grain,
        candidate.candidate_name,
        candidate.actual_sales,
        candidate.predicted_sales AS candidate_prediction,
        benchmark.predicted_sales AS benchmark_prediction
    FROM analytics.exp_observed_average_predictions AS candidate
    JOIN analytics.exp_observed_average_predictions AS benchmark
      USING (grain, fold_id, product_id, entity_suffix, week_no)
    WHERE candidate.history_policy = 'POSITIVE_OBSERVED_NORMAL_HISTORY_ONLY'
      AND benchmark.candidate_name = 'current_rolling_median_13'
      AND candidate.predicted_sales IS NOT NULL
      AND benchmark.predicted_sales IS NOT NULL
), comparison AS (
    SELECT
        common.grain,
        common.candidate_name,
        'candidate'::text AS compared_model,
        common.actual_sales,
        common.candidate_prediction AS predicted_sales
    FROM common
    UNION ALL
    SELECT
        common.grain,
        common.candidate_name,
        'current_rolling_median_13',
        common.actual_sales,
        common.benchmark_prediction
    FROM common
)
SELECT
    comparison.grain,
    comparison.candidate_name,
    comparison.compared_model,
    count(*)::integer AS common_rows,
    avg(abs(comparison.predicted_sales - comparison.actual_sales)) AS mae,
    sqrt(avg(power(comparison.predicted_sales - comparison.actual_sales, 2)))
        AS rmse,
    sum(abs(comparison.predicted_sales - comparison.actual_sales))
        / NULLIF(sum(abs(comparison.actual_sales)), 0) AS wape,
    sum(comparison.predicted_sales - comparison.actual_sales)
        / NULLIF(sum(comparison.actual_sales), 0) AS bias
FROM comparison
GROUP BY
    comparison.grain,
    comparison.candidate_name,
    comparison.compared_model;

CREATE UNIQUE INDEX exp_observed_average_common_metric_key
    ON analytics.exp_observed_average_common_metrics (
        grain, candidate_name, compared_model
    );

CREATE MATERIALIZED VIEW analytics.exp_observed_average_selection AS
WITH eligible AS (
    SELECT
        pooled.*,
        pooled.minimum_fold_coverage >= acceptance.minimum_coverage_each_fold
            AND pooled.maximum_fold_wape <= acceptance.maximum_wape_each_fold
            AND pooled.maximum_absolute_fold_bias
                <= acceptance.maximum_absolute_bias_each_fold
            AND pooled.fold_count = 2 AS passes_acceptance
    FROM analytics.exp_observed_average_pooled_metrics AS pooled
    CROSS JOIN analytics.exp_observed_average_config AS config
    CROSS JOIN LATERAL jsonb_to_record(config.acceptance) AS acceptance(
        minimum_coverage_each_fold double precision,
        maximum_wape_each_fold double precision,
        maximum_absolute_bias_each_fold double precision
    )
    WHERE pooled.history_policy = 'POSITIVE_OBSERVED_NORMAL_HISTORY_ONLY'
), ranked AS (
    SELECT
        eligible.*,
        row_number() OVER (
            PARTITION BY eligible.grain
            ORDER BY
                eligible.passes_acceptance DESC,
                eligible.wape,
                eligible.maximum_fold_wape,
                eligible.rmse,
                eligible.candidate_name
        ) AS candidate_rank
    FROM eligible
)
SELECT
    ranked.*,
    ranked.candidate_rank = 1 AND ranked.passes_acceptance AS is_selected
FROM ranked;

CREATE UNIQUE INDEX exp_observed_average_selection_key
    ON analytics.exp_observed_average_selection (grain, candidate_name);
