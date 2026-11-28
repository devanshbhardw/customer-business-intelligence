"""Transform: combine cleaned + generated data into the final core star-schema tables."""
from __future__ import annotations

import numpy as np
import pandas as pd


def enrich_items(items: pd.DataFrame, products: pd.DataFrame) -> pd.DataFrame:
    i = items.merge(products[["product_id", "cost_ratio"]], on="product_id", how="left")
    i["unit_cost"] = (i.price * i.cost_ratio).round(2)
    i["gross_profit"] = (i.price - i.unit_cost).round(2)
    return i.drop(columns="cost_ratio")


def enrich_orders(orders: pd.DataFrame, items: pd.DataFrame, payments: pd.DataFrame,
                  reviews: pd.DataFrame) -> pd.DataFrame:
    agg = items.groupby("order_id").agg(items_count=("order_item_id", "count"), items_value=("price", "sum"),
                                         freight_value=("freight_value", "sum"),
                                         gross_profit=("gross_profit", "sum"))
    pay = payments.groupby("order_id").payment_value.sum().rename("payment_value")
    score = reviews.sort_values("created_ts").groupby("order_id").review_score.last()
    o = orders.merge(agg, on="order_id", how="left").merge(pay, on="order_id", how="left")
    o["review_score"] = o.order_id.map(score).astype("Int64")
    for c in ["items_count", "items_value", "freight_value", "gross_profit", "payment_value"]:
        o[c] = o[c].fillna(0)
    o["items_count"] = o.items_count.astype(int)
    o["order_value"] = (o.items_value + o.freight_value).round(2)
    return o


def build_dim_customer(customers: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    stats = orders.groupby("customer_key").agg(first_order_ts=("purchase_ts", "min"),
                                               last_order_ts=("purchase_ts", "max"),
                                               total_orders=("order_id", "count"))
    c = customers.merge(stats, on="customer_key", how="left")
    c["total_orders"] = c.total_orders.fillna(0).astype(int)
    return c


def bool_cols_to_text(df: pd.DataFrame) -> pd.DataFrame:
    """COPY CSV needs 'true'/'false' (and NULL) for booleans."""
    out = df.copy()
    for c in out.columns:
        if out[c].dtype == bool:
            out[c] = np.where(out[c], "true", "false")
        elif isinstance(out[c].dtype, pd.BooleanDtype):
            out[c] = out[c].map({True: "true", False: "false"}).astype(object)
        elif out[c].dtype == object and out[c].dropna().map(type).isin([bool, np.bool_]).all() and out[c].notna().any():
            out[c] = out[c].map({True: "true", False: "false"})
    return out
