from __future__ import annotations

from promo_intelligence.build_product_week_features import project_root, sql_files
from promo_intelligence.train_product_week_models import choose_model, stable_hash


def _metric(
    model: str,
    fold: str,
    wape: float,
    bias: float,
    coverage: float = 1.0,
    scope: str = "normal_all",
) -> dict:
    return {
        "model_name": model,
        "fold_id": fold,
        "scope": scope,
        "wape": wape,
        "bias": bias,
        "coverage": coverage,
        "absolute_error_sum": wape * 100,
        "absolute_actual_sum": 100,
    }


def test_product_week_sql_is_bounded_and_past_only() -> None:
    root = project_root()
    files = sql_files(root / "sql" / "product_week")
    assert [path.name for path in files] == [
        "00_drop_previous.sql",
        "01_features.sql",
        "02_validate.sql",
    ]
    feature_sql = files[1].read_text(encoding="utf-8")
    assert "product.week_no <= cfg.validation_2_end_week" in feature_sql
    assert "RANGE BETWEEN 13 PRECEDING AND 1 PRECEDING" in feature_sql
    assert "current_reporting" not in feature_sql


def test_selection_requires_both_fold_improvement() -> None:
    config = {
        "validation_folds": ["validation_1", "validation_2"],
        "acceptance": {
            "minimum_coverage": 0.8,
            "maximum_wape": 0.9,
            "maximum_absolute_bias": 0.25,
        },
    }
    rows = []
    for fold in config["validation_folds"]:
        rows.append(_metric("rolling_median_13_product_week", fold, 0.4, 0.1, 0.85))
        for model in ("ridge", "xgboost", "catboost"):
            rows.append(_metric(model, fold, 0.3, 0.05))
            rows.append(_metric(model, fold, 0.3, 0.05, scope="normal_common"))
    assert choose_model(rows, config) == {
        "selected_model": "catboost",
        "accepted": True,
    }
    bad = [dict(row) for row in rows]
    for row in bad:
        if row["model_name"] == "catboost" and row["fold_id"] == "validation_2":
            row["wape"] = 0.5
    result = choose_model(bad, config)
    assert result["selected_model"] in {"ridge", "xgboost"}


def test_product_week_hash_is_deterministic() -> None:
    assert stable_hash({"a": 1, "b": 2}) == stable_hash({"b": 2, "a": 1})
