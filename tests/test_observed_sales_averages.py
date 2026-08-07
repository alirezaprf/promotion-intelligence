from pathlib import Path

import pytest

from promo_intelligence.evaluate_observed_averages import load_config, sql_files


def test_observed_average_config_is_frozen() -> None:
    config = load_config(Path("configs/observed_sales_averages.json"))
    assert config["methods"] == ["sma", "wma", "ema"]
    assert config["windows"] == [4, 8, 13]
    assert config["minimum_history"] == 2
    assert "positive_observed_sales_only" in config["history_rule"]


def test_observed_average_sql_has_leakage_and_zero_guards() -> None:
    files = sql_files(Path("sql/observed_averages"))
    sql = "\n".join(file.read_text(encoding="utf-8") for file in files)
    assert "prior.week_no < target.week_no" in sql
    assert "prior.sales > 0" in sql
    assert "prior.target_sales > 0" in sql
    assert "history_max_week >= week_no" in sql
    assert "week_no > 90" in sql
    assert "AS rmse" in sql
    assert "exact same predictable rows" in sql


def test_observed_average_config_rejects_changed_grid(tmp_path: Path) -> None:
    source = Path("configs/observed_sales_averages.json").read_text(encoding="utf-8")
    changed = tmp_path / "changed.json"
    changed.write_text(source.replace('"windows": [4, 8, 13]', '"windows": [4, 8]'))
    with pytest.raises(ValueError, match="windows"):
        load_config(changed)
