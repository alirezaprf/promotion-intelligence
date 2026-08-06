CREATE TABLE analytics.model_ml_feature_manifest (
    feature_name text PRIMARY KEY,
    source_feature_name text NOT NULL UNIQUE,
    feature_type text NOT NULL CHECK (feature_type IN ('categorical', 'numeric')),
    transformation text NOT NULL CHECK (
        transformation IN ('identity', 'log1p', 'signed_log1p')
    ),
    missing_strategy text NOT NULL,
    notes text NOT NULL
);

INSERT INTO analytics.model_ml_feature_manifest VALUES
    ('product_category', 'product_category', 'categorical', 'identity', 'UNKNOWN', 'Product identifier'),
    ('store_category', 'store_category', 'categorical', 'identity', 'UNKNOWN', 'Store identifier'),
    ('manufacturer_category', 'manufacturer_category', 'categorical', 'identity', 'UNKNOWN', 'Manufacturer'),
    ('department_category', 'department_category', 'categorical', 'identity', 'UNKNOWN', 'Department'),
    ('brand_category', 'brand_category', 'categorical', 'identity', 'UNKNOWN', 'Brand'),
    ('commodity_category', 'commodity_category', 'categorical', 'identity', 'UNKNOWN', 'Commodity'),
    ('sub_commodity_category', 'sub_commodity_category', 'categorical', 'identity', 'UNKNOWN', 'Sub-commodity'),
    ('category_key', 'category_key', 'categorical', 'identity', 'UNKNOWN', 'Full hierarchy path'),
    ('time_index', 'time_index', 'numeric', 'identity', 'none', 'Relative week; no invented calendar date'),
    ('weeks_since_entity_start_log1p', 'weeks_since_entity_start', 'numeric', 'log1p', 'none', 'Compressed entity age'),
    ('prior_observed_week_count_log1p', 'prior_observed_week_count', 'numeric', 'log1p', 'none', 'Compressed target history count'),
    ('prior_normal_week_count_log1p', 'prior_normal_week_count', 'numeric', 'log1p', 'none', 'Compressed normal history count'),
    ('normal_sales_mean_prev_4_signed_log1p', 'normal_sales_mean_prev_4', 'numeric', 'signed_log1p', 'keep_null', 'Normal local demand; preserves returns'),
    ('normal_sales_mean_prev_8_signed_log1p', 'normal_sales_mean_prev_8', 'numeric', 'signed_log1p', 'keep_null', 'Normal local demand; preserves returns'),
    ('normal_sales_mean_prev_13_signed_log1p', 'normal_sales_mean_prev_13', 'numeric', 'signed_log1p', 'keep_null', 'Normal local demand; preserves returns'),
    ('normal_sales_std_prev_13_log1p', 'normal_sales_std_prev_13', 'numeric', 'log1p', 'keep_null', 'Normal local volatility'),
    ('normal_sales_count_prev_4_log1p', 'normal_sales_count_prev_4', 'numeric', 'log1p', 'none', 'Local feature support'),
    ('normal_sales_count_prev_8_log1p', 'normal_sales_count_prev_8', 'numeric', 'log1p', 'none', 'Local feature support'),
    ('normal_sales_count_prev_13_log1p', 'normal_sales_count_prev_13', 'numeric', 'log1p', 'none', 'Local feature support'),
    ('normal_zero_rate_prev_13', 'normal_zero_rate_prev_13', 'numeric', 'identity', 'keep_null', 'Normal zero-demand frequency'),
    ('product_normal_mean_prev_4_signed_log1p', 'product_normal_mean_prev_4', 'numeric', 'signed_log1p', 'keep_null', 'Product fallback; preserves returns'),
    ('product_normal_mean_prev_8_signed_log1p', 'product_normal_mean_prev_8', 'numeric', 'signed_log1p', 'keep_null', 'Product fallback; preserves returns'),
    ('product_normal_mean_prev_13_signed_log1p', 'product_normal_mean_prev_13', 'numeric', 'signed_log1p', 'keep_null', 'Product fallback; preserves returns'),
    ('product_normal_store_observations_prev_13_log1p', 'product_normal_store_observations_prev_13', 'numeric', 'log1p', 'none', 'Product fallback support'),
    ('category_store_normal_mean_prev_4_signed_log1p', 'category_store_normal_mean_prev_4', 'numeric', 'signed_log1p', 'keep_null', 'Category-store fallback; preserves returns'),
    ('category_store_normal_mean_prev_13_signed_log1p', 'category_store_normal_mean_prev_13', 'numeric', 'signed_log1p', 'keep_null', 'Category-store fallback; preserves returns'),
    ('category_store_normal_observations_prev_13_log1p', 'category_store_normal_observations_prev_13', 'numeric', 'log1p', 'none', 'Category-store fallback support');

