CREATE TABLE analytics.model_baseline_catalog (
    baseline_name text NOT NULL,
    history_mode text NOT NULL CHECK (history_mode IN ('reference', 'observed', 'normal')),
    baseline_family text NOT NULL,
    minimum_history integer NOT NULL CHECK (minimum_history >= 0),
    description text NOT NULL,
    PRIMARY KEY (baseline_name, history_mode)
);

INSERT INTO analytics.model_baseline_catalog VALUES
    ('zero', 'reference', 'zero', 0, 'Always predicts zero'),
    ('historical_mean', 'observed', 'mean', 4, 'Mean of all prior observed entity weeks'),
    ('historical_mean', 'normal', 'mean', 4, 'Mean of all prior normal entity weeks'),
    ('last_week', 'observed', 'lag', 1, 'Exact prior calendar week'),
    ('last_week', 'normal', 'lag', 1, 'Exact prior week only when normal-demand eligible'),
    ('lag_4', 'observed', 'lag', 1, 'Exact four-week lag'),
    ('lag_4', 'normal', 'lag', 1, 'Exact four-week lag only when normal-demand eligible'),
    ('lag_13', 'observed', 'lag', 1, 'Exact thirteen-week lag'),
    ('lag_13', 'normal', 'lag', 1, 'Exact thirteen-week lag only when normal-demand eligible'),
    ('seasonal_median_lags', 'observed', 'median', 2, 'Median of available exact lags 1/2/4/8/13'),
    ('seasonal_median_lags', 'normal', 'median', 2, 'Median of normal exact lags 1/2/4/8/13'),
    ('rolling_mean_4', 'observed', 'rolling_mean', 2, 'Prior four calendar weeks'),
    ('rolling_mean_8', 'observed', 'rolling_mean', 2, 'Prior eight calendar weeks'),
    ('rolling_mean_13', 'observed', 'rolling_mean', 2, 'Prior thirteen calendar weeks'),
    ('rolling_mean_4', 'normal', 'rolling_mean', 2, 'Prior four normal calendar weeks'),
    ('rolling_mean_8', 'normal', 'rolling_mean', 2, 'Prior eight normal calendar weeks'),
    ('rolling_mean_13', 'normal', 'rolling_mean', 2, 'Prior thirteen normal calendar weeks'),
    ('rolling_median_4', 'observed', 'rolling_median', 2, 'Prior four calendar weeks'),
    ('rolling_median_8', 'observed', 'rolling_median', 2, 'Prior eight calendar weeks'),
    ('rolling_median_13', 'observed', 'rolling_median', 2, 'Prior thirteen calendar weeks'),
    ('rolling_median_4', 'normal', 'rolling_median', 2, 'Prior four normal calendar weeks'),
    ('rolling_median_8', 'normal', 'rolling_median', 2, 'Prior eight normal calendar weeks'),
    ('rolling_median_13', 'normal', 'rolling_median', 2, 'Prior thirteen normal calendar weeks'),
    ('ewm_4', 'observed', 'exponential_mean', 2, 'Past-only exponential mean with span 4'),
    ('ewm_8', 'observed', 'exponential_mean', 2, 'Past-only exponential mean with span 8'),
    ('ewm_13', 'observed', 'exponential_mean', 2, 'Past-only exponential mean with span 13'),
    ('ewm_4', 'normal', 'exponential_mean', 2, 'Past-only normal exponential mean with span 4'),
    ('ewm_8', 'normal', 'exponential_mean', 2, 'Past-only normal exponential mean with span 8'),
    ('ewm_13', 'normal', 'exponential_mean', 2, 'Past-only normal exponential mean with span 13'),
    ('simple_ensemble', 'observed', 'ensemble', 2, 'Median of last-week, lag-4, and rolling-median-13'),
    ('simple_ensemble', 'normal', 'ensemble', 2, 'Median of normal mean-4, median-13, and EWM-8');

-- One row per observed evaluation target. The lateral history query is bounded
-- to strictly earlier weeks and calculates both explicit history modes once.
CREATE MATERIALIZED VIEW analytics.model_baseline_context AS
SELECT
    feature.product_id,
    feature.store_id,
    feature.week_no,
    assignment.fold_id,
    folds.evaluation_role,
    feature.target_sales AS actual_sales,
    feature.media_state,
    feature.period_label_2w,
    feature.media_episode_id,
    coalesce(episode.episode_fold_status, 'NOT_MEDIA_EPISODE')
        AS episode_fold_status,
    feature.observed_sales_lag_1,
    feature.observed_sales_lag_2,
    feature.observed_sales_lag_4,
    feature.observed_sales_lag_8,
    feature.observed_sales_lag_13,
    history.*
