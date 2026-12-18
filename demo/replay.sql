-- Run with psql -X -f demo/replay.sql in an empty scratch database.
-- Refuse an existing analytics schema. Nothing is committed.
\set ON_ERROR_STOP on
BEGIN;
CREATE SCHEMA analytics;
CREATE TEMP TABLE all_product_wma8_config AS
SELECT 8 AS history_window_observations, 2 AS minimum_wma_history, 2 AS washout_weeks;

\ir raw.sql
-- A and B share a category. Three unrelated items exercise sparse history.
CREATE TEMP TABLE sales(product_id int, week_no int, amount int, display boolean);
INSERT INTO sales
SELECT item, week, 100, false
FROM generate_series(1, 8) AS week CROSS JOIN (VALUES (1), (2)) AS items(item);
INSERT INTO sales VALUES
    (1, 9, 140, true), (2, 9, 70, false),
    (1, 10, 300, false), (1, 11, 250, false), -- washout
    (1, 12, 120, true), (1, 13, 999, false),  -- future observation
    (3, 8, 24, false), (3, 9, 31, true),
    (4, 9, 75, true),
    (5, 8, 0, false), (5, 9, 15, true);

INSERT INTO raw.product (product_id, department, commodity_desc, sub_commodity_desc)
SELECT DISTINCT product_id, 'Grocery', 'Coffee',
       CASE WHEN product_id <= 2 THEN 'Ground' ELSE 'Other' || product_id END
FROM sales;
INSERT INTO raw.transactions
SELECT 1, row_number() OVER (), 7 * week_no, product_id, 1, amount,
       1, 0, 1200, week_no, 0, 0
FROM sales;
INSERT INTO raw.causal_data
SELECT product_id, 1, week_no, '1', '0' FROM sales WHERE display;
-- A repeated display record must not double the sale.
INSERT INTO raw.causal_data VALUES (1, 1, 9, '1', '0');

\ir ../sql/enrichment/00_preflight.sql
\ir ../sql/enrichment/02_dimensions.sql
\ir ../sql/enrichment/03_transaction_context.sql
\ir ../sql/enrichment/04_campaign_coupon.sql
\ir ../sql/enrichment/05_media.sql
\ir ../sql/enrichment/06_transactions_enriched.sql
\ir ../sql/enrichment/07_validate.sql
\ir ../sql/enrichment/08_model_panel.sql
\ir ../sql/enrichment/09_validate_model_panel.sql

\ir ../sql/all_product_counterfactuals/01_periods.sql
\ir ../sql/all_product_counterfactuals/02_predictions.sql
\ir ../sql/all_product_counterfactuals/03_diagnostics.sql
\ir ../sql/all_product_counterfactuals/03_validate.sql

\ir sales_weekly.sql
\ir ../sql/copilot/01_contracts.sql

SELECT product_id, week_no, actual_sales, counterfactual_sales, estimate_status
FROM analytics.model_all_product_wma8_counterfactuals ORDER BY product_id, week_no;

SELECT product_incremental_sales_value AS product_gap,
       category_incremental_sales_value AS category_gap,
       potential_cannibalized_sales_value AS possible_switching
FROM analytics.model_all_product_episode_cannibalization
WHERE product_id = 1 AND episode_start_week = 9;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT FROM analytics.model_all_product_episode_cannibalization
        WHERE product_id = 1 AND episode_start_week = 9
          AND product_incremental_sales_value = 40
          AND category_incremental_sales_value = 10
          AND potential_cannibalized_sales_value = 30 AND NOT causal_claim
    ) THEN RAISE EXCEPTION 'Expected gaps of 40 and 10 and possible switching of 30'; END IF;

    IF (SELECT count(*) FROM analytics.model_all_product_wma8_counterfactuals
        WHERE product_id = 1 AND counterfactual_sales = 100
          AND wma_history_observations = 8 AND history_max_week = 8) <> 2
    THEN RAISE EXCEPTION 'Check first-promotion history and washout'; END IF;

    IF (SELECT count(*) FROM analytics.model_all_product_wma8_counterfactuals
        WHERE (product_id = 3 AND estimate_status = 'SPARSE_HISTORY_FALLBACK' AND counterfactual_sales = 24)
           OR (product_id = 4 AND estimate_status = 'NO_PRIOR_NORMAL_WEEK' AND counterfactual_sales IS NULL)
           OR (product_id = 5 AND estimate_status = 'NO_POSITIVE_PRIOR_NORMAL_SALES' AND counterfactual_sales IS NULL)
    ) <> 3 THEN RAISE EXCEPTION 'Sparse histories are misclassified'; END IF;
END $$;
ROLLBACK;
