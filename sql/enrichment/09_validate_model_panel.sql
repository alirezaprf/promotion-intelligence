ALTER TABLE analytics.enrichment_validation
    ADD COLUMN weekly_source_keys bigint,
    ADD COLUMN weekly_panel_rows bigint;

UPDATE analytics.enrichment_validation
SET
    weekly_source_keys = (SELECT count(*) FROM analytics.enrich_sales_keys),
    weekly_panel_rows = (SELECT count(*) FROM analytics.counterfactual_weekly_panel);

DO $$
DECLARE
    source_keys bigint;
    panel_rows bigint;
BEGIN
    SELECT weekly_source_keys, weekly_panel_rows
    INTO STRICT source_keys, panel_rows
    FROM analytics.enrichment_validation;
    IF source_keys <> panel_rows THEN
        RAISE EXCEPTION 'Weekly panel grain failed: source keys %, panel rows %',
            source_keys, panel_rows;
    END IF;
END $$;

ANALYZE analytics.transactions_enriched;
ANALYZE analytics.counterfactual_weekly_panel;

