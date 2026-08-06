-- Entity history uses exact calendar-week joins for lags. Rolling windows use
-- RANGE, not ROWS, so an absent store-week cannot silently change window length.
CREATE MATERIALIZED VIEW analytics.model_entity_history AS
WITH base AS (
    SELECT
        p.*,
        concat_ws(
            ' > ',
            coalesce(p.department, 'UNKNOWN'),
            coalesce(p.commodity_desc, 'UNKNOWN'),
            coalesce(p.sub_commodity_desc, 'UNKNOWN')
        ) AS category_key
    FROM analytics.modeling_panel_labeled AS p
)
SELECT
    current_row.*,
    current_row.week_no - min(current_row.week_no) OVER entity_history
        AS weeks_since_entity_start,
    count(current_row.sales) OVER entity_history_before
        AS prior_observed_week_count,
    count(current_row.sales) FILTER (
        WHERE current_row.normal_demand_eligible_2w
    ) OVER entity_history_before AS prior_normal_week_count,
    lag_1.sales AS observed_sales_lag_1,
    lag_2.sales AS observed_sales_lag_2,
    lag_4.sales AS observed_sales_lag_4,
    lag_8.sales AS observed_sales_lag_8,
    lag_13.sales AS observed_sales_lag_13,
    avg(current_row.sales) FILTER (
        WHERE current_row.normal_demand_eligible_2w
    ) OVER entity_previous_4 AS normal_sales_mean_prev_4,
    avg(current_row.sales) FILTER (
        WHERE current_row.normal_demand_eligible_2w
    ) OVER entity_previous_8 AS normal_sales_mean_prev_8,
    avg(current_row.sales) FILTER (
        WHERE current_row.normal_demand_eligible_2w
    ) OVER entity_previous_13 AS normal_sales_mean_prev_13,
    stddev_samp(current_row.sales) FILTER (
        WHERE current_row.normal_demand_eligible_2w
    ) OVER entity_previous_13 AS normal_sales_std_prev_13,
    count(current_row.sales) FILTER (
        WHERE current_row.normal_demand_eligible_2w
    ) OVER entity_previous_4 AS normal_sales_count_prev_4,
    count(current_row.sales) FILTER (
        WHERE current_row.normal_demand_eligible_2w
    ) OVER entity_previous_8 AS normal_sales_count_prev_8,
    count(current_row.sales) FILTER (
        WHERE current_row.normal_demand_eligible_2w
    ) OVER entity_previous_13 AS normal_sales_count_prev_13,
    (
        count(*) FILTER (
            WHERE current_row.normal_demand_eligible_2w
              AND current_row.sales = 0
        ) OVER entity_previous_13
    )::numeric
    / nullif(
        count(current_row.sales) FILTER (
            WHERE current_row.normal_demand_eligible_2w
        ) OVER entity_previous_13,
        0
    ) AS normal_zero_rate_prev_13
FROM base AS current_row
LEFT JOIN analytics.modeling_panel_labeled AS lag_1
  ON lag_1.product_id = current_row.product_id
 AND lag_1.store_id = current_row.store_id
 AND lag_1.week_no = current_row.week_no - 1
LEFT JOIN analytics.modeling_panel_labeled AS lag_2
  ON lag_2.product_id = current_row.product_id
 AND lag_2.store_id = current_row.store_id
 AND lag_2.week_no = current_row.week_no - 2
LEFT JOIN analytics.modeling_panel_labeled AS lag_4
  ON lag_4.product_id = current_row.product_id
 AND lag_4.store_id = current_row.store_id
 AND lag_4.week_no = current_row.week_no - 4
LEFT JOIN analytics.modeling_panel_labeled AS lag_8
  ON lag_8.product_id = current_row.product_id
 AND lag_8.store_id = current_row.store_id
 AND lag_8.week_no = current_row.week_no - 8
LEFT JOIN analytics.modeling_panel_labeled AS lag_13
  ON lag_13.product_id = current_row.product_id
 AND lag_13.store_id = current_row.store_id
 AND lag_13.week_no = current_row.week_no - 13
