-- The runner wraps the rebuild in one transaction, so a later failure restores
-- the previously committed modeling panel.
DROP MATERIALIZED VIEW IF EXISTS analytics.model_baseline_predictions;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_baseline_context;
DROP TABLE IF EXISTS analytics.model_baseline_catalog;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_features_weekly;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_category_store_week_history;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_product_week_history;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_entity_history;
DROP TABLE IF EXISTS analytics.model_feature_catalog;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_episode_fold_assignments;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_week_fold_assignments;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_backtest_folds;
DROP MATERIALIZED VIEW IF EXISTS analytics.modeling_panel_labeled;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_media_episodes;
DROP MATERIALIZED VIEW IF EXISTS analytics.modeling_panel;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_panel_keys;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_entity_bounds;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_store_active_weeks;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_sales_weekly;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_media_scope_stores;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_media_scope_products;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_media_events;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_ranked_products;
DROP TABLE IF EXISTS analytics.modeling_panel_validation;
DROP TABLE IF EXISTS analytics.modeling_panel_config;
