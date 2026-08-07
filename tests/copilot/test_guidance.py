from pathlib import Path

import pytest

from promo_intelligence.copilot import (
    APPROVED_VIEW_SCHEMAS,
    load_skill,
    skill_catalog,
    system_prompt,
)


def test_skill_catalog_is_lazy_and_path_safe(tmp_path: Path) -> None:
    catalog = skill_catalog()
    assert set(catalog) == {
        "data_dictionary",
        "sales_analysis",
        "product_hierarchy",
        "media_activity",
        "coupon_campaigns",
        "customer_segments",
        "sql_guidance",
        "campaign_performance",
        "potential_cannibalization",
    }
    prompt = system_prompt()
    assert "Available skills" in prompt
    assert "# Approved data contracts" not in prompt
    assert "analytics.copilot_campaign_performance" in prompt
    assert "2-5 purposeful emojis" in prompt
    assert "incremental sales" in prompt
    assert "Currency is US dollars (USD)" in prompt
    assert "`US$` prefix" in prompt
    assert "currency is unknown" not in prompt.lower()
    assert "why the" in prompt
    assert 'never say the campaign "drove"' in prompt
    assert "does not mean the forecast is accurate" in prompt
    assert "do not\n    infer deep" in prompt
    assert "# Recorded-media campaign performance" in load_skill(
        "campaign_performance"
    )["content"]
    assert "potential_cannibalized_sales_value" in load_skill(
        "campaign_performance"
    )["content"]
    assert "# Potential cannibalization" in load_skill(
        "potential_cannibalization"
    )["content"]
    assert "US dollars" in load_skill("data_dictionary")["content"]
    assert "sales-value units" not in "\n".join(
        item["content"] for item in catalog.values()
    )
    assert len(APPROVED_VIEW_SCHEMAS) == 12
    assert sum(map(len, APPROVED_VIEW_SCHEMAS.values())) == 231
    assert "Approved view schema manifest (exact columns)" in prompt
    assert "analytics.copilot_campaign_performance(media_episode_id" in prompt
    assert "Never query data to\n   discover columns" in prompt
    assert "Prefer explicit columns" in prompt
    assert "Never use it merely to\n    discover columns" in prompt
    assert "# Approved data contracts" in load_skill("data_dictionary")["content"]
    with pytest.raises(ValueError):
        load_skill("../../.env")
