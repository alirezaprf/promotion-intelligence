-- Compact transaction keys used for campaign and redemption matching. This
-- avoids repeatedly carrying all twelve transaction columns through N:M joins.
CREATE MATERIALIZED VIEW analytics.enrich_transaction_context AS
SELECT
    t.household_key,
    t.day,
    t.product_id,
    count(*)::integer AS transaction_line_count,
    count(DISTINCT t.basket_id)::integer AS basket_count,
    count(DISTINCT t.store_id)::integer AS store_count,
    count(*) FILTER (WHERE t.coupon_disc < 0)::integer AS coupon_discount_line_count
FROM raw.transactions AS t
GROUP BY t.household_key, t.day, t.product_id;

CREATE UNIQUE INDEX enrich_transaction_context_key
    ON analytics.enrich_transaction_context (household_key, day, product_id);
CREATE INDEX enrich_transaction_context_product
    ON analytics.enrich_transaction_context (product_id);

-- A separate compact key set bounds the 36M-row media join to combinations
-- for which sales were actually observed.
CREATE MATERIALIZED VIEW analytics.enrich_sales_keys AS
SELECT DISTINCT
    t.product_id,
    t.store_id,
    t.week_no
FROM raw.transactions AS t;

CREATE UNIQUE INDEX enrich_sales_keys_key
    ON analytics.enrich_sales_keys (product_id, store_id, week_no);

