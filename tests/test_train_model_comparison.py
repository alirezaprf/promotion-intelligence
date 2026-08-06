from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from promo_intelligence.causal import (
    FeatureSpec,
    fit_candidate,
    inverse_signed_log1p,
    predict_raw,
    signed_log1p,
    validate_feature_spec,
)
from promo_intelligence.train_model_comparison import (
    PredictionSafetyError,
    apply_prediction_policy,
    score_predictions,
    select_winner,
)


def test_signed_log_round_trip_preserves_returns_zero_and_sales() -> None:
    values = np.array([-100.0, -1.0, 0.0, 1.0, 100.0])
    assert np.allclose(inverse_signed_log1p(signed_log1p(values)), values)


def test_feature_manifest_rejects_unknown_types() -> None:
    with pytest.raises(ValueError, match="unsupported feature type"):
        validate_feature_spec(
            [{"feature_name": "leak", "feature_type": "target"}]
        )


@pytest.mark.parametrize("model_name", ["ridge", "xgboost", "catboost"])
def test_candidate_fit_predict_smoke(model_name: str) -> None:
    spec = FeatureSpec(
        names=("product_category", "history"),
        categorical=("product_category",),
        numeric=("history",),
    )
    features = pd.DataFrame(
        {
            "product_category": ["A", "B"] * 15,
            "history": np.linspace(0.0, 10.0, 30, dtype=np.float32),
        }
    )
    actual = np.linspace(0.0, 20.0, 30)
    model_config = {
        "ridge": {
            "target_scale": "signed_log1p",
            "parameters": {"alpha": 1.0, "solver": "lsqr"},
        },
        "xgboost": {
            "target_scale": "raw_nonnegative",
            "parameters": {
                "objective": "reg:tweedie",
                "tweedie_variance_power": 1.3,
                "n_estimators": 3,
                "max_depth": 2,
                "n_jobs": 1,
            },
        },
        "catboost": {
            "target_scale": "raw_nonnegative",
            "parameters": {
                "loss_function": "Tweedie:variance_power=1.3",
                "iterations": 3,
                "depth": 2,
                "verbose": False,
                "allow_writing_files": False,
            },
        },
    }[model_name]
    model = fit_candidate(
        model_name,
        features,
        (
            signed_log1p(actual)
            if model_config["target_scale"] == "signed_log1p"
            else actual
        ),
        spec,
        model_config["parameters"],
        random_seed=42,
    )
    predictions = predict_raw(
        model, features, target_scale=model_config["target_scale"]
    )
    assert predictions.shape == actual.shape
    assert np.isfinite(predictions).all()


def test_scoring_uses_normal_rows_and_common_baseline_subset() -> None:
    evaluation = pd.DataFrame(
        {
            "target_sales": [10.0, 20.0, 1000.0],
            "period_label_2w": ["NORMAL", "NORMAL", "MEDIA_PROMO"],
            "selected_baseline_has_history": [True, False, True],
            "promotion_effect_eligible": [False, False, True],
        }
    )
    records = score_predictions(
        evaluation,
        np.array([11.0, 22.0, 0.0]),
        fold_id="validation_1",
        model_name="ridge",
        raw_negative_rate=0.0,
    )
    by_scope = {row["scope"]: row for row in records}
    assert by_scope["normal_all"]["target_rows"] == 2
    assert by_scope["normal_common"]["target_rows"] == 1
    assert by_scope["promo_diagnostic"]["target_rows"] == 1


def test_prediction_policy_stops_nonfinite_and_extreme_outputs() -> None:
    config = {
        "sanity": {
            "maximum_raw_negative_rate": 0.20,
            "maximum_p99_to_train_p99_ratio": 20.0,
        }
    }
    with pytest.raises(PredictionSafetyError, match="non-finite"):
        apply_prediction_policy(
            np.array([1.0, np.inf]),
            np.array([1.0, 2.0]),
            config,
            model_name="ridge",
            fold_id="validation_1",
        )
    with pytest.raises(PredictionSafetyError, match="p99 scale"):
        apply_prediction_policy(
            np.array([1000.0, 1000.0]),
            np.array([1.0, 2.0]),
            config,
            model_name="ridge",
            fold_id="validation_1",
        )


def test_selection_keeps_baseline_without_required_improvement() -> None:
    config = {
        "validation_folds": ["validation_1", "validation_2"],
        "minimum_relative_wape_improvement": 0.05,
        "maximum_fold_wape_regression": 0.05,
        "maximum_absolute_bias_increase": 0.10,
    }
    records = []
    for fold in config["validation_folds"]:
        records.append(
            {
                "fold_id": fold,
                "model_name": "rolling_median_13",
                "scope": "normal_common",
                "target_rows": 100,
                "absolute_error_sum": 100.0,
                "absolute_actual_sum": 100.0,
                "signed_error_sum": -20.0,
                "actual_sum": 100.0,
                "wape": 1.0,
                "mae": 2.0,
                "bias": -0.2,
            }
        )
        for name, wape in (("ridge", 0.98), ("xgboost", 1.1), ("catboost", 1.2)):
            records.append(
                {
                    "fold_id": fold,
                    "model_name": name,
                    "scope": "normal_common",
                    "target_rows": 100,
                    "absolute_error_sum": wape * 100.0,
                    "absolute_actual_sum": 100.0,
                    "signed_error_sum": -20.0,
                    "actual_sum": 100.0,
                    "wape": wape,
                    "mae": 2.0,
                    "bias": -0.2,
                }
            )
    selection = select_winner(records, config)
    assert selection["winner"] == "rolling_median_13"
    assert not selection["advanced_accepted"]
