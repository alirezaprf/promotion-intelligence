CREATE TABLE analytics.model_recovery_store_feature_validation AS
SELECT
    count(*) AS feature_rows,
    count(*) FILTER (WHERE last_normal_week IS NOT NULL)
        AS rows_with_last_normal,
    count(*) FILTER (WHERE last_positive_normal_week IS NOT NULL)
        AS rows_with_last_positive,
    count(*) FILTER (WHERE prior_normal_zero_streak > 0)
        AS rows_with_prior_zero_streak
FROM analytics.model_recovery_store_features;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM analytics.model_recovery_store_features AS feature
        CROSS JOIN analytics.modeling_panel_config AS cfg
        WHERE feature.week_no > cfg.validation_2_end_week
    ) THEN
        RAISE EXCEPTION 'Store recovery features accessed audit-only weeks';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_recovery_store_features
        WHERE last_normal_week >= week_no
           OR weeks_since_last_normal <= 0
           OR weeks_since_last_positive_normal <= 0
           OR prior_normal_zero_streak < 0
    ) THEN
        RAISE EXCEPTION 'Store recovery feature used current/future state';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_recovery_store_features AS feature
        LEFT JOIN analytics.model_recovery_eligible_store_entities AS eligible
          USING (product_id, store_id)
        WHERE eligible.product_id IS NULL
    ) THEN
        RAISE EXCEPTION 'Store recovery feature contains an ineligible entity';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_recovery_store_features AS feature
        JOIN analytics.modeling_panel_labeled AS expected
          ON expected.product_id = feature.product_id
         AND expected.store_id = feature.store_id
         AND expected.week_no = feature.last_normal_week
        WHERE feature.last_normal_sales <> expected.sales
    ) THEN
        RAISE EXCEPTION 'Last-normal-sales feature does not match its source week';
    END IF;
END $$;

ANALYZE analytics.model_recovery_store_features;
