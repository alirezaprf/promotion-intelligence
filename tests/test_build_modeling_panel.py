import json
from argparse import Namespace

import pytest

from promo_intelligence.build_modeling_panel import (
    build,
    default_sql_dir,
    load_settings,
    sql_files,
)


def test_modeling_sql_runs_in_numbered_order() -> None:
    names = [path.name for path in sql_files(default_sql_dir())]

    assert names == sorted(names)
    assert names[0] == "00_preflight.sql"
    assert names[-1] == "17_validate_ml_dataset.sql"


def test_config_rejects_future_ranking_boundary(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "min_week": 10,
                "max_week": 50,
                "ranking_end_week": 51,
                "validation_1_start_week": 52,
                "validation_1_end_week": 60,
                "validation_2_start_week": 61,
                "validation_2_end_week": 70,
                "final_test_start_week": 71,
                "final_test_end_week": 50,
                "top_products": 100,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="ranges"):
        load_settings(path)


def test_config_rejects_boolean_integer(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "min_week": 10,
                "max_week": 101,
                "ranking_end_week": 70,
                "validation_1_start_week": 71,
                "validation_1_end_week": 80,
                "validation_2_start_week": 81,
                "validation_2_end_week": 90,
                "final_test_start_week": 91,
                "final_test_end_week": 101,
                "top_products": True,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="integers"):
        load_settings(path)


def test_invalid_work_mem_is_rejected_before_connecting() -> None:
    args = Namespace(
        work_mem="all of it",
        config=None,
        sql_dir=default_sql_dir(),
    )

    with pytest.raises(ValueError, match="--work-mem"):
        build(args)


def test_panel_preserves_zero_sale_media_events() -> None:
    scope = (default_sql_dir() / "02_scope.sql").read_text(encoding="utf-8")
    keys = (default_sql_dir() / "03_panel_keys.sql").read_text(encoding="utf-8")
    panel = (default_sql_dir() / "04_panel.sql").read_text(encoding="utf-8")

    assert "FROM raw.causal_data AS c" in scope
    assert "SELECT product_id, store_id, week_no\n    FROM analytics.model_media_events" in keys
    assert "WHEN k.store_observed_this_week THEN 0::numeric" in panel


def test_unknown_media_is_never_normal_eligible() -> None:
    panel = (default_sql_dir() / "04_panel.sql").read_text(encoding="utf-8")
    validation = (default_sql_dir() / "05_validate.sql").read_text(encoding="utf-8")

    assert "WHEN NOT k.media_scope_known THEN 'UNKNOWN'" in panel
    assert "k.media_scope_known" in panel
    assert "pre_washout_normal_eligible AND media_state <> 'NO_MEDIA'" in validation


def test_washout_uses_prior_weeks_only() -> None:
    periods = (default_sql_dir() / "06_period_labels.sql").read_text(
        encoding="utf-8"
    )

    assert "media_previous_1.week_no = p.week_no - 1" in periods
    assert "media_previous_2.week_no = p.week_no - 2" in periods
    assert "campaign_previous_1.week_no = p.week_no - 1" in periods
    assert "campaign_previous_2.week_no = p.week_no - 2" in periods
    assert "p.week_no +" not in periods


def test_two_week_normal_eligibility_is_guarded() -> None:
    validation = (default_sql_dir() / "07_validate_period_labels.sql").read_text(
        encoding="utf-8"
    )

    assert "is_washout_1w AND NOT is_washout_2w" in validation
    assert "media_state <> 'NO_MEDIA'" in validation
    assert "OR sales IS NULL" in validation


def test_panel_extends_entity_boundary_for_washout() -> None:
    keys = (default_sql_dir() / "03_panel_keys.sql").read_text(encoding="utf-8")
    validation = (default_sql_dir() / "07_validate_period_labels.sql").read_text(
        encoding="utf-8"
    )

    assert "least(b.last_active_week + 2, cfg.max_week)" in keys
    assert "promotion.week_no + 1" in validation
    assert "least(promotion.week_no + 2, cfg.max_week)" in validation
    assert "Observable post-promotion washout week is missing" in validation


def test_fold_config_rejects_gaps(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "min_week": 10,
                "max_week": 101,
                "ranking_end_week": 70,
                "validation_1_start_week": 72,
                "validation_1_end_week": 80,
                "validation_2_start_week": 81,
                "validation_2_end_week": 90,
                "final_test_start_week": 91,
                "final_test_end_week": 101,
                "top_products": 100,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="ranges"):
        load_settings(path)


def test_complete_evaluation_episodes_include_washout() -> None:
    folds = (default_sql_dir() / "08_folds.sql").read_text(encoding="utf-8")
    validation = (default_sql_dir() / "09_validate_folds.sql").read_text(
        encoding="utf-8"
    )

    assert "episode.episode_end_week + 2 AS washout_end_week" in folds
    assert "episode.episode_end_week + 2 <= folds.evaluation_end_week" in folds
    assert "assignment.washout_end_week > folds.evaluation_end_week" in validation


