CREATE MATERIALIZED VIEW analytics.model_recovery_product_week_features AS
WITH bounded AS (
    SELECT product.*
    FROM analytics.model_recovery_product_week AS product
    CROSS JOIN analytics.modeling_panel_config AS cfg
    WHERE product.week_no <= cfg.validation_2_end_week
), attributes AS (
    SELECT
        feature.product_id,
        min(feature.manufacturer_category) AS manufacturer_category,
        min(feature.department_category) AS department_category,
        min(feature.brand_category) AS brand_category,
        min(feature.commodity_category) AS commodity_category,
        min(feature.sub_commodity_category) AS sub_commodity_category,
        min(feature.category_key) AS category_key
    FROM analytics.model_features_weekly AS feature
    CROSS JOIN analytics.modeling_panel_config AS cfg
    WHERE feature.week_no BETWEEN cfg.min_week AND cfg.ranking_end_week
    GROUP BY feature.product_id
), history AS (
    SELECT
        current.*,
        max(current.week_no) FILTER (
            WHERE current.is_fully_normal
              AND current.target_sales IS NOT NULL
        ) OVER product_before AS last_normal_week,
        count(current.target_sales) FILTER (
            WHERE current.is_fully_normal
        ) OVER product_before AS prior_normal_week_count,
        avg(current.target_sales) FILTER (
            WHERE current.is_fully_normal
        ) OVER product_previous_4 AS normal_sales_mean_prev_4,
        avg(current.target_sales) FILTER (
            WHERE current.is_fully_normal
        ) OVER product_previous_8 AS normal_sales_mean_prev_8,
        avg(current.target_sales) FILTER (
            WHERE current.is_fully_normal
        ) OVER product_previous_13 AS normal_sales_mean_prev_13,
        stddev_samp(current.target_sales) FILTER (
            WHERE current.is_fully_normal
        ) OVER product_previous_13 AS normal_sales_std_prev_13,
        count(current.target_sales) FILTER (
            WHERE current.is_fully_normal
        ) OVER product_previous_13 AS normal_sales_count_prev_13,
        avg((current.target_sales = 0)::integer) FILTER (
            WHERE current.is_fully_normal
        ) OVER product_previous_13 AS normal_zero_rate_prev_13,
        avg(current.reporting_known_media_stores) OVER product_previous_4
            AS reporting_stores_mean_prev_4,
        avg(current.reporting_known_media_stores) OVER product_previous_13
            AS reporting_stores_mean_prev_13,
        avg(current.positive_sales_stores) FILTER (
            WHERE current.is_fully_normal
        ) OVER product_previous_13 AS positive_stores_mean_prev_13
    FROM bounded AS current
    WINDOW
        product_before AS (
            PARTITION BY current.product_id
            ORDER BY current.week_no
            RANGE BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ),
        product_previous_4 AS (
            PARTITION BY current.product_id
            ORDER BY current.week_no
            RANGE BETWEEN 4 PRECEDING AND 1 PRECEDING
        ),
        product_previous_8 AS (
            PARTITION BY current.product_id
            ORDER BY current.week_no
            RANGE BETWEEN 8 PRECEDING AND 1 PRECEDING
        ),
        product_previous_13 AS (
            PARTITION BY current.product_id
            ORDER BY current.week_no
            RANGE BETWEEN 13 PRECEDING AND 1 PRECEDING
        )
)
SELECT
    history.product_id,
    history.week_no,
    history.target_sales,
    history.is_fully_normal,
    history.last_normal_week,
    history.week_no - history.last_normal_week AS weeks_since_last_normal,
    last_normal.target_sales::double precision AS last_normal_sales,
    history.prior_normal_week_count::integer AS prior_normal_week_count,
    history.normal_sales_mean_prev_4::double precision,
    history.normal_sales_mean_prev_8::double precision,
    history.normal_sales_mean_prev_13::double precision,
    history.normal_sales_std_prev_13::double precision,
    history.normal_sales_count_prev_13::integer,
    history.normal_zero_rate_prev_13::double precision,
    history.reporting_stores_mean_prev_4::double precision,
    history.reporting_stores_mean_prev_13::double precision,
    history.positive_stores_mean_prev_13::double precision,
    coalesce(history.product_id::text, 'UNKNOWN') AS product_category,
    coalesce(attributes.manufacturer_category, 'UNKNOWN') AS manufacturer_category,
    coalesce(attributes.department_category, 'UNKNOWN') AS department_category,
    coalesce(attributes.brand_category, 'UNKNOWN') AS brand_category,
    coalesce(attributes.commodity_category, 'UNKNOWN') AS commodity_category,
    coalesce(attributes.sub_commodity_category, 'UNKNOWN')
        AS sub_commodity_category,
    coalesce(attributes.category_key, 'UNKNOWN') AS category_key,
    history.week_no - cfg.min_week AS time_index
FROM history
CROSS JOIN analytics.modeling_panel_config AS cfg
LEFT JOIN bounded AS last_normal
  ON last_normal.product_id = history.product_id
 AND last_normal.week_no = history.last_normal_week
LEFT JOIN attributes
  ON attributes.product_id = history.product_id;

CREATE UNIQUE INDEX model_recovery_product_week_features_key
    ON analytics.model_recovery_product_week_features (product_id, week_no);
