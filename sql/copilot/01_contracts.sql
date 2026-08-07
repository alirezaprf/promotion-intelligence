-- Descriptive-only semantic layer for the local copilot.
-- Most contracts expose observed facts. Two reviewed diagnostic contracts add
-- forecasted media counterfactuals and potential cannibalization; neither is a
-- proven causal effect, profit, or ROI calculation.

DROP MATERIALIZED VIEW IF EXISTS analytics.copilot_potential_cannibalization;
DROP MATERIALIZED VIEW IF EXISTS analytics.copilot_campaign_performance;
DROP MATERIALIZED VIEW IF EXISTS analytics.copilot_promotion_lifecycle;
DROP TABLE IF EXISTS analytics.copilot_subcommodity_margins;

DROP MATERIALIZED VIEW IF EXISTS analytics.copilot_data_overview;
DROP MATERIALIZED VIEW IF EXISTS analytics.copilot_demographic_week_sales;
DROP MATERIALIZED VIEW IF EXISTS analytics.copilot_coupon_campaign_summary;
DROP MATERIALIZED VIEW IF EXISTS analytics.copilot_media_episode_summary;
DROP MATERIALIZED VIEW IF EXISTS analytics.copilot_media_episode_weeks;
DROP MATERIALIZED VIEW IF EXISTS analytics.copilot_media_product_week;
DROP MATERIALIZED VIEW IF EXISTS analytics.copilot_hierarchy_week_sales;
DROP MATERIALIZED VIEW IF EXISTS analytics.copilot_store_week_sales;
DROP MATERIALIZED VIEW IF EXISTS analytics.copilot_product_week_sales;
DROP MATERIALIZED VIEW IF EXISTS analytics.copilot_product_catalog;

CREATE MATERIALIZED VIEW analytics.copilot_product_catalog AS
SELECT
    product.product_id,
    product.manufacturer,
    product.department,
    product.brand,
    product.commodity_desc,
    product.sub_commodity_desc,
    product.curr_size_of_product,
    concat_ws(
        ' > ',
        product.department,
        product.commodity_desc,
        product.sub_commodity_desc
    ) AS hierarchy_path
FROM raw.product AS product;

CREATE UNIQUE INDEX copilot_product_catalog_key
    ON analytics.copilot_product_catalog (product_id);
CREATE INDEX copilot_product_catalog_hierarchy
    ON analytics.copilot_product_catalog (
        department, commodity_desc, sub_commodity_desc
    );

CREATE MATERIALIZED VIEW analytics.copilot_product_week_sales AS
SELECT
    transaction.product_id,
    transaction.week_no,
    min(transaction.department) AS department,
    min(transaction.commodity_desc) AS commodity_desc,
    min(transaction.sub_commodity_desc) AS sub_commodity_desc,
    sum(transaction.sales_value) AS sales_value,
    sum(transaction.quantity) AS units,
    -sum(transaction.retail_disc) AS retail_discount_value,
    -sum(transaction.coupon_disc) AS coupon_discount_value,
    -sum(transaction.coupon_match_disc) AS coupon_match_discount_value,
    count(*)::integer AS transaction_lines,
    count(DISTINCT transaction.household_key)::integer AS households,
    count(DISTINCT transaction.basket_id)::integer AS baskets,
    count(DISTINCT transaction.store_id)::integer AS stores_with_sales,
    sum(transaction.sales_value) FILTER (
        WHERE transaction.media_promo
    ) AS sales_on_recorded_media_lines,
    count(*) FILTER (
        WHERE transaction.media_promo
    )::integer AS recorded_media_transaction_lines,
    bool_or(transaction.media_promo) AS has_recorded_media_on_sales,
    bool_or(transaction.campaign_coupon_promo)
        AS has_eligible_coupon_campaign_purchase,
    bool_or(transaction.has_retail_discount) AS has_retail_discount,
    bool_or(transaction.has_transaction_coupon_discount)
        AS has_transaction_coupon_discount,
    bool_or(transaction.has_coupon_match_discount)
        AS has_coupon_match_discount,
    'OBSERVED_TRANSACTION_SALES'::text AS analysis_status
FROM analytics.transactions_enriched AS transaction
GROUP BY transaction.product_id, transaction.week_no;