def test_feature_windows_end_before_current_week() -> None:
    features = (default_sql_dir() / "10_features.sql").read_text(encoding="utf-8")

    assert "RANGE BETWEEN 4 PRECEDING AND 1 PRECEDING" in features
    assert "RANGE BETWEEN 8 PRECEDING AND 1 PRECEDING" in features
    assert "RANGE BETWEEN 13 PRECEDING AND 1 PRECEDING" in features
    assert "RANGE BETWEEN 4 PRECEDING AND CURRENT ROW" not in features
    assert "RANGE BETWEEN 8 PRECEDING AND CURRENT ROW" not in features
    assert "RANGE BETWEEN 13 PRECEDING AND CURRENT ROW" not in features


def test_observed_lags_are_not_default_counterfactual_features() -> None:
    features = (default_sql_dir() / "10_features.sql").read_text(encoding="utf-8")
    validation = (default_sql_dir() / "11_validate_features.sql").read_text(
        encoding="utf-8"
    )

    assert "('observed_sales_lag_1', 'observed_history', 'numeric', false" in features
    assert "'observed_sales_lag_1'," in validation
    assert "contaminated history entered the default feature whitelist" in validation


def test_feature_layer_has_hierarchical_fallbacks() -> None:
    features = (default_sql_dir() / "10_features.sql").read_text(encoding="utf-8")

    assert "model_product_week_history" in features
    assert "model_category_store_week_history" in features
    assert "product_normal_store_observations_prev_13" in features
    assert "category_store_normal_observations_prev_13" in features


def test_baseline_history_stops_before_prediction_week() -> None:
    baselines = (default_sql_dir() / "12_baselines.sql").read_text(encoding="utf-8")

    assert "h.week_no < feature.week_no" in baselines
    assert "h.week_no <= feature.week_no" not in baselines


def test_baseline_modes_are_explicit() -> None:
    baselines = (default_sql_dir() / "12_baselines.sql").read_text(encoding="utf-8")

    assert "history_mode IN ('reference', 'observed', 'normal')" in baselines
    assert "WHERE h.normal_demand_eligible_2w" in baselines
    assert "('rolling_median_13', 'normal'" in baselines
    assert "('seasonal_median_lags', 'normal'" in baselines


def test_insufficient_baseline_history_stays_null() -> None:
    baselines = (default_sql_dir() / "12_baselines.sql").read_text(encoding="utf-8")
    validation = (default_sql_dir() / "13_validate_baselines.sql").read_text(
        encoding="utf-8"
    )

    assert "ELSE NULL" in baselines
    assert "NOT has_sufficient_history AND predicted_sales IS NOT NULL" in validation


def test_observed_ewm_ignores_null_target_weights() -> None:
    baselines = (default_sql_dir() / "12_baselines.sql").read_text(encoding="utf-8")

    denominator_guard = """sum(power(0.6, feature.week_no - h.week_no - 1)) FILTER (
                WHERE h.sales IS NOT NULL
            )"""
    assert denominator_guard in baselines
    assert baselines.count("WHERE h.sales IS NOT NULL") >= 6


def test_baseline_selection_never_uses_final_test_or_promo_rows() -> None:
    evaluation = (default_sql_dir() / "14_evaluate_baselines.sql").read_text(
        encoding="utf-8"
    )
    validation = (
        default_sql_dir() / "15_validate_baseline_evaluation.sql"
    ).read_text(encoding="utf-8")

    assert "fold.evaluation_role = 'VALIDATION'" in evaluation
    assert "metric.segment_value = 'NORMAL'" in evaluation
    assert "metric.history_mode = 'normal'" in evaluation
    assert "'final_test' = ANY(selection_folds)" in validation


def test_mase_scale_uses_exact_normal_training_weeks() -> None:
    evaluation = (default_sql_dir() / "14_evaluate_baselines.sql").read_text(
        encoding="utf-8"
    )

    assert "assignment.split_role = 'TRAIN'" in evaluation
    assert "panel.normal_demand_eligible_2w" in evaluation
    assert "previous.week_no = current.week_no - 1" in evaluation


def test_ml_training_rows_are_normal_only() -> None:
    dataset = (default_sql_dir() / "16_ml_dataset.sql").read_text(encoding="utf-8")
    validation = (default_sql_dir() / "17_validate_ml_dataset.sql").read_text(
        encoding="utf-8"
    )

    assert "assignment.split_role = 'TRAIN'" in dataset
    assert "feature.normal_demand_eligible_2w" in dataset
    assert "period_label_2w <> 'NORMAL'" in validation


def test_ml_log_transforms_preserve_nulls() -> None:
    dataset = (default_sql_dir() / "16_ml_dataset.sql").read_text(encoding="utf-8")
    validation = (default_sql_dir() / "17_validate_ml_dataset.sql").read_text(
        encoding="utf-8"
    )

    assert "abs(feature.normal_sales_mean_prev_4)::double precision" in dataset
    assert "sign(feature.normal_sales_mean_prev_4)" in dataset
    assert "coalesce(feature.normal_sales_mean_prev_4" not in dataset
    assert "target_sales IS NULL AND target_sales_signed_log1p IS NOT NULL" in validation
    assert "target_sales < 0" in validation


def test_ml_manifest_matches_reviewed_feature_whitelist() -> None:
    validation = (default_sql_dir() / "17_validate_ml_dataset.sql").read_text(
        encoding="utf-8"
    )

    assert "ML manifest disagrees with default counterfactual feature whitelist" in validation
    assert "WHERE counterfactual_default" in validation
