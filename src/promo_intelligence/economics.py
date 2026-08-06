"""Transparent business-effect formulas with explicit missing-value behavior."""

from __future__ import annotations

import math


def incremental_revenue(actual_revenue: float, counterfactual_revenue: float) -> float:
    """Return observed minus forecasted counterfactual revenue."""
    if not math.isfinite(actual_revenue) or not math.isfinite(counterfactual_revenue):
        raise ValueError("Revenue inputs must be finite")
    return actual_revenue - counterfactual_revenue


def lift_pct(actual_revenue: float, counterfactual_revenue: float) -> float | None:
    """Return lift relative to counterfactual, or None for a zero denominator."""
    effect = incremental_revenue(actual_revenue, counterfactual_revenue)
    return effect / counterfactual_revenue if counterfactual_revenue > 0 else None


def incremental_interval(
    actual_revenue: float,
    counterfactual_lower: float,
    counterfactual_upper: float,
) -> tuple[float, float]:
    """Invert a counterfactual interval into an incremental-revenue interval."""
    if counterfactual_lower > counterfactual_upper:
        raise ValueError("Counterfactual interval is reversed")
    return (
        incremental_revenue(actual_revenue, counterfactual_upper),
        incremental_revenue(actual_revenue, counterfactual_lower),
    )