CREATE UNIQUE INDEX copilot_product_week_sales_key
    ON analytics.copilot_product_week_sales (product_id, week_no);
CREATE INDEX copilot_product_week_sales_week
    ON analytics.copilot_product_week_sales (week_no);
CREATE INDEX copilot_product_week_sales_hierarchy
    ON analytics.copilot_product_week_sales (
        department, commodity_desc, sub_commodity_desc, week_no
    );

CREATE MATERIALIZED VIEW analytics.copilot_store_week_sales AS
SELECT
    transaction.store_id,
    transaction.week_no,
    sum(transaction.sales_value) AS sales_value,
    sum(transaction.quantity) AS units,
    -sum(transaction.retail_disc) AS retail_discount_value,
    -sum(transaction.coupon_disc) AS coupon_discount_value,
    -sum(transaction.coupon_match_disc) AS coupon_match_discount_value,
    count(*)::integer AS transaction_lines,
    count(DISTINCT transaction.product_id)::integer AS products_sold,
    count(DISTINCT transaction.household_key)::integer AS households,
    count(DISTINCT transaction.basket_id)::integer AS baskets,
    sum(transaction.sales_value) FILTER (
        WHERE transaction.media_promo
    ) AS sales_on_recorded_media_lines,
    count(DISTINCT transaction.product_id) FILTER (
        WHERE transaction.media_promo
    )::integer AS products_with_recorded_media_sales,
    'OBSERVED_TRANSACTION_SALES'::text AS analysis_status
FROM analytics.transactions_enriched AS transaction
GROUP BY transaction.store_id, transaction.week_no;

CREATE UNIQUE INDEX copilot_store_week_sales_key
    ON analytics.copilot_store_week_sales (store_id, week_no);
CREATE INDEX copilot_store_week_sales_week
    ON analytics.copilot_store_week_sales (week_no);

CREATE MATERIALIZED VIEW analytics.copilot_hierarchy_week_sales AS
SELECT
    transaction.department,
    transaction.commodity_desc,
    transaction.sub_commodity_desc,
    transaction.week_no,
    sum(transaction.sales_value) AS sales_value,
    sum(transaction.quantity) AS units,
    -sum(transaction.retail_disc) AS retail_discount_value,
    -sum(transaction.coupon_disc) AS coupon_discount_value,
    -sum(transaction.coupon_match_disc) AS coupon_match_discount_value,
    count(*)::integer AS transaction_lines,
    count(DISTINCT transaction.product_id)::integer AS products_sold,
    count(DISTINCT transaction.household_key)::integer AS households,
    count(DISTINCT transaction.basket_id)::integer AS baskets,
    count(DISTINCT transaction.store_id)::integer AS stores_with_sales,
    sum(transaction.sales_value) FILTER (
        WHERE transaction.media_promo
    ) AS sales_on_recorded_media_lines,
    'OBSERVED_TRANSACTION_SALES'::text AS analysis_status
FROM analytics.transactions_enriched AS transaction
WHERE transaction.department IS NOT NULL
  AND transaction.commodity_desc IS NOT NULL
  AND transaction.sub_commodity_desc IS NOT NULL
GROUP BY
    transaction.department,
    transaction.commodity_desc,
    transaction.sub_commodity_desc,
    transaction.week_no;

CREATE UNIQUE INDEX copilot_hierarchy_week_sales_key
    ON analytics.copilot_hierarchy_week_sales (
        department, commodity_desc, sub_commodity_desc, week_no
    );
CREATE INDEX copilot_hierarchy_week_sales_week
    ON analytics.copilot_hierarchy_week_sales (week_no);

