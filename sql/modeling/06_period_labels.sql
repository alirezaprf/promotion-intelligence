-- Consecutive media-promotion weeks form one episode. Episodes are scoped to a
-- product-store pair and are later kept intact when chronological folds are built.
CREATE MATERIALIZED VIEW analytics.model_media_episodes AS
WITH promo_weeks AS (
    SELECT product_id, store_id, week_no
    FROM analytics.modeling_panel
    WHERE media_state = 'MEDIA_PROMO'
), with_previous AS (
    SELECT
        product_id,
        store_id,
        week_no,
        lag(week_no) OVER (
            PARTITION BY product_id, store_id ORDER BY week_no
        ) AS previous_promo_week
    FROM promo_weeks
), numbered AS (
    SELECT
        product_id,
        store_id,
        week_no,
        sum(
            CASE
                WHEN previous_promo_week = week_no - 1 THEN 0
                ELSE 1
            END
        ) OVER (
            PARTITION BY product_id, store_id ORDER BY week_no
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) AS episode_number
    FROM with_previous
)
SELECT
    product_id,
    store_id,
    episode_number,
    min(week_no) AS episode_start_week,
    max(week_no) AS episode_end_week,
    count(*)::integer AS episode_duration_weeks,
    concat(
        product_id::text,
        ':',
        store_id::text,
        ':',
        min(week_no)::text
    ) AS media_episode_id
FROM numbered
GROUP BY product_id, store_id, episode_number;

CREATE UNIQUE INDEX model_media_episodes_key
    ON analytics.model_media_episodes (product_id, store_id, episode_number);
CREATE UNIQUE INDEX model_media_episodes_id
    ON analytics.model_media_episodes (media_episode_id);
CREATE INDEX model_media_episodes_lookup
    ON analytics.model_media_episodes (
        product_id, store_id, episode_start_week, episode_end_week
    );

CREATE MATERIALIZED VIEW analytics.modeling_panel_labeled AS
WITH period_context AS (
    SELECT
        p.*,
        episode.media_episode_id,
        episode.episode_start_week AS media_episode_start_week,
        episode.episode_end_week AS media_episode_end_week,
        episode.episode_duration_weeks AS media_episode_duration_weeks,
        (
            p.media_state <> 'MEDIA_PROMO'
            AND coalesce(media_previous_1.has_display, false)
                OR p.media_state <> 'MEDIA_PROMO'
                   AND coalesce(media_previous_1.has_mailer, false)
        ) AS is_media_washout_1w,
        (
            p.media_state <> 'MEDIA_PROMO'
            AND (
                coalesce(media_previous_1.has_display, false)
                OR coalesce(media_previous_1.has_mailer, false)
                OR coalesce(media_previous_2.has_display, false)
                OR coalesce(media_previous_2.has_mailer, false)
            )
        ) AS is_media_washout_2w,
        (
            NOT p.campaign_coupon_active
            AND campaign_previous_1.product_id IS NOT NULL
        ) AS is_campaign_washout_1w,
        (
            NOT p.campaign_coupon_active
            AND (
                campaign_previous_1.product_id IS NOT NULL
                OR campaign_previous_2.product_id IS NOT NULL
            )
        ) AS is_campaign_washout_2w
    FROM analytics.modeling_panel AS p
    LEFT JOIN analytics.model_media_episodes AS episode
      ON episode.product_id = p.product_id
     AND episode.store_id = p.store_id
     AND p.week_no BETWEEN episode.episode_start_week AND episode.episode_end_week
     AND p.media_state = 'MEDIA_PROMO'
    LEFT JOIN analytics.model_media_events AS media_previous_1
      ON media_previous_1.product_id = p.product_id
     AND media_previous_1.store_id = p.store_id
     AND media_previous_1.week_no = p.week_no - 1
    LEFT JOIN analytics.model_media_events AS media_previous_2
      ON media_previous_2.product_id = p.product_id
     AND media_previous_2.store_id = p.store_id
     AND media_previous_2.week_no = p.week_no - 2
    LEFT JOIN analytics.enrich_campaign_product_weeks AS campaign_previous_1
      ON campaign_previous_1.product_id = p.product_id
     AND campaign_previous_1.week_no = p.week_no - 1
    LEFT JOIN analytics.enrich_campaign_product_weeks AS campaign_previous_2
      ON campaign_previous_2.product_id = p.product_id
     AND campaign_previous_2.week_no = p.week_no - 2
), washout AS (
    SELECT
        period_context.*,
        (is_media_washout_1w OR is_campaign_washout_1w) AS is_washout_1w,
        (is_media_washout_2w OR is_campaign_washout_2w) AS is_washout_2w
    FROM period_context
)
SELECT
    washout.*,
    (
        pre_washout_normal_eligible
        AND NOT is_washout_1w
    ) AS normal_demand_eligible_1w,
    (
        pre_washout_normal_eligible
        AND NOT is_washout_2w
    ) AS normal_demand_eligible_2w,
    (
        media_state = 'MEDIA_PROMO'
        AND campaign_coupon_active
    ) AS media_campaign_overlap,
    (
        media_state = 'MEDIA_PROMO'
        AND (
            has_retail_discount
            OR has_transaction_coupon_discount
            OR has_coupon_match_discount
        )
    ) AS media_discount_overlap,
    CASE
        WHEN NOT store_observed_this_week THEN 'UNOBSERVED_TARGET'
        WHEN media_state = 'UNKNOWN' THEN 'UNKNOWN_MEDIA'
        WHEN media_state = 'MEDIA_PROMO' THEN 'MEDIA_PROMO'
        WHEN campaign_coupon_active THEN 'COUPON_CAMPAIGN_CONTAMINATION'
        WHEN has_retail_discount
          OR has_transaction_coupon_discount
          OR has_coupon_match_discount THEN 'DISCOUNT_CONTAMINATION'
        WHEN is_washout_2w THEN 'WASHOUT'
        WHEN pre_washout_normal_eligible THEN 'NORMAL'
        ELSE 'OTHER_EXCLUDED'
    END AS period_label_2w
FROM washout;

CREATE UNIQUE INDEX modeling_panel_labeled_key
    ON analytics.modeling_panel_labeled (product_id, store_id, week_no);
CREATE INDEX modeling_panel_labeled_training
    ON analytics.modeling_panel_labeled (week_no, normal_demand_eligible_2w);
CREATE INDEX modeling_panel_labeled_period
    ON analytics.modeling_panel_labeled (period_label_2w, week_no);

COMMENT ON MATERIALIZED VIEW analytics.modeling_panel_labeled IS
    'Step-2 panel with contiguous media episodes and past-only 1/2-week washout labels. No model features, folds, predictions, or training.';
