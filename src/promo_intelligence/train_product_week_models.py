"""Compare fixed product-week counterfactual candidates on validation folds."""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import psycopg2
from psycopg2.extras import RealDictCursor

from promo_intelligence.causal import (
    MODEL_NAMES,
    FeatureSpec,
    fit_candidate,
    predict_raw,
    prepare_frame,
    save_model,
    signed_log1p,
)
from promo_intelligence.train_model_comparison import (
    PredictionSafetyError,
    apply_prediction_policy,
    metric_record,
)


CATEGORICAL_FEATURES = (
    "product_category",
    "manufacturer_category",
    "department_category",
    "brand_category",
    "commodity_category",
    "sub_commodity_category",
    "category_key",
)
NUMERIC_FEATURES = (
    "time_index",
    "weeks_since_last_normal",
    "last_normal_sales",
    "prior_normal_week_count",
    "normal_sales_mean_prev_4",
    "normal_sales_mean_prev_8",
    "normal_sales_mean_prev_13",
    "normal_sales_std_prev_13",
    "normal_sales_count_prev_13",
    "normal_zero_rate_prev_13",
    "reporting_stores_mean_prev_4",
    "reporting_stores_mean_prev_13",
    "positive_stores_mean_prev_13",
)
FEATURE_SPEC = FeatureSpec(
    names=(*CATEGORICAL_FEATURES, *NUMERIC_FEATURES),
    categorical=CATEGORICAL_FEATURES,
    numeric=NUMERIC_FEATURES,
)


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def connection_kwargs(args: argparse.Namespace) -> dict[str, Any]:
    if args.dsn:
        return {"dsn": args.dsn}
    return {
        "host": args.host,
        "port": args.port,
        "dbname": args.database,
        "user": args.user,
        "password": os.getenv("PGPASSWORD"),
        "application_name": "promo_intelligence_product_week_models",
    }


def load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    if config.get("validation_folds") != ["validation_1", "validation_2"]:
        raise ValueError("Product-week models must use validation folds only")
    if set(MODEL_NAMES) - set(config):
        raise ValueError("Product-week configuration is missing a candidate")
    return config


def stable_hash(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def load_metadata(connection: Any, config: dict[str, Any]) -> dict[str, Any]:
    with connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            """
            SELECT fold_id, train_start_week, train_end_week,
                   evaluation_start_week, evaluation_end_week, evaluation_role
            FROM analytics.model_backtest_folds
            WHERE fold_id = ANY(%s)
            ORDER BY fold_sequence
            """,
            (config["validation_folds"],),
        )
        folds = [dict(row) for row in cursor.fetchall()]
        cursor.execute(
            """
            SELECT to_jsonb(audit) AS audit
            FROM analytics.model_recovery_product_week_feature_validation AS audit
            """
        )
        feature_audit = cursor.fetchone()["audit"]
        cursor.execute(
            """
            SELECT fold.fold_id,
                   count(*) FILTER (
                       WHERE feature.week_no BETWEEN fold.train_start_week
                                                 AND fold.train_end_week
                         AND feature.is_fully_normal
                   ) AS train_rows,
                   count(*) FILTER (
                       WHERE feature.week_no BETWEEN fold.evaluation_start_week
                                                 AND fold.evaluation_end_week
                         AND feature.is_fully_normal
                   ) AS evaluation_rows,
                   sum(feature.target_sales) FILTER (
                       WHERE feature.week_no BETWEEN fold.train_start_week
                                                 AND fold.train_end_week
                         AND feature.is_fully_normal
                   ) AS train_target_sum,
                   sum(feature.target_sales) FILTER (
                       WHERE feature.week_no BETWEEN fold.evaluation_start_week
                                                 AND fold.evaluation_end_week
                         AND feature.is_fully_normal
                   ) AS evaluation_target_sum
            FROM analytics.model_backtest_folds AS fold
            CROSS JOIN analytics.model_recovery_product_week_features AS feature
            WHERE fold.fold_id = ANY(%s)
            GROUP BY fold.fold_sequence, fold.fold_id
            ORDER BY fold.fold_sequence
            """,
            (config["validation_folds"],),
        )
        signatures = [dict(row) for row in cursor.fetchall()]
    if len(folds) != 2 or len(signatures) != 2:
        raise ValueError("Configured validation folds are missing")
    signature = {
        "feature_audit": feature_audit,
        "folds": folds,
        "fold_signatures": signatures,
        "features": list(FEATURE_SPEC.names),
    }
    return {
        "dataset_version": stable_hash(signature),
        "data_signature": signature,
        "feature_names": list(FEATURE_SPEC.names),
        "target": "weekly product revenue across reporting known-media stores",
        "training_rule": "fully normal product-weeks within each fold train window",
        "evaluation_rule": "fully normal product-weeks in weeks 71-90 only",
        "missing_product_week_policy": (
            "absent product-weeks are excluded, not filled with zero"
        ),
        "population_scope": (
            "observed product-weeks from reporting stores with known media state"
        ),
        "current_reporting_store_count_used": False,
        "promotion_or_current_outcome_features_used": False,
        "random_seed": config["random_seed"],
        "parameters": {name: config[name] for name in MODEL_NAMES},
        "acceptance": config["acceptance"],
        "sanity": config["sanity"],
    }


