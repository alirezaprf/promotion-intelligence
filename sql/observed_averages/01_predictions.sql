CREATE TABLE analytics.exp_observed_average_config AS
SELECT * FROM pg_temp.observed_average_config;

CREATE TABLE analytics.exp_observed_average_candidates AS
SELECT * FROM pg_temp.observed_average_candidates;

ALTER TABLE analytics.exp_observed_average_candidates
    ADD PRIMARY KEY (grain, method, window_weeks);

-- Positive evaluation targets only. This deliberately estimates sales amount
-- conditional on a positive observed sale; it does not predict sale occurrence.
CREATE MATERIALIZED VIEW analytics.exp_observed_average_targets AS
SELECT
    baseline.grain,
    baseline.fold_id,
    baseline.product_id,
    baseline.entity_suffix,
    CASE
        WHEN baseline.grain = 'product_store_week_all'
            THEN baseline.entity_suffix::bigint
    END AS store_id,
    baseline.week_no,
    baseline.actual_sales
FROM analytics.model_recovery_baseline_predictions AS baseline
JOIN analytics.exp_observed_average_config AS config
  ON baseline.fold_id = ANY(config.validation_folds)
WHERE baseline.grain IN (
        'product_week_known_media',
        'product_store_week_all'
    )
  AND baseline.actual_sales > 0;

CREATE UNIQUE INDEX exp_observed_average_target_key
    ON analytics.exp_observed_average_targets (
        grain, fold_id, product_id, entity_suffix, week_no
    );

-- Rank prior positive, fully normal observations by recency. Missing/zero weeks
-- do not consume a position in the 4/8/13-observation windows.
CREATE MATERIALIZED VIEW analytics.exp_observed_average_history AS
WITH store_history AS (
    SELECT
        target.grain,
        target.fold_id,
        target.product_id,
        target.entity_suffix,
        target.week_no,
        prior.week_no AS history_week,
        prior.sales::double precision AS history_sales
    FROM analytics.exp_observed_average_targets AS target
    JOIN analytics.modeling_panel_labeled AS prior
      ON target.grain = 'product_store_week_all'
     AND prior.product_id = target.product_id
     AND prior.store_id = target.store_id
     AND prior.week_no < target.week_no
    CROSS JOIN analytics.modeling_panel_config AS panel_config
    WHERE prior.week_no >= panel_config.min_week
      AND prior.normal_demand_eligible_2w
      AND prior.store_observed_this_week
      AND prior.media_state <> 'UNKNOWN'
      AND prior.sales > 0
), product_history AS (
    SELECT
        target.grain,
        target.fold_id,
        target.product_id,
        target.entity_suffix,
        target.week_no,
        prior.week_no AS history_week,
        prior.target_sales AS history_sales
    FROM analytics.exp_observed_average_targets AS target
    JOIN analytics.model_recovery_product_week AS prior
      ON target.grain = 'product_week_known_media'
     AND prior.product_id = target.product_id
     AND prior.week_no < target.week_no
    CROSS JOIN analytics.modeling_panel_config AS panel_config
    WHERE prior.week_no >= panel_config.min_week
      AND prior.is_fully_normal
      AND prior.target_sales > 0
), combined AS (
    SELECT * FROM store_history
    UNION ALL
    SELECT * FROM product_history
)
SELECT
    combined.*,
    row_number() OVER (
        PARTITION BY
            combined.grain,
            combined.fold_id,
            combined.product_id,
            combined.entity_suffix,
            combined.week_no
        ORDER BY combined.history_week DESC
    )::integer AS recency_rank
FROM combined;

CREATE INDEX exp_observed_average_history_lookup
    ON analytics.exp_observed_average_history (
        grain, fold_id, product_id, entity_suffix, week_no, recency_rank
    );

