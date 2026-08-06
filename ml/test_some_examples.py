import os
import pandas as pd
from sqlalchemy import create_engine
import joblib


engine = create_engine(
    os.environ["DATABASE_URL"]
)

model = joblib.load("counterfactual_sales_model.pkl")


FEATURES = [
    "week_no",
    "store_id",
    "product_id",
    "sales_prev_week",
    "sales_4_weeks_ago",
    "avg_previous_4_weeks",
    "retail_discount",
    "coupon_discount",
    "coupon_match_discount"
]


# get promoted examples

query = """
SELECT *
FROM analytics.incremental_sales_features
WHERE promoted = 1
ORDER BY sales DESC
LIMIT 20
"""

df = pd.read_sql(query, engine)


# predict counterfactual

X = df[FEATURES].fillna(0)

df["counterfactual_sales"] = model.predict(X)

df["incremental_sales"] = (
    df["sales"] - df["counterfactual_sales"]
)

df["lift_percent"] = (
    df["incremental_sales"]
    /
    df["counterfactual_sales"]
    *
    100
)


print(
    df[
        [
            "product_id",
            "store_id",
            "week_no",
            "sales",
            "counterfactual_sales",
            "incremental_sales",
            "lift_percent"
        ]
    ]
)