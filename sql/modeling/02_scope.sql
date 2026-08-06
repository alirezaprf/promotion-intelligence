CREATE TABLE analytics.modeling_panel_config AS
SELECT
    true AS singleton,
    min_week,
    max_week,
    ranking_end_week,
    validation_1_start_week,
    validation_1_end_week,
    validation_2_start_week,
    validation_2_end_week,
    final_test_start_week,
    final_test_end_week,
    top_products
FROM pg_temp.modeling_settings;

ALTER TABLE analytics.modeling_panel_config
    ADD PRIMARY KEY (singleton),
    ADD CONSTRAINT modeling_panel_config_singleton CHECK (singleton = true);

-- Products are selected using only the configured ranking period. Later
-- validation/test weeks cannot influence which products enter the MVP scope.
CREATE MATERIALIZED VIEW analytics.model_ranked_products AS
WITH ranked AS (
    SELECT
        p.product_id,
        sum(p.sales) AS ranking_sales,
        row_number() OVER (
            ORDER BY sum(p.sales) DESC, p.product_id
        ) AS revenue_rank
    FROM analytics.counterfactual_weekly_panel AS p
    CROSS JOIN analytics.modeling_panel_config AS cfg
    WHERE p.week_no BETWEEN cfg.min_week AND cfg.ranking_end_week
    GROUP BY p.product_id
)
SELECT product_id, ranking_sales, revenue_rank
FROM ranked
CROSS JOIN analytics.modeling_panel_config AS cfg
WHERE revenue_rank <= cfg.top_products;

CREATE UNIQUE INDEX model_ranked_products_key
    ON analytics.model_ranked_products (product_id);

-- Unlike enrich_media_matches, this view starts from raw.causal_data rather
-- than observed sales keys. It therefore preserves promotions with zero sales.
-- The 36M-row source is scanned on PostgreSQL, never fetched into Python.
CREATE MATERIALIZED VIEW analytics.model_media_events AS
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
JOIN analytics.model_ranked_products AS rp USING (product_id)
CROSS JOIN analytics.modeling_panel_config AS cfg
WHERE c.week_no BETWEEN cfg.min_week AND cfg.max_week
GROUP BY c.product_id, c.store_id, c.week_no;

CREATE UNIQUE INDEX model_media_events_key
    ON analytics.model_media_events (product_id, store_id, week_no);

-- Scope is deliberately conservative: a product/store is considered covered
-- only if the causal source contains at least one event for a selected product.
CREATE MATERIALIZED VIEW analytics.model_media_scope_products AS
SELECT DISTINCT product_id
FROM analytics.model_media_events;

CREATE UNIQUE INDEX model_media_scope_products_key
    ON analytics.model_media_scope_products (product_id);

CREATE MATERIALIZED VIEW analytics.model_media_scope_stores AS
SELECT DISTINCT store_id
FROM analytics.model_media_events;

CREATE UNIQUE INDEX model_media_scope_stores_key
    ON analytics.model_media_scope_stores (store_id);
