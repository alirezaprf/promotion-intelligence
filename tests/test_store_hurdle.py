from __future__ import annotations

import numpy as np
import pandas as pd

from promo_intelligence.build_store_recovery_features import project_root, sql_files
from promo_intelligence.causal import FeatureSpec, fit_hurdle_model
from promo_intelligence.train_store_hurdle import data_version_hash


def test_store_feature_sql_order_and_leakage_guards() -> None:
    root = project_root()
    names = [path.name for path in sql_files(root / "sql" / "store_hurdle")]
    assert names == ["00_drop_previous.sql", "01_store_features.sql", "02_validate.sql"]
    feature_sql = (root / "sql" / "store_hurdle" / "01_store_features.sql").read_text(
        encoding="utf-8"
    )
    validation = (root / "sql" / "store_hurdle" / "02_validate.sql").read_text(
        encoding="utf-8"
    )
    assert "RANGE BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING" in feature_sql
    assert "RANGE BETWEEN 4 PRECEDING AND 1 PRECEDING" in feature_sql
    assert "distribution.product_id = history.product_id" in feature_sql
    assert "last_normal_week >= week_no" in validation
    assert "cfg.validation_2_end_week" in validation


def test_hurdle_model_smoke() -> None:
    frame = pd.DataFrame(
        {
            "product": ["A", "B"] * 20,
            "history": np.linspace(0, 5, 40, dtype=np.float32),
        }
    )
    target = np.array(([0.0, 0.0, 1.0, 2.0] * 10), dtype=np.float64)
    spec = FeatureSpec(
        names=("product", "history"),
        categorical=("product",),
        numeric=("history",),
    )
    parameters = {
        "iterations": 3,
        "depth": 2,
        "verbose": False,
        "allow_writing_files": False,
    }
    model = fit_hurdle_model(
        frame,
        target,
        spec,
        {"loss_function": "Logloss", **parameters},
        {"loss_function": "Tweedie:variance_power=1.3", **parameters},
        random_seed=42,
    )
    predicted, probability, conditional = model.predict_components(frame)
    assert np.isfinite(predicted).all()
    assert (predicted >= 0).all()
    assert ((probability >= 0) & (probability <= 1)).all()
    assert (conditional >= 0).all()


def test_data_version_hash_is_deterministic_and_content_sensitive() -> None:
    first = data_version_hash({"fold": "validation_1", "rows": 10})
    reordered = data_version_hash({"rows": 10, "fold": "validation_1"})
    changed = data_version_hash({"fold": "validation_1", "rows": 11})
    assert first == reordered
    assert first != changed
