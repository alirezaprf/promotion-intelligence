from __future__ import annotations

from promo_intelligence.build_coupon_diagnostics import project_root, sql_files


def test_coupon_diagnostic_workflow_preserves_attribution_states() -> None:
    root = project_root()
    files = sql_files(root / "sql" / "coupon_diagnostics")
    assert [file.name for file in files] == [
        "00_drop_previous.sql",
        "01_funnel.sql",
        "02_validate.sql",
    ]
    funnel = files[1].read_text(encoding="utf-8")
    assert "'CONFIDENT'" in funnel
    assert "'AMBIGUOUS'" in funnel
    assert "'UNMATCHED'" in funnel
    assert "DESCRIPTIVE_COUPON_FUNNEL_NOT_CAUSAL" in funnel
    assert "model_product_media_episode_effects" not in funnel
