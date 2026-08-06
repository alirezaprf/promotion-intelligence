ALTER TABLE analytics.modeling_panel_validation
    ADD COLUMN feature_rows bigint,
    ADD COLUMN catalog_features integer,
    ADD COLUMN default_counterfactual_features integer,
    ADD COLUMN rows_with_entity_normal_history bigint,
    ADD COLUMN rows_with_product_fallback bigint,
    ADD COLUMN rows_with_category_store_fallback bigint,
    ADD COLUMN unit_target_eligible_rows bigint;

UPDATE analytics.modeling_panel_validation
SET
    feature_rows = (
        SELECT count(*) FROM analytics.model_features_weekly
    ),
    catalog_features = (
        SELECT count(*) FROM analytics.model_feature_catalog
    ),
    default_counterfactual_features = (
        SELECT count(*) FROM analytics.model_feature_catalog
        WHERE counterfactual_default
    ),
    rows_with_entity_normal_history = (
        SELECT count(*) FROM analytics.model_features_weekly
        WHERE normal_sales_count_prev_13 > 0
    ),
    rows_with_product_fallback = (
        SELECT count(*) FROM analytics.model_features_weekly
        WHERE product_normal_store_observations_prev_13 > 0
    ),
    rows_with_category_store_fallback = (
        SELECT count(*) FROM analytics.model_features_weekly
        WHERE category_store_normal_observations_prev_13 > 0
    ),
    unit_target_eligible_rows = (
        SELECT count(*) FROM analytics.model_features_weekly
        WHERE unit_target_eligible
    );

DO $$
DECLARE
    audit analytics.modeling_panel_validation%ROWTYPE;
BEGIN
    SELECT * INTO STRICT audit FROM analytics.modeling_panel_validation;

    IF audit.feature_rows <> audit.labeled_panel_rows THEN
        RAISE EXCEPTION 'Feature layer changed panel grain: % versus %',
            audit.feature_rows, audit.labeled_panel_rows;
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_features_weekly AS feature
        LEFT JOIN analytics.modeling_panel_labeled AS previous
          ON previous.product_id = feature.product_id
         AND previous.store_id = feature.store_id
         AND previous.week_no = feature.week_no - 1
        WHERE feature.observed_sales_lag_1 IS DISTINCT FROM previous.sales
    ) THEN
        RAISE EXCEPTION 'Exact lag-1 invariant failed';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_feature_catalog
        WHERE counterfactual_default
          AND feature_name IN (
              'target_sales',
              'target_units',
              'media_state',
              'period_label_2w',
              'media_episode_id',
              'observed_sales_lag_1',
              'observed_sales_lag_2',
              'observed_sales_lag_4',
              'observed_sales_lag_8',
              'observed_sales_lag_13'
          )
    ) THEN
        RAISE EXCEPTION 'Treatment, target, or contaminated history entered the default feature whitelist';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_features_weekly
        WHERE prior_observed_week_count = 0
          AND (
              normal_sales_mean_prev_4 IS NOT NULL
              OR normal_sales_mean_prev_8 IS NOT NULL
              OR normal_sales_mean_prev_13 IS NOT NULL
          )
    ) THEN
        RAISE EXCEPTION 'Historical feature exists without prior observations';
    END IF;
END $$;

ANALYZE analytics.model_entity_history;
ANALYZE analytics.model_product_week_history;
ANALYZE analytics.model_category_store_week_history;
ANALYZE analytics.model_features_weekly;
