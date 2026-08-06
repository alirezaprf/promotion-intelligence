import os
# %%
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
FROM analytics.model_ml_dataset limit 20;
"""


print("Starting to read ....")
_start_ = time.time()

df = pd.read_sql(query, engine)
print(f"Took { time.time() - _start_ : 0.1f}s")

df.to_excel("./model_ml_dataset.xlsx")