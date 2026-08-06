"""Train and evaluate fold-aware normal-demand forecasting candidates."""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import psycopg2
from psycopg2 import sql
from psycopg2.extras import RealDictCursor

from promo_intelligence.causal import (
    MODEL_NAMES,
    FeatureSpec,
    fit_candidate,
    predict_raw,
    prepare_frame,
    save_model,
    validate_feature_spec,
)


META_COLUMNS = (
    "product_id",
    "store_id",
    "week_no",
    "target_sales",
    "target_sales_signed_log1p",
    "period_label_2w",
    "promotion_effect_eligible",
    "selected_baseline_prediction",
    "selected_baseline_has_history",
)


class PredictionSafetyError(RuntimeError):
    """Raised when model outputs are materially implausible."""


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    if tuple(config.get("validation_folds", ())) != (
        "validation_1",
        "validation_2",
    ):
        raise ValueError("Validation folds must remain validation_1 and validation_2")
    if config.get("final_test_fold") != "final_test":
        raise ValueError("Final-test fold must remain final_test")
    if set(MODEL_NAMES) - set(config):
        raise ValueError("Configuration is missing one or more required models")
    for model_name in MODEL_NAMES:
        model_config = config[model_name]
        if model_config.get("target_scale") not in {
            "signed_log1p",
            "raw_nonnegative",
        }:
            raise ValueError(f"Invalid target scale for {model_name}")
        if not isinstance(model_config.get("parameters"), dict):
            raise ValueError(f"Missing parameter mapping for {model_name}")
    return config


def connection_kwargs(args: argparse.Namespace) -> dict[str, Any]:
    if args.dsn:
        return {"dsn": args.dsn}
    return {
        "host": args.host,
        "port": args.port,
        "dbname": args.database,
        "user": args.user,
        "password": os.getenv("PGPASSWORD"),
        "application_name": "promo_intelligence_model_comparison",
    }


def load_feature_spec(connection: Any) -> tuple[FeatureSpec, list[dict[str, Any]]]:
    with connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            """
            SELECT feature_name, source_feature_name, feature_type,
                   transformation, missing_strategy
            FROM analytics.model_ml_feature_manifest
            ORDER BY feature_name
            """
        )
        rows = [dict(row) for row in cursor.fetchall()]
    return validate_feature_spec(rows), rows


def _select_sql(spec: FeatureSpec, eligibility: str) -> sql.Composed:
    if eligibility not in {"training_eligible", "forecast_evaluation_eligible"}:
        raise ValueError("Unsupported eligibility column")
    columns = [sql.Identifier(column) for column in (*META_COLUMNS, *spec.names)]
    return sql.SQL("SELECT {} FROM analytics.model_ml_dataset ").format(
        sql.SQL(", ").join(columns)
    ) + sql.SQL("WHERE fold_id = %s AND {} ORDER BY product_id, store_id, week_no").format(
        sql.Identifier(eligibility)
    )


def load_fold_frame(
    connection: Any, fold_id: str, spec: FeatureSpec, *, training: bool
) -> pd.DataFrame:
    query = _select_sql(
        spec, "training_eligible" if training else "forecast_evaluation_eligible"
    )
    with connection.cursor() as cursor:
        cursor.execute(query, (fold_id,))
        columns = [description.name for description in cursor.description]
        rows = cursor.fetchall()
    frame = pd.DataFrame.from_records(rows, columns=columns)
    if frame.empty:
        role = "training" if training else "evaluation"
        raise ValueError(f"No {role} rows found for {fold_id}")
    return frame


