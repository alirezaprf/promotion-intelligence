"""Transparent potential-cannibalization formulas."""

from __future__ import annotations

import math


def potential_cannibalized_revenue(
    product_incremental_revenue: float,
    category_incremental_revenue: float,
) -> float | None:
    """Return a nonnegative indirect offset only for positive product lift."""
    if not math.isfinite(product_incremental_revenue) or not math.isfinite(
        category_incremental_revenue
    ):
        raise ValueError("Cannibalization inputs must be finite")
    if product_incremental_revenue <= 0:
        return None
    return max(product_incremental_revenue - category_incremental_revenue, 0.0)


def potential_cannibalization_rate(
    product_incremental_revenue: float,
    category_incremental_revenue: float,
) -> float | None:
    """Return potential offset as a share of positive promoted-product lift."""
    amount = potential_cannibalized_revenue(
        product_incremental_revenue, category_incremental_revenue
    )
    return amount / product_incremental_revenue if amount is not None else None
