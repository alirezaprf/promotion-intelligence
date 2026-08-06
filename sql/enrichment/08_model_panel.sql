-- Compact base panel for forecasting normal weekly sales. Feature lags and
-- chronological folds should be built later with cutoff-aware model code.
CREATE MATERIALIZED VIEW analytics.counterfactual_weekly_panel AS
WITH weekly AS (
    SELECT
        e.product_id,
        e.store_id,
        e.week_no,
        min(e.manufacturer) AS manufacturer,
        min(e.department) AS department,
        min(e.brand) AS brand,
        min(e.commodity_desc) AS commodity_desc,
        min(e.sub_commodity_desc) AS sub_commodity_desc,
        sum(e.sales_value) AS sales,
        sum(e.quantity) AS units,
        sum(e.retail_disc) AS retail_discount,
        sum(e.coupon_disc) AS coupon_discount,
        sum(e.coupon_match_disc) AS coupon_match_discount,
        count(*)::integer AS transaction_lines,
        count(DISTINCT e.household_key)::integer AS unique_households,
        count(DISTINCT e.basket_id)::integer AS baskets,
        count(*) FILTER (WHERE e.campaign_targeted)::integer AS campaign_targeted_lines,
        count(*) FILTER (WHERE e.campaign_coupon_promo)::integer AS campaign_coupon_lines,
        count(*) FILTER (WHERE e.coupon_redemption_candidate)::integer AS redemption_candidate_lines,
        count(*) FILTER (WHERE e.coupon_redemption_confident)::integer AS redemption_confident_lines,
        bool_or(e.has_retail_discount) AS has_retail_discount,
        bool_or(e.has_transaction_coupon_discount) AS has_transaction_coupon_discount,
        bool_or(e.has_coupon_match_discount) AS has_coupon_match_discount
    FROM analytics.transactions_enriched AS e
    GROUP BY e.product_id, e.store_id, e.week_no
)
SELECT
    w.*,
    coalesce(m.display_codes, ARRAY[]::text[]) AS display_codes,
    coalesce(m.mailer_codes, ARRAY[]::text[]) AS mailer_codes,
    coalesce(m.has_display, false) AS has_display,
    coalesce(m.has_mailer, false) AS has_mailer,
    (coalesce(m.has_display, false) OR coalesce(m.has_mailer, false)) AS media_promo,
    coalesce(cpw.active_campaign_ids, ARRAY[]::integer[]) AS active_campaign_ids,
    coalesce(cpw.active_campaign_count, 0) AS active_campaign_count,
    cpw.product_id IS NOT NULL AS campaign_coupon_active,
    (
        coalesce(m.has_display, false)
        OR coalesce(m.has_mailer, false)
        OR cpw.product_id IS NOT NULL
        OR coalesce(w.has_retail_discount, false)
        OR coalesce(w.has_transaction_coupon_discount, false)
        OR coalesce(w.has_coupon_match_discount, false)
    ) AS any_recorded_promo,
    NOT (
        coalesce(m.has_display, false)
        OR coalesce(m.has_mailer, false)
        OR cpw.product_id IS NOT NULL
        OR coalesce(w.has_retail_discount, false)
        OR coalesce(w.has_transaction_coupon_discount, false)
        OR coalesce(w.has_coupon_match_discount, false)
    ) AS normal_demand_eligible
FROM weekly AS w
LEFT JOIN analytics.enrich_media_matches AS m
  USING (product_id, store_id, week_no)
LEFT JOIN analytics.enrich_campaign_product_weeks AS cpw
  USING (product_id, week_no);

CREATE UNIQUE INDEX counterfactual_weekly_panel_key
    ON analytics.counterfactual_weekly_panel (product_id, store_id, week_no);
CREATE INDEX counterfactual_weekly_panel_split
    ON analytics.counterfactual_weekly_panel (week_no, normal_demand_eligible);

COMMENT ON MATERIALIZED VIEW analytics.counterfactual_weekly_panel IS
    'One row per product-store-week. Base panel only: build leakage-safe lags and chronological folds downstream.';
