"""Train the active-pair store-level hurdle recovery candidate."""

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
from psycopg2 import sql
from psycopg2.extras import RealDictCursor
from sklearn.metrics import log_loss, roc_auc_score

from promo_intelligence.causal import (
    FeatureSpec,
    fit_hurdle_model,
    prepare_frame,
    validate_feature_spec,
)
from promo_intelligence.train_model_comparison import metric_record


EXTRA_NUMERIC_FEATURES = (
    "last_normal_sales",
    "weeks_since_last_normal",
    "weeks_since_last_positive_normal",
    "prior_normal_zero_streak",
    "normal_sales_sum_prev_4",
    "normal_sales_sum_prev_13",
    "product_positive_stores_prev_1",
    "product_positive_stores_mean_prev_4",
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
        "application_name": "promo_intelligence_store_hurdle",
    }


def load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    if config.get("validation_folds") != ["validation_1", "validation_2"]:
        raise ValueError("Store hurdle must use the two validation folds only")
    return config


def load_feature_spec(connection: Any) -> FeatureSpec:
    with connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute(
            """
            SELECT feature_name, feature_type
            FROM analytics.model_ml_feature_manifest
            ORDER BY feature_name
            """
        )
        rows = [dict(row) for row in cursor.fetchall()]
    base = validate_feature_spec(rows)
    return FeatureSpec(
        names=(*base.names, *EXTRA_NUMERIC_FEATURES),
        categorical=base.categorical,
        numeric=(*base.numeric, *EXTRA_NUMERIC_FEATURES),
    )


def data_version_hash(payload: dict[str, Any]) -> str:
    serialized = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(serialized).hexdigest()


def load_experiment_metadata(
    connection: Any, spec: FeatureSpec, config: dict[str, Any]
) -> dict[str, Any]:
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
            "SELECT to_jsonb(audit) AS audit FROM analytics.modeling_panel_validation AS audit"
        )
        modeling_audit = cursor.fetchone()["audit"]
        cursor.execute(
            """
            SELECT dataset.fold_id,
                   count(*) FILTER (WHERE dataset.training_eligible) AS train_rows,
                   count(*) FILTER (
                       WHERE dataset.forecast_evaluation_eligible
                         AND dataset.period_label_2w = 'NORMAL'
                   ) AS normal_evaluation_rows,
                   sum(dataset.target_sales) FILTER (
                       WHERE dataset.training_eligible
                   ) AS train_target_sum,
                   sum(dataset.target_sales) FILTER (
                       WHERE dataset.forecast_evaluation_eligible
                         AND dataset.period_label_2w = 'NORMAL'
                   ) AS normal_evaluation_target_sum
            FROM analytics.model_ml_dataset AS dataset
            JOIN analytics.model_recovery_store_features AS recovery
              USING (product_id, store_id, week_no)
            WHERE dataset.fold_id = ANY(%s)
            GROUP BY dataset.fold_id
            ORDER BY dataset.fold_id
            """,
            (config["validation_folds"],),
        )
        fold_signatures = [dict(row) for row in cursor.fetchall()]
    if len(folds) != len(config["validation_folds"]):
        raise ValueError("Database is missing a configured validation fold")
    signature_payload = {
        "modeling_audit": modeling_audit,
        "folds": folds,
        "fold_signatures": fold_signatures,
        "features": list(spec.names),
    }
    return {
        "dataset_version": data_version_hash(signature_payload),
        "data_signature": signature_payload,
        "feature_names": list(spec.names),
        "target": "weekly product-store revenue",
        "training_rule": "training_eligible: normal demand with two-week washout",
        "evaluation_rule": "normal validation rows only; weeks 91-101 excluded",
        "folds": folds,
        "random_seed": config["random_seed"],
        "parameters": {
            "classifier": config["classifier"],
            "positive_regressor": config["positive_regressor"],
            "acceptance": config["acceptance"],
            "sanity": config["sanity"],
        },
    }


