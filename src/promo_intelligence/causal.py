"""Leakage-safe wrappers for forecasted counterfactual candidates.

These models predict normal demand. Their residuals are not causal estimates
without the later identification checks described in the project plan.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from catboost import CatBoostClassifier, CatBoostRegressor
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBRegressor


MODEL_NAMES = ("ridge", "xgboost", "catboost")


@dataclass(frozen=True)
class FeatureSpec:
    names: tuple[str, ...]
    categorical: tuple[str, ...]
    numeric: tuple[str, ...]


@dataclass
class HurdleModel:
    classifier: CatBoostClassifier
    positive_regressor: CatBoostRegressor
    categorical: tuple[str, ...]

    def predict_components(
        self, features: pd.DataFrame
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        probability = np.asarray(
            self.classifier.predict_proba(features)[:, 1], dtype=np.float64
        )
        positive_revenue = np.asarray(
            self.positive_regressor.predict(features), dtype=np.float64
        )
        expected_revenue = probability * positive_revenue
        return expected_revenue, probability, positive_revenue

    def save(self, directory: Path) -> tuple[Path, Path]:
        directory.mkdir(parents=True, exist_ok=True)
        classifier_path = directory / "sale_classifier.cbm"
        regressor_path = directory / "positive_revenue_regressor.cbm"
        self.classifier.save_model(classifier_path)
        self.positive_regressor.save_model(regressor_path)
        return classifier_path, regressor_path


def signed_log1p(values: np.ndarray) -> np.ndarray:
    values = np.asarray(values, dtype=np.float64)
    return np.sign(values) * np.log1p(np.abs(values))


def inverse_signed_log1p(values: np.ndarray) -> np.ndarray:
    values = np.asarray(values, dtype=np.float64)
    return np.sign(values) * np.expm1(np.abs(values))


def validate_feature_spec(rows: list[dict[str, Any]]) -> FeatureSpec:
    if not rows:
        raise ValueError("ML feature manifest is empty")
    names = tuple(str(row["feature_name"]) for row in rows)
    if len(names) != len(set(names)):
        raise ValueError("ML feature manifest contains duplicate output names")
    categorical = tuple(
        str(row["feature_name"])
        for row in rows
        if row["feature_type"] == "categorical"
    )
    numeric = tuple(
        str(row["feature_name"])
        for row in rows
        if row["feature_type"] == "numeric"
    )
    if len(categorical) + len(numeric) != len(names):
        raise ValueError("ML feature manifest contains an unsupported feature type")
    return FeatureSpec(names=names, categorical=categorical, numeric=numeric)


def prepare_frame(frame: pd.DataFrame, spec: FeatureSpec) -> pd.DataFrame:
    missing = sorted(set(spec.names) - set(frame.columns))
    if missing:
        raise ValueError(f"Dataset is missing manifest features: {missing}")
    result = frame.loc[:, spec.names].copy()
    for column in spec.categorical:
        result[column] = result[column].fillna("UNKNOWN").astype(str)
    for column in spec.numeric:
        result[column] = pd.to_numeric(result[column], errors="raise").astype(
            np.float32
        )
    return result


def _one_hot_preprocessor(
    spec: FeatureSpec, *, scale_numeric: bool
) -> ColumnTransformer:
    numeric_steps: list[tuple[str, Any]] = [
        ("imputer", SimpleImputer(strategy="median", add_indicator=True))
    ]
    if scale_numeric:
        numeric_steps.append(("scaler", StandardScaler(with_mean=False)))
    return ColumnTransformer(
        transformers=[
            ("numeric", Pipeline(numeric_steps), list(spec.numeric)),
            (
                "categorical",
                OneHotEncoder(
                    handle_unknown="ignore", dtype=np.float32, sparse_output=True
                ),
                list(spec.categorical),
            ),
        ],
        sparse_threshold=1.0,
    )


def fit_candidate(
    model_name: str,
    train_features: pd.DataFrame,
    train_target: np.ndarray,
    spec: FeatureSpec,
    parameters: dict[str, Any],
    random_seed: int,
) -> Any:
    if model_name == "ridge":
        model = Pipeline(
            [
                ("prepare", _one_hot_preprocessor(spec, scale_numeric=True)),
                ("model", Ridge(**parameters)),
            ]
        )
        return model.fit(train_features, train_target)
    if model_name == "xgboost":
        model = Pipeline(
            [
                ("prepare", _one_hot_preprocessor(spec, scale_numeric=False)),
                (
                    "model",
                    XGBRegressor(random_state=random_seed, **parameters),
                ),
            ]
        )
        return model.fit(train_features, train_target)
    if model_name == "catboost":
        model = CatBoostRegressor(random_seed=random_seed, **parameters)
        return model.fit(
            train_features,
            train_target,
            cat_features=list(spec.categorical),
        )
    raise ValueError(f"Unsupported model: {model_name}")


def fit_hurdle_model(
    train_features: pd.DataFrame,
    train_actual: np.ndarray,
    spec: FeatureSpec,
    classifier_parameters: dict[str, Any],
    regressor_parameters: dict[str, Any],
    random_seed: int,
) -> HurdleModel:
    train_actual = np.asarray(train_actual, dtype=np.float64)
    if not np.isfinite(train_actual).all() or (train_actual < 0).any():
        raise ValueError("Hurdle training requires finite nonnegative revenue")
    occurrence = (train_actual > 0).astype(np.int8)
    if np.unique(occurrence).size != 2:
        raise ValueError("Hurdle classifier requires both zero and positive sales")
    classifier = CatBoostClassifier(
        random_seed=random_seed, **classifier_parameters
    ).fit(
        train_features,
        occurrence,
        cat_features=list(spec.categorical),
    )
    positive = train_actual > 0
    regressor = CatBoostRegressor(
        random_seed=random_seed, **regressor_parameters
    ).fit(
        train_features.loc[positive],
        train_actual[positive],
        cat_features=list(spec.categorical),
    )
    return HurdleModel(
        classifier=classifier,
        positive_regressor=regressor,
        categorical=spec.categorical,
    )


def predict_raw(
    model: Any, features: pd.DataFrame, *, target_scale: str
) -> np.ndarray:
    predictions = np.asarray(model.predict(features), dtype=np.float64)
    if target_scale == "signed_log1p":
        return inverse_signed_log1p(predictions)
    if target_scale == "raw_nonnegative":
        return predictions
    raise ValueError(f"Unsupported target scale: {target_scale}")


def save_model(model_name: str, model: Any, path_without_suffix: Path) -> Path:
    path_without_suffix.parent.mkdir(parents=True, exist_ok=True)
    if model_name == "catboost":
        output = path_without_suffix.with_suffix(".cbm")
        model.save_model(output)
    elif model_name == "xgboost":
        output = path_without_suffix.with_suffix(".joblib")
        joblib.dump(model, output)
    elif model_name == "ridge":
        output = path_without_suffix.with_suffix(".joblib")
        joblib.dump(model, output)
    else:
        raise ValueError(f"Unsupported model: {model_name}")
    return output