def metric_record(
    actual: np.ndarray,
    predicted: np.ndarray,
    *,
    fold_id: str,
    model_name: str,
    scope: str,
    target_rows: int,
    raw_negative_rate: float = 0.0,
) -> dict[str, Any]:
    actual = np.asarray(actual, dtype=np.float64)
    predicted = np.asarray(predicted, dtype=np.float64)
    if len(actual) != len(predicted) or not len(actual):
        raise ValueError("Metrics require equal non-empty actual and prediction arrays")
    error = predicted - actual
    absolute_error_sum = float(np.abs(error).sum())
    absolute_actual_sum = float(np.abs(actual).sum())
    signed_error_sum = float(error.sum())
    actual_sum = float(actual.sum())
    squared_error_sum = float(np.square(error).sum())
    return {
        "fold_id": fold_id,
        "model_name": model_name,
        "scope": scope,
        "target_rows": int(target_rows),
        "predicted_rows": int(len(predicted)),
        "coverage": float(len(predicted) / target_rows),
        "absolute_error_sum": absolute_error_sum,
        "absolute_actual_sum": absolute_actual_sum,
        "signed_error_sum": signed_error_sum,
        "actual_sum": actual_sum,
        "squared_error_sum": squared_error_sum,
        "mae": float(absolute_error_sum / len(actual)),
        "wape": (
            float(absolute_error_sum / absolute_actual_sum)
            if absolute_actual_sum
            else None
        ),
        "bias": float(signed_error_sum / actual_sum) if actual_sum else None,
        "rmse": float(np.sqrt(squared_error_sum / len(actual))),
        "raw_negative_rate": float(raw_negative_rate),
    }


def score_predictions(
    evaluation: pd.DataFrame,
    predicted: np.ndarray,
    *,
    fold_id: str,
    model_name: str,
    raw_negative_rate: float,
) -> list[dict[str, Any]]:
    normal = evaluation["period_label_2w"].eq("NORMAL").to_numpy()
    common = normal & evaluation["selected_baseline_has_history"].fillna(False).to_numpy()
    promo = evaluation["promotion_effect_eligible"].fillna(False).to_numpy()
    records = [
        metric_record(
            evaluation.loc[normal, "target_sales"].to_numpy(),
            predicted[normal],
            fold_id=fold_id,
            model_name=model_name,
            scope="normal_all",
            target_rows=int(normal.sum()),
            raw_negative_rate=raw_negative_rate,
        ),
        metric_record(
            evaluation.loc[common, "target_sales"].to_numpy(),
            predicted[common],
            fold_id=fold_id,
            model_name=model_name,
            scope="normal_common",
            target_rows=int(common.sum()),
            raw_negative_rate=raw_negative_rate,
        ),
    ]
    if promo.any():
        records.append(
            metric_record(
                evaluation.loc[promo, "target_sales"].to_numpy(),
                predicted[promo],
                fold_id=fold_id,
                model_name=model_name,
                scope="promo_diagnostic",
                target_rows=int(promo.sum()),
                raw_negative_rate=raw_negative_rate,
            )
        )
    return records


def score_baseline(evaluation: pd.DataFrame, fold_id: str) -> dict[str, Any]:
    common = (
        evaluation["period_label_2w"].eq("NORMAL")
        & evaluation["selected_baseline_has_history"].fillna(False)
        & evaluation["selected_baseline_prediction"].notna()
    )
    return metric_record(
        evaluation.loc[common, "target_sales"].to_numpy(),
        evaluation.loc[common, "selected_baseline_prediction"].to_numpy(),
        fold_id=fold_id,
        model_name="rolling_median_13",
        scope="normal_common",
        target_rows=int(common.sum()),
    )


def apply_prediction_policy(
    raw_predictions: np.ndarray,
    train_actual: np.ndarray,
    config: dict[str, Any],
    *,
    model_name: str,
    fold_id: str,
) -> tuple[np.ndarray, dict[str, float]]:
    raw_predictions = np.asarray(raw_predictions, dtype=np.float64)
    if not np.isfinite(raw_predictions).all():
        raise PredictionSafetyError(f"{model_name}/{fold_id}: non-finite prediction")
    negative_rate = float((raw_predictions < 0).mean())
    train_p99 = float(np.quantile(np.abs(train_actual), 0.99))
    prediction_p99 = float(np.quantile(np.abs(raw_predictions), 0.99))
    ratio = prediction_p99 / max(train_p99, 1.0)
    sanity = config["sanity"]
    if negative_rate > sanity["maximum_raw_negative_rate"]:
        raise PredictionSafetyError(
            f"{model_name}/{fold_id}: negative prediction rate {negative_rate:.3f}"
        )
    if ratio > sanity["maximum_p99_to_train_p99_ratio"]:
        raise PredictionSafetyError(
            f"{model_name}/{fold_id}: p99 scale ratio {ratio:.2f}"
        )
    # A zero floor is valid only when this fold's training target has no returns.
    predictions = np.maximum(raw_predictions, 0) if train_actual.min() >= 0 else raw_predictions
    return predictions, {
        "raw_negative_rate": negative_rate,
        "train_actual_p99": train_p99,
        "prediction_p99": prediction_p99,
        "p99_ratio": ratio,
    }


