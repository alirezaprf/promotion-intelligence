CREATE MATERIALIZED VIEW analytics.model_media_episode_scorecards AS
WITH combined AS (
    SELECT
        effect.product_media_episode_id,
        effect.product_id,
        hierarchy.department,
        hierarchy.commodity_desc,
        hierarchy.sub_commodity_desc,
        effect.promotion_start_week,
        effect.promotion_end_week,
        effect.promotion_weeks,
        effect.washout_weeks,
        effect.target_rows,
        effect.estimable_rows,
        effect.actual_sales,
        effect.counterfactual_sales,
        effect.forecasted_incremental_revenue,
        effect.incremental_revenue_lower,
        effect.incremental_revenue_upper,
        CASE
            WHEN effect.counterfactual_sales >= greatest(
                abs(calibration.residual_lower),
                abs(calibration.residual_upper)
            )
            THEN effect.forecasted_incremental_revenue
                 / effect.counterfactual_sales
        END AS forecasted_lift_pct,
        greatest(
            abs(calibration.residual_lower),
            abs(calibration.residual_upper)
        ) AS minimum_lift_denominator,
        CASE
            WHEN effect.counterfactual_sales >= greatest(
                abs(calibration.residual_lower),
                abs(calibration.residual_upper)
            ) THEN 'AVAILABLE'
            ELSE 'UNAVAILABLE_LOW_COUNTERFACTUAL_DENOMINATOR'
        END AS lift_status,
        effect.estimate_status,
        effect.has_partial_exposure,
        effect.incremental_margin,
        effect.campaign_cost,
        effect.incremental_profit,
        effect.roi,
        effect.economics_status,
        diagnostic.cannibalization_status,
        diagnostic.potential_cannibalized_revenue,
        diagnostic.potential_cannibalization_rate,
        CASE
            WHEN diagnostic.cannibalization_status
                 = 'ESTIMABLE_POTENTIAL_CANNIBALIZATION'
            THEN effect.forecasted_incremental_revenue
                 - diagnostic.potential_cannibalized_revenue
        END AS revenue_after_potential_cannibalization,
        effect.estimate_status = 'FULL_COVERAGE'
            AND NOT effect.has_partial_exposure AS rank_eligible,
        CASE
            WHEN effect.estimate_status = 'NOT_ESTIMABLE'
                THEN 'LOW_NOT_ESTIMABLE'
            WHEN effect.estimate_status = 'PARTIAL_COVERAGE'
                THEN 'LOW_PARTIAL_COVERAGE'
            WHEN effect.has_partial_exposure
                THEN 'MEDIUM_PARTIAL_EXPOSURE'
            ELSE 'MEDIUM_FORECAST_INTERVAL'
        END AS confidence_status,
        CASE
            WHEN effect.estimate_status <> 'FULL_COVERAGE' THEN 'UNKNOWN'
            WHEN effect.incremental_revenue_lower > 0 THEN 'POSITIVE_RANGE'
            WHEN effect.incremental_revenue_upper < 0 THEN 'NEGATIVE_RANGE'
            ELSE 'INCONCLUSIVE_RANGE'
        END AS effect_direction,
        CASE
            WHEN effect.estimate_status = 'NOT_ESTIMABLE'
                THEN 'COLLECT_MORE_NORMAL_HISTORY'
            WHEN effect.estimate_status = 'PARTIAL_COVERAGE'
                THEN 'REVIEW_DATA_COVERAGE'
            WHEN effect.has_partial_exposure
                THEN 'REVIEW_PARTIAL_STORE_EXPOSURE'
            WHEN effect.incremental_revenue_lower > 0
                THEN 'CANDIDATE_FOR_CONTROLLED_RETEST'
            WHEN effect.incremental_revenue_upper < 0
                THEN 'AVOID_OR_REDESIGN'
            ELSE 'INCONCLUSIVE_RUN_CONTROLLED_TEST'
        END AS recommended_next_action
    FROM analytics.model_product_media_episode_effects AS effect
    LEFT JOIN analytics.model_product_hierarchy AS hierarchy USING (product_id)
    LEFT JOIN analytics.model_cannibalization_episode_diagnostics AS diagnostic
      USING (product_media_episode_id)
    CROSS JOIN analytics.model_product_week_residual_calibration AS calibration
), ranked AS (
    SELECT
        combined.*,
        CASE WHEN combined.rank_eligible THEN dense_rank() OVER (
            ORDER BY CASE WHEN combined.rank_eligible
                          THEN combined.forecasted_incremental_revenue END
                     DESC NULLS LAST
        ) END AS incremental_revenue_rank,
        CASE WHEN combined.rank_eligible
               AND combined.forecasted_lift_pct IS NOT NULL THEN dense_rank() OVER (
            ORDER BY CASE WHEN combined.rank_eligible
                          THEN combined.forecasted_lift_pct END
                     DESC NULLS LAST
        ) END AS lift_rank
    FROM combined
)
SELECT
    ranked.*,
    'forecasted_counterfactual_not_causal'::text AS analysis_method,
    false AS estimated_causal_effect
FROM ranked;

CREATE UNIQUE INDEX model_media_episode_scorecard_key
    ON analytics.model_media_episode_scorecards (product_media_episode_id);
CREATE INDEX model_media_episode_scorecard_ranking
    ON analytics.model_media_episode_scorecards (
        rank_eligible, incremental_revenue_rank
    );
