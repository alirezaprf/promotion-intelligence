CREATE TABLE analytics.model_coupon_diagnostic_validation AS
SELECT
    (SELECT count(*) FROM analytics.model_coupon_campaign_funnel) AS campaigns,
    (SELECT count(*) FROM analytics.model_coupon_redemption_events)
        AS redemption_events,
    (SELECT count(*) FROM analytics.model_coupon_redemption_events
     WHERE attribution_status = 'CONFIDENT') AS confident_events,
    (SELECT count(*) FROM analytics.model_coupon_redemption_events
     WHERE attribution_status = 'AMBIGUOUS') AS ambiguous_events,
    (SELECT count(*) FROM analytics.model_coupon_redemption_events
     WHERE attribution_status = 'UNMATCHED') AS unmatched_events,
    (SELECT count(*) FROM analytics.model_coupon_campaign_funnel
     WHERE redemption_events > 0) AS campaigns_with_redemptions;

DO $$
BEGIN
    IF (SELECT count(*) FROM analytics.model_coupon_campaign_funnel)
       <> (SELECT count(*) FROM raw.campaign_desc) THEN
        RAISE EXCEPTION 'Coupon funnel dropped or duplicated campaigns';
    END IF;

    IF (SELECT count(*) FROM analytics.model_coupon_redemption_events)
       <> (SELECT count(*) FROM raw.coupon_redempt) THEN
        RAISE EXCEPTION 'Coupon diagnostic dropped or duplicated redemption events';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_coupon_campaign_funnel
        WHERE reached_households > targeted_households
           OR eligible_product_purchasing_households > reached_households
           OR redeeming_households > targeted_households
           OR confidently_redeeming_households > redeeming_households
           OR confident_redemption_events > redemption_events
           OR ambiguous_redemption_events + unmatched_redemption_events
              + confident_redemption_events <> redemption_events
           OR analysis_status <> 'DESCRIPTIVE_COUPON_FUNNEL_NOT_CAUSAL'
    ) THEN
        RAISE EXCEPTION 'Coupon funnel counts or status are inconsistent';
    END IF;
END $$;

ANALYZE analytics.model_coupon_redemption_events;
ANALYZE analytics.model_coupon_campaign_funnel;