def pooled_metric(records: list[dict[str, Any]], model_name: str) -> dict[str, Any]:
    selected = [
        row
        for row in records
        if row["model_name"] == model_name and row["scope"] == "normal_common"
    ]
    if len(selected) != 2:
        raise ValueError(f"Expected two validation folds for {model_name}")
    target_rows = sum(row["target_rows"] for row in selected)
    absolute_error_sum = sum(row["absolute_error_sum"] for row in selected)
    absolute_actual_sum = sum(row["absolute_actual_sum"] for row in selected)
    signed_error_sum = sum(row["signed_error_sum"] for row in selected)
    actual_sum = sum(row["actual_sum"] for row in selected)
    return {
        "model_name": model_name,
        "folds": [row["fold_id"] for row in selected],
        "wape": float(absolute_error_sum / absolute_actual_sum),
        "mae": float(absolute_error_sum / target_rows),
        "bias": float(signed_error_sum / actual_sum) if actual_sum else None,
        "fold_wape": {row["fold_id"]: row["wape"] for row in selected},
    }


def select_winner(records: list[dict[str, Any]], config: dict[str, Any]) -> dict[str, Any]:
    baseline = pooled_metric(records, "rolling_median_13")
    candidates = [pooled_metric(records, name) for name in MODEL_NAMES]
    candidates.sort(key=lambda row: (row["wape"], MODEL_NAMES.index(row["model_name"])))
    best = candidates[0]
    relative_improvement = (
        (baseline["wape"] - best["wape"]) / baseline["wape"]
        if baseline["wape"]
        else 0.0
    )
    fold_stable = all(
        best["fold_wape"][fold]
        <= baseline["fold_wape"][fold] * (1 + config["maximum_fold_wape_regression"])
        for fold in config["validation_folds"]
    )
    bias_ok = (
        best["bias"] is not None
        and baseline["bias"] is not None
        and abs(best["bias"])
        <= abs(baseline["bias"]) + config["maximum_absolute_bias_increase"]
    )
    accepted = (
        relative_improvement >= config["minimum_relative_wape_improvement"]
        and fold_stable
        and bias_ok
    )
    return {
        "winner": best["model_name"] if accepted else baseline["model_name"],
        "advanced_candidate": best["model_name"],
        "advanced_accepted": accepted,
        "relative_wape_improvement": relative_improvement,
        "fold_stable": fold_stable,
        "bias_acceptable": bias_ok,
        "baseline": baseline,
        "candidates": candidates,
    }


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")


def _run_id(phase: str, config: dict[str, Any], manifest: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256(
        json.dumps({"config": config, "manifest": manifest}, sort_keys=True).encode()
    ).hexdigest()[:10]
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{phase}-{timestamp}-{digest}"


def prediction_frame(
    evaluation: pd.DataFrame, predicted: np.ndarray, model_name: str
) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "product_id": evaluation["product_id"],
            "store_id": evaluation["store_id"],
            "week_no": evaluation["week_no"],
            "period_label_2w": evaluation["period_label_2w"],
            "promotion_effect_eligible": evaluation["promotion_effect_eligible"],
            "actual_sales": evaluation["target_sales"],
            "predicted_sales": predicted,
            "model_name": model_name,
        }
    )


