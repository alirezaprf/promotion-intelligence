from pathlib import Path

from promo_intelligence.setup_copilot_db import APPROVED_RELATIONS


def test_copilot_contracts_are_reviewed_and_causally_labeled() -> None:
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
        "copilot_campaign_performance",
        "copilot_potential_cannibalization",
    }
    assert set(APPROVED_RELATIONS) == expected
    assert "DESCRIPTIVE_RECORDED_MEDIA_NOT_CAUSAL" in sql
    assert "Observed before/during/after comparison" in sql
    assert "FORECASTED_COUNTERFACTUAL_NOT_PROVEN_CAUSAL_EFFECT" in sql
    assert "model_all_product_episode_cannibalization" in sql
    assert "sales_based_better_without_media" in sql
    assert "potential_cannibalized_sales_value" in sql
    assert "copilot_subcommodity_margins" not in APPROVED_RELATIONS