CREATE MATERIALIZED VIEW analytics.model_ml_dataset AS
WITH selected_predictions AS (
    SELECT prediction.*
    FROM analytics.model_baseline_predictions AS prediction
    JOIN analytics.model_baseline_selection AS selection
      USING (baseline_name, history_mode)
    WHERE selection.is_selected
)
SELECT
    assignment.fold_id,
    assignment.fold_sequence,
    assignment.split_role,
    folds.evaluation_role,
    feature.product_id,
    feature.store_id,
    feature.week_no,
    feature.target_sales,
    CASE
        WHEN feature.target_sales IS NULL THEN NULL
        ELSE sign(feature.target_sales) * ln(1 + abs(feature.target_sales)::double precision)
    END AS target_sales_signed_log1p,
    feature.target_units,
    feature.unit_target_eligible,
    feature.media_state,
    feature.period_label_2w,
    feature.media_episode_id,
    coalesce(episode.episode_fold_status, 'NOT_MEDIA_EPISODE')
        AS episode_fold_status,
    (
        assignment.split_role = 'TRAIN'
        AND feature.normal_demand_eligible_2w
        AND feature.target_sales IS NOT NULL
    ) AS training_eligible,
    (
        assignment.split_role = 'EVALUATION'
        AND feature.target_sales IS NOT NULL
    ) AS forecast_evaluation_eligible,
    (
        assignment.split_role = 'EVALUATION'
        AND feature.target_sales IS NOT NULL
        AND feature.media_state = 'MEDIA_PROMO'
        AND episode.episode_fold_status = 'EVALUATION_COMPLETE'
    ) AS promotion_effect_eligible,
    (
        assignment.fold_id = 'final_test'
        AND assignment.split_role = 'EVALUATION'
    ) AS is_final_test_evaluation,
    selected.predicted_sales AS selected_baseline_prediction,
    selected.has_sufficient_history AS selected_baseline_has_history,
    feature.product_category,
    feature.store_category,
    feature.manufacturer_category,
    feature.department_category,
    feature.brand_category,
    feature.commodity_category,
    feature.sub_commodity_category,
    feature.category_key,
    feature.time_index,
    ln(1 + feature.weeks_since_entity_start::double precision)
        AS weeks_since_entity_start_log1p,
    ln(1 + feature.prior_observed_week_count::double precision)
        AS prior_observed_week_count_log1p,
    ln(1 + feature.prior_normal_week_count::double precision)
        AS prior_normal_week_count_log1p,
    sign(feature.normal_sales_mean_prev_4)
        * ln(1 + abs(feature.normal_sales_mean_prev_4)::double precision)
        AS normal_sales_mean_prev_4_signed_log1p,
    sign(feature.normal_sales_mean_prev_8)
        * ln(1 + abs(feature.normal_sales_mean_prev_8)::double precision)
        AS normal_sales_mean_prev_8_signed_log1p,
    sign(feature.normal_sales_mean_prev_13)
        * ln(1 + abs(feature.normal_sales_mean_prev_13)::double precision)
        AS normal_sales_mean_prev_13_signed_log1p,
    ln(1 + feature.normal_sales_std_prev_13::double precision)
        AS normal_sales_std_prev_13_log1p,
    ln(1 + feature.normal_sales_count_prev_4::double precision)
        AS normal_sales_count_prev_4_log1p,
    ln(1 + feature.normal_sales_count_prev_8::double precision)
        AS normal_sales_count_prev_8_log1p,
    ln(1 + feature.normal_sales_count_prev_13::double precision)
        AS normal_sales_count_prev_13_log1p,
    feature.normal_zero_rate_prev_13,
    sign(feature.product_normal_mean_prev_4)
        * ln(1 + abs(feature.product_normal_mean_prev_4)::double precision)
        AS product_normal_mean_prev_4_signed_log1p,
    sign(feature.product_normal_mean_prev_8)
        * ln(1 + abs(feature.product_normal_mean_prev_8)::double precision)
        AS product_normal_mean_prev_8_signed_log1p,
    sign(feature.product_normal_mean_prev_13)
        * ln(1 + abs(feature.product_normal_mean_prev_13)::double precision)
        AS product_normal_mean_prev_13_signed_log1p,
    ln(1 + feature.product_normal_store_observations_prev_13::double precision)
        AS product_normal_store_observations_prev_13_log1p,
    sign(feature.category_store_normal_mean_prev_4)
        * ln(1 + abs(feature.category_store_normal_mean_prev_4)::double precision)
        AS category_store_normal_mean_prev_4_signed_log1p,
    sign(feature.category_store_normal_mean_prev_13)
        * ln(1 + abs(feature.category_store_normal_mean_prev_13)::double precision)
        AS category_store_normal_mean_prev_13_signed_log1p,
    ln(1 + feature.category_store_normal_observations_prev_13::double precision)
        AS category_store_normal_observations_prev_13_log1p
FROM analytics.model_features_weekly AS feature
JOIN analytics.model_week_fold_assignments AS assignment
  ON assignment.week_no = feature.week_no
 AND assignment.split_role IN ('TRAIN', 'EVALUATION')
JOIN analytics.model_backtest_folds AS folds USING (fold_id)
LEFT JOIN analytics.model_episode_fold_assignments AS episode
  ON episode.fold_id = assignment.fold_id
 AND episode.media_episode_id = feature.media_episode_id
LEFT JOIN selected_predictions AS selected
  ON selected.fold_id = assignment.fold_id
 AND selected.product_id = feature.product_id
 AND selected.store_id = feature.store_id
 AND selected.week_no = feature.week_no;

CREATE UNIQUE INDEX model_ml_dataset_key
    ON analytics.model_ml_dataset (fold_id, product_id, store_id, week_no);
CREATE INDEX model_ml_dataset_training
    ON analytics.model_ml_dataset (fold_id, training_eligible);
CREATE INDEX model_ml_dataset_evaluation
    ON analytics.model_ml_dataset (
        fold_id, forecast_evaluation_eligible, promotion_effect_eligible
    );

COMMENT ON MATERIALIZED VIEW analytics.model_ml_dataset IS
    'Fold-aware Step-7 dataset with deterministic transforms and eligibility flags. No model has been fitted or trained.';
