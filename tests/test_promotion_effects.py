from __future__ import annotations

import pytest

from promo_intelligence.build_promotion_effects import project_root, sql_files
from promo_intelligence.economics import (
    incremental_interval,
    incremental_revenue,
    lift_pct,
)


def test_effect_sql_is_ordered_and_past_only() -> None:
    root = project_root()
    files = sql_files(root / "sql" / "effects")
    assert [file.name for file in files] == [
        "00_drop_previous.sql",
        "01_counterfactuals.sql",
        "02_effects.sql",
        "03_validate.sql",
    ]
    counterfactual = files[1].read_text(encoding="utf-8")
    assert "current.week_no - cfg.history_window_weeks" in counterfactual
    assert "current.week_no - 1" in counterfactual
    assert "prediction.fold_id = ANY(cfg.calibration_folds)" in counterfactual


def test_incremental_revenue_and_lift_handle_zero_denominator() -> None:
    assert incremental_revenue(120.0, 100.0) == 20.0
    assert lift_pct(120.0, 100.0) == 0.2
    assert lift_pct(10.0, 0.0) is None
    with pytest.raises(ValueError):
        incremental_revenue(float("nan"), 10.0)


def test_incremental_interval_inverts_counterfactual_bounds() -> None:
    assert incremental_interval(120.0, 80.0, 110.0) == (10.0, 40.0)
    with pytest.raises(ValueError):
        incremental_interval(120.0, 110.0, 80.0)
