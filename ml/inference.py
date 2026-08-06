import os
import pandas as pd
import joblib
from sqlalchemy import create_engine


engine = create_engine(
    os.environ["DATABASE_URL"]
)


# load model once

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

def estimate_incremental_sales(product_id, store_id, week_no):

    query = f"""
    SELECT *
    FROM analytics.product_week_features
    WHERE product_id={product_id}
    AND week_no={week_no}
    """

    df = pd.read_sql(query, engine)


    if len(df) == 0:
        return {
            "error": "No matching data found"
        }


    row = df.iloc[0]


    # actual sales

    actual_sales = row["sales"]


    # features

    X = df[FEATURES].fillna(0)


    # counterfactual prediction

    predicted_sales = model.predict(X)[0]


    incremental_sales = (
        actual_sales - predicted_sales
    )


    lift = (
        incremental_sales / predicted_sales
        if predicted_sales > 0
        else None
    )


    return {

        "product_id": product_id,
        "store_id": store_id,
        "week_no": week_no,

        "actual_sales": round(
            float(actual_sales),2
        ),

        "counterfactual_sales": round(
            float(predicted_sales),2
        ),

        "incremental_sales": round(
            float(incremental_sales),2
        ),

        "lift_percent": round(
            float(lift*100),2
        ) if lift else None
    }