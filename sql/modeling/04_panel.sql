CREATE MATERIALIZED VIEW analytics.modeling_panel AS
SELECT
    k.product_id,
    k.store_id,
    k.week_no,
    p.manufacturer,
    nullif(trim(p.department), '') AS department,
    p.brand,
    nullif(trim(p.commodity_desc), '') AS commodity_desc,
    nullif(trim(p.sub_commodity_desc), '') AS sub_commodity_desc,
    CASE
        WHEN s.product_id IS NOT NULL THEN s.sales
        WHEN k.store_observed_this_week THEN 0::numeric
        ELSE NULL::numeric
    END AS sales,
    CASE
        WHEN s.product_id IS NOT NULL THEN s.units
        WHEN k.store_observed_this_week THEN 0::numeric
        ELSE NULL::numeric
    END AS units,
    coalesce(s.retail_discount, 0::numeric) AS retail_discount,
    coalesce(s.coupon_discount, 0::numeric) AS coupon_discount,
    coalesce(s.coupon_match_discount, 0::numeric) AS coupon_match_discount,
    coalesce(s.transaction_lines, 0) AS transaction_lines,
    coalesce(s.unique_households, 0) AS unique_households,
    coalesce(s.baskets, 0) AS baskets,
    s.product_id IS NOT NULL AS is_observed_sales_row,
    s.product_id IS NULL AND k.store_observed_this_week AS is_assumed_zero,
    k.store_observed_this_week,
    k.media_scope_known,
    me.product_id IS NOT NULL AS media_event_recorded,
    coalesce(me.display_codes, ARRAY[]::text[]) AS display_codes,
    coalesce(me.mailer_codes, ARRAY[]::text[]) AS mailer_codes,
    coalesce(me.has_display, false) AS has_display,
    coalesce(me.has_mailer, false) AS has_mailer,
    CASE
        WHEN NOT k.media_scope_known THEN 'UNKNOWN'
        WHEN coalesce(me.has_display, false) OR coalesce(me.has_mailer, false)
            THEN 'MEDIA_PROMO'
        ELSE 'NO_MEDIA'
    END AS media_state,
    coalesce(cpw.active_campaign_ids, ARRAY[]::integer[]) AS active_campaign_ids,
    coalesce(cpw.active_campaign_count, 0) AS active_campaign_count,
    cpw.product_id IS NOT NULL AS campaign_coupon_active,
    coalesce(s.has_retail_discount, false) AS has_retail_discount,
    coalesce(s.has_transaction_coupon_discount, false) AS has_transaction_coupon_discount,
    coalesce(s.has_coupon_match_discount, false) AS has_coupon_match_discount,
    (
        k.store_observed_this_week
        AND k.media_scope_known
        AND NOT (coalesce(me.has_display, false) OR coalesce(me.has_mailer, false))
        AND cpw.product_id IS NULL
        AND NOT coalesce(s.has_retail_discount, false)
        AND NOT coalesce(s.has_transaction_coupon_discount, false)
        AND NOT coalesce(s.has_coupon_match_discount, false)
    ) AS pre_washout_normal_eligible
FROM analytics.model_panel_keys AS k
JOIN raw.product AS p USING (product_id)
LEFT JOIN analytics.model_sales_weekly AS s
  USING (product_id, store_id, week_no)
LEFT JOIN analytics.model_media_events AS me
  USING (product_id, store_id, week_no)
LEFT JOIN analytics.enrich_campaign_product_weeks AS cpw
  USING (product_id, week_no);

CREATE UNIQUE INDEX modeling_panel_key
    ON analytics.modeling_panel (product_id, store_id, week_no);
CREATE INDEX modeling_panel_training_scope
    ON analytics.modeling_panel (week_no, pre_washout_normal_eligible);
CREATE INDEX modeling_panel_media_state
    ON analytics.modeling_panel (media_state, week_no);

COMMENT ON MATERIALIZED VIEW analytics.modeling_panel IS
    'Scoped product-store-week outcomes with explicit MEDIA_PROMO/NO_MEDIA/UNKNOWN state. No features, folds, washout, or model predictions.';
