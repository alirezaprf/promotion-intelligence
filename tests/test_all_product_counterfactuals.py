from pathlib import Path

import pytest

from promo_intelligence.build_all_product_counterfactuals import (
    load_config,
    sql_files,
)


def test_all_product_counterfactual_config_is_frozen() -> None:
    config = load_config(Path("configs/all_product_wma8_counterfactuals.json"))
    assert config["history_window_observations"] == 8
    assert config["minimum_wma_history"] == 2
    assert config["washout_weeks"] == 2
    assert config["causal_claim"] is False


def test_all_product_sql_preserves_sparse_rows_and_blocks_leakage() -> None:
    files = sql_files(Path("sql/all_product_counterfactuals"))
    sql = "\n".join(file.read_text(encoding="utf-8") for file in files)
    assert "history.week_no < target.week_no" in sql
    assert "history.actual_sales > 0" in sql
    assert "history.is_normal" in sql
    assert "LIMIT config.history_window_observations" in sql
    assert "SPARSE_HISTORY_FALLBACK" in sql
    assert "NO_PRIOR_NORMAL_WEEK" in sql
    assert "NO_POSITIVE_PRIOR_NORMAL_SALES" in sql
    assert "has_no_prior_normal_week" in sql
    assert "has_no_normal_week_in_observed_data" in sql
    assert "not prediction inputs" in sql
    assert "has_normal_history_but_no_positive_sales" in sql
    assert "A recorded-media target was dropped" in sql
    assert "model_all_product_media_episode_performance" in sql
    assert "model_all_product_episode_cannibalization" in sql
    assert "history_max_week >= week_no" in sql
    assert "POTENTIAL_CANNIBALIZATION_FROM_INDEPENDENT_WMA8_BASELINES" in sql


def test_all_product_config_rejects_zero_filling(tmp_path: Path) -> None:
    source = Path("configs/all_product_wma8_counterfactuals.json").read_text(
        encoding="utf-8"
    )
    changed = tmp_path / "changed.json"
    changed.write_text(
        source.replace(
            "exclude_zero_negative_and_missing_sales_from_counterfactual_history",
            "zero_fill_missing_weeks",
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="zero_policy"):
        load_config(changed)
