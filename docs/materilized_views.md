
# Dunnhumby Analytics Layer Documentation

## Purpose

This document describes the analytics layer built on top of the raw Dunnhumby PostgreSQL tables.

Architecture:

Raw Tables
    ↓
Analytics Views / Materialized Views
    ↓
ML Features
    ↓
AI Copilot Tools


---

# 1. analytics.sales_weekly

## Type
Materialized View

## Grain

One row per:

```

PRODUCT_ID × STORE_ID × WEEK_NO

```

## Source

```

raw.transactions

```

## Purpose

Fast product-store-week sales analysis.

Avoids scanning millions of transaction rows.

## Schema

| Column | Description |
|---|---|
| product_id | Product identifier |
| store_id | Store identifier |
| week_no | Week number |
| units | Total quantity sold |
| sales | Total sales value |
| retail_discount | Retail discount amount |
| coupon_discount | Coupon discount amount |
| coupon_match_discount | Matched coupon discount |
| unique_households | Number of households |
| baskets | Number of baskets |

## Answers

Examples:

- "Sales of product X in week 50?"
- "Which stores sell the most?"
- "Show weekly sales trend"

---

# 2. analytics.dim_product

## Type

Table

## Grain

One row per:

```

PRODUCT_ID

```

## Source

```

raw.product

```

## Purpose

Product business hierarchy.

Converts:

```

PRODUCT_ID = 12345

```

into:

```

Department
Category
Brand
Sub-category

```

## Schema

| Column | Description |
|-|-|
| product_id | Product ID |
| manufacturer | Manufacturer |
| department | Department |
| brand | National / Private |
| commodity_desc | Category |
| sub_commodity_desc | Sub-category |
| curr_size_of_product | Product size |

## Answers

Examples:

- "What category is this product?"
- "Compare brands"
- "Analyze by department"

---

# 3. analytics.promotion_weekly

## Type

Materialized View

## Grain

One row per:

```

PRODUCT_ID × STORE_ID × WEEK_NO

```

## Source

```

raw.causal_data

```

## Purpose

Promotion event lookup.

Defines whether a product was promoted.

## Schema

| Column | Description |
|-|-|
| product_id | Product |
| store_id | Store |
| week_no | Week |
| promoted | 1 if promotion exists |
| display | Display code |
| mailer | Mailer code |

## Answers

Examples:

- "Which products were promoted?"
- "How many promotions happened?"
- "Compare display vs mailer"

---

# 4. analytics.promotion_features

## Type

Materialized View

## Grain

One row per:

```

PRODUCT_ID × STORE_ID × WEEK_NO

```

## Sources

Combines:

```

sales_weekly
+
promotion_weekly
+
dim_product

```

## Purpose

Main analytical table for promotion intelligence.

Also the base table for ML models.

## Schema

| Column | Description |
|-|-|
| product_id | Product |
| store_id | Store |
| week_no | Week |
| sales | Sales |
| units | Units |
| retail_discount | Discount |
| coupon_discount | Coupon discount |
| coupon_match_discount | Coupon match |
| promoted | Promotion flag |
| display | Display type |
| mailer | Mailer type |
| department | Department |
| brand | Brand |
| commodity_desc | Category |
| sub_commodity_desc | Sub-category |

## Answers

Examples:

- "Did promoted products sell more?"
- "Which display type works better?"
- "Prepare data for incremental sales model"

---

# 5. analytics.category_weekly

## Type

Materialized View

## Grain

One row per:

```

CATEGORY × WEEK

```

## Source

```

raw.transactions
+
raw.product

```

## Purpose

Category-level trends.

## Schema

| Column | Description |
|-|-|
| department | Department |
| commodity_desc | Category |
| sub_commodity_desc | Sub-category |
| week_no | Week |
| sales | Sales |
| units | Units |
| customers | Unique customers |
| baskets | Number of baskets |

## Answers

Examples:

- "Which categories are growing?"
- "Coffee sales trend?"
- "Compare categories"

---

# 6. analytics.customer_features

## Type

Materialized View

## Grain

One row per:

```

HOUSEHOLD_KEY

```

## Source

```

raw.transactions

```

## Purpose

Customer value and behavior.

## Schema

| Column | Description |
|-|-|
| household_key | Customer |
| total_baskets | Shopping frequency |
| active_weeks | Engagement |
| total_sales | Total spend |
| total_units | Total purchased units |
| avg_transaction_value | Average basket value |
| coupon_usage_count | Coupon usage |

## Answers

Examples:

- "Who are the most valuable customers?"
- "Who uses coupons?"
- "Create customer ML features"

---

# 7. analytics.customer_category_preferences

## Type

Materialized View

## Grain

One row per:

```

HOUSEHOLD_KEY × CATEGORY

```

## Sources

```

raw.transactions
+
raw.product

```

## Purpose

Understand customer interests.

## Schema

| Column | Description |
|-|-|
| household_key | Customer |
| department | Department |
| commodity_desc | Category |
| category_sales | Sales in category |
| category_units | Units |
| category_baskets | Visits containing category |

## Answers

Examples:

- "Which customers buy coffee?"
- "Find customers interested in category X"
- "Build targeting features"

---

# 8. analytics.promotion_performance

## Type

Materialized View

## Grain

One row per:

```

PRODUCT_ID × STORE_ID × WEEK_NO

```

## Sources

Combines:

```

sales_weekly
+
promotion_weekly
+
dim_product

```

## Purpose

Promotion evaluation layer.

Foundation for:

- campaign ranking
- causal models
- incremental sales estimation

## Schema

| Column | Description |
|-|-|
| product_id | Product |
| store_id | Store |
| week_no | Week |
| department | Department |
| commodity_desc | Category |
| sub_commodity_desc | Sub-category |
| sales | Sales |
| units | Units |
| retail_discount | Discount |
| coupon_discount | Coupon discount |
| coupon_match_discount | Coupon match |
| promoted | Promotion flag |
| display | Display code |
| mailer | Mailer code |

## Answers

Examples:

- "Which promotions performed best?"
- "Compare promoted vs non-promoted sales"
- "Analyze promotion types"

---

# Current Analytics Layer

```

analytics

├── sales_weekly
├── dim_product
├── promotion_weekly
├── promotion_features
├── category_weekly
├── customer_features
├── customer_category_preferences
└── promotion_performance

```

---

# Important Rules

## Keep raw data untouched

Raw layer:

```

raw.*

```

is the source of truth.

Analytics layer:

```

analytics.*

```

can be cleaned and optimized.

---

## Empty values

Analytics views remove invalid empty categories:

Example:

```

department IS NULL
department = ''

```

are excluded where needed.

---

# Next Development Stage

After this layer is stable:

1. Build ML feature tables
2. Train incremental sales / counterfactual model
3. Add agent tools:
   - query_sales()
   - analyze_promotion()
   - predict_incremental_sales()
   - recommend_campaign()
