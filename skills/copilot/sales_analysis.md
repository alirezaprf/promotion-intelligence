---
name: sales_analysis
description: Answer observed product, store, weekly trend, ranking, unit, basket, household, and discount questions.
---
# Observed sales analysis

## Product-week schema

`analytics.copilot_product_week_sales` has one row per `product_id × week_no`.

| Column | Exact meaning |
|---|---|
| `product_id`, `week_no` | row key |
| `department`, `commodity_desc`, `sub_commodity_desc` | product hierarchy labels |
| `sales_value`, `units` | net observed sales value and quantity |
| `retail_discount_value` | sign-adjusted net retailer discount value |
| `coupon_discount_value` | sign-adjusted net transaction coupon value |
| `coupon_match_discount_value` | sign-adjusted net coupon-match value |
| `transaction_lines` | source transaction lines |
| `households`, `baskets`, `stores_with_sales` | distinct counts within product-week |
| `sales_on_recorded_media_lines` | sales lines matched to recorded display/mailer context |
| `recorded_media_transaction_lines` | matched transaction-line count |
| `has_recorded_media_on_sales` | at least one matched media sales line |
| `has_eligible_coupon_campaign_purchase` | at least one targeted eligible-product purchase |
| three `has_*discount` flags | discount type appeared that week |

Do not call `sales_on_recorded_media_lines` sales caused by media.

## Store-week schema

`analytics.copilot_store_week_sales` has one row per `store_id × week_no` and
contains `sales_value`, `units`, three discount values, `transaction_lines`,
`products_sold`, `households`, `baskets`, `sales_on_recorded_media_lines`, and
`products_with_recorded_media_sales`.

## Reliable query patterns

Top products over a requested period:

```python
from copilot_runtime import query

result = query("""
SELECT product_id, min(department) AS department,
       min(commodity_desc) AS commodity_desc,
       sum(sales_value) AS sales_value
FROM analytics.copilot_product_week_sales
WHERE week_no BETWEEN %(start_week)s AND %(end_week)s
GROUP BY product_id
ORDER BY sales_value DESC
LIMIT %(limit)s
""", {"start_week": 10, "end_week": 20, "limit": 10})
print(result.to_string(index=False))
```

Product trend:

```python
from copilot_runtime import query

result = query("""
SELECT week_no, sales_value, stores_with_sales,
       retail_discount_value, coupon_discount_value,
       has_recorded_media_on_sales
FROM analytics.copilot_product_week_sales
WHERE product_id = %(product_id)s
ORDER BY week_no
""", {"product_id": 930118})
print(result.to_string(index=False))
```

Store ranking:

```python
from copilot_runtime import query

result = query("""
SELECT store_id, sum(sales_value) AS sales_value,
       sum(transaction_lines) AS transaction_lines
FROM analytics.copilot_store_week_sales
WHERE week_no BETWEEN %(start_week)s AND %(end_week)s
GROUP BY store_id
ORDER BY sales_value DESC
LIMIT %(limit)s
""", {"start_week": 10, "end_week": 20, "limit": 10})
print(result.to_string(index=False))
```

## Interpretation rules

- State the exact period and grain.
- Format sales and discount values as US dollars with `US$`; do not apply a
  currency prefix to `units`, counts, or percentages.
- For percentage change, return both periods' values and guard division by zero.
- A high discount value is discount spend, not proof that discounts increased
  sales.
- Product/store rankings are rankings of observed sales, not profitability.
- Negative sales or units can reflect net returns; do not silently remove them.
- Add `units` to a query only when the user asks about quantity.