def load_fold(connection: Any, fold_id: str, *, training: bool) -> pd.DataFrame:
    boundary = (
        "feature.week_no BETWEEN fold.train_start_week AND fold.train_end_week"
        if training
        else (
            "feature.week_no BETWEEN fold.evaluation_start_week "
            "AND fold.evaluation_end_week"
        )
    )
    baseline_columns = (
        "NULL::double precision AS baseline_prediction, false AS baseline_has_history"
        if training
        else "baseline.predicted_sales AS baseline_prediction, "
        "coalesce(baseline.has_sufficient_history, false) AS baseline_has_history"
    )
    baseline_join = (
        ""
        if training
        else """
        LEFT JOIN analytics.model_recovery_baseline_predictions AS baseline
          ON baseline.grain = 'product_week_known_media'
         AND baseline.fold_id = fold.fold_id
         AND baseline.product_id = feature.product_id
         AND baseline.week_no = feature.week_no
        """
    )
    query = f"""
        SELECT feature.*, {baseline_columns}
        FROM analytics.model_recovery_product_week_features AS feature
        JOIN analytics.model_backtest_folds AS fold ON fold.fold_id = %s
        {baseline_join}
        WHERE {boundary}
          AND feature.is_fully_normal
        ORDER BY feature.product_id, feature.week_no
    """
    with connection.cursor() as cursor:
        cursor.execute(query, (fold_id,))
        columns = [description.name for description in cursor.description]
        frame = pd.DataFrame.from_records(cursor.fetchall(), columns=columns)
    if frame.empty:
        role = "training" if training else "evaluation"
        raise ValueError(f"No {role} rows for {fold_id}")
    return frame


def _baseline_metric(frame: pd.DataFrame, fold_id: str) -> dict[str, Any]:
    available = frame["baseline_has_history"].fillna(False).to_numpy(dtype=bool)
    return metric_record(
        frame.loc[available, "target_sales"].to_numpy(dtype=np.float64),
        frame.loc[available, "baseline_prediction"].to_numpy(dtype=np.float64),
        fold_id=fold_id,
        model_name="rolling_median_13_product_week",
        scope="normal_all",
        target_rows=len(frame),
    )


