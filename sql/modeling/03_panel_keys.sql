-- Observed weekly outcomes for ranked products. This is still sparse and is
-- kept separate so validation can prove observed targets remain unchanged.
CREATE MATERIALIZED VIEW analytics.model_sales_weekly AS
SELECT p.*
FROM analytics.counterfactual_weekly_panel AS p
JOIN analytics.model_ranked_products AS rp USING (product_id)
CROSS JOIN analytics.modeling_panel_config AS cfg
WHERE p.week_no BETWEEN cfg.min_week AND cfg.max_week;

CREATE UNIQUE INDEX model_sales_weekly_key
    ON analytics.model_sales_weekly (product_id, store_id, week_no);

CREATE MATERIALIZED VIEW analytics.model_store_active_weeks AS
SELECT DISTINCT store_id, week_no
FROM analytics.counterfactual_weekly_panel AS p
CROSS JOIN analytics.modeling_panel_config AS cfg
WHERE p.week_no BETWEEN cfg.min_week AND cfg.max_week;

CREATE UNIQUE INDEX model_store_active_weeks_key
    ON analytics.model_store_active_weeks (store_id, week_no);

-- Activity includes both sales and media events. This prevents a zero-sale
-- promotion at an entity boundary from disappearing from the panel.
CREATE MATERIALIZED VIEW analytics.model_entity_bounds AS
WITH activity AS (
    SELECT s.product_id, s.store_id, s.week_no
    FROM analytics.model_sales_weekly AS s
    JOIN analytics.model_media_scope_products AS p USING (product_id)
    JOIN analytics.model_media_scope_stores AS st USING (store_id)
    UNION
    SELECT product_id, store_id, week_no
    FROM analytics.model_media_events
)
SELECT
    product_id,
    store_id,
    min(week_no) AS first_active_week,
    max(week_no) AS last_active_week
FROM activity
GROUP BY product_id, store_id;

CREATE UNIQUE INDEX model_entity_bounds_key
    ON analytics.model_entity_bounds (product_id, store_id);

CREATE MATERIALIZED VIEW analytics.model_panel_keys AS
WITH known_scope AS (
    SELECT
        b.product_id,
        b.store_id,
        week.week_no,
        true AS media_scope_known,
        sw.store_id IS NOT NULL AS store_observed_this_week
    FROM analytics.model_entity_bounds AS b
    CROSS JOIN analytics.modeling_panel_config AS cfg
    CROSS JOIN LATERAL generate_series(
        b.first_active_week,
        least(b.last_active_week + 2, cfg.max_week)
    ) AS week(week_no)
    LEFT JOIN analytics.model_store_active_weeks AS sw
      ON sw.store_id = b.store_id
     AND sw.week_no = week.week_no
    LEFT JOIN analytics.model_media_events AS me
      ON me.product_id = b.product_id
     AND me.store_id = b.store_id
     AND me.week_no = week.week_no
    WHERE sw.store_id IS NOT NULL OR me.product_id IS NOT NULL
), unknown_observed_sales AS (
    SELECT
        s.product_id,
        s.store_id,
        s.week_no,
        false AS media_scope_known,
        true AS store_observed_this_week
    FROM analytics.model_sales_weekly AS s
    WHERE NOT (
        EXISTS (
            SELECT 1 FROM analytics.model_media_scope_products AS p
            WHERE p.product_id = s.product_id
        )
        AND EXISTS (
            SELECT 1 FROM analytics.model_media_scope_stores AS st
            WHERE st.store_id = s.store_id
        )
    )
)
SELECT * FROM known_scope
UNION ALL
SELECT * FROM unknown_observed_sales;

CREATE UNIQUE INDEX model_panel_keys_key
    ON analytics.model_panel_keys (product_id, store_id, week_no);
CREATE INDEX model_panel_keys_scope
    ON analytics.model_panel_keys (media_scope_known, week_no);