WINDOW
    entity_history AS (
        PARTITION BY current_row.product_id, current_row.store_id
        ORDER BY current_row.week_no
        RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ),
    entity_history_before AS (
        PARTITION BY current_row.product_id, current_row.store_id
        ORDER BY current_row.week_no
        RANGE BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
    ),
    entity_previous_4 AS (
        PARTITION BY current_row.product_id, current_row.store_id
        ORDER BY current_row.week_no
        RANGE BETWEEN 4 PRECEDING AND 1 PRECEDING
    ),
    entity_previous_8 AS (
        PARTITION BY current_row.product_id, current_row.store_id
        ORDER BY current_row.week_no
        RANGE BETWEEN 8 PRECEDING AND 1 PRECEDING
    ),
    entity_previous_13 AS (
        PARTITION BY current_row.product_id, current_row.store_id
        ORDER BY current_row.week_no
        RANGE BETWEEN 13 PRECEDING AND 1 PRECEDING
    );

CREATE UNIQUE INDEX model_entity_history_key
    ON analytics.model_entity_history (product_id, store_id, week_no);

-- Product-level history shares information across stores. The same-week value
-- is never exposed; final features contain only shifted rolling summaries.
CREATE MATERIALIZED VIEW analytics.model_product_week_history AS
WITH weekly AS (
    SELECT
        product_id,
        week_no,
        avg(sales) FILTER (
            WHERE normal_demand_eligible_2w
        ) AS normal_store_sales_mean,
        count(sales) FILTER (
            WHERE normal_demand_eligible_2w
        )::integer AS normal_store_count
    FROM analytics.modeling_panel_labeled
    GROUP BY product_id, week_no
)
SELECT
    product_id,
    week_no,
    avg(normal_store_sales_mean) OVER product_previous_4
        AS product_normal_mean_prev_4,
    avg(normal_store_sales_mean) OVER product_previous_8
        AS product_normal_mean_prev_8,
    avg(normal_store_sales_mean) OVER product_previous_13
        AS product_normal_mean_prev_13,
    sum(normal_store_count) OVER product_previous_13
        AS product_normal_store_observations_prev_13
FROM weekly
WINDOW
    product_previous_4 AS (
        PARTITION BY product_id ORDER BY week_no
        RANGE BETWEEN 4 PRECEDING AND 1 PRECEDING
    ),
    product_previous_8 AS (
        PARTITION BY product_id ORDER BY week_no
        RANGE BETWEEN 8 PRECEDING AND 1 PRECEDING
    ),
    product_previous_13 AS (
        PARTITION BY product_id ORDER BY week_no
        RANGE BETWEEN 13 PRECEDING AND 1 PRECEDING
    );

CREATE UNIQUE INDEX model_product_week_history_key
    ON analytics.model_product_week_history (product_id, week_no);

-- Category-store history is the sparse-entity fallback. Category identity uses
-- the full hierarchy path because labels are not unique across departments.
CREATE MATERIALIZED VIEW analytics.model_category_store_week_history AS
WITH weekly AS (
    SELECT
        concat_ws(
            ' > ',
            coalesce(department, 'UNKNOWN'),
            coalesce(commodity_desc, 'UNKNOWN'),
            coalesce(sub_commodity_desc, 'UNKNOWN')
        ) AS category_key,
        store_id,
        week_no,
        avg(sales) FILTER (
            WHERE normal_demand_eligible_2w
        ) AS normal_product_sales_mean,
        count(sales) FILTER (
            WHERE normal_demand_eligible_2w
        )::integer AS normal_product_count
    FROM analytics.modeling_panel_labeled
    GROUP BY category_key, store_id, week_no
)
SELECT
    category_key,
    store_id,
    week_no,
    avg(normal_product_sales_mean) OVER category_previous_4
        AS category_store_normal_mean_prev_4,
    avg(normal_product_sales_mean) OVER category_previous_13
        AS category_store_normal_mean_prev_13,
    sum(normal_product_count) OVER category_previous_13
        AS category_store_normal_observations_prev_13