-- Media scope is conservative: enrich_media_matches contains recorded media
-- contexts that also have an observed product-store-week sales key.
CREATE MATERIALIZED VIEW analytics.copilot_media_product_week AS
WITH media AS (
    SELECT
        event.product_id,
        event.week_no,
        count(DISTINCT event.store_id)::integer AS recorded_media_stores,
        bool_or(event.has_display) AS has_display,
        bool_or(event.has_mailer) AS has_mailer,
        array_agg(DISTINCT code ORDER BY code) FILTER (
            WHERE code IS NOT NULL AND trim(code) <> '0'
        ) AS active_media_codes
    FROM analytics.enrich_media_matches AS event
    LEFT JOIN LATERAL unnest(
        array_cat(event.display_codes::text[], event.mailer_codes::text[])
    ) AS code ON true
    WHERE event.has_display OR event.has_mailer
    GROUP BY event.product_id, event.week_no
), promoted_sales AS (
    SELECT
        event.product_id,
        event.week_no,
        sum(sales.sales) AS sales_value_in_recorded_media_stores,
        sum(sales.units) AS units_in_recorded_media_stores
    FROM analytics.enrich_media_matches AS event
    JOIN analytics.sales_weekly AS sales
      USING (product_id, store_id, week_no)
    WHERE event.has_display OR event.has_mailer
    GROUP BY event.product_id, event.week_no
)
SELECT
    media.product_id,
    media.week_no,
    catalog.department,
    catalog.commodity_desc,
    catalog.sub_commodity_desc,
    media.recorded_media_stores,
    media.has_display,
    media.has_mailer,
    coalesce(media.active_media_codes, ARRAY[]::text[]) AS active_media_codes,
    product.sales_value AS total_product_sales_value,
    product.units AS total_product_units,
    product.stores_with_sales AS total_stores_with_sales,
    promoted.sales_value_in_recorded_media_stores,
    promoted.units_in_recorded_media_stores,
    'RECORDED_MEDIA_WITH_OBSERVED_SALES_CONTEXT_ONLY'::text AS coverage_status,
    'DESCRIPTIVE_RECORDED_MEDIA_NOT_CAUSAL'::text AS analysis_status
FROM media
JOIN analytics.copilot_product_catalog AS catalog USING (product_id)
LEFT JOIN analytics.copilot_product_week_sales AS product
  USING (product_id, week_no)
LEFT JOIN promoted_sales AS promoted USING (product_id, week_no);

CREATE UNIQUE INDEX copilot_media_product_week_key
    ON analytics.copilot_media_product_week (product_id, week_no);
CREATE INDEX copilot_media_product_week_hierarchy
    ON analytics.copilot_media_product_week (
        department, commodity_desc, sub_commodity_desc, week_no
    );

