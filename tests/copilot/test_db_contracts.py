from pathlib import Path

from promo_intelligence.setup_copilot_db import APPROVED_RELATIONS


def test_copilot_contracts_keep_causal_and_margin_guards() -> None:
    sql = Path("sql/copilot/01_contracts.sql").read_text(encoding="utf-8")
    assert "false AS estimated_causal_effect" in sql
    assert "PLACEHOLDER_NOT_ACTUAL_COGS" in sql
    assert "ON CONFLICT (sub_commodity_key) DO NOTHING" in sql
    assert "copilot_promotion_lifecycle" in APPROVED_RELATIONS
    assert "copilot_subcommodity_margins" in APPROVED_RELATIONS
