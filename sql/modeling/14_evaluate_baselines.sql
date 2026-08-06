-- MASE scaling uses exact adjacent normal-demand training weeks only. Scales are
-- fold-specific and therefore never use validation or final-test outcomes.
CREATE MATERIALIZED VIEW analytics.model_mase_scales AS
WITH train_normal AS (
    SELECT
        assignment.fold_id,
        panel.product_id,
        panel.store_id,
        panel.week_no,
        panel.sales
    FROM analytics.modeling_panel_labeled AS panel
    JOIN analytics.model_week_fold_assignments AS assignment
      ON assignment.week_no = panel.week_no
     AND assignment.split_role = 'TRAIN'
    WHERE panel.normal_demand_eligible_2w
      AND panel.sales IS NOT NULL
), differences AS (
    SELECT
        current.fold_id,
        current.product_id,
        current.store_id,
        abs(current.sales - previous.sales) AS absolute_difference
    FROM train_normal AS current
    JOIN train_normal AS previous
      ON previous.fold_id = current.fold_id
     AND previous.product_id = current.product_id
     AND previous.store_id = current.store_id
     AND previous.week_no = current.week_no - 1
)
SELECT
    fold_id,
    product_id,
    store_id,
    avg(absolute_difference) AS mase_scale,
    count(*)::integer AS mase_scale_pairs
FROM differences
GROUP BY fold_id, product_id, store_id;

CREATE UNIQUE INDEX model_mase_scales_key
    ON analytics.model_mase_scales (fold_id, product_id, store_id);

CREATE MATERIALIZED VIEW analytics.model_baseline_product_metrics AS
SELECT
    prediction.fold_id,
    prediction.baseline_name,
    prediction.history_mode,
    prediction.product_id,
    count(*) AS target_rows,
    count(*) FILTER (WHERE prediction.has_sufficient_history) AS predicted_rows,
    count(*) FILTER (WHERE prediction.has_sufficient_history)::numeric
        / nullif(count(*), 0) AS coverage,
    avg(abs(prediction.predicted_sales - prediction.actual_sales)) FILTER (
        WHERE prediction.has_sufficient_history
    ) AS mae,
    sum(abs(prediction.predicted_sales - prediction.actual_sales)) FILTER (
        WHERE prediction.has_sufficient_history
    ) / nullif(
        sum(abs(prediction.actual_sales)) FILTER (
            WHERE prediction.has_sufficient_history
        ), 0
    ) AS wape,
    sum(prediction.predicted_sales - prediction.actual_sales) FILTER (
        WHERE prediction.has_sufficient_history
    ) / nullif(
        sum(prediction.actual_sales) FILTER (
            WHERE prediction.has_sufficient_history
        ), 0
    ) AS bias,
    sqrt(avg(power(prediction.predicted_sales - prediction.actual_sales, 2)) FILTER (
        WHERE prediction.has_sufficient_history
    )) AS rmse,
    avg(
        abs(prediction.predicted_sales - prediction.actual_sales)
        / scale.mase_scale
    ) FILTER (
        WHERE prediction.has_sufficient_history
          AND scale.mase_scale > 0
    ) AS mase
FROM analytics.model_baseline_predictions AS prediction
LEFT JOIN analytics.model_mase_scales AS scale
  USING (fold_id, product_id, store_id)
GROUP BY
    prediction.fold_id,
    prediction.baseline_name,
    prediction.history_mode,
    prediction.product_id;

CREATE UNIQUE INDEX model_baseline_product_metrics_key
    ON analytics.model_baseline_product_metrics (
        fold_id, baseline_name, history_mode, product_id
    );

