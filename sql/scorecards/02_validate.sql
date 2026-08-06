CREATE TABLE analytics.model_scorecard_validation AS
SELECT
    count(*) AS scorecards,
    count(*) FILTER (WHERE rank_eligible) AS rank_eligible_scorecards,
    count(*) FILTER (
        WHERE effect_direction = 'POSITIVE_RANGE'
    ) AS positive_range_scorecards,
    count(*) FILTER (
        WHERE effect_direction = 'NEGATIVE_RANGE'
    ) AS negative_range_scorecards,
    count(*) FILTER (
        WHERE effect_direction = 'INCONCLUSIVE_RANGE'
    ) AS inconclusive_range_scorecards,
    count(*) FILTER (
        WHERE effect_direction = 'UNKNOWN'
    ) AS unknown_direction_scorecards
FROM analytics.model_media_episode_scorecards;

DO $$
BEGIN
    IF (SELECT count(*) FROM analytics.model_media_episode_scorecards)
       <> (SELECT count(*)
           FROM analytics.model_product_media_episode_effects) THEN
        RAISE EXCEPTION 'Scorecards dropped or duplicated media episodes';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_media_episode_scorecards
        WHERE estimated_causal_effect
           OR analysis_method <> 'forecasted_counterfactual_not_causal'
           OR (rank_eligible AND incremental_revenue_rank IS NULL)
           OR (NOT rank_eligible AND incremental_revenue_rank IS NOT NULL)
           OR (rank_eligible AND estimate_status <> 'FULL_COVERAGE')
           OR (rank_eligible AND has_partial_exposure)
           OR (lift_status = 'AVAILABLE' AND forecasted_lift_pct IS NULL)
           OR (lift_status <> 'AVAILABLE' AND forecasted_lift_pct IS NOT NULL)
           OR incremental_margin IS NOT NULL
           OR campaign_cost IS NOT NULL
           OR incremental_profit IS NOT NULL
           OR roi IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'Scorecard ranking, causal, or economics contract failed';
    END IF;
END $$;

ANALYZE analytics.model_media_episode_scorecards;
