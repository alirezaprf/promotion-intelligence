CREATE SCHEMA IF NOT EXISTS analytics;

-- One row per household-campaign assignment, including the official window.
CREATE MATERIALIZED VIEW analytics.enrich_campaign_households AS
SELECT
    ct.household_key,
    ct.campaign,
    cd.description AS campaign_type,
    ct.description AS assignment_type,
    cd.start_day,
    cd.end_day
FROM raw.campaign_table AS ct
JOIN raw.campaign_desc AS cd USING (campaign);

CREATE UNIQUE INDEX enrich_campaign_households_key
    ON analytics.enrich_campaign_households (household_key, campaign);
CREATE INDEX enrich_campaign_households_lookup
    ON analytics.enrich_campaign_households (household_key, start_day, end_day);

-- raw.coupon contains exact duplicate mappings; DISTINCT prevents them from
-- multiplying later joins.
CREATE MATERIALIZED VIEW analytics.enrich_campaign_coupon_products AS
SELECT DISTINCT
    c.campaign,
    c.coupon_upc,
    c.product_id
FROM raw.coupon AS c;

CREATE UNIQUE INDEX enrich_campaign_coupon_products_key
    ON analytics.enrich_campaign_coupon_products (campaign, coupon_upc, product_id);
CREATE INDEX enrich_campaign_coupon_products_campaign_product
    ON analytics.enrich_campaign_coupon_products (campaign, product_id);
CREATE INDEX enrich_campaign_coupon_products_redemption
    ON analytics.enrich_campaign_coupon_products (campaign, coupon_upc, product_id);

