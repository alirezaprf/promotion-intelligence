-- The Python runner executes the whole workflow in one transaction. If any
-- later step fails, these drops are rolled back and the previous build remains.
DROP MATERIALIZED VIEW IF EXISTS analytics.counterfactual_weekly_panel;
DROP MATERIALIZED VIEW IF EXISTS analytics.transactions_enriched;
DROP MATERIALIZED VIEW IF EXISTS analytics.enrich_media_matches;
DROP MATERIALIZED VIEW IF EXISTS analytics.enrich_sales_keys;
DROP MATERIALIZED VIEW IF EXISTS analytics.enrich_redemption_matches;
DROP MATERIALIZED VIEW IF EXISTS analytics.enrich_redemption_event_candidates;
DROP MATERIALIZED VIEW IF EXISTS analytics.enrich_coupon_campaign_matches;
DROP MATERIALIZED VIEW IF EXISTS analytics.enrich_active_campaign_matches;
DROP MATERIALIZED VIEW IF EXISTS analytics.enrich_campaign_product_weeks;
DROP MATERIALIZED VIEW IF EXISTS analytics.enrich_transaction_context;
DROP MATERIALIZED VIEW IF EXISTS analytics.enrich_campaign_coupon_products;
DROP MATERIALIZED VIEW IF EXISTS analytics.enrich_campaign_households;
DROP TABLE IF EXISTS analytics.enrichment_validation;