def load_fold(
    connection: Any, fold_id: str, spec: FeatureSpec, *, training: bool
) -> pd.DataFrame:
    meta = ["product_id", "store_id", "week_no", "target_sales"]
    if not training:
        meta.extend(["selected_baseline_prediction", "selected_baseline_has_history"])
    query = sql.SQL(
        """
        SELECT {columns}
        FROM analytics.model_ml_dataset AS dataset
        JOIN analytics.model_recovery_store_features AS recovery
          USING (product_id, store_id, week_no)
        WHERE dataset.fold_id = %s
          AND {eligibility}
          {normal_only}
        ORDER BY dataset.product_id, dataset.store_id, dataset.week_no
        """
    ).format(
        columns=sql.SQL(", ").join(
            [
                sql.SQL("dataset.{} AS {}").format(
                    sql.Identifier(column), sql.Identifier(column)
                )
                if column not in EXTRA_NUMERIC_FEATURES
                else sql.SQL("recovery.{} AS {}").format(
                    sql.Identifier(column), sql.Identifier(column)
                )
                for column in (*meta, *spec.names)
            ]
        ),
        eligibility=sql.SQL(
            "dataset.training_eligible"
            if training
            else "dataset.forecast_evaluation_eligible"
        ),
        normal_only=sql.SQL("") if training else sql.SQL("AND dataset.period_label_2w = 'NORMAL'"),
    )
    with connection.cursor() as cursor:
        cursor.execute(query, (fold_id,))
        columns = [description.name for description in cursor.description]
        frame = pd.DataFrame.from_records(cursor.fetchall(), columns=columns)
    if frame.empty:
        raise ValueError(f"No {'training' if training else 'evaluation'} rows for {fold_id}")
    return frame