FROM weekly
WINDOW
    category_previous_4 AS (
        PARTITION BY category_key, store_id ORDER BY week_no
        RANGE BETWEEN 4 PRECEDING AND 1 PRECEDING
    ),
    category_previous_13 AS (
        PARTITION BY category_key, store_id ORDER BY week_no
        RANGE BETWEEN 13 PRECEDING AND 1 PRECEDING
    );

CREATE UNIQUE INDEX model_category_store_week_history_key
    ON analytics.model_category_store_week_history (
        category_key, store_id, week_no
    );

CREATE MATERIALIZED VIEW analytics.model_features_weekly AS
SELECT
    entity.product_id,
    entity.store_id,
    entity.week_no,
    entity.sales AS target_sales,
    entity.units AS target_units,
    entity.media_state,
    entity.period_label_2w,
    entity.normal_demand_eligible_2w,
    entity.media_episode_id,
    entity.is_observed_sales_row,
    entity.is_assumed_zero,
    entity.store_observed_this_week,
    entity.department NOT IN ('KIOSK-GAS', 'MISC SALES TRAN')
        AS unit_target_eligible,
    coalesce(entity.product_id::text, 'UNKNOWN') AS product_category,
    coalesce(entity.store_id::text, 'UNKNOWN') AS store_category,
    coalesce(entity.manufacturer::text, 'UNKNOWN') AS manufacturer_category,
    coalesce(entity.department, 'UNKNOWN') AS department_category,
    coalesce(entity.brand::text, 'UNKNOWN') AS brand_category,
    coalesce(entity.commodity_desc, 'UNKNOWN') AS commodity_category,
    coalesce(entity.sub_commodity_desc, 'UNKNOWN') AS sub_commodity_category,
    entity.category_key,
    entity.week_no - cfg.min_week AS time_index,
    entity.weeks_since_entity_start,
    entity.prior_observed_week_count,
    entity.prior_normal_week_count,
    entity.observed_sales_lag_1,
    entity.observed_sales_lag_2,
    entity.observed_sales_lag_4,
    entity.observed_sales_lag_8,
    entity.observed_sales_lag_13,
    entity.normal_sales_mean_prev_4,
    entity.normal_sales_mean_prev_8,
    entity.normal_sales_mean_prev_13,
    entity.normal_sales_std_prev_13,
    entity.normal_sales_count_prev_4,
    entity.normal_sales_count_prev_8,
    entity.normal_sales_count_prev_13,
    entity.normal_zero_rate_prev_13,
    product.product_normal_mean_prev_4,
    product.product_normal_mean_prev_8,
    product.product_normal_mean_prev_13,
    product.product_normal_store_observations_prev_13,
    category.category_store_normal_mean_prev_4,
    category.category_store_normal_mean_prev_13,
    category.category_store_normal_observations_prev_13
FROM analytics.model_entity_history AS entity
CROSS JOIN analytics.modeling_panel_config AS cfg
LEFT JOIN analytics.model_product_week_history AS product
  USING (product_id, week_no)
LEFT JOIN analytics.model_category_store_week_history AS category
  USING (category_key, store_id, week_no);

CREATE UNIQUE INDEX model_features_weekly_key
    ON analytics.model_features_weekly (product_id, store_id, week_no);
CREATE INDEX model_features_weekly_training
    ON analytics.model_features_weekly (week_no, normal_demand_eligible_2w);

-- This whitelist prevents labels/current outcomes from silently becoming model
-- inputs. Downstream model code must select features from this catalog.
CREATE TABLE analytics.model_feature_catalog (
    feature_name text PRIMARY KEY,
    feature_group text NOT NULL,
    feature_type text NOT NULL CHECK (feature_type IN ('categorical', 'numeric')),
    counterfactual_default boolean NOT NULL,
    missing_strategy text NOT NULL,
    notes text NOT NULL
);

