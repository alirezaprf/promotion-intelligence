DO $$
BEGIN
    IF EXISTS (
        SELECT product_id, week_no
        FROM analytics.model_all_product_wma8_counterfactuals
        GROUP BY product_id, week_no
        HAVING count(*) > 1
    ) THEN
        RAISE EXCEPTION 'Duplicate all-product counterfactual target key';
    END IF;

    IF (
        SELECT count(*) FROM analytics.model_all_product_wma8_counterfactuals
    ) <> (
        SELECT count(*) FROM analytics.model_all_product_media_targets
    ) THEN
        RAISE EXCEPTION 'A recorded-media target was dropped';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_all_product_wma8_history
        WHERE history_week >= week_no OR history_sales <= 0
    ) THEN
        RAISE EXCEPTION 'History contains current/future or non-positive sales';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_all_product_wma8_history AS history
        JOIN analytics.model_all_product_week_periods AS period
          ON period.product_id = history.product_id
         AND period.week_no = history.history_week
        WHERE NOT period.is_normal
    ) THEN
        RAISE EXCEPTION 'Promotion or washout row entered normal history';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_all_product_wma8_counterfactuals
        WHERE (estimate_status IN ('WMA_ESTIMATE', 'SPARSE_HISTORY_FALLBACK'))
              <> (counterfactual_sales IS NOT NULL)
           OR (has_no_prior_normal_week AND prior_normal_week_count <> 0)
           OR (
               has_no_normal_week_in_observed_data
               AND all_observed_normal_weeks <> 0
           )
           OR (
               has_normal_history_but_no_positive_sales
               AND NOT (
                   prior_normal_week_count > 0
                   AND prior_positive_normal_week_count = 0
               )
           )
           OR history_max_week >= week_no
    ) THEN
        RAISE EXCEPTION 'Counterfactual status or history flag is inconsistent';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_all_product_media_episode_performance
        WHERE estimated_weeks > episode_weeks
           OR estimate_coverage_rate < 0
           OR estimate_coverage_rate > 1
           OR (
               estimate_coverage_status = 'FULL_COVERAGE'
               AND full_episode_incremental_sales_value IS NULL
           )
           OR (
               estimate_coverage_status <> 'FULL_COVERAGE'
               AND full_episode_incremental_sales_value IS NOT NULL
           )
    ) THEN
        RAISE EXCEPTION 'Invalid media episode performance contract';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_all_product_subcommodity_wma8
        WHERE history_max_week >= week_no
    ) THEN
        RAISE EXCEPTION 'Category counterfactual history leaks current/future week';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_all_product_episode_cannibalization
        WHERE causal_claim
           OR (
               cannibalization_status
                   <> 'ESTIMABLE_POTENTIAL_CANNIBALIZATION'
               AND potential_cannibalized_sales_value IS NOT NULL
           )
    ) THEN
        RAISE EXCEPTION 'Invalid potential-cannibalization contract';
    END IF;
END
$$;

CREATE TABLE analytics.model_all_product_wma8_validation AS
SELECT
    count(*)::bigint AS target_product_weeks,
    count(DISTINCT product_id)::bigint AS target_products,
    count(counterfactual_sales)::bigint AS estimated_product_weeks,
    count(DISTINCT product_id) FILTER (
        WHERE counterfactual_sales IS NOT NULL
    )::bigint AS estimated_products,
    count(*) FILTER (WHERE has_no_prior_normal_week)::bigint
        AS no_prior_normal_week_rows,
    count(DISTINCT product_id) FILTER (
        WHERE has_no_normal_week_in_observed_data
    )::bigint AS products_with_no_normal_week_anywhere,
    count(*) FILTER (
        WHERE has_normal_history_but_no_positive_sales
    )::bigint AS no_positive_normal_sales_rows,
    count(*) FILTER (
        WHERE estimate_status = 'SPARSE_HISTORY_FALLBACK'
    )::bigint AS sparse_fallback_rows,
    max(history_max_week - week_no)::integer AS maximum_history_lead,
    (SELECT count(*) FROM
        analytics.model_all_product_media_episode_performance)::bigint
        AS media_episodes,
    (SELECT count(*) FROM
        analytics.model_all_product_episode_cannibalization
        WHERE cannibalization_status
            = 'ESTIMABLE_POTENTIAL_CANNIBALIZATION')::bigint
        AS estimable_cannibalization_episodes,
    'PASS'::text AS validation_status
FROM analytics.model_all_product_wma8_counterfactuals;

ANALYZE analytics.model_all_product_week_periods;
ANALYZE analytics.model_all_product_history_flags;
ANALYZE analytics.model_all_product_media_targets;
ANALYZE analytics.model_all_product_wma8_history;
ANALYZE analytics.model_all_product_wma8_counterfactuals;
ANALYZE analytics.model_all_product_media_episode_weeks;
ANALYZE analytics.model_all_product_media_episode_performance;
ANALYZE analytics.model_all_product_subcommodity_week;
ANALYZE analytics.model_all_product_subcommodity_wma8;
ANALYZE analytics.model_all_product_episode_cannibalization;
