CREATE MATERIALIZED VIEW analytics.transactions_enriched AS
SELECT
    row_number() OVER () AS enriched_transaction_id,
    t.household_key,
    t.basket_id,
    t.day,
    t.product_id,
    t.quantity,
    t.sales_value,
    t.store_id,
    t.retail_disc,
    t.trans_time,
    t.week_no,
    t.coupon_disc,
    t.coupon_match_disc,

    p.manufacturer,
    p.department,
    p.brand,
    p.commodity_desc,
    p.sub_commodity_desc,
    p.curr_size_of_product,

    d.age_desc,
    d.marital_status_code,
    d.income_desc,
    d.homeowner_desc,
    d.hh_comp_desc,
    d.household_size_desc,
    d.kid_category_desc,

    coalesce(ac.targeted_campaign_ids, ARRAY[]::integer[]) AS targeted_campaign_ids,
    coalesce(ac.targeted_campaign_types, ARRAY[]::text[]) AS targeted_campaign_types,
    coalesce(ac.targeted_campaign_start_days, ARRAY[]::integer[]) AS targeted_campaign_start_days,
    coalesce(ac.targeted_campaign_end_days, ARRAY[]::integer[]) AS targeted_campaign_end_days,
    coalesce(ac.targeted_campaign_count, 0) AS targeted_campaign_count,
    ac.household_key IS NOT NULL AS campaign_targeted,

    coalesce(cc.eligible_campaign_ids, ARRAY[]::integer[]) AS eligible_campaign_ids,
    coalesce(cc.eligible_campaign_types, ARRAY[]::text[]) AS eligible_campaign_types,
    coalesce(cc.eligible_coupon_upcs, ARRAY[]::bigint[]) AS eligible_coupon_upcs,
    coalesce(cc.eligible_campaign_coupon_matches, '[]'::jsonb) AS eligible_campaign_coupon_matches,
    coalesce(cc.eligible_campaign_count, 0) AS eligible_campaign_count,
    coalesce(cc.eligible_coupon_count, 0) AS eligible_coupon_count,
    cc.household_key IS NOT NULL AS campaign_coupon_promo,

    coalesce(r.possible_redeemed_coupon_upcs, ARRAY[]::bigint[]) AS possible_redeemed_coupon_upcs,
    coalesce(r.possible_redemption_campaign_ids, ARRAY[]::integer[]) AS possible_redemption_campaign_ids,
    coalesce(r.possible_redemption_matches, '[]'::jsonb) AS possible_redemption_matches,
    coalesce(r.candidate_redemption_count, 0) AS candidate_redemption_count,
    coalesce(r.max_candidate_product_count, 0) AS max_redemption_candidate_products,
    coalesce(r.max_candidate_line_count, 0) AS max_redemption_candidate_lines,
    r.household_key IS NOT NULL AS coupon_redemption_candidate,
    coalesce(
        r.has_single_line_redemption_match
        OR (t.coupon_disc < 0 AND r.has_single_discount_redemption_match),
        false
    ) AS coupon_redemption_confident,
    coalesce(r.has_ambiguous_redemption_match, false) AS coupon_redemption_ambiguous,

    coalesce(m.display_codes, ARRAY[]::text[]) AS display_codes,
    coalesce(m.mailer_codes, ARRAY[]::text[]) AS mailer_codes,
    coalesce(m.has_display, false) AS has_display,
    coalesce(m.has_mailer, false) AS has_mailer,
    (
        coalesce(m.has_display, false)
        OR coalesce(m.has_mailer, false)
    ) AS media_promo,
    coalesce(m.source_media_row_count, 0) AS source_media_row_count,

    coalesce(t.retail_disc < 0, false) AS has_retail_discount,
    coalesce(t.coupon_disc < 0, false) AS has_transaction_coupon_discount,
    coalesce(t.coupon_match_disc < 0, false) AS has_coupon_match_discount,
    (
        cc.household_key IS NOT NULL
        OR coalesce(m.has_display, false)
        OR coalesce(m.has_mailer, false)
        OR coalesce(t.retail_disc < 0, false)
        OR coalesce(t.coupon_disc < 0, false)
        OR coalesce(t.coupon_match_disc < 0, false)
    ) AS any_recorded_promo,
    array_remove(ARRAY[
        CASE WHEN cc.household_key IS NOT NULL THEN 'campaign_coupon' END,
        CASE WHEN coalesce(m.has_display, false) OR coalesce(m.has_mailer, false)
            THEN 'store_media' END,
        CASE WHEN coalesce(t.retail_disc < 0, false) THEN 'retail_discount' END,
        CASE WHEN coalesce(t.coupon_disc < 0, false) THEN 'transaction_coupon' END,
        CASE WHEN coalesce(t.coupon_match_disc < 0, false) THEN 'coupon_match' END
    ]::text[], NULL) AS promo_channels
FROM raw.transactions AS t
LEFT JOIN raw.product AS p USING (product_id)
LEFT JOIN raw.hh_demographic AS d USING (household_key)
LEFT JOIN analytics.enrich_active_campaign_matches AS ac
  ON ac.household_key = t.household_key
 AND ac.day = t.day
 AND ac.product_id = t.product_id
LEFT JOIN analytics.enrich_coupon_campaign_matches AS cc
  ON cc.household_key = t.household_key
 AND cc.day = t.day
 AND cc.product_id = t.product_id
LEFT JOIN analytics.enrich_redemption_matches AS r
  ON r.household_key = t.household_key
 AND r.day = t.day
 AND r.product_id = t.product_id
LEFT JOIN analytics.enrich_media_matches AS m
  ON m.product_id = t.product_id
 AND m.store_id = t.store_id
 AND m.week_no = t.week_no;

CREATE UNIQUE INDEX transactions_enriched_id
    ON analytics.transactions_enriched (enriched_transaction_id);
CREATE INDEX transactions_enriched_product_store_week
    ON analytics.transactions_enriched (product_id, store_id, week_no);
CREATE INDEX transactions_enriched_household_day
    ON analytics.transactions_enriched (household_key, day);
CREATE INDEX transactions_enriched_promo
    ON analytics.transactions_enriched (week_no, any_recorded_promo);
