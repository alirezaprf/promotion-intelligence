from pathlib import Path

import pytest

from promo_intelligence.copilot import load_skill, skill_catalog, system_prompt


def test_skill_catalog_is_lazy_and_path_safe(tmp_path: Path) -> None:
    catalog = skill_catalog()
    assert set(catalog) == {
        "data_dictionary",
        "counterfactual_analysis",
        "promotion_decisions",
        "coupon_campaigns",
        "margin_and_sql",
    }
    prompt = system_prompt()
    assert "Available skills" in prompt
    assert "# Approved data contracts" not in prompt
    assert "forecasted counterfactual" in prompt
    assert "# Approved data contracts" in load_skill("data_dictionary")["content"]
    with pytest.raises(ValueError):
        load_skill("../../.env")
