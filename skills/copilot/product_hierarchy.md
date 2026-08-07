---
name: product_hierarchy
description: Product catalog lookup and department, commodity, and sub-commodity sales comparisons.
---
# Products and hierarchy

## Catalog

`analytics.copilot_product_catalog` has one row per product.

Columns: `product_id`, `manufacturer`, `department`, `brand`,
`commodity_desc`, `sub_commodity_desc`, `curr_size_of_product`, and
`hierarchy_path`.

The same commodity or sub-commodity description can occur under multiple
parents. Use the full `(department, commodity_desc, sub_commodity_desc)` path
when an exact group is required.

## Hierarchy weekly sales

`analytics.copilot_hierarchy_week_sales` has one row per full hierarchy path ×
week. It contains:

- `sales_value`, `units`;
- three sign-adjusted net discount-value columns;
- `transaction_lines`, `products_sold`, `households`, `baskets`;
- `stores_with_sales`, `sales_on_recorded_media_lines`.

For department or commodity questions, aggregate the relevant hierarchy rows.
Sum additive measures such as sales and units. Do **not** sum households,
baskets, or stores across hierarchy rows because the same entity can appear in
multiple rows. If the user needs an exact distinct total not provided by a
view, explain that limitation.

## Query patterns

Dataset hierarchy counts:

```python
from copilot_runtime import query

result = query("""
SELECT count(*) AS products,
       count(DISTINCT department) AS departments,
       count(DISTINCT commodity_desc) AS commodity_names,
       count(DISTINCT hierarchy_path) AS sub_commodity_paths
FROM analytics.copilot_product_catalog
""")
print(result.to_string(index=False))
```

Top full sub-commodity paths:

```python
from copilot_runtime import query

result = query("""
SELECT department, commodity_desc, sub_commodity_desc,
       sum(sales_value) AS sales_value
FROM analytics.copilot_hierarchy_week_sales
WHERE week_no BETWEEN %(start_week)s AND %(end_week)s
GROUP BY department, commodity_desc, sub_commodity_desc
ORDER BY sales_value DESC
LIMIT %(limit)s
""", {"start_week": 10, "end_week": 20, "limit": 10})
print(result.to_string(index=False))
```

Call these observed sales comparisons—not category performance caused by a
promotion.

Format sales and discount values as US dollars with `US$`.

The physical meaning and scale of `units` are not standardized in the reviewed
data. Never guess that a value represents gallons, litres, ounces, packages, or
individual items from the department or product description. If the quantity
looks unusual, report it as net transaction quantity and flag the unit-of-
measure limitation.

Unless the user explicitly asks about quantity, do not select or discuss
`units` in hierarchy sales rankings. This avoids distracting business users
with incomparable quantities.