FROM analytics.model_features_weekly AS feature
JOIN analytics.model_week_fold_assignments AS assignment
  ON assignment.week_no = feature.week_no
 AND assignment.split_role = 'EVALUATION'
JOIN analytics.model_backtest_folds AS folds USING (fold_id)
LEFT JOIN analytics.model_episode_fold_assignments AS episode
  ON episode.fold_id = assignment.fold_id
 AND episode.media_episode_id = feature.media_episode_id
LEFT JOIN LATERAL (
    SELECT
        count(h.sales)::integer AS observed_count_all,
        count(h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
        )::integer AS normal_count_all,
        avg(h.sales) AS observed_historical_mean,
        avg(h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
        ) AS normal_historical_mean,
        max(h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
              AND h.week_no = feature.week_no - 1
        ) AS normal_sales_lag_1,
        max(h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
              AND h.week_no = feature.week_no - 2
        ) AS normal_sales_lag_2,
        max(h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
              AND h.week_no = feature.week_no - 4
        ) AS normal_sales_lag_4,
        max(h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
              AND h.week_no = feature.week_no - 8
        ) AS normal_sales_lag_8,
        max(h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
              AND h.week_no = feature.week_no - 13
        ) AS normal_sales_lag_13,
        count(h.sales) FILTER (
            WHERE h.week_no >= feature.week_no - 4
        )::integer AS observed_count_4,
        count(h.sales) FILTER (
            WHERE h.week_no >= feature.week_no - 8
        )::integer AS observed_count_8,
        count(h.sales) FILTER (
            WHERE h.week_no >= feature.week_no - 13
        )::integer AS observed_count_13,
        count(h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
              AND h.week_no >= feature.week_no - 4
        )::integer AS normal_count_4,
        count(h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
              AND h.week_no >= feature.week_no - 8
        )::integer AS normal_count_8,
        count(h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
              AND h.week_no >= feature.week_no - 13
        )::integer AS normal_count_13,
        avg(h.sales) FILTER (
            WHERE h.week_no >= feature.week_no - 4
        ) AS observed_mean_4,
        avg(h.sales) FILTER (
            WHERE h.week_no >= feature.week_no - 8
        ) AS observed_mean_8,
        avg(h.sales) FILTER (
            WHERE h.week_no >= feature.week_no - 13
        ) AS observed_mean_13,
        avg(h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
              AND h.week_no >= feature.week_no - 4
        ) AS normal_mean_4,
        avg(h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
              AND h.week_no >= feature.week_no - 8
        ) AS normal_mean_8,
        avg(h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
              AND h.week_no >= feature.week_no - 13
        ) AS normal_mean_13,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY h.sales) FILTER (
            WHERE h.week_no >= feature.week_no - 4
        ) AS observed_median_4,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY h.sales) FILTER (
            WHERE h.week_no >= feature.week_no - 8
        ) AS observed_median_8,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY h.sales) FILTER (
            WHERE h.week_no >= feature.week_no - 13
        ) AS observed_median_13,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
              AND h.week_no >= feature.week_no - 4
        ) AS normal_median_4,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
              AND h.week_no >= feature.week_no - 8
        ) AS normal_median_8,
        percentile_cont(0.5) WITHIN GROUP (ORDER BY h.sales) FILTER (
            WHERE h.normal_demand_eligible_2w
              AND h.week_no >= feature.week_no - 13
        ) AS normal_median_13,
        sum(h.sales * power(0.6, feature.week_no - h.week_no - 1)) FILTER (
            WHERE h.sales IS NOT NULL
        ) / nullif(
            sum(power(0.6, feature.week_no - h.week_no - 1)) FILTER (
                WHERE h.sales IS NOT NULL
            ), 0
        )
            AS observed_ewm_4,
        sum(h.sales * power(7.0 / 9.0, feature.week_no - h.week_no - 1)) FILTER (
            WHERE h.sales IS NOT NULL
        ) / nullif(
            sum(power(7.0 / 9.0, feature.week_no - h.week_no - 1)) FILTER (
                WHERE h.sales IS NOT NULL
            ), 0
        )
            AS observed_ewm_8,
        sum(h.sales * power(6.0 / 7.0, feature.week_no - h.week_no - 1)) FILTER (
            WHERE h.sales IS NOT NULL
        ) / nullif(
            sum(power(6.0 / 7.0, feature.week_no - h.week_no - 1)) FILTER (
                WHERE h.sales IS NOT NULL
            ), 0
        )
            AS observed_ewm_13,
        sum(h.sales * power(0.6, feature.week_no - h.week_no - 1)) FILTER (
            WHERE h.normal_demand_eligible_2w
        ) / nullif(
            sum(power(0.6, feature.week_no - h.week_no - 1)) FILTER (
                WHERE h.normal_demand_eligible_2w
            ), 0
        ) AS normal_ewm_4,
        sum(h.sales * power(7.0 / 9.0, feature.week_no - h.week_no - 1)) FILTER (
            WHERE h.normal_demand_eligible_2w
        ) / nullif(
            sum(power(7.0 / 9.0, feature.week_no - h.week_no - 1)) FILTER (
                WHERE h.normal_demand_eligible_2w
            ), 0
        ) AS normal_ewm_8,
        sum(h.sales * power(6.0 / 7.0, feature.week_no - h.week_no - 1)) FILTER (
            WHERE h.normal_demand_eligible_2w
        ) / nullif(
            sum(power(6.0 / 7.0, feature.week_no - h.week_no - 1)) FILTER (
                WHERE h.normal_demand_eligible_2w
            ), 0
        ) AS normal_ewm_13
    FROM analytics.modeling_panel_labeled AS h
    WHERE h.product_id = feature.product_id
      AND h.store_id = feature.store_id
      AND h.week_no < feature.week_no
) AS history ON true
WHERE feature.target_sales IS NOT NULL;

