ALTER TABLE analytics.modeling_panel_validation
    ADD COLUMN mase_scale_rows bigint,
    ADD COLUMN baseline_metric_rows bigint,
    ADD COLUMN baseline_product_metric_rows bigint,
    ADD COLUMN baseline_category_metric_rows bigint,
    ADD COLUMN selected_baseline_name text,
    ADD COLUMN selected_baseline_mode text,
    ADD COLUMN selected_validation_wape numeric,
    ADD COLUMN selected_validation_bias numeric,
    ADD COLUMN selected_validation_coverage numeric;

UPDATE analytics.modeling_panel_validation
SET
    mase_scale_rows = (
        SELECT count(*) FROM analytics.model_mase_scales
    ),
    baseline_metric_rows = (
        SELECT count(*) FROM analytics.model_baseline_metrics
    ),
    baseline_product_metric_rows = (
        SELECT count(*) FROM analytics.model_baseline_product_metrics
    ),
    baseline_category_metric_rows = (
        SELECT count(*) FROM analytics.model_baseline_category_metrics
    ),
    selected_baseline_name = (
        SELECT baseline_name FROM analytics.model_baseline_selection
        WHERE is_selected
    ),
    selected_baseline_mode = (
        SELECT history_mode FROM analytics.model_baseline_selection
        WHERE is_selected
    ),
    selected_validation_wape = (
        SELECT validation_wape FROM analytics.model_baseline_selection
        WHERE is_selected
    ),
    selected_validation_bias = (
        SELECT validation_bias FROM analytics.model_baseline_selection
        WHERE is_selected
    ),
    selected_validation_coverage = (
        SELECT validation_coverage FROM analytics.model_baseline_selection
        WHERE is_selected
    );

DO $$
DECLARE
    audit analytics.modeling_panel_validation%ROWTYPE;
BEGIN
    SELECT * INTO STRICT audit FROM analytics.modeling_panel_validation;

    IF (SELECT count(*) FROM analytics.model_baseline_selection WHERE is_selected) <> 1 THEN
        RAISE EXCEPTION 'Baseline selection must produce exactly one winner';
    END IF;

    IF audit.selected_baseline_mode <> 'normal'
       OR audit.selected_validation_coverage < 0.50 THEN
        RAISE EXCEPTION 'Selected baseline violates history-mode or coverage policy';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_baseline_selection
        WHERE 'final_test' = ANY(selection_folds)
           OR selection_folds IS DISTINCT FROM ARRAY['validation_1', 'validation_2']::text[]
    ) THEN
        RAISE EXCEPTION 'Final test or incomplete validation folds entered selection';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_baseline_metrics
        WHERE coverage < 0 OR coverage > 1
    ) THEN
        RAISE EXCEPTION 'Baseline metric coverage is outside [0,1]';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_mase_scales
        WHERE mase_scale < 0
    ) THEN
        RAISE EXCEPTION 'MASE scale cannot be negative';
    END IF;
END $$;

ANALYZE analytics.model_mase_scales;
ANALYZE analytics.model_baseline_product_metrics;
ANALYZE analytics.model_baseline_category_metrics;
ANALYZE analytics.model_baseline_metrics;
ANALYZE analytics.model_baseline_selection;
