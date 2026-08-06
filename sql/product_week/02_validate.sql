CREATE TABLE analytics.model_recovery_product_week_feature_validation AS
SELECT
    count(*) AS feature_rows,
    count(*) FILTER (WHERE is_fully_normal) AS fully_normal_rows,
    count(*) FILTER (WHERE last_normal_week IS NOT NULL) AS rows_with_history,
    min(target_sales) AS minimum_target_sales,
    max(target_sales) AS maximum_target_sales
FROM analytics.model_recovery_product_week_features;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM analytics.model_recovery_product_week_features AS feature
        CROSS JOIN analytics.modeling_panel_config AS cfg
        WHERE feature.week_no > cfg.validation_2_end_week
    ) THEN
        RAISE EXCEPTION 'Product-week features accessed audit-only weeks';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_recovery_product_week_features
        WHERE last_normal_week >= week_no
           OR weeks_since_last_normal <= 0
           OR prior_normal_week_count < 0
           OR normal_sales_count_prev_13 < 0
    ) THEN
        RAISE EXCEPTION 'Product-week feature used current/future state';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_recovery_product_week_features AS feature
        JOIN analytics.model_recovery_product_week AS expected
          ON expected.product_id = feature.product_id
         AND expected.week_no = feature.last_normal_week
        WHERE feature.last_normal_sales <> expected.target_sales
    ) THEN
        RAISE EXCEPTION 'Last-normal product sales does not match its source week';
    END IF;
END $$;

ANALYZE analytics.model_recovery_product_week_features;