CREATE MATERIALIZED VIEW analytics.exp_observed_average_predictions AS
WITH eligible_history AS (
    SELECT
        target.grain,
        target.fold_id,
        target.product_id,
        target.entity_suffix,
        target.week_no,
        target.actual_sales,
        candidate.method,
        candidate.window_weeks,
        candidate.minimum_history,
        history.history_week,
        history.history_sales,
        history.recency_rank,
        count(history.history_sales) OVER (
            PARTITION BY
                target.grain,
                target.fold_id,
                target.product_id,
                target.entity_suffix,
                target.week_no,
                candidate.method,
                candidate.window_weeks
        )::integer AS available_history
    FROM analytics.exp_observed_average_targets AS target
    JOIN analytics.exp_observed_average_candidates AS candidate
      ON candidate.grain = target.grain
    LEFT JOIN analytics.exp_observed_average_history AS history
      ON history.grain = target.grain
     AND history.fold_id = target.fold_id
     AND history.product_id = target.product_id
     AND history.entity_suffix = target.entity_suffix
     AND history.week_no = target.week_no
     AND history.recency_rank <= candidate.window_weeks
), candidate_predictions AS (
    SELECT
        eligible.grain,
        eligible.fold_id,
        eligible.product_id,
        eligible.entity_suffix,
        eligible.week_no,
        max(eligible.actual_sales) AS actual_sales,
        concat(eligible.method, '_', eligible.window_weeks)
            AS candidate_name,
        max(eligible.method) AS method,
        max(eligible.window_weeks) AS window_weeks,
        max(eligible.available_history) AS available_history,
        max(eligible.history_week) AS history_max_week,
        CASE
            WHEN max(eligible.available_history)
                 >= max(eligible.minimum_history)
            THEN CASE max(eligible.method)
                WHEN 'sma' THEN avg(eligible.history_sales)
                WHEN 'wma' THEN
                    sum(
                        eligible.history_sales
                        * (eligible.available_history - eligible.recency_rank + 1)
                    ) / NULLIF(
                        sum(
                            eligible.available_history
                            - eligible.recency_rank + 1
                        ),
                        0
                    )
                WHEN 'ema' THEN
                    sum(
                        eligible.history_sales
                        * power(
                            1 - 2.0 / (eligible.window_weeks + 1),
                            eligible.recency_rank - 1
                        )
                    ) / NULLIF(
                        sum(
                            power(
                                1 - 2.0 / (eligible.window_weeks + 1),
                                eligible.recency_rank - 1
                            )
                        ),
                        0
                    )
            END
        END::double precision AS predicted_sales,
        'POSITIVE_OBSERVED_NORMAL_HISTORY_ONLY'::text AS history_policy
    FROM eligible_history AS eligible
    GROUP BY
        eligible.grain,
        eligible.fold_id,
        eligible.product_id,
        eligible.entity_suffix,
        eligible.week_no,
        eligible.method,
        eligible.window_weeks
), current_benchmark AS (
    SELECT
        target.grain,
        target.fold_id,
        target.product_id,
        target.entity_suffix,
        target.week_no,
        target.actual_sales,
        'current_rolling_median_13'::text AS candidate_name,
        'rolling_median'::text AS method,
        13 AS window_weeks,
        NULL::integer AS available_history,
        baseline.history_max_week,
        CASE
            WHEN baseline.has_sufficient_history
                THEN baseline.predicted_sales
        END AS predicted_sales,
        'CURRENT_NORMAL_HISTORY_INCLUDING_ZERO_CALENDAR_WEEKS'::text
            AS history_policy
    FROM analytics.exp_observed_average_targets AS target
    JOIN analytics.model_recovery_baseline_predictions AS baseline
      USING (grain, fold_id, product_id, entity_suffix, week_no)
)
SELECT * FROM candidate_predictions
UNION ALL
SELECT * FROM current_benchmark;

CREATE UNIQUE INDEX exp_observed_average_prediction_key
    ON analytics.exp_observed_average_predictions (
        grain, fold_id, product_id, entity_suffix, week_no, candidate_name
    );
