from __future__ import annotations

from promo_intelligence.build_recovery_diagnostics import project_root, sql_files


def test_recovery_sql_order_is_fixed() -> None:
    names = [path.name for path in sql_files(project_root() / "sql" / "recovery")]
    assert names == [
        "00_drop_previous.sql",
        "01_candidate_grains.sql",
        "02_baseline_diagnostics.sql",
        "03_validate.sql",
    ]


def test_recovery_sql_excludes_audit_only_weeks_and_future_history() -> None:
    validation = (project_root() / "sql" / "recovery" / "03_validate.sql").read_text(
        encoding="utf-8"
    )
    baseline = (
        project_root() / "sql" / "recovery" / "02_baseline_diagnostics.sql"
    ).read_text(encoding="utf-8")
    assert "cfg.validation_2_end_week" in validation
    assert "history_max_week >= week_no" in validation
    assert "current.week_no - 1" in baseline
    assert "fold.evaluation_role = 'VALIDATION'" in baseline


def test_active_pair_eligibility_uses_ranking_window_only() -> None:
    candidate = (
        project_root() / "sql" / "recovery" / "01_candidate_grains.sql"
    ).read_text(encoding="utf-8")
    assert "cfg.ranking_end_week" in candidate
    assert ">= 8" in candidate
