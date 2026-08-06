from pathlib import Path

from promo_intelligence.setup_copilot_db import APPROVED_RELATIONS


def test_copilot_contracts_are_descriptive_only() -> None:
    sql = Path("sql/copilot/01_contracts.sql").read_text(encoding="utf-8")
    expected = {
        "copilot_data_overview",
        "copilot_product_catalog",
        "copilot_product_week_sales",
        "copilot_store_week_sales",
        "copilot_hierarchy_week_sales",
        "copilot_media_product_week",
        "copilot_media_episode_weeks",
        "copilot_media_episode_summary",
        "copilot_coupon_campaign_summary",
        "copilot_demographic_week_sales",
    }
    assert set(APPROVED_RELATIONS) == expected
    assert "DESCRIPTIVE_RECORDED_MEDIA_NOT_CAUSAL" in sql
    assert "Observed before/during/after comparison" in sql
    assert "counterfactual_sales" not in sql
    assert "incremental_revenue" not in sql
    assert "copilot_subcommodity_margins" not in APPROVED_RELATIONS