def _candidate_metrics(
    frame: pd.DataFrame, predictions: np.ndarray, fold_id: str, model_name: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    available = frame["baseline_has_history"].fillna(False).to_numpy(dtype=bool)
    actual = frame["target_sales"].to_numpy(dtype=np.float64)
    all_rows = metric_record(
        actual,
        predictions,
        fold_id=fold_id,
        model_name=model_name,
        scope="normal_all",
        target_rows=len(frame),
    )
    common = metric_record(
        actual[available],
        predictions[available],
        fold_id=fold_id,
        model_name=model_name,
        scope="normal_common",
        target_rows=int(available.sum()),
    )
    return all_rows, common


def choose_model(
    metrics: list[dict[str, Any]], config: dict[str, Any]
) -> dict[str, Any]:
    folds = config["validation_folds"]
    baseline = {
        row["fold_id"]: row
        for row in metrics
        if row["model_name"] == "rolling_median_13_product_week"
    }
    accepted_candidates = []
    for name in MODEL_NAMES:
        overall = {
            row["fold_id"]: row
            for row in metrics
            if row["model_name"] == name and row["scope"] == "normal_all"
        }
        common = {
            row["fold_id"]: row
            for row in metrics
            if row["model_name"] == name and row["scope"] == "normal_common"
        }
        accepted = len(overall) == 2 and all(
            overall[fold]["coverage"] >= config["acceptance"]["minimum_coverage"]
            and overall[fold]["wape"] <= config["acceptance"]["maximum_wape"]
            and abs(overall[fold]["bias"])
            <= config["acceptance"]["maximum_absolute_bias"]
            and common[fold]["wape"] < baseline[fold]["wape"]
            for fold in folds
        )
        if accepted:
            pooled_error = sum(overall[fold]["absolute_error_sum"] for fold in folds)
            pooled_actual = sum(overall[fold]["absolute_actual_sum"] for fold in folds)
            accepted_candidates.append((pooled_error / pooled_actual, name))
    baseline_accepted = all(
        baseline[fold]["coverage"] >= config["acceptance"]["minimum_coverage"]
        and baseline[fold]["wape"] <= config["acceptance"]["maximum_wape"]
        and abs(baseline[fold]["bias"])
        <= config["acceptance"]["maximum_absolute_bias"]
        for fold in folds
    )
    if accepted_candidates:
        accepted_candidates.sort()
        return {"selected_model": accepted_candidates[0][1], "accepted": True}
    return {
        "selected_model": (
            "rolling_median_13_product_week" if baseline_accepted else None
        ),
        "accepted": baseline_accepted,
    }


def run(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config(args.config)
    if args.dry_run:
        return {"config": config, "audit_only_weeks_accessed": False}
    connection = psycopg2.connect(**connection_kwargs(args))
    started = time.perf_counter()
    try:
        experiment = load_metadata(connection, config)
        run_id = (
            datetime.now(UTC).strftime("product-week-%Y%m%dT%H%M%SZ-")
            + experiment["dataset_version"][:10]
        )
        run_dir = args.output_dir / "runs" / run_id
        metrics: list[dict[str, Any]] = []
        audits: list[dict[str, Any]] = []
        for fold_id in config["validation_folds"]:
            training = load_fold(connection, fold_id, training=True)
            evaluation = load_fold(connection, fold_id, training=False)
            train_features = prepare_frame(training, FEATURE_SPEC)
            evaluation_features = prepare_frame(evaluation, FEATURE_SPEC)
            train_actual = training["target_sales"].to_numpy(dtype=np.float64)
            metrics.append(_baseline_metric(evaluation, fold_id))
            for model_name in MODEL_NAMES:
                model_config = config[model_name]
                target_scale = model_config["target_scale"]
                train_target = (
                    signed_log1p(train_actual)
                    if target_scale == "signed_log1p"
                    else train_actual
                )
                model_started = time.perf_counter()
                model = fit_candidate(
                    model_name,
                    train_features,
                    train_target,
                    FEATURE_SPEC,
                    model_config["parameters"],
                    config["random_seed"],
                )
                raw = predict_raw(model, evaluation_features, target_scale=target_scale)
                predicted, safety = apply_prediction_policy(
                    raw,
                    train_actual,
                    config,
                    model_name=model_name,
                    fold_id=fold_id,
                )
                all_rows, common = _candidate_metrics(
                    evaluation, predicted, fold_id, model_name
                )
                if all_rows["wape"] > config["sanity"]["maximum_wape"]:
                    raise PredictionSafetyError(
                        f"{model_name}/{fold_id}: WAPE safety stop"
                    )
                metrics.extend((all_rows, common))
                model_path = save_model(
                    model_name, model, run_dir / "models" / fold_id / model_name
                )
                prediction_path = (
                    run_dir / "predictions" / f"{fold_id}_{model_name}.parquet"
                )
                prediction_path.parent.mkdir(parents=True, exist_ok=True)
                pd.DataFrame(
                    {
                        "product_id": evaluation["product_id"],
                        "week_no": evaluation["week_no"],
                        "actual_sales": evaluation["target_sales"],
                        "predicted_sales": predicted,
                        "model_name": model_name,
                    }
                ).to_parquet(prediction_path, index=False)
                audits.append(
                    {
                        "fold_id": fold_id,
                        "model_name": model_name,
                        "train_rows": len(training),
                        "evaluation_rows": len(evaluation),
                        "target_scale": target_scale,
                        "runtime_seconds": round(
                            time.perf_counter() - model_started, 3
                        ),
                        "model_path": str(model_path.resolve()),
                        "prediction_path": str(prediction_path.resolve()),
                        **safety,
                    }
                )
                del model, raw, predicted
                gc.collect()
            del training, evaluation, train_features, evaluation_features
            gc.collect()
    finally:
        connection.close()
    selection = choose_model(metrics, config)
    result = {
        "run_id": run_id,
        "accepted": selection["accepted"],
        "selection": selection,
        "experiment": experiment,
        "feature_count": len(FEATURE_SPEC.names),
        "metrics": metrics,
        "audits": audits,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "audit_only_weeks_accessed": False,
        "scope_warning": (
            "Only 140 fully normal validation rows across 42 products; absent "
            "product-weeks are excluded rather than treated as zero"
        ),
    }
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "run.json").write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8"
    )
    return result


def parse_args() -> argparse.Namespace:
    root = project_root()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=root / "configs" / "product_week_models.json"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=root / "artifacts" / "model_recovery" / "product_week",
    )
    parser.add_argument("--dsn", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PGPORT", "5432")))
    parser.add_argument("--database", default=os.getenv("PGDATABASE", "dunnhumby"))
    parser.add_argument("--user", default=os.getenv("PGUSER", "admin"))
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> None:
    result = run(parse_args())
    print(
        json.dumps(
            {
                "run_id": result.get("run_id"),
                "selected_model": result.get("selection", {}).get("selected_model"),
                "accepted": result.get("accepted"),
                "elapsed_seconds": result.get("elapsed_seconds"),
                "audit_only_weeks_accessed": result["audit_only_weeks_accessed"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