CREATE UNIQUE INDEX model_baseline_context_key
    ON analytics.model_baseline_context (fold_id, product_id, store_id, week_no);

CREATE MATERIALIZED VIEW analytics.model_baseline_predictions AS
WITH enriched AS (
    SELECT
        context.*,
        (
            SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY value)
            FROM unnest(ARRAY[
                context.observed_sales_lag_1,
                context.observed_sales_lag_2,
                context.observed_sales_lag_4,
                context.observed_sales_lag_8,
                context.observed_sales_lag_13
            ]) AS candidate(value)
            WHERE value IS NOT NULL
        ) AS observed_seasonal_median,
        (
            SELECT count(*)
            FROM unnest(ARRAY[
                context.observed_sales_lag_1,
                context.observed_sales_lag_2,
                context.observed_sales_lag_4,
                context.observed_sales_lag_8,
                context.observed_sales_lag_13
            ]) AS candidate(value)
            WHERE value IS NOT NULL
        ) AS observed_seasonal_count,
        (
            SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY value)
            FROM unnest(ARRAY[
                context.normal_sales_lag_1,
                context.normal_sales_lag_2,
                context.normal_sales_lag_4,
                context.normal_sales_lag_8,
                context.normal_sales_lag_13
            ]) AS candidate(value)
            WHERE value IS NOT NULL
        ) AS normal_seasonal_median,
        (
            SELECT count(*)
            FROM unnest(ARRAY[
                context.normal_sales_lag_1,
                context.normal_sales_lag_2,
                context.normal_sales_lag_4,
                context.normal_sales_lag_8,
                context.normal_sales_lag_13
            ]) AS candidate(value)
            WHERE value IS NOT NULL
        ) AS normal_seasonal_count,
        (
            SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY value)
            FROM unnest(ARRAY[
                context.observed_sales_lag_1,
                context.observed_sales_lag_4,
                context.observed_median_13
            ]) AS candidate(value)
            WHERE value IS NOT NULL
        ) AS observed_ensemble,
        (
            SELECT count(*)
            FROM unnest(ARRAY[
                context.observed_sales_lag_1,
                context.observed_sales_lag_4,
                context.observed_median_13
            ]) AS candidate(value)
            WHERE value IS NOT NULL
        ) AS observed_ensemble_count,
        (
            SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY value)
            FROM unnest(ARRAY[
                context.normal_mean_4,
                context.normal_median_13,
                context.normal_ewm_8
            ]) AS candidate(value)
            WHERE value IS NOT NULL
        ) AS normal_ensemble,
        (
            SELECT count(*)
            FROM unnest(ARRAY[
                context.normal_mean_4,
                context.normal_median_13,
                context.normal_ewm_8
            ]) AS candidate(value)
            WHERE value IS NOT NULL
        ) AS normal_ensemble_count
    FROM analytics.model_baseline_context AS context
)
SELECT
    context.product_id,
    context.store_id,
    context.week_no,
    context.fold_id,
    context.evaluation_role,
    context.actual_sales,
    context.media_state,
    context.period_label_2w,
    context.media_episode_id,
    context.episode_fold_status,
    prediction.baseline_name,
    prediction.history_mode,
    prediction.minimum_history,
    prediction.available_history,
    prediction.available_history >= prediction.minimum_history
        AND prediction.predicted_sales IS NOT NULL AS has_sufficient_history,
    CASE
        WHEN prediction.available_history >= prediction.minimum_history
            THEN greatest(prediction.predicted_sales, 0)
        ELSE NULL
    END AS predicted_sales
