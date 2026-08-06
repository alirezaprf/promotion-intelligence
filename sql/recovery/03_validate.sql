CREATE TABLE analytics.model_recovery_validation AS
SELECT
    (SELECT count(*) FROM analytics.model_recovery_product_week)
        AS product_week_rows,
    (SELECT count(*) FROM analytics.model_recovery_eligible_store_entities)
        AS eligible_store_entities,
    (SELECT count(*) FROM analytics.model_recovery_baseline_predictions)
        AS prediction_rows,
    (SELECT count(*) FROM analytics.model_recovery_baseline_metrics)
        AS metric_rows;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM analytics.model_recovery_eligible_store_entities
        WHERE ranking_normal_weeks < 8
    ) THEN
        RAISE EXCEPTION 'Active-pair eligibility admitted fewer than 8 ranking normal weeks';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_recovery_baseline_predictions
        CROSS JOIN analytics.modeling_panel_config AS cfg
        WHERE week_no > cfg.validation_2_end_week
    ) THEN
        RAISE EXCEPTION 'Recovery diagnostics accessed audit-only weeks after 90';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_recovery_baseline_predictions
        WHERE grain = 'product_week_known_media'
          AND history_max_week >= week_no
    ) THEN
        RAISE EXCEPTION 'Product-week baseline used current or future history';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_recovery_product_week AS product
        JOIN (
            SELECT
                panel.product_id,
                panel.week_no,
                sum(panel.sales)::double precision AS expected_sales
            FROM analytics.modeling_panel_labeled AS panel
            WHERE panel.store_observed_this_week
              AND panel.media_state <> 'UNKNOWN'
              AND panel.sales IS NOT NULL
            GROUP BY panel.product_id, panel.week_no
        ) AS expected USING (product_id, week_no)
        WHERE product.target_sales <> expected.expected_sales
    ) THEN
        RAISE EXCEPTION 'Product-week target does not reconcile to scoped store rows';
    END IF;
END $$;

ANALYZE analytics.model_recovery_product_week;
ANALYZE analytics.model_recovery_baseline_predictions;
