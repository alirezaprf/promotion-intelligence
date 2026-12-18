CREATE TABLE analytics.model_all_product_wma8_config AS
SELECT * FROM pg_temp.all_product_wma8_config;

-- This is an observed-row panel. Missing product-weeks are deliberately not
-- manufactured or zero-filled because absence is ambiguous in this dataset.
CREATE MATERIALIZED VIEW analytics.model_all_product_week_periods AS
WITH product_week AS (
    SELECT
        transaction.product_id,
        transaction.week_no,
        min(transaction.department) AS department,
        min(transaction.commodity_desc) AS commodity_desc,
        min(transaction.sub_commodity_desc) AS sub_commodity_desc,
        sum(transaction.sales_value)::double precision AS actual_sales,
        sum(transaction.quantity)::double precision AS actual_units,
        count(DISTINCT transaction.store_id)::integer AS stores_with_sales,
        bool_or(transaction.media_promo) AS has_recorded_media_on_sales,
        bool_or(transaction.campaign_coupon_promo) AS has_coupon_campaign_signal,
        bool_or(transaction.has_retail_discount) AS has_retail_discount,
        bool_or(transaction.has_transaction_coupon_discount)
            AS has_transaction_coupon_discount,
        bool_or(transaction.has_coupon_match_discount)
            AS has_coupon_match_discount,
        bool_or(transaction.any_recorded_promo) AS has_any_promotion_signal
    FROM analytics.transactions_enriched AS transaction
    GROUP BY transaction.product_id, transaction.week_no
), media AS (
    SELECT
        event.product_id,
        event.week_no,
        true AS has_recorded_media_context
    FROM analytics.enrich_media_matches AS event
    WHERE event.has_display OR event.has_mailer
    GROUP BY event.product_id, event.week_no
), classified AS (
    SELECT
        product_week.*,
        coalesce(media.has_recorded_media_context, false)
            AS has_recorded_media_context,
        (
            product_week.has_any_promotion_signal
            OR coalesce(media.has_recorded_media_context, false)
        ) AS is_promotion
    FROM product_week
    LEFT JOIN media USING (product_id, week_no)
), prior_promotion AS (
    SELECT
        classified.*,
        max(classified.week_no) FILTER (WHERE classified.is_promotion) OVER (
            PARTITION BY classified.product_id
            ORDER BY classified.week_no
            ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        )::integer AS latest_prior_promotion_week
    FROM classified
), labeled AS (
    SELECT
        prior_promotion.*,
        (
            NOT prior_promotion.is_promotion
            -- Weeks before the first promotion are eligible history.
            AND prior_promotion.latest_prior_promotion_week IS NOT NULL
            AND prior_promotion.latest_prior_promotion_week >=
                prior_promotion.week_no - config.washout_weeks
        ) AS is_washout
    FROM prior_promotion
    CROSS JOIN analytics.model_all_product_wma8_config AS config
)
SELECT
    labeled.*,
    (NOT labeled.is_promotion AND NOT labeled.is_washout) AS is_normal,
    CASE
        WHEN labeled.is_promotion THEN 'PROMOTION'
        WHEN labeled.is_washout THEN 'WASHOUT'
        ELSE 'NORMAL'
    END::text AS period_status
FROM labeled;

CREATE UNIQUE INDEX model_all_product_week_periods_key
    ON analytics.model_all_product_week_periods (product_id, week_no);
CREATE INDEX model_all_product_week_periods_history
    ON analytics.model_all_product_week_periods
    (product_id, is_normal, week_no DESC);

-- Whole-dataset metadata only. These fields are not prediction inputs because
-- they may include weeks after a target; they let downstream agents distinguish
-- "not yet observed" from "never observed anywhere in the available data".
CREATE MATERIALIZED VIEW analytics.model_all_product_history_flags AS
SELECT
    period.product_id,
    count(*)::integer AS all_observed_product_weeks,
    count(*) FILTER (WHERE period.is_normal)::integer
        AS all_observed_normal_weeks,
    count(*) FILTER (
        WHERE period.is_normal AND period.actual_sales > 0
    )::integer AS all_observed_positive_normal_weeks,
    (count(*) FILTER (WHERE period.is_normal) = 0)
        AS has_no_normal_week_in_observed_data,
    (
        count(*) FILTER (WHERE period.is_normal) > 0
        AND count(*) FILTER (
            WHERE period.is_normal AND period.actual_sales > 0
        ) = 0
    ) AS has_normal_weeks_but_no_positive_sales_in_observed_data
FROM analytics.model_all_product_week_periods AS period
GROUP BY period.product_id;

CREATE UNIQUE INDEX model_all_product_history_flags_key
    ON analytics.model_all_product_history_flags (product_id);

-- Every recorded media product-week is retained, including rows for which no
-- counterfactual can be produced. Counts describe all strictly prior history.
CREATE MATERIALIZED VIEW analytics.model_all_product_media_targets AS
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
)
SELECT
    media.product_id,
    media.week_no,
    period.department,
    period.commodity_desc,
    period.sub_commodity_desc,
    media.recorded_media_stores,
    media.has_display,
    media.has_mailer,
    coalesce(media.active_media_codes, ARRAY[]::text[]) AS active_media_codes,
    period.actual_sales,
    period.actual_units,
    period.stores_with_sales,
    flags.all_observed_product_weeks,
    flags.all_observed_normal_weeks,
    flags.all_observed_positive_normal_weeks,
    flags.has_no_normal_week_in_observed_data,
    flags.has_normal_weeks_but_no_positive_sales_in_observed_data,
    history.prior_normal_week_count,
    history.prior_positive_normal_week_count,
    history.first_positive_normal_week,
    history.latest_positive_normal_week
FROM media
JOIN analytics.model_all_product_week_periods AS period
  USING (product_id, week_no)
JOIN analytics.model_all_product_history_flags AS flags USING (product_id)
LEFT JOIN LATERAL (
    SELECT
        count(*)::integer AS prior_normal_week_count,
        count(*) FILTER (WHERE prior.actual_sales > 0)::integer
            AS prior_positive_normal_week_count,
        min(prior.week_no) FILTER (WHERE prior.actual_sales > 0)::integer
            AS first_positive_normal_week,
        max(prior.week_no) FILTER (WHERE prior.actual_sales > 0)::integer
            AS latest_positive_normal_week
    FROM analytics.model_all_product_week_periods AS prior
    WHERE prior.product_id = media.product_id
      AND prior.week_no < media.week_no
      AND prior.is_normal
) AS history ON true;

CREATE UNIQUE INDEX model_all_product_media_targets_key
    ON analytics.model_all_product_media_targets (product_id, week_no);
