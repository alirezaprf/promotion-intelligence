CREATE MATERIALIZED VIEW analytics.model_backtest_folds AS
SELECT
    1 AS fold_sequence,
    'validation_1'::text AS fold_id,
    cfg.min_week AS train_start_week,
    cfg.ranking_end_week AS train_end_week,
    cfg.validation_1_start_week AS evaluation_start_week,
    cfg.validation_1_end_week AS evaluation_end_week,
    'VALIDATION'::text AS evaluation_role
FROM analytics.modeling_panel_config AS cfg
UNION ALL
SELECT
    2,
    'validation_2',
    cfg.min_week,
    cfg.validation_1_end_week,
    cfg.validation_2_start_week,
    cfg.validation_2_end_week,
    'VALIDATION'
FROM analytics.modeling_panel_config AS cfg
UNION ALL
SELECT
    3,
    'final_test',
    cfg.min_week,
    cfg.validation_2_end_week,
    cfg.final_test_start_week,
    cfg.final_test_end_week,
    'TEST'
FROM analytics.modeling_panel_config AS cfg;

CREATE UNIQUE INDEX model_backtest_folds_sequence
    ON analytics.model_backtest_folds (fold_sequence);
CREATE UNIQUE INDEX model_backtest_folds_id
    ON analytics.model_backtest_folds (fold_id);

-- Small reusable calendar map. Downstream features join this table instead of
-- duplicating split conditions in Python or SQL.
CREATE MATERIALIZED VIEW analytics.model_week_fold_assignments AS
SELECT
    folds.fold_id,
    folds.fold_sequence,
    week.week_no,
    CASE
        WHEN week.week_no BETWEEN folds.train_start_week AND folds.train_end_week
            THEN 'TRAIN'
        WHEN week.week_no BETWEEN folds.evaluation_start_week AND folds.evaluation_end_week
            THEN 'EVALUATION'
        ELSE 'OUTSIDE'
    END AS split_role
FROM analytics.model_backtest_folds AS folds
CROSS JOIN analytics.modeling_panel_config AS cfg
CROSS JOIN LATERAL generate_series(cfg.min_week, cfg.max_week) AS week(week_no);

CREATE UNIQUE INDEX model_week_fold_assignments_key
    ON analytics.model_week_fold_assignments (fold_id, week_no);
CREATE INDEX model_week_fold_assignments_lookup
    ON analytics.model_week_fold_assignments (week_no, split_role);

-- Episode status is fold-specific. A promotion is evaluation-eligible only if
-- the complete episode and its full two-week washout fit inside the evaluation
-- window. Boundary episodes remain visible but cannot contribute lift metrics.
CREATE MATERIALIZED VIEW analytics.model_episode_fold_assignments AS
SELECT
    folds.fold_id,
    folds.fold_sequence,
    episode.media_episode_id,
    episode.product_id,
    episode.store_id,
    episode.episode_start_week,
    episode.episode_end_week,
    episode.episode_end_week + 2 AS washout_end_week,
    CASE
        WHEN episode.episode_end_week + 2 <= folds.train_end_week
            THEN 'TRAIN_HISTORY'
        WHEN episode.episode_start_week >= folds.evaluation_start_week
         AND episode.episode_end_week + 2 <= folds.evaluation_end_week
            THEN 'EVALUATION_COMPLETE'
        WHEN episode.episode_start_week <= folds.evaluation_end_week
         AND episode.episode_end_week + 2 >= folds.evaluation_start_week
            THEN 'BOUNDARY_EXCLUDED'
        ELSE 'OUTSIDE'
    END AS episode_fold_status
FROM analytics.model_media_episodes AS episode
CROSS JOIN analytics.model_backtest_folds AS folds;

CREATE UNIQUE INDEX model_episode_fold_assignments_key
    ON analytics.model_episode_fold_assignments (fold_id, media_episode_id);
CREATE INDEX model_episode_fold_assignments_status
    ON analytics.model_episode_fold_assignments (fold_id, episode_fold_status);

COMMENT ON MATERIALIZED VIEW analytics.model_episode_fold_assignments IS
    'Fold-specific media episode integrity. Only EVALUATION_COMPLETE episodes may contribute promotion-effect metrics.';
