from __future__ import annotations

import json

from promo_intelligence.build_subcommodity_baseline import (
    load_config,
    project_root,
    sql_files,
)


def test_subcommodity_workflow_is_ordered_and_validation_only() -> None:
    root = project_root()
    files = sql_files(root / "sql" / "subcommodity")
    assert [file.name for file in files] == [
        "00_drop_previous.sql",
        "01_baseline.sql",
        "02_validate.sql",
    ]
    baseline = files[1].read_text(encoding="utf-8")
    assert "fold.evaluation_role = 'VALIDATION'" in baseline
    assert "current.week_no - candidate.window_weeks" in baseline
    assert "current.week_no - 1" in baseline
    assert "sub_commodity_key" in baseline


def test_subcommodity_config_keeps_grain_and_windows_explicit(tmp_path) -> None:
    config = {
        "grain": "sub_commodity_week_known_media",
        "candidate_windows": [4, 8, 13],
        "minimum_history": 2,
        "validation_folds": ["validation_1", "validation_2"],
        "acceptance": {
            "minimum_coverage": 0.8,
            "maximum_wape": 0.9,
            "maximum_absolute_bias": 0.25,
        },
    }
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    assert load_config(path) == config
