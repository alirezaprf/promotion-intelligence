ALTER TABLE analytics.modeling_panel_validation
    ADD COLUMN ml_manifest_features integer,
    ADD COLUMN ml_dataset_rows bigint,
    ADD COLUMN ml_training_rows bigint,
    ADD COLUMN ml_evaluation_rows bigint,
    ADD COLUMN ml_promotion_effect_rows bigint,
    ADD COLUMN ml_final_test_rows bigint;

UPDATE analytics.modeling_panel_validation
SET
    ml_manifest_features = (
        SELECT count(*) FROM analytics.model_ml_feature_manifest
    ),
    ml_dataset_rows = (
        SELECT count(*) FROM analytics.model_ml_dataset
    ),
    ml_training_rows = (
        SELECT count(*) FROM analytics.model_ml_dataset
        WHERE training_eligible
    ),
    ml_evaluation_rows = (
        SELECT count(*) FROM analytics.model_ml_dataset
        WHERE forecast_evaluation_eligible
    ),
    ml_promotion_effect_rows = (
        SELECT count(*) FROM analytics.model_ml_dataset
        WHERE promotion_effect_eligible
    ),
    ml_final_test_rows = (
        SELECT count(*) FROM analytics.model_ml_dataset
        WHERE is_final_test_evaluation
          AND forecast_evaluation_eligible
    );

DO $$
DECLARE
    audit analytics.modeling_panel_validation%ROWTYPE;
    expected_rows bigint;
BEGIN
    SELECT * INTO STRICT audit FROM analytics.modeling_panel_validation;

    SELECT count(*) INTO expected_rows
    FROM analytics.model_features_weekly AS feature
    JOIN analytics.model_week_fold_assignments AS assignment
      ON assignment.week_no = feature.week_no
     AND assignment.split_role IN ('TRAIN', 'EVALUATION');

    IF audit.ml_dataset_rows <> expected_rows THEN
        RAISE EXCEPTION 'ML dataset grain failed: expected %, found %',
            expected_rows, audit.ml_dataset_rows;
    END IF;

    IF audit.ml_manifest_features <> audit.default_counterfactual_features
       OR EXISTS (
            SELECT source_feature_name
            FROM analytics.model_ml_feature_manifest
            EXCEPT
            SELECT feature_name
            FROM analytics.model_feature_catalog
            WHERE counterfactual_default
       ) OR EXISTS (
            SELECT feature_name
            FROM analytics.model_feature_catalog
            WHERE counterfactual_default
            EXCEPT
            SELECT source_feature_name
            FROM analytics.model_ml_feature_manifest
       ) THEN
        RAISE EXCEPTION 'ML manifest disagrees with default counterfactual feature whitelist';
    END IF;

    IF EXISTS (
        SELECT 1 FROM analytics.model_ml_dataset
        WHERE training_eligible
          AND (
              split_role <> 'TRAIN'
              OR period_label_2w <> 'NORMAL'
              OR target_sales IS NULL
          )
    ) THEN
        RAISE EXCEPTION 'Invalid row entered ML training eligibility';
    END IF;

    IF EXISTS (
        SELECT 1 FROM analytics.model_ml_dataset
        WHERE forecast_evaluation_eligible
          AND (split_role <> 'EVALUATION' OR target_sales IS NULL)
    ) THEN
        RAISE EXCEPTION 'Invalid row entered forecast evaluation eligibility';
    END IF;

    IF EXISTS (
        SELECT 1 FROM analytics.model_ml_dataset
        WHERE promotion_effect_eligible
          AND (
              split_role <> 'EVALUATION'
              OR media_state <> 'MEDIA_PROMO'
              OR episode_fold_status <> 'EVALUATION_COMPLETE'
              OR target_sales IS NULL
          )
    ) THEN
        RAISE EXCEPTION 'Invalid row entered promotion-effect eligibility';
    END IF;

    IF EXISTS (
        SELECT 1 FROM analytics.model_ml_dataset
        WHERE is_final_test_evaluation AND split_role <> 'EVALUATION'
    ) THEN
        RAISE EXCEPTION 'Final-test flag leaked outside evaluation rows';
    END IF;

    IF EXISTS (
        SELECT 1 FROM analytics.model_ml_dataset
        WHERE target_sales IS NULL AND target_sales_signed_log1p IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'Target transformation replaced missing values';
    END IF;

    IF EXISTS (
        SELECT 1 FROM analytics.model_ml_dataset
        WHERE target_sales < 0
          AND (
              target_sales_signed_log1p IS NULL
              OR target_sales_signed_log1p >= 0
          )
    ) THEN
        RAISE EXCEPTION 'Signed target transformation did not preserve returns';
    END IF;
END $$;

ANALYZE analytics.model_ml_dataset;