def run_validation(
    connection: Any,
    config: dict[str, Any],
    spec: FeatureSpec,
    manifest: list[dict[str, Any]],
    output_dir: Path,
) -> dict[str, Any]:
    run_id = _run_id("validation", config, manifest)
    run_dir = output_dir / "runs" / run_id
    metrics: list[dict[str, Any]] = []
    audits: list[dict[str, Any]] = []
    started = time.perf_counter()
    for fold_id in config["validation_folds"]:
        training = load_fold_frame(connection, fold_id, spec, training=True)
        evaluation = load_fold_frame(connection, fold_id, spec, training=False)
        train_features = prepare_frame(training, spec)
        evaluation_features = prepare_frame(evaluation, spec)
        train_actual = training["target_sales"].to_numpy(dtype=np.float64)
        metrics.append(score_baseline(evaluation, fold_id))
        for model_name in MODEL_NAMES:
            model_started = time.perf_counter()
            model_config = config[model_name]
            target_scale = model_config["target_scale"]
            if target_scale == "raw_nonnegative":
                if (train_actual < 0).any():
                    raise PredictionSafetyError(
                        f"{model_name}/{fold_id}: Tweedie target contains returns"
                    )
                train_target = train_actual
            else:
                train_target = training["target_sales_signed_log1p"].to_numpy(
                    dtype=np.float64
                )
            model = fit_candidate(
                model_name,
                train_features,
                train_target,
                spec,
                model_config["parameters"],
                config["random_seed"],
            )
            raw_predictions = predict_raw(
                model, evaluation_features, target_scale=target_scale
            )
            predictions, audit = apply_prediction_policy(
                raw_predictions,
                train_actual,
                config,
                model_name=model_name,
                fold_id=fold_id,
            )
            model_metrics = score_predictions(
                evaluation,
                predictions,
                fold_id=fold_id,
                model_name=model_name,
                raw_negative_rate=audit["raw_negative_rate"],
            )
            if any(
                row["wape"] is not None
                and row["scope"] == "normal_all"
                and row["wape"] > config["sanity"]["maximum_wape"]
                for row in model_metrics
            ):
                raise PredictionSafetyError(f"{model_name}/{fold_id}: WAPE safety stop")
            metrics.extend(model_metrics)
            model_path = save_model(
                model_name, model, run_dir / "models" / fold_id / model_name
            )
            prediction_path = run_dir / "predictions" / f"{fold_id}_{model_name}.parquet"
            prediction_path.parent.mkdir(parents=True, exist_ok=True)
            prediction_frame(evaluation, predictions, model_name).to_parquet(
                prediction_path, index=False
            )
            audits.append(
                {
                    "fold_id": fold_id,
                    "model_name": model_name,
                    "train_rows": len(training),
                    "evaluation_rows": len(evaluation),
                    "target_scale": target_scale,
                    "runtime_seconds": round(time.perf_counter() - model_started, 3),
                    "model_path": str(model_path.resolve()),
                    "prediction_path": str(prediction_path.resolve()),
                    **audit,
                }
            )
            del model, raw_predictions, predictions
            gc.collect()
        del training, evaluation, train_features, evaluation_features
        gc.collect()
    selection = select_winner(metrics, config)
    result = {
        "run_id": run_id,
        "phase": "validation",
        "created_at": datetime.now(UTC).isoformat(),
        "feature_count": len(spec.names),
        "features": list(spec.names),
        "metrics": metrics,
        "audits": audits,
        "selection": selection,
        "runtime_seconds": round(time.perf_counter() - started, 3),
    }
    write_json(run_dir / "run.json", result)
    pd.DataFrame(metrics).to_csv(run_dir / "metrics.csv", index=False)
    write_json(output_dir / "selection.json", {**selection, "run_id": run_id})
    return result


def parse_args() -> argparse.Namespace:
    root = project_root()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("validation", "final-test"), required=True)
    parser.add_argument(
        "--config", type=Path, default=root / "configs" / "model_comparison.json"
    )
    parser.add_argument(
        "--output-dir", type=Path, default=root / "artifacts" / "model_comparison"
    )
    parser.add_argument("--dsn", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PGPORT", "5432")))
    parser.add_argument("--database", default=os.getenv("PGDATABASE", "dunnhumby"))
    parser.add_argument("--user", default=os.getenv("PGUSER", "admin"))
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    if args.dry_run:
        print(json.dumps({"phase": args.phase, "config": config}, indent=2))
        return
    if args.phase == "final-test":
        raise SystemExit("Final-test execution is added only after validation selection")
    connection = psycopg2.connect(**connection_kwargs(args))
    try:
        spec, manifest = load_feature_spec(connection)
        result = run_validation(
            connection, config, spec, manifest, args.output_dir.resolve()
        )
    finally:
        connection.close()
    summary = {
        "run_id": result["run_id"],
        "winner": result["selection"]["winner"],
        "relative_wape_improvement": result["selection"][
            "relative_wape_improvement"
        ],
        "runtime_seconds": result["runtime_seconds"],
    }
    if not all(math.isfinite(float(value)) for value in summary.values() if isinstance(value, float)):
        raise PredictionSafetyError("Run summary contains non-finite values")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
