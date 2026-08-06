ALTER TABLE analytics.modeling_panel_validation
    ADD COLUMN baseline_catalog_rows integer,
    ADD COLUMN baseline_context_rows bigint,
    ADD COLUMN baseline_prediction_rows bigint,
    ADD COLUMN baseline_predictions_with_history bigint,
    ADD COLUMN baseline_evaluation_targets bigint;

UPDATE analytics.modeling_panel_validation
SET
    baseline_catalog_rows = (
        SELECT count(*) FROM analytics.model_baseline_catalog
    ),
    baseline_context_rows = (
        SELECT count(*) FROM analytics.model_baseline_context
    ),
    baseline_prediction_rows = (
        SELECT count(*) FROM analytics.model_baseline_predictions
    ),
    baseline_predictions_with_history = (
        SELECT count(*) FROM analytics.model_baseline_predictions
        WHERE has_sufficient_history
    ),
    baseline_evaluation_targets = (
        SELECT count(*)
        FROM analytics.model_features_weekly AS feature
        JOIN analytics.model_week_fold_assignments AS assignment
          ON assignment.week_no = feature.week_no
         AND assignment.split_role = 'EVALUATION'
        WHERE feature.target_sales IS NOT NULL
    );

DO $$
DECLARE
    audit analytics.modeling_panel_validation%ROWTYPE;
BEGIN
    SELECT * INTO STRICT audit FROM analytics.modeling_panel_validation;

    IF audit.baseline_context_rows <> audit.baseline_evaluation_targets THEN
        RAISE EXCEPTION 'Baseline context does not preserve evaluation targets';
    END IF;

    IF audit.baseline_prediction_rows
       <> audit.baseline_context_rows * audit.baseline_catalog_rows THEN
        RAISE EXCEPTION 'Every evaluation target must have every baseline candidate';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_baseline_predictions
        WHERE NOT has_sufficient_history AND predicted_sales IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'Insufficient-history baseline fabricated a prediction';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_baseline_predictions
        WHERE predicted_sales < 0
    ) THEN
        RAISE EXCEPTION 'Baseline produced negative revenue';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_baseline_predictions
        WHERE baseline_name = 'zero'
          AND (predicted_sales <> 0 OR NOT has_sufficient_history)
    ) THEN
        RAISE EXCEPTION 'Zero baseline invariant failed';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_baseline_predictions AS prediction
        LEFT JOIN analytics.model_baseline_catalog AS catalog
          USING (baseline_name, history_mode)
        WHERE catalog.baseline_name IS NULL
           OR prediction.minimum_history <> catalog.minimum_history
    ) THEN
        RAISE EXCEPTION 'Prediction and baseline catalogs disagree';
    END IF;
END $$;

ANALYZE analytics.model_baseline_context;
ANALYZE analytics.model_baseline_predictions;
