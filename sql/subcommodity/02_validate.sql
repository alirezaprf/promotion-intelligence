CREATE TABLE analytics.model_subcommodity_validation AS
SELECT
    (SELECT count(*) FROM analytics.model_subcommodity_week) AS series_rows,
    (SELECT count(DISTINCT sub_commodity_key)
     FROM analytics.model_subcommodity_week) AS sub_commodities,
    (SELECT count(*) FROM analytics.model_subcommodity_predictions)
        AS validation_prediction_rows,
    (SELECT count(*) FROM analytics.model_subcommodity_selection
     WHERE is_selected) AS selected_models,
    (SELECT min(target_sales) FROM analytics.model_subcommodity_week)
        AS minimum_target_sales,
    (SELECT max(target_sales) FROM analytics.model_subcommodity_week)
        AS maximum_target_sales;

DO $$
BEGIN
    IF (SELECT count(*) FROM analytics.model_subcommodity_selection
        WHERE is_selected) <> 1 THEN
        RAISE EXCEPTION 'Sub-commodity selection did not produce one accepted model';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_subcommodity_predictions AS prediction
        CROSS JOIN analytics.modeling_panel_config AS cfg
        WHERE prediction.week_no > cfg.validation_2_end_week
           OR prediction.history_max_week >= prediction.week_no
    ) THEN
        RAISE EXCEPTION 'Sub-commodity validation accessed invalid weeks';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_subcommodity_week
        WHERE is_fully_normal AND (has_media_promotion OR washout_rows > 0)
    ) THEN
        RAISE EXCEPTION 'Normal sub-commodity week contains promotion/washout';
    END IF;
END $$;

ANALYZE analytics.model_subcommodity_week;
ANALYZE analytics.model_subcommodity_predictions;
