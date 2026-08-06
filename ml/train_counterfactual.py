import os
import time

import pandas as pd
from sqlalchemy import create_engine
from xgboost import XGBRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import mean_absolute_error
import joblib


# PostgreSQL connection

engine = create_engine(
    os.environ["DATABASE_URL"]
)


# Load features

query = """
SELECT *
FROM analytics.product_week_features
"""


print("Starting to read ....")
_start_ = time.time()

df = pd.read_sql(query, engine)
print(f"Took { time.time() - _start_ : 0.1f}s")

print(df.shape)
print(df.head())


# ----------------------------
# Prepare data
# ----------------------------

# remove missing history
df = df.fillna(0)


# We train only on NON promoted data
# because we want:
# "what happens without promotion?"

train = df[df.promoted == 0]


features = [
    "week_no",
    "product_id",
    "units",
    "stores",
    "retail_discount",
    "coupon_discount",
    "coupon_match_discount",
    "avg_previous_4_weeks"
]


X = train[features]
y = train["sales"]


# split

X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.2,
    random_state=42
)


# ----------------------------
# Train model
# ----------------------------

model = XGBRegressor(
    n_estimators=300,
    max_depth=6,
    learning_rate=0.05,
    random_state=42
)


model.fit(
    X_train,
    y_train
)


# evaluate

pred = model.predict(X_test)

print(
    "MAE:",
    mean_absolute_error(y_test,pred)
)


# save

joblib.dump(
    model,
    "counterfactual_sales_model.pkl"
)

print("saved")