INSERT INTO analytics.model_feature_catalog VALUES
    ('product_category', 'identity', 'categorical', true, 'UNKNOWN', 'High-cardinality product identifier'),
    ('store_category', 'identity', 'categorical', true, 'UNKNOWN', 'Store identifier'),
    ('manufacturer_category', 'product', 'categorical', true, 'UNKNOWN', 'Static product manufacturer'),
    ('department_category', 'product', 'categorical', true, 'UNKNOWN', 'Static product department'),
    ('brand_category', 'product', 'categorical', true, 'UNKNOWN', 'Static product brand'),
    ('commodity_category', 'product', 'categorical', true, 'UNKNOWN', 'Static product commodity'),
    ('sub_commodity_category', 'product', 'categorical', true, 'UNKNOWN', 'Static product sub-commodity'),
    ('category_key', 'product', 'categorical', true, 'UNKNOWN', 'Full hierarchy path'),
    ('time_index', 'calendar', 'numeric', true, 'none', 'Relative week index; no invented calendar date'),
    ('weeks_since_entity_start', 'history', 'numeric', true, 'none', 'Cold-start/history-length signal'),
    ('prior_observed_week_count', 'history', 'numeric', true, 'none', 'Prior non-null target count'),
    ('prior_normal_week_count', 'history', 'numeric', true, 'none', 'Prior two-week-washout normal count'),
    ('observed_sales_lag_1', 'observed_history', 'numeric', false, 'keep_null', 'Past-only but may contain promotion lift'),
    ('observed_sales_lag_2', 'observed_history', 'numeric', false, 'keep_null', 'Past-only but may contain promotion lift'),
    ('observed_sales_lag_4', 'observed_history', 'numeric', false, 'keep_null', 'Past-only but may contain promotion lift'),
    ('observed_sales_lag_8', 'observed_history', 'numeric', false, 'keep_null', 'Past-only but may contain promotion lift'),
    ('observed_sales_lag_13', 'observed_history', 'numeric', false, 'keep_null', 'Past-only but may contain promotion lift'),
    ('normal_sales_mean_prev_4', 'normal_history', 'numeric', true, 'keep_null', 'Prior normal entity weeks only'),
    ('normal_sales_mean_prev_8', 'normal_history', 'numeric', true, 'keep_null', 'Prior normal entity weeks only'),
    ('normal_sales_mean_prev_13', 'normal_history', 'numeric', true, 'keep_null', 'Prior normal entity weeks only'),
    ('normal_sales_std_prev_13', 'normal_history', 'numeric', true, 'keep_null', 'Prior normal entity volatility'),
    ('normal_sales_count_prev_4', 'history_coverage', 'numeric', true, 'none', 'Normal observations supporting 4-week statistic'),
    ('normal_sales_count_prev_8', 'history_coverage', 'numeric', true, 'none', 'Normal observations supporting 8-week statistic'),
    ('normal_sales_count_prev_13', 'history_coverage', 'numeric', true, 'none', 'Normal observations supporting 13-week statistic'),
    ('normal_zero_rate_prev_13', 'normal_history', 'numeric', true, 'keep_null', 'Prior normal zero-demand frequency'),
    ('product_normal_mean_prev_4', 'product_fallback', 'numeric', true, 'keep_null', 'Prior normal demand shared across stores'),
    ('product_normal_mean_prev_8', 'product_fallback', 'numeric', true, 'keep_null', 'Prior normal demand shared across stores'),
    ('product_normal_mean_prev_13', 'product_fallback', 'numeric', true, 'keep_null', 'Prior normal demand shared across stores'),
    ('product_normal_store_observations_prev_13', 'history_coverage', 'numeric', true, 'none', 'Support for product fallback'),
    ('category_store_normal_mean_prev_4', 'category_store_fallback', 'numeric', true, 'keep_null', 'Prior normal category-store demand'),
    ('category_store_normal_mean_prev_13', 'category_store_fallback', 'numeric', true, 'keep_null', 'Prior normal category-store demand'),
    ('category_store_normal_observations_prev_13', 'history_coverage', 'numeric', true, 'none', 'Support for category-store fallback');

COMMENT ON MATERIALIZED VIEW analytics.model_features_weekly IS
    'Past-only Step-4 features. Counterfactual inputs are whitelisted by analytics.model_feature_catalog; no fitted transforms or predictions.';
