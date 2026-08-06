from pathlib import Path

import pytest

from promo_intelligence.copilot import load_skill, skill_catalog, system_prompt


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
    }
    prompt = system_prompt()
    assert "Available skills" in prompt
    assert "# Approved data contracts" not in prompt
    assert "descriptive only" in prompt
    assert "2-5 purposeful emojis" in prompt
    assert "incremental sales" in prompt
    assert "# Descriptive data contracts" in load_skill("data_dictionary")["content"]
    with pytest.raises(ValueError):
        load_skill("../../.env")
