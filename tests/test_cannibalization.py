from __future__ import annotations

import pytest

from promo_intelligence.build_cannibalization import project_root, sql_files
from promo_intelligence.cannibalization import (
    potential_cannibalization_rate,
    potential_cannibalized_revenue,
)


def test_cannibalization_formula_is_indirect_and_nonnegative() -> None:
    assert potential_cannibalized_revenue(100.0, 70.0) == 30.0
    assert potential_cannibalization_rate(100.0, 70.0) == 0.3
    assert potential_cannibalized_revenue(100.0, 120.0) == 0.0
    assert potential_cannibalized_revenue(-10.0, -20.0) is None
    with pytest.raises(ValueError):
        potential_cannibalized_revenue(float("nan"), 10.0)


def test_cannibalization_sql_keeps_qualified_language_and_past_history() -> None:
    root = project_root()
    files = sql_files(root / "sql" / "cannibalization")
    assert [file.name for file in files] == [
        "00_drop_previous.sql",
        "01_diagnostics.sql",
        "02_validate.sql",
    ]
    diagnostic = files[1].read_text(encoding="utf-8")
    assert "current.week_no - selection.window_weeks" in diagnostic
    assert "current.week_no - 1" in diagnostic
    assert "potential_cannibalized_revenue" in diagnostic
    assert "false AS causal_claim" in diagnostic
