"""Point-in-time customer features, shared by the churn model (and later the recommender).

`customer_features(as_of)` uses ONLY data before `as_of`, so we can build training sets at past
snapshot dates without leaking the future into the features.

Synthetic data (returns, web sessions, product cost) is deliberately NOT used: those signals are
generated from the same real fields (reviews, delays), so they would add no real information and
could make the model look better than it is.
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from ml.common import read_sql

TOP_CATEGORIES = 15


@lru_cache(maxsize=1)
def _orders() -> pd.DataFrame:
    o = read_sql("""
        select o.order_id, o.customer_key, o.purchase_ts, o.order_value, o.items_count, o.freight_value,
               o.delivery_days, o.delay_days, o.is_late, o.review_score, o.estimated_delivery_date,
               c.state_code, r.region_name
        from core.fact_order o
        join core.dim_customer c using (customer_key)
        join core.dim_region r using (state_code)
        where o.is_completed and o.order_value > 0""")
    o["purchase_ts"] = pd.to_datetime(o.purchase_ts)
    o["estimated_delivery_date"] = pd.to_datetime(o.estimated_delivery_date)
    o["is_late"] = o.is_late.astype("float")
    return o


@lru_cache(maxsize=1)
def _order_extras() -> pd.DataFrame:
    """Per-order: main payment type, instalments, top category, distinct sellers, review has text."""
    pay = read_sql("""select distinct on (order_id) order_id, payment_type, installments
                      from core.fact_payment order by order_id, payment_value desc""")
    cat = read_sql("""with i as (
                          select i.order_id, i.seller_id, i.price, p.category,
                                 (s.state_code = c.state_code) as local
                          from core.fact_order_item i
                          join core.dim_product p using (product_id)
                          join core.dim_seller s using (seller_id)
                          join core.fact_order o using (order_id)
                          join core.dim_customer c using (customer_key))
                      select t.order_id, t.category, a.sellers, a.local_seller
                      from (select distinct on (order_id) order_id, category from i order by order_id, price desc) t
                      join (select order_id, count(distinct seller_id) as sellers, bool_or(local) as local_seller
                            from i group by 1) a using (order_id)""")
    txt = read_sql("""select order_id, bool_or(has_text) as review_has_text from core.fact_review group by 1""")
    return pay.merge(cat, on="order_id", how="outer").merge(txt, on="order_id", how="outer")


@lru_cache(maxsize=1)
def top_categories() -> list[str]:
    o = _orders().merge(_order_extras()[["order_id", "category"]], on="order_id", how="left")
    return o.category.value_counts().head(TOP_CATEGORIES).index.tolist()


def customer_features(as_of: str | pd.Timestamp) -> pd.DataFrame:
    """One row per customer with >=1 completed order before `as_of`."""
    as_of = pd.Timestamp(as_of)
    o = _orders()
    o = o[o.purchase_ts < as_of].merge(_order_extras(), on="order_id", how="left")
    # Delivery/review info is only "known" if the order was delivered before as_of
    # (reviews are requested after delivery). Prevents leaking future information.
    known_delivery = (o.purchase_ts + pd.to_timedelta(o.delivery_days, unit="D")) < as_of
    o.loc[~known_delivery, ["delivery_days", "delay_days", "is_late", "review_score"]] = np.nan
    o = o.sort_values("purchase_ts")

    g = o.groupby("customer_key")
    last = g.tail(1).set_index("customer_key")
    f = pd.DataFrame({
        "recency_days": (as_of - g.purchase_ts.max()).dt.days,
        "tenure_days": (as_of - g.purchase_ts.min()).dt.days,
        "orders": g.size(),
        # money on a log scale: a few R$5-13K orders would otherwise dominate linear models
        "log_monetary": np.log1p(g.order_value.sum()),
        "log_avg_order_value": np.log1p(g.order_value.mean()),
        "items_per_order": g.items_count.mean(),
        "distinct_categories": g.category.nunique(),
        "avg_freight_share": (o.freight_value / o.order_value).groupby(o.customer_key).mean(),
        "avg_installments": g.installments.mean(),
        "avg_review_score": g.review_score.mean(),
        "min_review_score": g.review_score.min(),
        "review_text_ratio": g.review_has_text.mean(),
        "late_ratio": g.is_late.mean(),
        "avg_delivery_days": g.delivery_days.mean(),
        "avg_sellers_per_order": g.sellers.mean(),
        "local_seller_ratio": g.local_seller.mean(),
    })
    recent = o[o.purchase_ts >= as_of - pd.Timedelta(days=90)].groupby("customer_key").size()
    f["orders_last_90d"] = recent.reindex(f.index).fillna(0)
    f["avg_days_between_orders"] = np.where(f.orders > 1, (f.tenure_days - f.recency_days) / (f.orders - 1).clip(lower=1), np.nan)
    f["last_review_score"] = last.review_score
    f["last_order_late"] = last.is_late
    f["last_delay_days"] = last.delay_days
    # (last_purchase_month was tried and removed: it captured seasonality of the snapshot, not behaviour)
    f["no_review_yet"] = f.last_review_score.isna().astype(int)

    # categoricals -> one-hot (fixed column set so every snapshot has identical columns)
    f["region"] = last.region_name
    f["payment_type"] = last.payment_type.fillna("unknown")
    cats = top_categories()
    f["category"] = last.category.where(last.category.isin(cats), "other")
    dummies = pd.get_dummies(f[["region", "payment_type", "category"]], dtype=int)
    expected = ([f"region_{r}" for r in ["Center-West", "North", "Northeast", "South", "Southeast"]]
                + [f"payment_type_{p}" for p in ["boleto", "credit_card", "debit_card", "voucher", "unknown"]]
                + [f"category_{c}" for c in cats + ["other"]])
    dummies = dummies.reindex(columns=expected, fill_value=0)
    f = pd.concat([f.drop(columns=["region", "payment_type", "category"]), dummies], axis=1)
    return f.astype(float)


def repurchase_label(as_of: str | pd.Timestamp, horizon_days: int) -> pd.Series:
    """1 if the customer placed a completed order in [as_of, as_of + horizon)."""
    as_of = pd.Timestamp(as_of)
    o = _orders()
    win = o[(o.purchase_ts >= as_of) & (o.purchase_ts < as_of + pd.Timedelta(days=horizon_days))]
    return pd.Series(1, index=win.customer_key.unique(), name="repurchased")
