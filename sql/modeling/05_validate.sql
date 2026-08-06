CREATE TABLE analytics.modeling_panel_validation AS
WITH source AS (
    SELECT
        count(*)::bigint AS rows,
        sum(sales) AS sales,
        sum(units) AS units
    FROM analytics.model_sales_weekly
), observed_panel AS (
    SELECT
        count(*)::bigint AS rows,
        sum(sales) AS sales,
        sum(units) AS units
    FROM analytics.modeling_panel
    WHERE is_observed_sales_row
), audit AS (
    SELECT
        cfg.*,
        (SELECT count(*) FROM analytics.model_ranked_products) AS ranked_products,
        (SELECT count(*) FROM analytics.model_media_scope_products) AS media_scope_products,
        (SELECT count(*) FROM analytics.model_media_scope_stores) AS media_scope_stores,
        (SELECT count(*) FROM analytics.model_media_events) AS media_event_keys,
        (SELECT count(*) FROM analytics.modeling_panel) AS panel_rows,
        (SELECT count(*) FROM analytics.modeling_panel WHERE media_state = 'MEDIA_PROMO') AS media_promo_rows,
        (SELECT count(*) FROM analytics.modeling_panel WHERE media_state = 'NO_MEDIA') AS no_media_rows,
        (SELECT count(*) FROM analytics.modeling_panel WHERE media_state = 'UNKNOWN') AS unknown_media_rows,
        (SELECT count(*) FROM analytics.modeling_panel WHERE is_assumed_zero) AS assumed_zero_rows,
        (SELECT count(*) FROM analytics.modeling_panel WHERE media_event_recorded AND is_assumed_zero) AS zero_sale_media_rows,
        (SELECT count(*) FROM analytics.modeling_panel WHERE media_event_recorded AND NOT store_observed_this_week) AS unobserved_store_media_rows,
        (SELECT count(*) FROM analytics.modeling_panel WHERE pre_washout_normal_eligible) AS pre_washout_normal_rows,
        source.rows AS source_observed_rows,
        observed_panel.rows AS panel_observed_rows,
        source.sales AS source_observed_sales,
        observed_panel.sales AS panel_observed_sales,
        source.units AS source_observed_units,
        observed_panel.units AS panel_observed_units
    FROM analytics.modeling_panel_config AS cfg
    CROSS JOIN source
    CROSS JOIN observed_panel
)
SELECT * FROM audit;

DO $$
DECLARE
    audit analytics.modeling_panel_validation%ROWTYPE;
BEGIN
    SELECT * INTO STRICT audit FROM analytics.modeling_panel_validation;

    IF audit.source_observed_rows <> audit.panel_observed_rows
       OR audit.source_observed_sales IS DISTINCT FROM audit.panel_observed_sales
       OR audit.source_observed_units IS DISTINCT FROM audit.panel_observed_units THEN
        RAISE EXCEPTION 'Observed sales invariants failed';
    END IF;

    IF audit.media_event_keys <> (
        SELECT count(*) FROM analytics.modeling_panel WHERE media_event_recorded
    ) THEN
        RAISE EXCEPTION 'Some media event keys are missing from the modeling panel';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.modeling_panel
        WHERE pre_washout_normal_eligible AND media_state <> 'NO_MEDIA'
    ) THEN
        RAISE EXCEPTION 'Unknown or promoted media rows entered normal-demand eligibility';
    END IF;
END $$;

ANALYZE analytics.modeling_panel;
