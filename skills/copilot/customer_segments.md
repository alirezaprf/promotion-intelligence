---
name: customer_segments
description: Compare observed weekly sales across anonymized demographic segment descriptions.
---
# Customer-segment sales

`analytics.copilot_demographic_week_sales` has one row per
`segment_type × segment_value × week_no`.

Supported `segment_type` values:

- `age`
- `marital_status`
- `income`
- `homeowner`
- `household_composition`
- `household_size`
- `children`

Measures are `sales_value`, `units`, `transaction_lines`, `households`, and
`baskets`. Only transactions connected to a non-null demographic description
are included.

## Query pattern

```python
from copilot_runtime import query

result = query("""
SELECT segment_value, sum(sales_value) AS sales_value
FROM analytics.copilot_demographic_week_sales
WHERE segment_type = %(segment_type)s
  AND week_no BETWEEN %(start_week)s AND %(end_week)s
GROUP BY segment_value
ORDER BY sales_value DESC
""", {"segment_type": "income", "start_week": 10, "end_week": 20})
print(result.to_string(index=False))
```

Do not sum `households` or `baskets` across weeks: the same household or basket
can be counted in more than one row. Describe results as observed transaction
sales for households with known descriptors. Do not infer preferences,
causality, or personal characteristics beyond the provided segment label.
Format `sales_value` as US dollars with `US$`; `units` is not a monetary field.
Query and discuss `units` only when the user explicitly requests quantity.
