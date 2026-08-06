ALTER TABLE analytics.modeling_panel_validation
    ADD COLUMN media_episodes bigint,
    ADD COLUMN labeled_panel_rows bigint,
    ADD COLUMN media_washout_1w_rows bigint,
    ADD COLUMN media_washout_2w_rows bigint,
    ADD COLUMN campaign_washout_1w_rows bigint,
    ADD COLUMN campaign_washout_2w_rows bigint,
    ADD COLUMN washout_1w_rows bigint,
    ADD COLUMN washout_2w_rows bigint,
    ADD COLUMN normal_eligible_1w_rows bigint,
    ADD COLUMN normal_eligible_2w_rows bigint,
    ADD COLUMN media_campaign_overlap_rows bigint,
    ADD COLUMN media_discount_overlap_rows bigint;

UPDATE analytics.modeling_panel_validation
SET
    media_episodes = (
        SELECT count(*) FROM analytics.model_media_episodes
    ),
    labeled_panel_rows = (
        SELECT count(*) FROM analytics.modeling_panel_labeled
    ),
    media_washout_1w_rows = (
        SELECT count(*) FROM analytics.modeling_panel_labeled
        WHERE is_media_washout_1w
    ),
    media_washout_2w_rows = (
        SELECT count(*) FROM analytics.modeling_panel_labeled
        WHERE is_media_washout_2w
    ),
    campaign_washout_1w_rows = (
        SELECT count(*) FROM analytics.modeling_panel_labeled
        WHERE is_campaign_washout_1w
    ),
    campaign_washout_2w_rows = (
        SELECT count(*) FROM analytics.modeling_panel_labeled
        WHERE is_campaign_washout_2w
    ),
    washout_1w_rows = (
        SELECT count(*) FROM analytics.modeling_panel_labeled
        WHERE is_washout_1w
    ),
    washout_2w_rows = (
        SELECT count(*) FROM analytics.modeling_panel_labeled
        WHERE is_washout_2w
    ),
    normal_eligible_1w_rows = (
        SELECT count(*) FROM analytics.modeling_panel_labeled
        WHERE normal_demand_eligible_1w
    ),
    normal_eligible_2w_rows = (
        SELECT count(*) FROM analytics.modeling_panel_labeled
        WHERE normal_demand_eligible_2w
    ),
    media_campaign_overlap_rows = (
        SELECT count(*) FROM analytics.modeling_panel_labeled
        WHERE media_campaign_overlap
    ),
    media_discount_overlap_rows = (
        SELECT count(*) FROM analytics.modeling_panel_labeled
        WHERE media_discount_overlap
    );

DO $$
DECLARE
    audit analytics.modeling_panel_validation%ROWTYPE;
BEGIN
    SELECT * INTO STRICT audit FROM analytics.modeling_panel_validation;

    IF audit.panel_rows <> audit.labeled_panel_rows THEN
        RAISE EXCEPTION 'Period labeling changed panel grain: % versus %',
            audit.panel_rows, audit.labeled_panel_rows;
    END IF;

    IF EXISTS (
        SELECT 1 FROM analytics.modeling_panel_labeled
        WHERE media_state = 'MEDIA_PROMO' AND media_episode_id IS NULL
    ) OR EXISTS (
        SELECT 1 FROM analytics.modeling_panel_labeled
        WHERE media_state <> 'MEDIA_PROMO' AND media_episode_id IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'Media episode assignment invariant failed';
    END IF;

    IF EXISTS (
        SELECT 1 FROM analytics.modeling_panel_labeled
        WHERE is_washout_1w AND NOT is_washout_2w
    ) THEN
        RAISE EXCEPTION 'One-week washout is not a subset of two-week washout';
    END IF;

    IF EXISTS (
        SELECT 1 FROM analytics.modeling_panel_labeled
        WHERE normal_demand_eligible_2w
          AND (
              NOT normal_demand_eligible_1w
              OR media_state <> 'NO_MEDIA'
              OR campaign_coupon_active
              OR has_retail_discount
              OR has_transaction_coupon_discount
              OR has_coupon_match_discount
              OR is_washout_2w
              OR sales IS NULL
          )
    ) THEN
        RAISE EXCEPTION 'Invalid row entered two-week normal-demand eligibility';
    END IF;

    IF EXISTS (
        SELECT 1 FROM analytics.modeling_panel_labeled
        WHERE period_label_2w = 'NORMAL' AND NOT normal_demand_eligible_2w
    ) THEN
        RAISE EXCEPTION 'NORMAL period label disagrees with eligibility';
    END IF;

    -- A promotion at an entity boundary must not silently lose observable
    -- washout weeks. Weeks beyond max_week are intentionally out of scope.
    IF EXISTS (
        SELECT 1
        FROM analytics.model_media_events AS promotion
        CROSS JOIN analytics.modeling_panel_config AS cfg
        CROSS JOIN LATERAL generate_series(
            promotion.week_no + 1,
            least(promotion.week_no + 2, cfg.max_week)
        ) AS washout_week(week_no)
        JOIN analytics.model_store_active_weeks AS store_week
          ON store_week.store_id = promotion.store_id
         AND store_week.week_no = washout_week.week_no
        LEFT JOIN analytics.model_panel_keys AS panel_key
          ON panel_key.product_id = promotion.product_id
         AND panel_key.store_id = promotion.store_id
         AND panel_key.week_no = washout_week.week_no
        WHERE panel_key.product_id IS NULL
    ) THEN
        RAISE EXCEPTION 'Observable post-promotion washout week is missing';
    END IF;
END $$;

ANALYZE analytics.model_media_episodes;
ANALYZE analytics.modeling_panel_labeled;
