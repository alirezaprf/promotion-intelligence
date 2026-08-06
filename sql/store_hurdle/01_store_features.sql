CREATE MATERIALIZED VIEW analytics.model_recovery_store_features AS
WITH active AS (
    SELECT entity.*
    FROM analytics.model_entity_history AS entity
    JOIN analytics.model_recovery_eligible_store_entities AS eligible
      USING (product_id, store_id)
    CROSS JOIN analytics.modeling_panel_config AS cfg
    WHERE entity.week_no <= cfg.validation_2_end_week
), prior_markers AS (
    SELECT
        active.*,
        max(active.week_no) FILTER (
            WHERE active.normal_demand_eligible_2w
              AND active.sales IS NOT NULL
        ) OVER entity_before AS last_normal_week,
        max(active.week_no) FILTER (
            WHERE active.normal_demand_eligible_2w
              AND active.sales > 0
        ) OVER entity_before AS last_positive_normal_week,
        count(*) FILTER (
            WHERE active.normal_demand_eligible_2w
              AND active.sales > 0
        ) OVER entity_before AS prior_positive_group
    FROM active
    WINDOW entity_before AS (
        PARTITION BY active.product_id, active.store_id
        ORDER BY active.week_no
        RANGE BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
    )
), streaks AS (
    SELECT
        marker.*,
        count(*) FILTER (
            WHERE marker.normal_demand_eligible_2w
              AND marker.sales = 0
        ) OVER (
            PARTITION BY
                marker.product_id,
                marker.store_id,
                marker.prior_positive_group
            ORDER BY marker.week_no
            RANGE BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
        ) AS prior_normal_zero_streak
    FROM prior_markers AS marker
), product_distribution_week AS (
    SELECT
        panel.product_id,
        panel.week_no,
        count(*) FILTER (
            WHERE panel.normal_demand_eligible_2w
              AND panel.sales > 0
        )::integer AS positive_normal_stores
    FROM analytics.modeling_panel_labeled AS panel
    CROSS JOIN analytics.modeling_panel_config AS cfg
    WHERE panel.week_no <= cfg.validation_2_end_week
    GROUP BY panel.product_id, panel.week_no
), product_distribution_history AS (
    SELECT
        distribution.product_id,
        distribution.week_no,
        lag_1.positive_normal_stores AS product_positive_stores_prev_1,
        avg(distribution.positive_normal_stores) OVER (
            PARTITION BY distribution.product_id
            ORDER BY distribution.week_no
            RANGE BETWEEN 4 PRECEDING AND 1 PRECEDING
        ) AS product_positive_stores_mean_prev_4
    FROM product_distribution_week AS distribution
    LEFT JOIN product_distribution_week AS lag_1
      ON lag_1.product_id = distribution.product_id
     AND lag_1.week_no = distribution.week_no - 1
)
SELECT
    history.product_id,
    history.store_id,
    history.week_no,
    history.last_normal_week,
    history.last_positive_normal_week,
    last_normal.sales::double precision AS last_normal_sales,
    history.week_no - history.last_normal_week AS weeks_since_last_normal,
    history.week_no - history.last_positive_normal_week
        AS weeks_since_last_positive_normal,
    history.prior_normal_zero_streak::integer AS prior_normal_zero_streak,
    (
        history.normal_sales_mean_prev_4
        * history.normal_sales_count_prev_4
    )::double precision AS normal_sales_sum_prev_4,
    (
        history.normal_sales_mean_prev_13
        * history.normal_sales_count_prev_13
    )::double precision AS normal_sales_sum_prev_13,
    distribution.product_positive_stores_prev_1,
    distribution.product_positive_stores_mean_prev_4::double precision
        AS product_positive_stores_mean_prev_4
FROM streaks AS history
LEFT JOIN analytics.modeling_panel_labeled AS last_normal
  ON last_normal.product_id = history.product_id
 AND last_normal.store_id = history.store_id
 AND last_normal.week_no = history.last_normal_week
LEFT JOIN product_distribution_history AS distribution
  ON distribution.product_id = history.product_id
 AND distribution.week_no = history.week_no;

CREATE UNIQUE INDEX model_recovery_store_features_key
    ON analytics.model_recovery_store_features (product_id, store_id, week_no);
