-- Household was targeted and the transaction day falls in the campaign
-- window. This does not yet require that the purchased product was eligible.
CREATE MATERIALIZED VIEW analytics.enrich_active_campaign_matches AS
SELECT
    k.household_key,
    k.day,
    k.product_id,
    array_agg(h.campaign ORDER BY h.campaign) AS targeted_campaign_ids,
    array_agg(h.campaign_type ORDER BY h.campaign) AS targeted_campaign_types,
    array_agg(h.start_day ORDER BY h.campaign) AS targeted_campaign_start_days,
    array_agg(h.end_day ORDER BY h.campaign) AS targeted_campaign_end_days,
    count(*)::integer AS targeted_campaign_count
FROM analytics.enrich_transaction_context AS k
JOIN analytics.enrich_campaign_households AS h
  ON h.household_key = k.household_key
 AND k.day BETWEEN h.start_day AND h.end_day
GROUP BY k.household_key, k.day, k.product_id;

CREATE UNIQUE INDEX enrich_active_campaign_matches_key
    ON analytics.enrich_active_campaign_matches (household_key, day, product_id);

-- Campaign-active product weeks are independent of observed purchasing. This
-- is the conservative exclusion label for the store-level weekly model: a
-- week remains campaign-exposed even when no targeted household bought the
-- product. Campaign effect estimation itself needs a household-level design.
CREATE MATERIALIZED VIEW analytics.enrich_campaign_product_weeks AS
WITH day_week AS (
    SELECT
        t.day,
        min(t.week_no) AS week_no
    FROM raw.transactions AS t
    GROUP BY t.day
), matches AS (
    SELECT DISTINCT
        cp.product_id,
        dw.week_no,
        cp.campaign
    FROM analytics.enrich_campaign_coupon_products AS cp
    JOIN raw.campaign_desc AS cd USING (campaign)
    JOIN day_week AS dw
      ON dw.day BETWEEN cd.start_day AND cd.end_day
)
SELECT
    product_id,
    week_no,
    array_agg(campaign ORDER BY campaign) AS active_campaign_ids,
    count(*)::integer AS active_campaign_count
FROM matches
GROUP BY product_id, week_no;

CREATE UNIQUE INDEX enrich_campaign_product_weeks_key
    ON analytics.enrich_campaign_product_weeks (product_id, week_no);

-- Stronger campaign/coupon exposure: targeted household + active dates +
-- purchased product supported by at least one campaign coupon.
CREATE MATERIALIZED VIEW analytics.enrich_coupon_campaign_matches AS
WITH matches AS (
    SELECT DISTINCT
        k.household_key,
        k.day,
        k.product_id,
        h.campaign,
        h.campaign_type,
        cp.coupon_upc
    FROM analytics.enrich_transaction_context AS k
    JOIN analytics.enrich_campaign_households AS h
      ON h.household_key = k.household_key
     AND k.day BETWEEN h.start_day AND h.end_day
    JOIN analytics.enrich_campaign_coupon_products AS cp
      ON cp.campaign = h.campaign
     AND cp.product_id = k.product_id
)
SELECT
    household_key,
    day,
    product_id,
    array_agg(DISTINCT campaign ORDER BY campaign) AS eligible_campaign_ids,
    array_agg(DISTINCT campaign_type ORDER BY campaign_type) AS eligible_campaign_types,
    array_agg(DISTINCT coupon_upc ORDER BY coupon_upc) AS eligible_coupon_upcs,
    jsonb_agg(
        jsonb_build_object(
            'campaign_id', campaign,
            'campaign_type', campaign_type,
            'coupon_upc', coupon_upc
        )
        ORDER BY campaign, coupon_upc
    ) AS eligible_campaign_coupon_matches,
    count(DISTINCT campaign)::integer AS eligible_campaign_count,
    count(DISTINCT coupon_upc)::integer AS eligible_coupon_count
FROM matches
GROUP BY household_key, day, product_id;

CREATE UNIQUE INDEX enrich_coupon_campaign_matches_key
    ON analytics.enrich_coupon_campaign_matches (household_key, day, product_id);

-- Candidate transaction contexts for every redemption event. The window
-- counts quantify whether a redemption can be assigned confidently.
CREATE MATERIALIZED VIEW analytics.enrich_redemption_event_candidates AS
WITH candidates AS (
    SELECT
        r.household_key,
        r.day,
        r.coupon_upc,
        r.campaign,
        k.product_id,
        k.transaction_line_count,
        k.coupon_discount_line_count
    FROM raw.coupon_redempt AS r
    JOIN analytics.enrich_campaign_coupon_products AS cp
      ON cp.campaign = r.campaign
     AND cp.coupon_upc = r.coupon_upc
    JOIN analytics.enrich_transaction_context AS k
      ON k.household_key = r.household_key
     AND k.day = r.day
     AND k.product_id = cp.product_id
)
SELECT
    c.*,
    count(*) OVER redemption_event AS candidate_product_count,
    sum(c.transaction_line_count) OVER redemption_event AS candidate_line_count,
    sum(c.coupon_discount_line_count) OVER redemption_event AS discounted_candidate_line_count
FROM candidates AS c
WINDOW redemption_event AS (
    PARTITION BY c.household_key, c.day, c.coupon_upc, c.campaign
);

CREATE INDEX enrich_redemption_event_candidates_context
    ON analytics.enrich_redemption_event_candidates (household_key, day, product_id);

CREATE MATERIALIZED VIEW analytics.enrich_redemption_matches AS
WITH distinct_candidates AS (
    SELECT DISTINCT
        household_key,
        day,
        product_id,
        coupon_upc,
        campaign,
        candidate_product_count,
        candidate_line_count,
        discounted_candidate_line_count,
        coupon_discount_line_count
    FROM analytics.enrich_redemption_event_candidates
)
SELECT
    household_key,
    day,
    product_id,
    array_agg(DISTINCT coupon_upc ORDER BY coupon_upc) AS possible_redeemed_coupon_upcs,
    array_agg(DISTINCT campaign ORDER BY campaign) AS possible_redemption_campaign_ids,
    jsonb_agg(
        jsonb_build_object(
            'coupon_upc', coupon_upc,
            'campaign_id', campaign,
            'candidate_products', candidate_product_count,
            'candidate_lines', candidate_line_count,
            'discounted_candidate_lines', discounted_candidate_line_count
        )
        ORDER BY campaign, coupon_upc
    ) AS possible_redemption_matches,
    count(DISTINCT (coupon_upc, campaign))::integer AS candidate_redemption_count,
    max(candidate_product_count)::integer AS max_candidate_product_count,
    max(candidate_line_count)::integer AS max_candidate_line_count,
    bool_or(candidate_line_count = 1) AS has_single_line_redemption_match,
    bool_or(
        discounted_candidate_line_count = 1
        AND coupon_discount_line_count > 0
    ) AS has_single_discount_redemption_match,
    bool_or(candidate_line_count > 1) AS has_ambiguous_redemption_match
FROM distinct_candidates
GROUP BY household_key, day, product_id;

CREATE UNIQUE INDEX enrich_redemption_matches_key
    ON analytics.enrich_redemption_matches (household_key, day, product_id);
