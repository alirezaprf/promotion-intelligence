-- Eligibility is fixed using weeks 10-ranking_end_week only. Validation outcomes
-- therefore cannot decide which product-store entities enter the active subset.
CREATE MATERIALIZED VIEW analytics.model_recovery_eligible_store_entities AS
SELECT
    panel.product_id,
    panel.store_id,
    count(*) FILTER (
        WHERE panel.normal_demand_eligible_2w
          AND panel.sales IS NOT NULL
    )::integer AS ranking_normal_weeks
FROM analytics.modeling_panel_labeled AS panel
CROSS JOIN analytics.modeling_panel_config AS cfg
WHERE panel.week_no BETWEEN cfg.min_week AND cfg.ranking_end_week
GROUP BY panel.product_id, panel.store_id
HAVING count(*) FILTER (
    WHERE panel.normal_demand_eligible_2w
      AND panel.sales IS NOT NULL
) >= 8;

CREATE UNIQUE INDEX model_recovery_eligible_store_key
    ON analytics.model_recovery_eligible_store_entities (product_id, store_id);

-- Product-week scope is limited to reporting stores whose media state is known.
-- This makes the target and exposure denominator explicit and auditable.
CREATE MATERIALIZED VIEW analytics.model_recovery_product_week AS
SELECT
    panel.product_id,
    panel.week_no,
    count(*)::integer AS reporting_known_media_stores,
    sum(panel.sales)::double precision AS target_sales,
    count(*) FILTER (WHERE panel.sales > 0)::integer AS positive_sales_stores,
    avg((panel.sales = 0)::integer)::double precision AS store_zero_rate,
    bool_and(panel.normal_demand_eligible_2w) AS is_fully_normal,
    bool_or(panel.media_state = 'MEDIA_PROMO') AS has_media_promotion,
    count(*) FILTER (
        WHERE panel.media_state = 'MEDIA_PROMO'
    )::integer AS promoted_store_count,
    count(*) FILTER (
        WHERE panel.period_label_2w = 'WASHOUT'
    )::integer AS washout_store_count,
    count(*) FILTER (
        WHERE panel.normal_demand_eligible_2w
    )::integer AS normal_store_count
FROM analytics.modeling_panel_labeled AS panel
WHERE panel.store_observed_this_week
  AND panel.media_state <> 'UNKNOWN'
  AND panel.sales IS NOT NULL
GROUP BY panel.product_id, panel.week_no;

CREATE UNIQUE INDEX model_recovery_product_week_key
    ON analytics.model_recovery_product_week (product_id, week_no);

CREATE MATERIALIZED VIEW analytics.model_recovery_density AS
WITH store_entity AS (
    SELECT
        panel.product_id,
        panel.store_id,
        count(*) FILTER (
            WHERE panel.normal_demand_eligible_2w
              AND panel.sales IS NOT NULL
        )::integer AS normal_weeks,
        count(*) FILTER (
            WHERE panel.normal_demand_eligible_2w
              AND panel.sales = 0
        )::integer AS zero_weeks
    FROM analytics.modeling_panel_labeled AS panel
    CROSS JOIN analytics.modeling_panel_config AS cfg
    WHERE panel.week_no BETWEEN cfg.min_week AND cfg.ranking_end_week
    GROUP BY panel.product_id, panel.store_id
), product_entity AS (
    SELECT
        product.product_id,
        count(*) FILTER (
            WHERE product.is_fully_normal
        )::integer AS normal_weeks,
        count(*) FILTER (
            WHERE product.is_fully_normal
              AND product.target_sales = 0
        )::integer AS zero_weeks
    FROM analytics.model_recovery_product_week AS product
    CROSS JOIN analytics.modeling_panel_config AS cfg
    WHERE product.week_no BETWEEN cfg.min_week AND cfg.ranking_end_week
    GROUP BY product.product_id
), candidates AS (
    SELECT
        'product_store_week_all'::text AS grain,
        normal_weeks,
        zero_weeks
    FROM store_entity
    WHERE normal_weeks > 0
    UNION ALL
    SELECT
        'product_store_week_active_8',
        entity.normal_weeks,
        entity.zero_weeks
    FROM store_entity AS entity
    JOIN analytics.model_recovery_eligible_store_entities AS eligible
      USING (product_id, store_id)
    UNION ALL
    SELECT
        'product_week_known_media',
        normal_weeks,
        zero_weeks
    FROM product_entity
    WHERE normal_weeks > 0
)
SELECT
    grain,
    count(*)::integer AS entities,
    sum(normal_weeks)::bigint AS normal_rows,
    sum(zero_weeks)::numeric / nullif(sum(normal_weeks), 0) AS zero_rate,
    percentile_cont(0.5) WITHIN GROUP (
        ORDER BY normal_weeks
    ) AS median_normal_weeks,
    avg((normal_weeks >= 4)::integer)::double precision AS entity_share_ge_4,
    avg((normal_weeks >= 8)::integer)::double precision AS entity_share_ge_8,
    avg((normal_weeks >= 13)::integer)::double precision AS entity_share_ge_13
FROM candidates
GROUP BY grain;