def run(args: argparse.Namespace) -> dict[str, Any]:
    config = load_config(args.config)
    if args.dry_run:
        return {"config": config, "audit_only_weeks_accessed": False}
    connection = psycopg2.connect(**connection_kwargs(args))
    started = time.perf_counter()
    try:
        spec = load_feature_spec(connection)
        experiment = load_experiment_metadata(connection, spec, config)
        metrics = []
        audits = []
        run_id = datetime.now(UTC).strftime("store-hurdle-%Y%m%dT%H%M%SZ-") + experiment[
            "dataset_version"
        ][:10]
        run_dir = args.output_dir / "runs" / run_id
        for fold_id in config["validation_folds"]:
            training = load_fold(connection, fold_id, spec, training=True)
            evaluation = load_fold(connection, fold_id, spec, training=False)
            train_features = prepare_frame(training, spec)
            evaluation_features = prepare_frame(evaluation, spec)
            train_actual = training["target_sales"].to_numpy(dtype=np.float64)
            model_started = time.perf_counter()
            model = fit_hurdle_model(
                train_features,
                train_actual,
                spec,
                config["classifier"],
                config["positive_regressor"],
                config["random_seed"],
            )
            predicted, sale_probability, positive_revenue = model.predict_components(
                evaluation_features
            )
            if (
                not np.isfinite(predicted).all()
                or (predicted < 0).any()
                or not np.logical_and(sale_probability >= 0, sale_probability <= 1).all()
            ):
                raise RuntimeError(f"{fold_id}: invalid hurdle prediction")
            actual = evaluation["target_sales"].to_numpy(dtype=np.float64)
            train_p99 = float(np.quantile(train_actual, 0.99))
            prediction_p99 = float(np.quantile(predicted, 0.99))
            p99_ratio = prediction_p99 / max(train_p99, 1.0)
            if p99_ratio > config["sanity"]["maximum_p99_to_train_p99_ratio"]:
                raise RuntimeError(f"{fold_id}: hurdle prediction scale is extreme")
            common = evaluation["selected_baseline_has_history"].fillna(False).to_numpy()
            metrics.append(
                metric_record(
                    actual,
                    predicted,
                    fold_id=fold_id,
                    model_name="catboost_hurdle",
                    scope="normal_all",
                    target_rows=len(actual),
                )
            )
            if metrics[-1]["wape"] > config["sanity"]["maximum_wape"]:
                raise RuntimeError(f"{fold_id}: hurdle WAPE safety stop")
            metrics.append(
                metric_record(
                    actual[common],
                    predicted[common],
                    fold_id=fold_id,
                    model_name="catboost_hurdle",
                    scope="normal_common",
                    target_rows=int(common.sum()),
                )
            )
            metrics.append(
                metric_record(
                    actual[common],
                    evaluation.loc[common, "selected_baseline_prediction"].to_numpy(
                        dtype=np.float64
                    ),
                    fold_id=fold_id,
                    model_name="rolling_median_13_active_8",
                    scope="normal_common",
                    target_rows=int(common.sum()),
                )
            )
            occurrence = (actual > 0).astype(np.int8)
            classifier_auc = float(roc_auc_score(occurrence, sale_probability))
            classifier_logloss = float(log_loss(occurrence, sale_probability))
            classifier_path, regressor_path = model.save(run_dir / "models" / fold_id)
            prediction_path = run_dir / "predictions" / f"{fold_id}.parquet"
            prediction_path.parent.mkdir(parents=True, exist_ok=True)
            pd.DataFrame(
                {
                    "product_id": evaluation["product_id"],
                    "store_id": evaluation["store_id"],
                    "week_no": evaluation["week_no"],
                    "actual_sales": actual,
                    "sale_probability": sale_probability,
                    "conditional_positive_revenue": positive_revenue,
                    "predicted_sales": predicted,
                }
            ).to_parquet(prediction_path, index=False)
            audits.append(
                {
                    "fold_id": fold_id,
                    "train_rows": len(training),
                    "positive_train_rows": int((train_actual > 0).sum()),
                    "evaluation_rows": len(evaluation),
                    "classifier_auc": classifier_auc,
                    "classifier_logloss": classifier_logloss,
                    "prediction_p99": prediction_p99,
                    "train_target_p99": train_p99,
                    "p99_ratio": p99_ratio,
                    "runtime_seconds": round(time.perf_counter() - model_started, 3),
                    "classifier_path": str(classifier_path.resolve()),
                    "regressor_path": str(regressor_path.resolve()),
                    "prediction_path": str(prediction_path.resolve()),
                }
            )
            del training, evaluation, train_features, evaluation_features, model
            gc.collect()
    finally:
        connection.close()
    by_fold = {
        row["fold_id"]: row
        for row in metrics
        if row["model_name"] == "catboost_hurdle" and row["scope"] == "normal_all"
    }
    common_model = {
        row["fold_id"]: row
        for row in metrics
        if row["model_name"] == "catboost_hurdle" and row["scope"] == "normal_common"
    }
    common_baseline = {
        row["fold_id"]: row
        for row in metrics
        if row["model_name"] == "rolling_median_13_active_8"
    }
    accepted = all(
        by_fold[fold]["coverage"] >= config["acceptance"]["minimum_coverage"]
        and by_fold[fold]["wape"] <= config["acceptance"]["maximum_wape"]
        and abs(by_fold[fold]["bias"])
        <= config["acceptance"]["maximum_absolute_bias"]
        and common_model[fold]["wape"] < common_baseline[fold]["wape"]
        for fold in config["validation_folds"]
    )
    result = {
        "run_id": run_id,
        "accepted": accepted,
        "experiment": experiment,
        "feature_count": len(spec.names),
        "metrics": metrics,
        "audits": audits,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "audit_only_weeks_accessed": False,
    }
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "run.json").write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8"
    )
    return result


def parse_args() -> argparse.Namespace:
    root = project_root()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=root / "configs" / "store_hurdle.json")
    parser.add_argument("--output-dir", type=Path, default=root / "artifacts" / "model_recovery" / "store_hurdle")
    parser.add_argument("--dsn", default=os.getenv("DATABASE_URL"))
    parser.add_argument("--host", default=os.getenv("PGHOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PGPORT", "5432")))
    parser.add_argument("--database", default=os.getenv("PGDATABASE", "dunnhumby"))
    parser.add_argument("--user", default=os.getenv("PGUSER", "admin"))
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> None:
    result = run(parse_args())
    summary = {
        "run_id": result.get("run_id"),
        "accepted": result.get("accepted"),
        "elapsed_seconds": result.get("elapsed_seconds"),
        "audit_only_weeks_accessed": result["audit_only_weeks_accessed"],
    }
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
