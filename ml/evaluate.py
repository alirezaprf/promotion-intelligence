import os
import pandas as pd
from sqlalchemy import create_engine
import joblib

from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score
)


engine = create_engine(
    os.environ["DATABASE_URL"]
)

model = joblib.load(
    "counterfactual_sales_model.pkl"
)


FEATURES = [
    "week_no",
    "product_id",
    "units",
    "stores",
    "retail_discount",
    "coupon_discount",
    "coupon_match_discount",
    "avg_previous_4_weeks"
]

# Use only non-promoted data for validation
query = """
SELECT *
FROM analytics.product_week_features
WHERE promoted = 0
"""

df = pd.read_sql(query, engine)


df = df.fillna(0)


X = df[FEATURES]
y = df["sales"]


# predictions

pred = model.predict(X)


# metrics

mae = mean_absolute_error(y, pred)

rmse = mean_squared_error(
    y,
    pred,
    squared=False
)

r2 = r2_score(y, pred)


print("Rows:", len(df))
print("MAE:", mae)
print("RMSE:", rmse)
print("R2:", r2)


# bias check

df["prediction"] = pred

df["error"] = (
    df["prediction"]
    -
    df["sales"]
)


print("\nAverage bias:")
print(df["error"].mean())


print("\nSample:")
print(
    df[
        [
            "sales",
            "prediction",
            "error"
        ]
    ].head(50)
)