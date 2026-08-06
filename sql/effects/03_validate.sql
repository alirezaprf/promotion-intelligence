CREATE TABLE analytics.model_promotion_effect_validation AS
SELECT
    (SELECT count(*) FROM analytics.model_product_week_counterfactuals)
        AS counterfactual_rows,
    (SELECT count(*) FROM analytics.model_product_media_episodes)
        AS media_episodes,
    (SELECT count(*) FROM analytics.model_product_week_effects) AS effect_rows,
    (SELECT count(*) FROM analytics.model_product_week_effects
     WHERE has_sufficient_history) AS estimable_effect_rows,
    (SELECT count(*) FROM analytics.model_product_media_episode_effects)
        AS episode_effect_rows,
    (SELECT calibration_rows
     FROM analytics.model_product_week_residual_calibration)
        AS calibration_rows,
    (SELECT empirical_coverage
     FROM analytics.model_product_week_residual_calibration)
        AS empirical_interval_coverage;

DO $$
BEGIN
    IF (SELECT count(*)
        FROM analytics.model_product_week_residual_calibration) <> 1 THEN
        RAISE EXCEPTION 'Residual calibration must contain exactly one row';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_product_week_counterfactuals
        WHERE history_max_week >= week_no
    ) THEN
        RAISE EXCEPTION 'Counterfactual history includes current/future week';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_product_week_effects
        WHERE effect_period NOT IN ('PROMOTION', 'MEDIA_WASHOUT')
           OR counterfactual_lower > counterfactual_upper
           OR (
               has_sufficient_history
               AND forecasted_incremental_revenue IS DISTINCT FROM
                   actual_sales - counterfactual_sales
           )
           OR (
               NOT has_sufficient_history
               AND forecasted_incremental_revenue IS NOT NULL
           )
    ) THEN
        RAISE EXCEPTION 'Promotion effect formulas or statuses are inconsistent';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_product_media_episode_effects
        WHERE estimable_rows > target_rows
           OR estimate_status = 'FULL_COVERAGE'
              AND estimable_rows <> target_rows
           OR incremental_margin IS NOT NULL
           OR campaign_cost IS NOT NULL
           OR incremental_profit IS NOT NULL
           OR roi IS NOT NULL
           OR economics_status
              <> 'UNAVAILABLE_MISSING_MARGIN_AND_CAMPAIGN_COST'
    ) THEN
        RAISE EXCEPTION 'Episode coverage or economics status is inconsistent';
    END IF;
END $$;

ANALYZE analytics.model_product_week_counterfactuals;
ANALYZE analytics.model_product_week_effects;
ANALYZE analytics.model_product_media_episode_effects;
