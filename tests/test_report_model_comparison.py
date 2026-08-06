from __future__ import annotations

import pytest

from promo_intelligence.report_model_comparison import render_validation_report


def _run() -> dict:
    baseline = {
        "model_name": "rolling_median_13",
        "wape": 1.0,
        "bias": -0.2,
        "mae": 0.5,
        "fold_wape": {"validation_1": 0.9, "validation_2": 1.1},
    }
    candidate = {
        "model_name": "ridge",
        "wape": 1.1,
        "bias": -0.3,
        "mae": 0.6,
        "fold_wape": {"validation_1": 1.0, "validation_2": 1.2},
    }
    return {
        "run_id": "validation-example",
        "phase": "validation",
        "selection": {
            "winner": "rolling_median_13",
            "advanced_candidate": "ridge",
            "relative_wape_improvement": -0.1,
            "baseline": baseline,
            "candidates": [candidate],
        },
        "audits": [
            {
                "model_name": "ridge",
                "runtime_seconds": 1.0,
                "raw_negative_rate": 0.1,
                "p99_ratio": 0.5,
            }
        ],
        "metrics": [
            {
                "model_name": "ridge",
                "scope": "normal_all",
                "target_rows": 20,
                "predicted_rows": 20,
                "absolute_error_sum": 10.0,
                "absolute_actual_sum": 20.0,
                "signed_error_sum": -5.0,
                "actual_sum": 20.0,
            },
            {
                "model_name": "ridge",
                "scope": "promo_diagnostic",
                "target_rows": 5,
                "predicted_rows": 5,
                "absolute_error_sum": 8.0,
                "absolute_actual_sum": 10.0,
                "signed_error_sum": -8.0,
                "actual_sum": 10.0,
            },
        ],
    }


def test_report_labels_negative_improvement_as_worse() -> None:
    report = render_validation_report(_run())
    assert "Selected model: `rolling_median_13`" in report
    assert "-10.00%" in report
    assert "negative value means" in report
    assert "final-test rows did not select" in report
    assert "Full normal-demand ML coverage" in report
    assert "not used for selection" in report


def test_report_rejects_non_validation_run() -> None:
    result = _run()
    result["phase"] = "final_test"
    with pytest.raises(ValueError, match="validation run"):
        render_validation_report(result)