CREATE MATERIALIZED VIEW analytics.model_baseline_category_metrics AS
SELECT
    prediction.fold_id,
    prediction.baseline_name,
    prediction.history_mode,
    feature.category_key,
    count(*) AS target_rows,
    count(*) FILTER (WHERE prediction.has_sufficient_history) AS predicted_rows,
    count(*) FILTER (WHERE prediction.has_sufficient_history)::numeric
        / nullif(count(*), 0) AS coverage,
    avg(abs(prediction.predicted_sales - prediction.actual_sales)) FILTER (
        WHERE prediction.has_sufficient_history
    ) AS mae,
    sum(abs(prediction.predicted_sales - prediction.actual_sales)) FILTER (
        WHERE prediction.has_sufficient_history
    ) / nullif(
        sum(abs(prediction.actual_sales)) FILTER (
            WHERE prediction.has_sufficient_history
        ), 0
    ) AS wape,
    sum(prediction.predicted_sales - prediction.actual_sales) FILTER (
        WHERE prediction.has_sufficient_history
    ) / nullif(
        sum(prediction.actual_sales) FILTER (
            WHERE prediction.has_sufficient_history
        ), 0
    ) AS bias,
    sqrt(avg(power(prediction.predicted_sales - prediction.actual_sales, 2)) FILTER (
        WHERE prediction.has_sufficient_history
    )) AS rmse
FROM analytics.model_baseline_predictions AS prediction
JOIN analytics.model_features_weekly AS feature
  USING (product_id, store_id, week_no)
GROUP BY
    prediction.fold_id,
    prediction.baseline_name,
    prediction.history_mode,
    feature.category_key;

CREATE UNIQUE INDEX model_baseline_category_metrics_key
    ON analytics.model_baseline_category_metrics (
        fold_id, baseline_name, history_mode, category_key
    );

CREATE MATERIALIZED VIEW analytics.model_baseline_metrics AS
WITH grouped AS (
    SELECT
        prediction.fold_id,
        prediction.baseline_name,
        prediction.history_mode,
        CASE
            WHEN grouping(prediction.period_label_2w) = 1 THEN 'ALL'
            ELSE 'PERIOD'
        END AS segment_type,
        CASE
            WHEN grouping(prediction.period_label_2w) = 1 THEN 'ALL'
            ELSE prediction.period_label_2w
        END AS segment_value,
        count(*) AS target_rows,
        count(*) FILTER (WHERE prediction.has_sufficient_history) AS predicted_rows,
        count(*) FILTER (WHERE prediction.has_sufficient_history)::numeric
            / nullif(count(*), 0) AS coverage,
        avg(abs(prediction.predicted_sales - prediction.actual_sales)) FILTER (
            WHERE prediction.has_sufficient_history
        ) AS mae,
        sum(abs(prediction.predicted_sales - prediction.actual_sales)) FILTER (
            WHERE prediction.has_sufficient_history
        ) AS absolute_error_sum,
        sum(abs(prediction.actual_sales)) FILTER (
            WHERE prediction.has_sufficient_history
        ) AS absolute_actual_sum,
        sum(prediction.predicted_sales - prediction.actual_sales) FILTER (
            WHERE prediction.has_sufficient_history
        ) AS signed_error_sum,
        sum(prediction.actual_sales) FILTER (
            WHERE prediction.has_sufficient_history
        ) AS actual_sum,
        sum(power(prediction.predicted_sales - prediction.actual_sales, 2)) FILTER (
            WHERE prediction.has_sufficient_history
        ) AS squared_error_sum,
        sum(abs(prediction.predicted_sales - prediction.actual_sales)) FILTER (
            WHERE prediction.has_sufficient_history
        ) / nullif(
            sum(abs(prediction.actual_sales)) FILTER (
                WHERE prediction.has_sufficient_history
            ), 0
        ) AS wape,
        sum(prediction.predicted_sales - prediction.actual_sales) FILTER (
            WHERE prediction.has_sufficient_history
        ) / nullif(
            sum(prediction.actual_sales) FILTER (
                WHERE prediction.has_sufficient_history
            ), 0
        ) AS bias,
        sqrt(avg(power(prediction.predicted_sales - prediction.actual_sales, 2)) FILTER (
            WHERE prediction.has_sufficient_history
        )) AS rmse,
        avg(
            abs(prediction.predicted_sales - prediction.actual_sales)
            / scale.mase_scale
        ) FILTER (
            WHERE prediction.has_sufficient_history
              AND scale.mase_scale > 0
        ) AS mase
    FROM analytics.model_baseline_predictions AS prediction
    LEFT JOIN analytics.model_mase_scales AS scale
      USING (fold_id, product_id, store_id)
    GROUP BY GROUPING SETS (
        (
            prediction.fold_id,
            prediction.baseline_name,
            prediction.history_mode
        ),
        (
            prediction.fold_id,
            prediction.baseline_name,
            prediction.history_mode,
            prediction.period_label_2w
        )
    )
), macro AS (
    SELECT
        fold_id,
        baseline_name,
        history_mode,
        avg(wape) FILTER (WHERE wape IS NOT NULL) AS macro_product_wape
    FROM analytics.model_baseline_product_metrics
    GROUP BY fold_id, baseline_name, history_mode
)
SELECT
    grouped.*,
    CASE
        WHEN grouped.segment_type = 'ALL' THEN macro.macro_product_wape
        ELSE NULL
    END AS macro_product_wape
