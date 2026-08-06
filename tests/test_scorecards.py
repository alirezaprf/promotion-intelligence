from __future__ import annotations

import argparse
import json

import pandas as pd
import pytest

from promo_intelligence.build_scorecards import project_root, sql_files
from promo_intelligence import pipeline as final_pipeline
from promo_intelligence.pipeline import (
    EXPECTED_MODULES,
    REQUIRED_UPSTREAM_RELATIONS,
    load_config,
)
from promo_intelligence.reporting import scorecard_table


def test_scorecard_sql_preserves_ranking_and_causal_guards() -> None:
    root = project_root()
    files = sql_files(root / "sql" / "scorecards")
    assert [file.name for file in files] == [
        "00_drop_previous.sql",
        "01_scorecards.sql",
        "02_validate.sql",
    ]
    scorecard = files[1].read_text(encoding="utf-8")
    assert "rank_eligible" in scorecard
    assert "false AS estimated_causal_effect" in scorecard
    assert "CANDIDATE_FOR_CONTROLLED_RETEST" in scorecard
    assert "incremental_profit" in scorecard


def test_scorecard_table_renders_precomputed_values() -> None:
    frame = pd.DataFrame(
        [
            {
                "incremental_revenue_rank": 1,
                "product_media_episode_id": "10:MEDIA:20",
                "product_id": 10,
                "promotion_start_week": 20,
                "promotion_end_week": 21,
                "forecasted_incremental_revenue": 50.0,
                "incremental_revenue_lower": 10.0,
                "incremental_revenue_upper": 80.0,
                "forecasted_lift_pct": 0.25,
                "recommended_next_action": "CANDIDATE_FOR_CONTROLLED_RETEST",
            }
        ]
    )
    rendered = scorecard_table(frame, 10)
    assert "10:MEDIA:20" in rendered
    assert "50.00" in rendered
    assert "25.0%" in rendered


def test_scorecard_table_suppresses_unavailable_lift() -> None:
    frame = pd.DataFrame(
        [
            {
                "incremental_revenue_rank": 1,
                "product_media_episode_id": "10:MEDIA:20",
                "product_id": 10,
                "promotion_start_week": 20,
                "promotion_end_week": 20,
                "forecasted_incremental_revenue": 50.0,
                "incremental_revenue_lower": 10.0,
                "incremental_revenue_upper": 80.0,
                "forecasted_lift_pct": None,
                "recommended_next_action": "CANDIDATE_FOR_CONTROLLED_RETEST",
            }
        ]
    )
    assert "N/A" in scorecard_table(frame, 10)


def test_final_pipeline_config_has_fixed_dependency_order() -> None:
    root = project_root()
    config = load_config(root / "configs" / "default.yaml", root)
    assert config["modules"] == EXPECTED_MODULES
    cleanup = (root / "sql" / "final_pipeline" / "00_drop_downstream.sql").read_text(
        encoding="utf-8"
    )
    assert cleanup.index("model_media_episode_scorecards") < cleanup.index(
        "model_product_media_episode_effects"
    )
    assert cleanup.index("model_product_media_episode_effects") < cleanup.index(
        "model_subcommodity_selection"
    )
    assert "analytics.modeling_panel_labeled" in REQUIRED_UPSTREAM_RELATIONS
    assert "analytics.model_recovery_product_week" in REQUIRED_UPSTREAM_RELATIONS
    pipeline = (root / "src" / "promo_intelligence" / "pipeline.py").read_text(
        encoding="utf-8"
    )
    assert '"status": "FAILED"' in pipeline
    assert '"status": "COMPLETE"' in pipeline


def test_final_pipeline_overwrites_metadata_when_preflight_fails(
    tmp_path, monkeypatch
) -> None:
    config_path = tmp_path / "config.json"
    metadata_path = tmp_path / "artifacts" / "pipeline" / "run.json"
    config_path.write_text(
        json.dumps(
            {
                "pipeline_name": "promotion_intelligence_mvp",
                "modules": EXPECTED_MODULES,
                "metadata_json": "artifacts/pipeline/run.json",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(final_pipeline, "project_root", lambda: tmp_path)
    monkeypatch.setattr(
        final_pipeline.psycopg2,
        "connect",
        lambda **_kwargs: (_ for _ in ()).throw(ConnectionError("database down")),
    )
    args = argparse.Namespace(
        config=config_path,
        dsn=None,
        host="localhost",
        port=5432,
        database="dunnhumby",
        user="admin",
        dry_run=False,
    )

    with pytest.raises(RuntimeError, match="preflight_cleanup"):
        final_pipeline.run(args)

    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["status"] == "FAILED"
    assert metadata["failed_stage"] == "preflight_cleanup"
    assert metadata["completed_stages"] == []
