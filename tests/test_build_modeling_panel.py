import json
from argparse import Namespace

import pytest

from promo_intelligence.build_modeling_panel import (
    build,
    default_sql_dir,
    load_settings,
    sql_files,
)


def test_modeling_sql_runs_in_numbered_order() -> None:
    names = [path.name for path in sql_files(default_sql_dir())]

    assert names == sorted(names)
    assert names[0] == "00_preflight.sql"
    assert names[-1] == "05_validate.sql"


def test_config_rejects_future_ranking_boundary(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "min_week": 10,
                "max_week": 50,
                "ranking_end_week": 51,
                "top_products": 100,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="ranges"):
        load_settings(path)


def test_config_rejects_boolean_integer(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "min_week": 10,
                "max_week": 101,
                "ranking_end_week": 70,
                "top_products": True,
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="integers"):
        load_settings(path)


def test_invalid_work_mem_is_rejected_before_connecting() -> None:
    args = Namespace(
        work_mem="all of it",
        config=None,
        sql_dir=default_sql_dir(),
    )

    with pytest.raises(ValueError, match="--work-mem"):
        build(args)


def test_panel_preserves_zero_sale_media_events() -> None:
    scope = (default_sql_dir() / "02_scope.sql").read_text(encoding="utf-8")
    keys = (default_sql_dir() / "03_panel_keys.sql").read_text(encoding="utf-8")
    panel = (default_sql_dir() / "04_panel.sql").read_text(encoding="utf-8")

    assert "FROM raw.causal_data AS c" in scope
    assert "SELECT product_id, store_id, week_no\n    FROM analytics.model_media_events" in keys
    assert "WHEN k.store_observed_this_week THEN 0::numeric" in panel


def test_unknown_media_is_never_normal_eligible() -> None:
    panel = (default_sql_dir() / "04_panel.sql").read_text(encoding="utf-8")
    validation = (default_sql_dir() / "05_validate.sql").read_text(encoding="utf-8")

    assert "WHEN NOT k.media_scope_known THEN 'UNKNOWN'" in panel
    assert "k.media_scope_known" in panel
    assert "pre_washout_normal_eligible AND media_state <> 'NO_MEDIA'" in validation
