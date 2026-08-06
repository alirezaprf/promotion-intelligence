ALTER TABLE analytics.modeling_panel_validation
    ADD COLUMN backtest_folds integer,
    ADD COLUMN week_fold_rows bigint,
    ADD COLUMN episode_fold_rows bigint,
    ADD COLUMN complete_evaluation_episode_assignments bigint,
    ADD COLUMN boundary_excluded_episode_assignments bigint,
    ADD COLUMN final_test_complete_episodes bigint,
    ADD COLUMN final_test_boundary_episodes bigint;

UPDATE analytics.modeling_panel_validation
SET
    backtest_folds = (
        SELECT count(*) FROM analytics.model_backtest_folds
    ),
    week_fold_rows = (
        SELECT count(*) FROM analytics.model_week_fold_assignments
    ),
    episode_fold_rows = (
        SELECT count(*) FROM analytics.model_episode_fold_assignments
    ),
    complete_evaluation_episode_assignments = (
        SELECT count(*) FROM analytics.model_episode_fold_assignments
        WHERE episode_fold_status = 'EVALUATION_COMPLETE'
    ),
    boundary_excluded_episode_assignments = (
        SELECT count(*) FROM analytics.model_episode_fold_assignments
        WHERE episode_fold_status = 'BOUNDARY_EXCLUDED'
    ),
    final_test_complete_episodes = (
        SELECT count(*) FROM analytics.model_episode_fold_assignments
        WHERE fold_id = 'final_test'
          AND episode_fold_status = 'EVALUATION_COMPLETE'
    ),
    final_test_boundary_episodes = (
        SELECT count(*) FROM analytics.model_episode_fold_assignments
        WHERE fold_id = 'final_test'
          AND episode_fold_status = 'BOUNDARY_EXCLUDED'
    );

DO $$
DECLARE
    audit analytics.modeling_panel_validation%ROWTYPE;
    expected_week_fold_rows bigint;
BEGIN
    SELECT * INTO STRICT audit FROM analytics.modeling_panel_validation;

    SELECT count(*) * (cfg.max_week - cfg.min_week + 1)
    INTO expected_week_fold_rows
    FROM analytics.model_backtest_folds
    CROSS JOIN analytics.modeling_panel_config AS cfg
    GROUP BY cfg.max_week, cfg.min_week;

    IF audit.backtest_folds <> 3 THEN
        RAISE EXCEPTION 'Expected 3 backtest folds, found %', audit.backtest_folds;
    END IF;

    IF audit.week_fold_rows <> expected_week_fold_rows THEN
        RAISE EXCEPTION 'Week-fold coverage failed: expected %, found %',
            expected_week_fold_rows, audit.week_fold_rows;
    END IF;

    IF audit.episode_fold_rows <> audit.media_episodes * audit.backtest_folds THEN
        RAISE EXCEPTION 'Every media episode must have one assignment per fold';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_backtest_folds
        WHERE train_start_week > train_end_week
           OR train_end_week >= evaluation_start_week
           OR evaluation_start_week > evaluation_end_week
    ) THEN
        RAISE EXCEPTION 'Chronological fold ordering failed';
    END IF;

    IF EXISTS (
        SELECT 1
        FROM analytics.model_episode_fold_assignments AS assignment
        JOIN analytics.model_backtest_folds AS folds USING (fold_id)
        WHERE assignment.episode_fold_status = 'EVALUATION_COMPLETE'
          AND (
              assignment.episode_start_week < folds.evaluation_start_week
              OR assignment.washout_end_week > folds.evaluation_end_week
          )
    ) THEN
        RAISE EXCEPTION 'Incomplete media episode entered evaluation';
    END IF;
END $$;

ANALYZE analytics.model_backtest_folds;
ANALYZE analytics.model_week_fold_assignments;
ANALYZE analytics.model_episode_fold_assignments;
