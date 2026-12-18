-- The hackathon database already had this relation. Reuse the enriched
-- product-store-week totals when provisioning a new database.
CREATE VIEW analytics.sales_weekly AS
SELECT product_id, store_id, week_no, sales, units
FROM analytics.counterfactual_weekly_panel;
