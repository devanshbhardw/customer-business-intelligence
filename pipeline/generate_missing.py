"""Generate the data the problem statement needs but Olist does not provide.

IMPORTANT — this data is SYNTHETIC and is labelled as such in the docs and dashboards:
  * product cost  -> cost_ratio per product (so profit can be analysed)
  * product name  -> readable label built from category + id
  * returns       -> linked to real low review scores and real late deliveries
  * web sessions  -> browsing sessions before each real order, plus browse-only sessions

Everything is driven by a fixed random seed, so every run produces identical data.
Generated signals are tied to REAL Olist fields only where the real-world link is well
known (bad review / late delivery -> return). Web activity is deliberately kept neutral
so it cannot fake a churn signal in the ML models.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

SEED = 42
DATA_END = pd.Timestamp("2018-10-17 23:59:59")


# ------------------------------------------------------------------ products
def add_product_cost_and_name(products: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    p = products.copy()
    cats = sorted(p.category.unique())
    # each category gets a cost ratio between 35% and 65% of price ...
    cat_ratio = dict(zip(cats, rng.uniform(0.35, 0.65, len(cats))))
    # ... and each product varies a little around its category
    noise = rng.normal(0, 0.04, len(p))
    p["cost_ratio"] = (p.category.map(cat_ratio) + noise).clip(0.20, 0.85).round(3)
    p["product_name"] = (p.category.str.replace("_", " ").str.title() + " " + p.product_id.str[:6].str.upper())
    return p


# ------------------------------------------------------------------ returns
RETURN_REASONS = {
    "late": (["Arrived too late", "No longer needed"], [0.7, 0.3]),
    "bad_review": (["Damaged / defective", "Not as described", "Wrong item received", "Poor quality"],
                   [0.30, 0.30, 0.15, 0.25]),
    "other": (["Changed mind", "Size / fit issue", "Found cheaper elsewhere"], [0.5, 0.3, 0.2]),
}
SELLER_FAULT = {"Damaged / defective", "Not as described", "Wrong item received", "Arrived too late"}


def generate_returns(items: pd.DataFrame, orders: pd.DataFrame, reviews: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(SEED + 1)
    latest_score = (reviews.sort_values("created_ts").groupby("order_id").review_score.last())
    o = orders[orders.order_status.eq("delivered") & orders.delivered_customer_ts.notna()]
    df = items.merge(o[["order_id", "customer_key", "delivered_customer_ts", "is_late"]], on="order_id")
    df["score"] = df.order_id.map(latest_score)
    late = df.is_late.fillna(False).astype(bool)  # nullable boolean -> plain bool

    # return probability rises with bad reviews and late delivery
    p = (0.02
         + 0.22 * (df.score == 1) + 0.10 * (df.score == 2) + 0.03 * (df.score == 3)
         + 0.05 * late)
    ret = df[rng.random(len(df)) < p].copy()

    cause = np.where(ret.score <= 2, "bad_review", np.where(ret.is_late.fillna(False).astype(bool).to_numpy(), "late", "other"))
    ret["reason"] = [rng.choice(RETURN_REASONS[c][0], p=RETURN_REASONS[c][1]) for c in cause]
    ret["return_ts"] = ret.delivered_customer_ts + pd.to_timedelta(rng.uniform(1, 20, len(ret)), unit="D")
    ret["status"] = np.where(rng.random(len(ret)) < 0.88, "refunded", "rejected")
    refund = ret.price + np.where(ret.reason.isin(SELLER_FAULT), ret.freight_value, 0)
    ret["refund_amount"] = np.where(ret.status == "refunded", refund, 0).round(2)
    ret = ret.reset_index(drop=True)
    ret["return_id"] = "R" + (ret.index + 1).astype(str).str.zfill(7)
    return ret[["return_id", "order_id", "order_item_id", "product_id", "customer_key",
                "return_ts", "reason", "status", "refund_amount"]]


# ------------------------------------------------------------------ web sessions
DEVICES = (["mobile", "desktop", "tablet"], [0.55, 0.38, 0.07])
CHANNELS = (["organic", "paid_search", "direct", "social", "email"], [0.32, 0.25, 0.18, 0.15, 0.10])


def _session_attrs(rng, n: int, converting: np.ndarray, cart_prob: np.ndarray) -> pd.DataFrame:
    pages = np.where(converting, 4 + rng.poisson(6, n), 1 + rng.poisson(3, n))
    products = np.minimum(pages, 1 + rng.poisson(np.where(converting, 3, 1.5), n))
    return pd.DataFrame({
        "device": rng.choice(DEVICES[0], n, p=DEVICES[1]),
        "channel": rng.choice(CHANNELS[0], n, p=CHANNELS[1]),
        "pages_viewed": pages,
        "products_viewed": products,
        "duration_seconds": (pages * rng.uniform(20, 90, n)).astype(int),
        "added_to_cart": converting | (rng.random(n) < cart_prob),
    })


def generate_web_sessions(orders: pd.DataFrame, customers: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(SEED + 2)
    o = orders[["order_id", "customer_key", "purchase_ts"]]

    # 1) the session in which each order was placed (a few minutes before purchase)
    conv = o.copy()
    conv["session_start_ts"] = conv.purchase_ts - pd.to_timedelta(rng.uniform(2, 40, len(conv)), unit="m")
    conv["converted_order_id"] = conv.order_id
    conv = pd.concat([conv.reset_index(drop=True),
                      _session_attrs(rng, len(conv), np.ones(len(conv), bool), np.zeros(len(conv)))], axis=1)

    # 2) research sessions in the 14 days before an order (0-5 per order)
    k = np.minimum(rng.poisson(1.5, len(o)), 5)
    pre = o.loc[o.index.repeat(k)].reset_index(drop=True)
    pre["session_start_ts"] = pre.purchase_ts - pd.to_timedelta(rng.uniform(0.1, 14, len(pre)), unit="D")
    pre["converted_order_id"] = None
    pre = pd.concat([pre, _session_attrs(rng, len(pre), np.zeros(len(pre), bool), np.full(len(pre), 0.25))], axis=1)

    # 3) browse-only sessions spread over the customer's lifetime (neutral: no churn signal)
    span = o.groupby("customer_key").purchase_ts.agg(["min", "max"]).reset_index()
    n = rng.poisson(1.2, len(span))
    br = span.loc[span.index.repeat(n)].reset_index(drop=True)
    start = br["min"] - pd.Timedelta(days=60)
    end = (br["max"] + pd.Timedelta(days=120)).clip(upper=DATA_END)
    br["session_start_ts"] = start + (end - start) * rng.random(len(br))
    br["converted_order_id"] = None
    br = pd.concat([br, _session_attrs(rng, len(br), np.zeros(len(br), bool), np.full(len(br), 0.12))], axis=1)

    s = pd.concat([conv, pre, br], ignore_index=True)
    s = s.sort_values("session_start_ts").reset_index(drop=True)
    s["session_start_ts"] = s.session_start_ts.dt.floor("s")
    s["session_date"] = s.session_start_ts.dt.date
    s["session_id"] = "S" + (s.index + 1).astype(str).str.zfill(8)
    return s[["session_id", "customer_key", "session_start_ts", "session_date", "device", "channel",
              "pages_viewed", "products_viewed", "duration_seconds", "added_to_cart", "converted_order_id"]]
