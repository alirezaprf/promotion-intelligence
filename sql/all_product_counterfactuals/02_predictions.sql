-- Keep only the eight most recent positive normal observations. recency_rank=1
-- is newest. Current and future rows cannot enter the history.
CREATE MATERIALIZED VIEW analytics.model_all_product_wma8_history AS
SELECT
    target.product_id,
    target.week_no,
    prior.history_week,
    prior.history_sales,
    prior.recency_rank
FROM analytics.model_all_product_media_targets AS target
CROSS JOIN analytics.model_all_product_wma8_config AS config
CROSS JOIN LATERAL (
    SELECT
        history.week_no AS history_week,
        history.actual_sales AS history_sales,
        row_number() OVER (ORDER BY history.week_no DESC)::integer
            AS recency_rank
    FROM analytics.model_all_product_week_periods AS history
    WHERE history.product_id = target.product_id
      AND history.week_no < target.week_no
      AND history.is_normal
      AND history.actual_sales > 0
    ORDER BY history.week_no DESC
    LIMIT config.history_window_observations
) AS prior;

CREATE UNIQUE INDEX model_all_product_wma8_history_key
    ON analytics.model_all_product_wma8_history
    (product_id, week_no, recency_rank);

CREATE MATERIALIZED VIEW analytics.model_all_product_wma8_counterfactuals AS
WITH scored AS (
    SELECT
        target.*,
        count(history.history_sales)::integer AS wma_history_observations,
        max(history.history_week)::integer AS history_max_week,
        avg(history.history_sales)::double precision AS available_history_mean,
        (
            sum(
                history.history_sales
                * (
                    least(
                        target.prior_positive_normal_week_count,
                        config.history_window_observations
                    ) - history.recency_rank + 1
                )
            ) / NULLIF(
                sum(
                    least(
                        target.prior_positive_normal_week_count,
                        config.history_window_observations
                    ) - history.recency_rank + 1
                ),
                0
            )
        )::double precision AS wma_prediction,
        config.minimum_wma_history
    FROM analytics.model_all_product_media_targets AS target
    CROSS JOIN analytics.model_all_product_wma8_config AS config
    LEFT JOIN analytics.model_all_product_wma8_history AS history
      USING (product_id, week_no)
    GROUP BY
        target.product_id,
        target.week_no,
        target.department,
        target.commodity_desc,
        target.sub_commodity_desc,
        target.recorded_media_stores,
        target.has_display,
        target.has_mailer,
        target.active_media_codes,
        target.actual_sales,
        target.actual_units,
        target.stores_with_sales,
        target.all_observed_product_weeks,
        target.all_observed_normal_weeks,
        target.all_observed_positive_normal_weeks,
        target.has_no_normal_week_in_observed_data,
        target.has_normal_weeks_but_no_positive_sales_in_observed_data,
        target.prior_normal_week_count,
        target.prior_positive_normal_week_count,
        target.first_positive_normal_week,
        target.latest_positive_normal_week,
        config.history_window_observations,
        config.minimum_wma_history
)
SELECT
    scored.product_id,
    scored.week_no,
    scored.department,
    scored.commodity_desc,
    scored.sub_commodity_desc,
    scored.recorded_media_stores,
    scored.has_display,
    scored.has_mailer,
    scored.active_media_codes,
    scored.actual_sales,
    scored.actual_units,
    scored.stores_with_sales,
    scored.all_observed_product_weeks,
    scored.all_observed_normal_weeks,
    scored.all_observed_positive_normal_weeks,
    scored.has_no_normal_week_in_observed_data,
    scored.has_normal_weeks_but_no_positive_sales_in_observed_data,
    scored.prior_normal_week_count,
    scored.prior_positive_normal_week_count,
    scored.wma_history_observations,
    scored.first_positive_normal_week,
    scored.latest_positive_normal_week,
    scored.history_max_week,
    CASE
        WHEN scored.prior_positive_normal_week_count >= scored.minimum_wma_history
            THEN scored.wma_prediction
        WHEN scored.prior_positive_normal_week_count = 1
            THEN scored.available_history_mean
    END::double precision AS counterfactual_sales,
    CASE
        WHEN scored.prior_positive_normal_week_count >= scored.minimum_wma_history
            THEN 'WMA_8_POSITIVE_NORMAL_HISTORY'
        WHEN scored.prior_positive_normal_week_count = 1
            THEN 'AVAILABLE_POSITIVE_NORMAL_MEAN'
        ELSE 'UNAVAILABLE'
    END::text AS counterfactual_method,
    CASE
        WHEN scored.prior_positive_normal_week_count >= scored.minimum_wma_history
            THEN 'WMA_ESTIMATE'
        WHEN scored.prior_positive_normal_week_count = 1
            THEN 'SPARSE_HISTORY_FALLBACK'
        WHEN scored.prior_normal_week_count = 0
            THEN 'NO_PRIOR_NORMAL_WEEK'
        ELSE 'NO_POSITIVE_PRIOR_NORMAL_SALES'
    END::text AS estimate_status,
    (scored.prior_normal_week_count = 0) AS has_no_prior_normal_week,
    (
        scored.prior_normal_week_count > 0
        AND scored.prior_positive_normal_week_count = 0
    ) AS has_normal_history_but_no_positive_sales,
    (scored.prior_positive_normal_week_count < scored.minimum_wma_history)
        AS has_insufficient_wma_history,
    'PRIOR_POSITIVE_OBSERVED_NORMAL_PRODUCT_WEEKS_ONLY'::text
        AS history_policy,
    'FORECASTED_COUNTERFACTUAL_NOT_CAUSAL'::text AS analysis_status
FROM scored;

CREATE UNIQUE INDEX model_all_product_wma8_counterfactuals_key
    ON analytics.model_all_product_wma8_counterfactuals
    (product_id, week_no);
CREATE INDEX model_all_product_wma8_counterfactuals_status
    ON analytics.model_all_product_wma8_counterfactuals
    (estimate_status, product_id, week_no);

CREATE MATERIALIZED VIEW analytics.model_all_product_wma8_summary AS
SELECT
    estimate_status,
    counterfactual_method,
    count(*)::bigint AS target_product_weeks,
    count(DISTINCT product_id)::bigint AS products,
    count(counterfactual_sales)::bigint AS estimated_product_weeks,
    sum(actual_sales)::double precision AS actual_sales,
    sum(counterfactual_sales)::double precision AS counterfactual_sales,
    min(week_no)::integer AS first_target_week,
    max(week_no)::integer AS last_target_week
FROM analytics.model_all_product_wma8_counterfactuals
GROUP BY estimate_status, counterfactual_method;
