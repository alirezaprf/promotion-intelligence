CREATE TABLE analytics.model_cannibalization_validation AS
SELECT
    (SELECT count(*) FROM analytics.model_product_hierarchy) AS mapped_products,
    (SELECT count(*) FROM analytics.model_product_hierarchy
     WHERE hierarchy_versions > 1) AS unstable_product_hierarchies,
    (SELECT count(*) FROM analytics.model_subcommodity_counterfactuals)
        AS category_counterfactual_rows,
    (SELECT count(*) FROM analytics.model_cannibalization_episode_diagnostics)
        AS episode_diagnostics,
    (SELECT count(*) FROM analytics.model_cannibalization_episode_diagnostics
     WHERE cannibalization_status = 'ESTIMABLE_POTENTIAL_CANNIBALIZATION')
        AS estimable_cannibalization_episodes;

DO $$
BEGIN
    IF (SELECT count(*)
        FROM analytics.model_cannibalization_episode_diagnostics)
       <> (SELECT count(*)
           FROM analytics.model_product_media_episode_effects) THEN
        RAISE EXCEPTION 'Cannibalization diagnostics dropped media episodes';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_subcommodity_counterfactuals
        WHERE history_max_week >= week_no
    ) THEN
        RAISE EXCEPTION 'Category counterfactual uses current/future history';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_cannibalization_episode_diagnostics
        WHERE causal_claim
           OR analysis_label <> 'potential_cannibalization'
           OR potential_cannibalized_revenue < 0
           OR potential_cannibalization_rate < 0
           OR (
               cannibalization_status
                   = 'ESTIMABLE_POTENTIAL_CANNIBALIZATION'
               AND potential_cannibalized_revenue IS NULL
           )
           OR (
               cannibalization_status
                   <> 'ESTIMABLE_POTENTIAL_CANNIBALIZATION'
               AND potential_cannibalized_revenue IS NOT NULL
           )
    ) THEN
        RAISE EXCEPTION 'Cannibalization value or status is inconsistent';
    END IF;
END $$;

ANALYZE analytics.model_subcommodity_counterfactuals;
ANALYZE analytics.model_cannibalization_episode_diagnostics;
