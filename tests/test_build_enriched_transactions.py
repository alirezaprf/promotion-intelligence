from argparse import Namespace

import pytest

from promo_intelligence.build_enriched_transactions import build, default_sql_dir, sql_files


def test_enrichment_sql_runs_in_numbered_order() -> None:
    names = [path.name for path in sql_files(default_sql_dir())]

    assert names == sorted(names)
    assert names[0] == "00_preflight.sql"
    assert names[-1] == "09_validate_model_panel.sql"


def test_validation_sql_guards_additive_facts() -> None:
    validation = (default_sql_dir() / "07_validate.sql").read_text(encoding="utf-8")

    assert "source_rows <> audit.enriched_rows" in validation
    assert "source_quantity IS DISTINCT FROM audit.enriched_quantity" in validation
    assert "source_sales_value IS DISTINCT FROM audit.enriched_sales_value" in validation


def test_treatment_labels_are_not_conditioned_on_purchasers() -> None:
    panel = (default_sql_dir() / "08_model_panel.sql").read_text(encoding="utf-8")
    enriched = (default_sql_dir() / "06_transactions_enriched.sql").read_text(
        encoding="utf-8"
    )

    assert "cpw.product_id IS NOT NULL AS campaign_coupon_active" in panel
    assert "m.product_id IS NOT NULL AS media_promo" not in enriched
    assert "coalesce(m.has_display, false)" in enriched


def test_campaign_coupon_relationships_are_preserved() -> None:
    campaign_sql = (default_sql_dir() / "04_campaign_coupon.sql").read_text(
        encoding="utf-8"
    )

    assert "eligible_campaign_coupon_matches" in campaign_sql
    assert "possible_redemption_matches" in campaign_sql


def test_invalid_work_mem_is_rejected_before_connecting() -> None:
    args = Namespace(work_mem="everything", sql_dir=default_sql_dir())

    with pytest.raises(ValueError, match="--work-mem"):
        build(args)