FROM enriched AS context
CROSS JOIN LATERAL (
    VALUES
        ('zero', 'reference', 0, 0, 0::double precision),
        ('historical_mean', 'observed', 4, context.observed_count_all, context.observed_historical_mean),
        ('historical_mean', 'normal', 4, context.normal_count_all, context.normal_historical_mean),
        ('last_week', 'observed', 1, (context.observed_sales_lag_1 IS NOT NULL)::integer, context.observed_sales_lag_1),
        ('last_week', 'normal', 1, (context.normal_sales_lag_1 IS NOT NULL)::integer, context.normal_sales_lag_1),
        ('lag_4', 'observed', 1, (context.observed_sales_lag_4 IS NOT NULL)::integer, context.observed_sales_lag_4),
        ('lag_4', 'normal', 1, (context.normal_sales_lag_4 IS NOT NULL)::integer, context.normal_sales_lag_4),
        ('lag_13', 'observed', 1, (context.observed_sales_lag_13 IS NOT NULL)::integer, context.observed_sales_lag_13),
        ('lag_13', 'normal', 1, (context.normal_sales_lag_13 IS NOT NULL)::integer, context.normal_sales_lag_13),
        ('seasonal_median_lags', 'observed', 2, context.observed_seasonal_count::integer, context.observed_seasonal_median),
        ('seasonal_median_lags', 'normal', 2, context.normal_seasonal_count::integer, context.normal_seasonal_median),
        ('rolling_mean_4', 'observed', 2, context.observed_count_4, context.observed_mean_4),
        ('rolling_mean_8', 'observed', 2, context.observed_count_8, context.observed_mean_8),
        ('rolling_mean_13', 'observed', 2, context.observed_count_13, context.observed_mean_13),
        ('rolling_mean_4', 'normal', 2, context.normal_count_4, context.normal_mean_4),
        ('rolling_mean_8', 'normal', 2, context.normal_count_8, context.normal_mean_8),
        ('rolling_mean_13', 'normal', 2, context.normal_count_13, context.normal_mean_13),
        ('rolling_median_4', 'observed', 2, context.observed_count_4, context.observed_median_4),
        ('rolling_median_8', 'observed', 2, context.observed_count_8, context.observed_median_8),
        ('rolling_median_13', 'observed', 2, context.observed_count_13, context.observed_median_13),
        ('rolling_median_4', 'normal', 2, context.normal_count_4, context.normal_median_4),
        ('rolling_median_8', 'normal', 2, context.normal_count_8, context.normal_median_8),
        ('rolling_median_13', 'normal', 2, context.normal_count_13, context.normal_median_13),
        ('ewm_4', 'observed', 2, context.observed_count_all, context.observed_ewm_4),
        ('ewm_8', 'observed', 2, context.observed_count_all, context.observed_ewm_8),
        ('ewm_13', 'observed', 2, context.observed_count_all, context.observed_ewm_13),
        ('ewm_4', 'normal', 2, context.normal_count_all, context.normal_ewm_4),
        ('ewm_8', 'normal', 2, context.normal_count_all, context.normal_ewm_8),
        ('ewm_13', 'normal', 2, context.normal_count_all, context.normal_ewm_13),
        ('simple_ensemble', 'observed', 2, context.observed_ensemble_count::integer, context.observed_ensemble),
        ('simple_ensemble', 'normal', 2, context.normal_ensemble_count::integer, context.normal_ensemble)
) AS prediction(
    baseline_name,
    history_mode,
    minimum_history,
    available_history,
    predicted_sales
);

CREATE UNIQUE INDEX model_baseline_predictions_key
    ON analytics.model_baseline_predictions (
        fold_id, product_id, store_id, week_no, baseline_name, history_mode
    );
CREATE INDEX model_baseline_predictions_evaluation
    ON analytics.model_baseline_predictions (
        fold_id, baseline_name, history_mode, has_sufficient_history
    );

COMMENT ON MATERIALIZED VIEW analytics.model_baseline_predictions IS
    'Row-level Step-5 weekly revenue baseline predictions for chronological evaluation rows. No ML model is trained.';
