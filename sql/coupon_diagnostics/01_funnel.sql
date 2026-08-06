CREATE MATERIALIZED VIEW analytics.model_coupon_redemption_events AS
WITH candidate AS (
    SELECT
        event.household_key,
        event.day,
        event.coupon_upc,
        event.campaign,
        max(event.candidate_product_count)::integer AS candidate_products,
        max(event.candidate_line_count)::integer AS candidate_lines,
        max(event.discounted_candidate_line_count)::integer
            AS discounted_candidate_lines,
        bool_or(
            event.candidate_line_count = 1
            OR (
                event.discounted_candidate_line_count = 1
                AND event.coupon_discount_line_count > 0
            )
        ) AS has_confident_match
    FROM analytics.enrich_redemption_event_candidates AS event
    GROUP BY event.household_key, event.day, event.coupon_upc, event.campaign
)
SELECT
    redemption.household_key,
    redemption.day,
    redemption.coupon_upc,
    redemption.campaign,
    candidate.candidate_products,
    candidate.candidate_lines,
    candidate.discounted_candidate_lines,
    CASE
        WHEN candidate.has_confident_match THEN 'CONFIDENT'
        WHEN candidate.candidate_lines IS NOT NULL THEN 'AMBIGUOUS'
        ELSE 'UNMATCHED'
    END AS attribution_status
FROM raw.coupon_redempt AS redemption
LEFT JOIN candidate USING (household_key, day, coupon_upc, campaign);

CREATE UNIQUE INDEX model_coupon_redemption_event_key
    ON analytics.model_coupon_redemption_events (
        household_key, day, coupon_upc, campaign
    );

CREATE MATERIALIZED VIEW analytics.model_coupon_campaign_funnel AS
WITH campaign AS (
    SELECT
        description AS campaign_desc,
        campaign,
        start_day,
        end_day
    FROM raw.campaign_desc
), targeted AS (
    SELECT
        household.campaign,
        min(household.campaign_type) AS campaign_type,
        count(DISTINCT household.household_key)::integer AS targeted_households
    FROM analytics.enrich_campaign_households AS household
    GROUP BY household.campaign
), coupon_scope AS (
    SELECT
        product.campaign,
        count(DISTINCT product.coupon_upc)::integer AS coupons,
        count(DISTINCT product.product_id)::integer AS coupon_eligible_products
    FROM analytics.enrich_campaign_coupon_products AS product
    GROUP BY product.campaign
), reached AS (
    SELECT
        expanded.campaign,
        count(DISTINCT match.household_key)::integer AS reached_households,
        count(DISTINCT (match.household_key, match.day))::integer
            AS reached_household_days
    FROM analytics.enrich_active_campaign_matches AS match
    CROSS JOIN LATERAL unnest(match.targeted_campaign_ids)
        AS expanded(campaign)
    GROUP BY expanded.campaign
), eligible AS (
    SELECT
        expanded.campaign,
        count(DISTINCT match.household_key)::integer
            AS eligible_product_purchasing_households,
        count(DISTINCT (match.household_key, match.day, match.product_id))::integer
            AS eligible_purchase_contexts
    FROM analytics.enrich_coupon_campaign_matches AS match
    CROSS JOIN LATERAL unnest(match.eligible_campaign_ids)
        AS expanded(campaign)
    GROUP BY expanded.campaign
), redemption AS (
    SELECT
        event.campaign,
        count(*)::integer AS redemption_events,
        count(DISTINCT event.household_key)::integer AS redeeming_households,
        count(*) FILTER (
            WHERE event.attribution_status = 'CONFIDENT'
        )::integer AS confident_redemption_events,
        count(*) FILTER (
            WHERE event.attribution_status = 'AMBIGUOUS'
        )::integer AS ambiguous_redemption_events,
        count(*) FILTER (
            WHERE event.attribution_status = 'UNMATCHED'
        )::integer AS unmatched_redemption_events,
        count(DISTINCT event.household_key) FILTER (
            WHERE event.attribution_status = 'CONFIDENT'
        )::integer AS confidently_redeeming_households
    FROM analytics.model_coupon_redemption_events AS event
    GROUP BY event.campaign
)
SELECT
    campaign.campaign,
    campaign.campaign_desc,
    targeted.campaign_type,
    campaign.start_day,
    campaign.end_day,
    campaign.end_day - campaign.start_day + 1 AS duration_days,
    coalesce(targeted.targeted_households, 0) AS targeted_households,
    coalesce(coupon_scope.coupons, 0) AS coupons,
    coalesce(coupon_scope.coupon_eligible_products, 0)
        AS coupon_eligible_products,
    coalesce(reached.reached_households, 0) AS reached_households,
    coalesce(reached.reached_household_days, 0) AS reached_household_days,
    coalesce(eligible.eligible_product_purchasing_households, 0)
        AS eligible_product_purchasing_households,
    coalesce(eligible.eligible_purchase_contexts, 0) AS eligible_purchase_contexts,
    coalesce(redemption.redemption_events, 0) AS redemption_events,
    coalesce(redemption.redeeming_households, 0) AS redeeming_households,
    coalesce(redemption.confident_redemption_events, 0)
        AS confident_redemption_events,
    coalesce(redemption.ambiguous_redemption_events, 0)
        AS ambiguous_redemption_events,
    coalesce(redemption.unmatched_redemption_events, 0)
        AS unmatched_redemption_events,
    coalesce(redemption.confidently_redeeming_households, 0)
        AS confidently_redeeming_households,
    reached.reached_households::double precision
        / nullif(targeted.targeted_households, 0) AS reached_household_rate,
    eligible.eligible_product_purchasing_households::double precision
        / nullif(targeted.targeted_households, 0) AS eligible_purchase_household_rate,
    redemption.confidently_redeeming_households::double precision
        / nullif(targeted.targeted_households, 0) AS confident_redemption_household_rate,
    CASE
        WHEN targeted.targeted_households IS NULL OR targeted.targeted_households = 0
            THEN 'NO_TARGET_HOUSEHOLDS'
        WHEN redemption.redemption_events IS NULL THEN 'TARGETED_NO_REDEMPTIONS'
        WHEN redemption.ambiguous_redemption_events > 0
          OR redemption.unmatched_redemption_events > 0
            THEN 'REDEMPTIONS_WITH_ATTRIBUTION_WARNING'
        ELSE 'REDEMPTIONS_CONFIDENTLY_MATCHED'
    END AS funnel_status,
    'DESCRIPTIVE_COUPON_FUNNEL_NOT_CAUSAL'::text AS analysis_status
FROM campaign
LEFT JOIN targeted USING (campaign)
LEFT JOIN coupon_scope USING (campaign)
LEFT JOIN reached USING (campaign)
LEFT JOIN eligible USING (campaign)
LEFT JOIN redemption USING (campaign);

CREATE UNIQUE INDEX model_coupon_campaign_funnel_key
    ON analytics.model_coupon_campaign_funnel (campaign);
