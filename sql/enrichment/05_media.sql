-- This is the only stage that scans the large causal table. It remains wholly
-- inside PostgreSQL and retains only exposure keys that occur in transactions.
-- GROUP BY guarantees one media row per product-store-week even if the source
-- contains duplicates or multiple codes.
CREATE MATERIALIZED VIEW analytics.enrich_media_matches AS
SELECT
    c.product_id,
    c.store_id,
    c.week_no,
    array_agg(DISTINCT c.display ORDER BY c.display) AS display_codes,
    array_agg(DISTINCT c.mailer ORDER BY c.mailer) AS mailer_codes,
    bool_or(coalesce(trim(c.display), '0') <> '0') AS has_display,
    bool_or(coalesce(trim(c.mailer), '0') <> '0') AS has_mailer,
    count(*)::integer AS source_media_row_count
FROM raw.causal_data AS c
JOIN analytics.enrich_sales_keys AS k
  USING (product_id, store_id, week_no)
GROUP BY c.product_id, c.store_id, c.week_no;

CREATE UNIQUE INDEX enrich_media_matches_key
    ON analytics.enrich_media_matches (product_id, store_id, week_no);

