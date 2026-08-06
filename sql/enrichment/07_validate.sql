-- Persist a one-row, cheap-to-read audit summary and fail atomically if the
-- enrichment changed the sales fact's row count or additive measures.
CREATE TABLE analytics.enrichment_validation AS
WITH source AS (
    SELECT
        count(*) AS row_count,
        sum(quantity) AS quantity,
        sum(sales_value) AS sales_value
    FROM raw.transactions
), enriched AS (
    SELECT
        count(*) AS row_count,
        sum(quantity) AS quantity,
        sum(sales_value) AS sales_value,
        count(*) FILTER (WHERE department IS NOT NULL) AS product_attribute_rows,
        count(*) FILTER (WHERE age_desc IS NOT NULL) AS demographic_rows,
        count(*) FILTER (WHERE campaign_targeted) AS campaign_targeted_rows,
        count(*) FILTER (WHERE campaign_coupon_promo) AS campaign_coupon_promo_rows,
        count(*) FILTER (WHERE media_promo) AS media_promo_rows,
        count(*) FILTER (WHERE coupon_redemption_candidate) AS redemption_candidate_rows,
        count(*) FILTER (WHERE coupon_redemption_confident) AS redemption_confident_rows,
        count(*) FILTER (WHERE coupon_redemption_ambiguous) AS redemption_ambiguous_rows,
        count(*) FILTER (WHERE any_recorded_promo) AS any_promo_rows
    FROM analytics.transactions_enriched
)
SELECT
    now() AS built_at,
    s.row_count AS source_rows,
    e.row_count AS enriched_rows,
    s.quantity AS source_quantity,
    e.quantity AS enriched_quantity,
    s.sales_value AS source_sales_value,
    e.sales_value AS enriched_sales_value,
    e.product_attribute_rows,
    e.demographic_rows,
    e.campaign_targeted_rows,
    e.campaign_coupon_promo_rows,
    e.media_promo_rows,
    e.redemption_candidate_rows,
    e.redemption_confident_rows,
    e.redemption_ambiguous_rows,
    e.any_promo_rows
FROM source AS s CROSS JOIN enriched AS e;

DO $$
DECLARE
    audit analytics.enrichment_validation%ROWTYPE;
BEGIN
    SELECT * INTO STRICT audit FROM analytics.enrichment_validation;
    IF audit.source_rows <> audit.enriched_rows THEN
        RAISE EXCEPTION 'Row multiplication detected: source %, enriched %',
            audit.source_rows, audit.enriched_rows;
    END IF;
    IF audit.source_quantity IS DISTINCT FROM audit.enriched_quantity THEN
        RAISE EXCEPTION 'Quantity invariant failed: source %, enriched %',
            audit.source_quantity, audit.enriched_quantity;
    END IF;
    IF audit.source_sales_value IS DISTINCT FROM audit.enriched_sales_value THEN
        RAISE EXCEPTION 'Sales invariant failed: source %, enriched %',
            audit.source_sales_value, audit.enriched_sales_value;
    END IF;
END $$;

COMMENT ON MATERIALIZED VIEW analytics.transactions_enriched IS
    'One row per raw transaction line enriched with product, household, campaign/coupon, redemption-candidate, and store-media context.';