CREATE MATERIALIZED VIEW analytics.copilot_media_episode_weeks AS
WITH ordered AS (
    SELECT
        media.*,
        lag(media.week_no) OVER (
            PARTITION BY media.product_id ORDER BY media.week_no
        ) AS previous_media_week
    FROM analytics.copilot_media_product_week AS media
), marked AS (
    SELECT
        ordered.*,
        CASE
            WHEN ordered.previous_media_week = ordered.week_no - 1 THEN 0
            ELSE 1
        END AS episode_start
    FROM ordered
), grouped AS (
    SELECT
        marked.*,
        sum(marked.episode_start) OVER (
            PARTITION BY marked.product_id
            ORDER BY marked.week_no
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS episode_number
    FROM marked
), identified AS (
    SELECT
        grouped.*,
        min(grouped.week_no) OVER (
            PARTITION BY grouped.product_id, grouped.episode_number
        ) AS episode_start_week,
        max(grouped.week_no) OVER (
            PARTITION BY grouped.product_id, grouped.episode_number
        ) AS episode_end_week
    FROM grouped
)
SELECT
    concat(
        identified.product_id,
        ':MEDIA_OBS:',
        identified.episode_start_week
    ) AS media_episode_id,
    identified.product_id,
    identified.department,
    identified.commodity_desc,
    identified.sub_commodity_desc,
    identified.week_no,
    identified.episode_start_week,
    identified.episode_end_week,
    identified.episode_end_week - identified.episode_start_week + 1
        AS episode_weeks,
    identified.recorded_media_stores,
    identified.has_display,
    identified.has_mailer,
    identified.active_media_codes,
    identified.total_product_sales_value,
    identified.total_product_units,
    identified.total_stores_with_sales,
    identified.sales_value_in_recorded_media_stores,
    identified.units_in_recorded_media_stores,
    identified.coverage_status,
    identified.analysis_status
FROM identified;

CREATE UNIQUE INDEX copilot_media_episode_weeks_key
    ON analytics.copilot_media_episode_weeks (media_episode_id, week_no);

CREATE MATERIALIZED VIEW analytics.copilot_media_episode_summary AS
WITH episodes AS (
    SELECT
        media_episode_id,
        product_id,
        min(department) AS department,
        min(commodity_desc) AS commodity_desc,
        min(sub_commodity_desc) AS sub_commodity_desc,
        min(episode_start_week)::integer AS episode_start_week,
        max(episode_end_week)::integer AS episode_end_week,
        max(episode_weeks)::integer AS episode_weeks,
        max(recorded_media_stores)::integer AS maximum_recorded_media_stores,
        bool_or(has_display) AS has_display,
        bool_or(has_mailer) AS has_mailer,
        sum(total_product_sales_value) AS during_sales_value,
        sum(total_product_units) AS during_units,
        sum(sales_value_in_recorded_media_stores)
            AS during_sales_value_in_recorded_media_stores
    FROM analytics.copilot_media_episode_weeks
    GROUP BY media_episode_id, product_id
), compared AS (
    SELECT
        episode.*,
        pre_period.before_observed_weeks,
        pre_period.before_sales_value,
        pre_period.before_sales_value_per_week,
        pre_period.before_has_other_recorded_media,
        episode.during_sales_value / NULLIF(episode.episode_weeks, 0)
            AS during_sales_value_per_week,
        post_period.after_observed_weeks,
        post_period.after_sales_value,
        post_period.after_sales_value_per_week,
        post_period.after_has_other_recorded_media
    FROM episodes AS episode
    LEFT JOIN LATERAL (
        SELECT
            count(*)::integer AS before_observed_weeks,
            sum(sales.sales_value) AS before_sales_value,
            avg(sales.sales_value) AS before_sales_value_per_week,
            bool_or(sales.has_recorded_media_on_sales)
                AS before_has_other_recorded_media
        FROM analytics.copilot_product_week_sales AS sales
        WHERE sales.product_id = episode.product_id
          AND sales.week_no BETWEEN episode.episode_start_week - 4
                                AND episode.episode_start_week - 1
    ) AS pre_period ON true
    LEFT JOIN LATERAL (
        SELECT
            count(*)::integer AS after_observed_weeks,
            sum(sales.sales_value) AS after_sales_value,
            avg(sales.sales_value) AS after_sales_value_per_week,
            bool_or(sales.has_recorded_media_on_sales)
                AS after_has_other_recorded_media
        FROM analytics.copilot_product_week_sales AS sales
        WHERE sales.product_id = episode.product_id
          AND sales.week_no BETWEEN episode.episode_end_week + 1
                                AND episode.episode_end_week + 2
    ) AS post_period ON true
)
SELECT
    compared.*,
    compared.during_sales_value_per_week
        - compared.before_sales_value_per_week
        AS observed_weekly_sales_change_value,
    (
        compared.during_sales_value_per_week
        - compared.before_sales_value_per_week
    ) / NULLIF(compared.before_sales_value_per_week, 0)
        AS observed_weekly_sales_change_pct,
    CASE
        WHEN compared.before_observed_weeks = 4 THEN 'FULL_4_WEEK_COVERAGE'
        WHEN compared.before_observed_weeks > 0 THEN 'PARTIAL_COVERAGE'
        ELSE 'NO_OBSERVED_SALES_WEEKS'
    END AS before_coverage_status,
    CASE
        WHEN compared.after_observed_weeks = 2 THEN 'FULL_2_WEEK_COVERAGE'
        WHEN compared.after_observed_weeks > 0 THEN 'PARTIAL_COVERAGE'
        ELSE 'NO_OBSERVED_SALES_WEEKS'
    END AS after_coverage_status,
    'Observed before/during/after comparison; not incremental or causal.'::text
        AS interpretation,
    'DESCRIPTIVE_RECORDED_MEDIA_NOT_CAUSAL'::text AS analysis_status
FROM compared;

CREATE UNIQUE INDEX copilot_media_episode_summary_key
    ON analytics.copilot_media_episode_summary (media_episode_id);
CREATE INDEX copilot_media_episode_summary_product
    ON analytics.copilot_media_episode_summary (product_id, episode_start_week);

CREATE MATERIALIZED VIEW analytics.copilot_coupon_campaign_summary AS
WITH redemption_candidate AS (
    SELECT
        candidate.household_key,
        candidate.day,
        candidate.coupon_upc,
        candidate.campaign,
        max(candidate.candidate_line_count)::integer AS candidate_lines,
        max(candidate.discounted_candidate_line_count)::integer
            AS discounted_candidate_lines,
        bool_or(
            candidate.candidate_line_count = 1
            OR (
                candidate.discounted_candidate_line_count = 1
                AND candidate.coupon_discount_line_count > 0
            )
        ) AS has_confident_match
    FROM analytics.enrich_redemption_event_candidates AS candidate
    GROUP BY
        candidate.household_key,
        candidate.day,
        candidate.coupon_upc,
        candidate.campaign
), redemption_event AS (
    SELECT
        redemption.household_key,
        redemption.day,
        redemption.coupon_upc,
        redemption.campaign,
        CASE
            WHEN candidate.has_confident_match THEN 'CONFIDENT'
            WHEN candidate.candidate_lines IS NOT NULL THEN 'AMBIGUOUS'
            ELSE 'UNMATCHED'
        END AS attribution_status
    FROM raw.coupon_redempt AS redemption
    LEFT JOIN redemption_candidate AS candidate
      USING (household_key, day, coupon_upc, campaign)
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
    CROSS JOIN LATERAL unnest(match.targeted_campaign_ids) AS expanded(campaign)
    GROUP BY expanded.campaign
), eligible AS (
    SELECT
        expanded.campaign,
        count(DISTINCT match.household_key)::integer
            AS eligible_product_purchasing_households,
        count(DISTINCT (match.household_key, match.day, match.product_id))::integer
            AS eligible_purchase_contexts
    FROM analytics.enrich_coupon_campaign_matches AS match
    CROSS JOIN LATERAL unnest(match.eligible_campaign_ids) AS expanded(campaign)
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
    FROM redemption_event AS event
    GROUP BY event.campaign
)
SELECT
    campaign.campaign,
    campaign.description AS campaign_desc,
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
    coalesce(eligible.eligible_purchase_contexts, 0)
        AS eligible_purchase_contexts,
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
        / NULLIF(targeted.targeted_households, 0) AS reached_household_rate,
    eligible.eligible_product_purchasing_households::double precision
        / NULLIF(targeted.targeted_households, 0)
        AS eligible_purchase_household_rate,
    redemption.confidently_redeeming_households::double precision
        / NULLIF(targeted.targeted_households, 0)
        AS confident_redemption_household_rate,
    CASE
        WHEN targeted.targeted_households IS NULL
          OR targeted.targeted_households = 0 THEN 'NO_TARGET_HOUSEHOLDS'
        WHEN redemption.redemption_events IS NULL THEN 'TARGETED_NO_REDEMPTIONS'
        WHEN redemption.ambiguous_redemption_events > 0
          OR redemption.unmatched_redemption_events > 0
            THEN 'REDEMPTIONS_WITH_ATTRIBUTION_WARNING'
        ELSE 'REDEMPTIONS_CONFIDENTLY_MATCHED'
    END AS funnel_status,
    'DESCRIPTIVE_COUPON_FUNNEL_NOT_CAUSAL'::text AS analysis_status
FROM raw.campaign_desc AS campaign
LEFT JOIN targeted USING (campaign)
LEFT JOIN coupon_scope USING (campaign)
LEFT JOIN reached USING (campaign)
LEFT JOIN eligible USING (campaign)
LEFT JOIN redemption USING (campaign);

CREATE UNIQUE INDEX copilot_coupon_campaign_summary_key
    ON analytics.copilot_coupon_campaign_summary (campaign);

CREATE MATERIALIZED VIEW analytics.copilot_demographic_week_sales AS
SELECT
    segment.segment_type,
    segment.segment_value,
    transaction.week_no,
    sum(transaction.sales_value) AS sales_value,
    sum(transaction.quantity) AS units,
    count(*)::integer AS transaction_lines,
    count(DISTINCT transaction.household_key)::integer AS households,
    count(DISTINCT transaction.basket_id)::integer AS baskets,
    'OBSERVED_HOUSEHOLD_TRANSACTIONS'::text AS analysis_status
FROM analytics.transactions_enriched AS transaction
CROSS JOIN LATERAL (
    VALUES
        ('age', transaction.age_desc),
        ('marital_status', transaction.marital_status_code),
        ('income', transaction.income_desc),
        ('homeowner', transaction.homeowner_desc),
        ('household_composition', transaction.hh_comp_desc),
        ('household_size', transaction.household_size_desc),
        ('children', transaction.kid_category_desc)
) AS segment(segment_type, segment_value)
WHERE segment.segment_value IS NOT NULL
GROUP BY segment.segment_type, segment.segment_value, transaction.week_no;

CREATE UNIQUE INDEX copilot_demographic_week_sales_key
    ON analytics.copilot_demographic_week_sales (
        segment_type, segment_value, week_no
    );

CREATE MATERIALIZED VIEW analytics.copilot_data_overview AS
WITH transaction_summary AS (
    SELECT
        count(*) AS transaction_lines,
        count(DISTINCT product_id) AS products_sold,
        count(DISTINCT store_id) AS stores,
        count(DISTINCT household_key) AS households,
        count(DISTINCT basket_id) AS baskets,
        min(day) AS first_day,
        max(day) AS last_day,
        min(week_no) AS first_week,
        max(week_no) AS last_week,
        sum(sales_value) AS sales_value,
        sum(quantity) AS units,
        count(*) FILTER (WHERE department IS NULL)
            AS lines_missing_product_hierarchy,
        count(*) FILTER (WHERE age_desc IS NULL)
            AS lines_missing_demographics
    FROM analytics.transactions_enriched
), catalog_summary AS (
    SELECT
        count(*) AS catalog_products,
        count(DISTINCT department) AS departments,
        count(DISTINCT commodity_desc) AS commodities,
        count(DISTINCT hierarchy_path) AS sub_commodity_paths
    FROM analytics.copilot_product_catalog
), media_summary AS (
    SELECT
        count(*) AS recorded_media_product_weeks,
        count(DISTINCT product_id) AS products_with_recorded_media,
        count(DISTINCT media_episode_id) AS recorded_media_episodes
    FROM analytics.copilot_media_episode_weeks
), coupon_summary AS (
    SELECT count(*) AS coupon_campaigns
    FROM analytics.copilot_coupon_campaign_summary
)
SELECT
    transaction_summary.*,
    catalog_summary.*,
    media_summary.*,
    coupon_summary.*,
    'Observed transaction coverage and descriptive program counts.'::text
        AS interpretation,
    'DESCRIPTIVE_DATASET_OVERVIEW'::text AS analysis_status
FROM transaction_summary
CROSS JOIN catalog_summary
CROSS JOIN media_summary
CROSS JOIN coupon_summary;

CREATE UNIQUE INDEX copilot_data_overview_singleton
    ON analytics.copilot_data_overview ((true));

CREATE MATERIALIZED VIEW analytics.copilot_campaign_performance AS
SELECT
    performance.media_episode_id,
    performance.product_id,
    performance.department,
    performance.commodity_desc,
    performance.sub_commodity_desc,
    performance.episode_start_week,
    performance.episode_end_week,
    performance.episode_weeks,
    performance.estimated_weeks,
    performance.estimate_coverage_rate,
    performance.estimate_coverage_status,
    performance.actual_sales_all_weeks,
    performance.actual_sales_comparable_weeks,
    performance.counterfactual_sales_comparable_weeks,
    performance.comparable_incremental_sales_value,
    performance.comparable_lift_pct,
    performance.full_episode_incremental_sales_value,
    performance.sales_verdict,
    performance.sales_based_better_without_media,
    performance.sparse_fallback_weeks,
    performance.has_no_normal_week_in_observed_data,
    performance.has_display,
    performance.has_mailer,
    performance.profit_status,
    performance.analysis_status,
    'Actual minus forecasted-without-media sales on estimable weeks. '
        'An episode verdict is available only with full week coverage.'::text
        AS interpretation
FROM analytics.model_all_product_media_episode_performance AS performance;

CREATE UNIQUE INDEX copilot_campaign_performance_key
    ON analytics.copilot_campaign_performance (media_episode_id);

CREATE MATERIALIZED VIEW analytics.copilot_potential_cannibalization AS
SELECT
    diagnostic.media_episode_id,
    diagnostic.product_id,
    diagnostic.department,
    diagnostic.commodity_desc,
    diagnostic.sub_commodity_desc,
    diagnostic.episode_start_week,
    diagnostic.episode_end_week,
    diagnostic.compared_weeks,
    diagnostic.full_product_coverage,
    diagnostic.full_category_coverage,
    diagnostic.has_overlapping_subcommodity_promotions,
    diagnostic.product_actual_sales,
    diagnostic.product_counterfactual_sales,
    diagnostic.product_incremental_sales_value,
    diagnostic.category_actual_sales,
    diagnostic.category_counterfactual_sales,
    diagnostic.category_incremental_sales_value,
    diagnostic.other_products_net_residual,
    diagnostic.potential_cannibalized_sales_value,
    diagnostic.potential_cannibalization_rate,
    diagnostic.cannibalization_status,
    diagnostic.causal_claim,
    diagnostic.analysis_status,
    'Potential cannibalization is max(product incremental minus sub-category '
        'incremental, 0). Independent forecast error or unavailable products '
        'can produce the same pattern; this does not prove switching.'::text
        AS interpretation
FROM analytics.model_all_product_episode_cannibalization AS diagnostic;

CREATE UNIQUE INDEX copilot_potential_cannibalization_key
    ON analytics.copilot_potential_cannibalization (media_episode_id);

DO $$
BEGIN
    IF (SELECT count(*) FROM analytics.copilot_data_overview) <> 1 THEN
        RAISE EXCEPTION 'Copilot data overview must contain exactly one row';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.copilot_media_episode_summary
        WHERE episode_end_week < episode_start_week
           OR episode_weeks <> episode_end_week - episode_start_week + 1
           OR before_observed_weeks > 4
           OR after_observed_weeks > 2
           OR analysis_status <> 'DESCRIPTIVE_RECORDED_MEDIA_NOT_CAUSAL'
    ) THEN
        RAISE EXCEPTION 'Invalid descriptive media episode contract';
    END IF;

    IF (SELECT sales_value FROM analytics.copilot_data_overview)
       IS DISTINCT FROM
       (SELECT sum(sales_value) FROM analytics.copilot_product_week_sales)
       OR (SELECT sales_value FROM analytics.copilot_data_overview)
       IS DISTINCT FROM
       (SELECT sum(sales_value) FROM analytics.copilot_store_week_sales)
       OR (SELECT sales_value FROM analytics.copilot_data_overview)
       IS DISTINCT FROM
       (SELECT sum(sales_value) FROM analytics.copilot_hierarchy_week_sales)
    THEN
        RAISE EXCEPTION 'Descriptive sales totals do not reconcile';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.copilot_coupon_campaign_summary
        WHERE reached_households > targeted_households
           OR eligible_product_purchasing_households > targeted_households
           OR confidently_redeeming_households > targeted_households
    ) THEN
        RAISE EXCEPTION 'Invalid descriptive coupon funnel counts';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.copilot_campaign_performance
        WHERE analysis_status
            <> 'FORECASTED_COUNTERFACTUAL_NOT_PROVEN_CAUSAL_EFFECT'
           OR (
               estimate_coverage_status <> 'FULL_COVERAGE'
               AND full_episode_incremental_sales_value IS NOT NULL
           )
    ) THEN
        RAISE EXCEPTION 'Invalid copilot campaign performance contract';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.copilot_potential_cannibalization
        WHERE causal_claim
           OR (
               cannibalization_status
                   <> 'ESTIMABLE_POTENTIAL_CANNIBALIZATION'
               AND potential_cannibalized_sales_value IS NOT NULL
           )
    ) THEN
        RAISE EXCEPTION 'Invalid copilot potential-cannibalization contract';
    END IF;

END $$;

ANALYZE analytics.copilot_product_catalog;
ANALYZE analytics.copilot_product_week_sales;
ANALYZE analytics.copilot_store_week_sales;
ANALYZE analytics.copilot_hierarchy_week_sales;
ANALYZE analytics.copilot_media_product_week;
ANALYZE analytics.copilot_media_episode_weeks;
ANALYZE analytics.copilot_media_episode_summary;
ANALYZE analytics.copilot_coupon_campaign_summary;
ANALYZE analytics.copilot_demographic_week_sales;
ANALYZE analytics.copilot_campaign_performance;
ANALYZE analytics.copilot_potential_cannibalization;
