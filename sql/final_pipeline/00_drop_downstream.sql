-- Explicit reverse-dependency cleanup makes the reviewed final stages rerunnable.
DROP MATERIALIZED VIEW IF EXISTS analytics.model_media_episode_scorecards;
DROP TABLE IF EXISTS analytics.model_scorecard_validation;

DROP MATERIALIZED VIEW IF EXISTS analytics.model_cannibalization_episode_diagnostics;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_subcommodity_counterfactuals;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_product_hierarchy;
DROP TABLE IF EXISTS analytics.model_cannibalization_validation;
DROP TABLE IF EXISTS analytics.model_cannibalization_config;

DROP MATERIALIZED VIEW IF EXISTS analytics.model_product_media_episode_effects;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_product_week_effects;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_product_media_episodes;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_product_week_residual_calibration;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_product_week_counterfactuals;
DROP TABLE IF EXISTS analytics.model_promotion_effect_validation;
DROP TABLE IF EXISTS analytics.model_promotion_effect_config;

DROP MATERIALIZED VIEW IF EXISTS analytics.model_coupon_campaign_funnel;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_coupon_redemption_events;
DROP TABLE IF EXISTS analytics.model_coupon_diagnostic_validation;

DROP MATERIALIZED VIEW IF EXISTS analytics.model_subcommodity_selection;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_subcommodity_metrics;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_subcommodity_predictions;
DROP MATERIALIZED VIEW IF EXISTS analytics.model_subcommodity_week;
DROP TABLE IF EXISTS analytics.model_subcommodity_validation;
DROP TABLE IF EXISTS analytics.model_subcommodity_config;