FROM grouped
JOIN macro USING (fold_id, baseline_name, history_mode);

CREATE UNIQUE INDEX model_baseline_metrics_key
    ON analytics.model_baseline_metrics (
        fold_id, baseline_name, history_mode, segment_type, segment_value
    );

-- Selection uses normal-period accuracy in validation folds only. Promotion
-- outcomes and final-test rows cannot influence the chosen counterfactual.
CREATE MATERIALIZED VIEW analytics.model_baseline_selection AS
WITH validation_summary AS (
    SELECT
        metric.baseline_name,
        metric.history_mode,
        array_agg(metric.fold_id ORDER BY metric.fold_id) AS selection_folds,
        sum(metric.predicted_rows)::numeric / nullif(sum(metric.target_rows), 0)
            AS validation_coverage,
        sum(metric.absolute_error_sum) / nullif(sum(metric.absolute_actual_sum), 0)
            AS validation_wape,
        sum(metric.signed_error_sum) / nullif(sum(metric.actual_sum), 0)
            AS validation_bias,
        sqrt(sum(metric.squared_error_sum) / nullif(sum(metric.predicted_rows), 0))
            AS validation_rmse
    FROM analytics.model_baseline_metrics AS metric
    JOIN analytics.model_backtest_folds AS fold USING (fold_id)
    WHERE fold.evaluation_role = 'VALIDATION'
      AND metric.segment_type = 'PERIOD'
      AND metric.segment_value = 'NORMAL'
      AND metric.history_mode = 'normal'
    GROUP BY metric.baseline_name, metric.history_mode
), eligible AS (
    SELECT
        validation_summary.*,
        row_number() OVER (
            ORDER BY
                validation_wape,
                abs(validation_bias),
                validation_coverage DESC,
                baseline_name
        ) AS selection_rank
    FROM validation_summary
    WHERE validation_coverage >= 0.50
      AND validation_wape IS NOT NULL
)
SELECT
    eligible.*,
    selection_rank = 1 AS is_selected,
    'normal validation rows; minimum 50% coverage; WAPE then absolute bias'
        AS selection_rule
FROM eligible;

CREATE UNIQUE INDEX model_baseline_selection_key
    ON analytics.model_baseline_selection (baseline_name, history_mode);
CREATE UNIQUE INDEX model_baseline_selection_winner
    ON analytics.model_baseline_selection (is_selected)
    WHERE is_selected;

COMMENT ON MATERIALIZED VIEW analytics.model_baseline_selection IS
    'Step-6 baseline leaderboard selected exclusively on NORMAL rows in validation_1/validation_2. final_test is untouched.';
