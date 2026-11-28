"""Clean: fix types, normalise text, handle missing values, dedupe.

Each function takes raw (all-text) frames and returns a cleaned frame.
Every rule is written as a comment so it can be explained in the report.
"""
from __future__ import annotations

import unicodedata

import numpy as np
import pandas as pd

ANALYSIS_START = pd.Timestamp("2017-01-01")
ANALYSIS_END = pd.Timestamp("2018-09-01")  # exclusive; Sep/Oct 2018 and 2016 have very few orders

# Olist translation file misses two categories
EXTRA_TRANSLATIONS = {
    "pc_gamer": "pc_gamer",
    "portateis_cozinha_e_preparadores_de_alimentos": "kitchen_portables_and_food_preparers",
}

# Brazilian states -> name and macro-region
STATES = {
    "AC": ("Acre", "North"), "AP": ("Amapá", "North"), "AM": ("Amazonas", "North"),
    "PA": ("Pará", "North"), "RO": ("Rondônia", "North"), "RR": ("Roraima", "North"),
    "TO": ("Tocantins", "North"),
    "AL": ("Alagoas", "Northeast"), "BA": ("Bahia", "Northeast"), "CE": ("Ceará", "Northeast"),
    "MA": ("Maranhão", "Northeast"), "PB": ("Paraíba", "Northeast"), "PE": ("Pernambuco", "Northeast"),
    "PI": ("Piauí", "Northeast"), "RN": ("Rio Grande do Norte", "Northeast"), "SE": ("Sergipe", "Northeast"),
    "DF": ("Distrito Federal", "Center-West"), "GO": ("Goiás", "Center-West"),
    "MT": ("Mato Grosso", "Center-West"), "MS": ("Mato Grosso do Sul", "Center-West"),
    "ES": ("Espírito Santo", "Southeast"), "MG": ("Minas Gerais", "Southeast"),
    "RJ": ("Rio de Janeiro", "Southeast"), "SP": ("São Paulo", "Southeast"),
    "PR": ("Paraná", "South"), "RS": ("Rio Grande do Sul", "South"), "SC": ("Santa Catarina", "South"),
}

HOLIDAYS = {  # national holidays + retail events relevant to e-commerce
    **{f"{y}-01-01": "New Year" for y in (2016, 2017, 2018)},
    **{f"{y}-04-21": "Tiradentes" for y in (2016, 2017, 2018)},
    **{f"{y}-05-01": "Labour Day" for y in (2016, 2017, 2018)},
    **{f"{y}-09-07": "Independence Day" for y in (2016, 2017, 2018)},
    **{f"{y}-10-12": "Our Lady of Aparecida" for y in (2016, 2017, 2018)},
    **{f"{y}-11-02": "All Souls' Day" for y in (2016, 2017, 2018)},
    **{f"{y}-11-15": "Republic Day" for y in (2016, 2017, 2018)},
    **{f"{y}-12-25": "Christmas" for y in (2016, 2017, 2018)},
    "2017-02-28": "Carnival", "2018-02-13": "Carnival",
    "2017-04-14": "Good Friday", "2018-03-30": "Good Friday",
    "2016-11-25": "Black Friday", "2017-11-24": "Black Friday", "2018-11-23": "Black Friday",
    "2017-05-14": "Mother's Day", "2018-05-13": "Mother's Day",
}


def normalise_text(s: pd.Series) -> pd.Series:
    """lower-case, strip, remove accents: 'São Paulo ' -> 'sao paulo'."""
    def _norm(x):
        if pd.isna(x):
            return x
        x = unicodedata.normalize("NFKD", str(x)).encode("ascii", "ignore").decode()
        return " ".join(x.lower().split())
    return s.map(_norm)


def to_ts(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, errors="coerce")


def to_num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


# ---------------------------------------------------------------- dimensions
def build_dim_region() -> pd.DataFrame:
    return pd.DataFrame([(k, v[0], v[1]) for k, v in STATES.items()],
                        columns=["state_code", "state_name", "region_name"])


def build_dim_date(start="2016-08-01", end="2018-12-31") -> pd.DataFrame:
    d = pd.DataFrame({"date_key": pd.date_range(start, end, freq="D")})
    d["year"] = d.date_key.dt.year
    d["quarter"] = d.date_key.dt.quarter
    d["month"] = d.date_key.dt.month
    d["month_name"] = d.date_key.dt.month_name()
    d["year_month"] = d.date_key.dt.strftime("%Y-%m")
    d["week_of_year"] = d.date_key.dt.isocalendar().week.astype(int)
    d["day_of_month"] = d.date_key.dt.day
    d["day_of_week"] = d.date_key.dt.dayofweek + 1
    d["day_name"] = d.date_key.dt.day_name()
    d["is_weekend"] = d.day_of_week >= 6
    d["holiday_name"] = d.date_key.dt.strftime("%Y-%m-%d").map(HOLIDAYS)
    d["is_holiday"] = d.holiday_name.notna()
    d["date_key"] = d.date_key.dt.date
    return d


def clean_geolocation(geo: pd.DataFrame) -> pd.DataFrame:
    """Drop points outside Brazil's bounding box, then average lat/lng per zip prefix."""
    g = geo.rename(columns={"geolocation_zip_code_prefix": "zip_code_prefix",
                            "geolocation_lat": "latitude", "geolocation_lng": "longitude"})
    g["latitude"], g["longitude"] = to_num(g.latitude), to_num(g.longitude)
    inside = g.latitude.between(-34, 5.5) & g.longitude.between(-74, -34)
    return (g[inside].groupby("zip_code_prefix", as_index=False)[["latitude", "longitude"]].mean())


def clean_customers(customers: pd.DataFrame, orders: pd.DataFrame, geo: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Olist gives a new customer_id per order; customer_unique_id is the real person.

    Returns (dim_customer, map olist_customer_id -> customer_key).
    Address = the one used on the customer's most recent order.
    """
    c = customers.copy()
    c["city"] = normalise_text(c.customer_city)
    c["state_code"] = c.customer_state.str.strip().str.upper()
    id_map = c[["customer_id", "customer_unique_id"]].rename(
        columns={"customer_id": "olist_customer_id", "customer_unique_id": "customer_key"})

    o = orders[["customer_id", "order_purchase_timestamp"]].copy()
    o["ts"] = to_ts(o.order_purchase_timestamp)
    c = c.merge(o[["customer_id", "ts"]], on="customer_id", how="left")
    latest = c.sort_values("ts").groupby("customer_unique_id").tail(1)

    dim = latest.rename(columns={"customer_unique_id": "customer_key",
                                 "customer_zip_code_prefix": "zip_code_prefix"})
    dim = dim[["customer_key", "zip_code_prefix", "city", "state_code"]]
    dim = dim.merge(geo, on="zip_code_prefix", how="left")
    return dim.reset_index(drop=True), id_map


def clean_sellers(sellers: pd.DataFrame, geo: pd.DataFrame) -> pd.DataFrame:
    s = sellers.rename(columns={"seller_zip_code_prefix": "zip_code_prefix"}).copy()
    s["city"] = normalise_text(s.seller_city)
    s["state_code"] = s.seller_state.str.strip().str.upper()
    s = s[["seller_id", "zip_code_prefix", "city", "state_code"]].drop_duplicates("seller_id")
    return s.merge(geo, on="zip_code_prefix", how="left")


def clean_products(products: pd.DataFrame, translation: pd.DataFrame) -> pd.DataFrame:
    tr = dict(zip(translation.product_category_name, translation.product_category_name_english))
    tr.update(EXTRA_TRANSLATIONS)
    p = products.copy()
    p["category_pt"] = p.product_category_name
    p["category"] = p.product_category_name.map(tr).fillna("unknown")  # 610 products have no category
    out = pd.DataFrame({
        "product_id": p.product_id,
        "category": p.category,
        "category_pt": p.category_pt,
        "weight_g": to_num(p.product_weight_g),
        "length_cm": to_num(p.product_length_cm),
        "height_cm": to_num(p.product_height_cm),
        "width_cm": to_num(p.product_width_cm),
        "photos_qty": to_num(p.product_photos_qty).astype("Int64"),
        # Olist misspells 'length' as 'lenght'
        "description_length": to_num(p.product_description_lenght).astype("Int64"),
    })
    return out.drop_duplicates("product_id")


# ---------------------------------------------------------------- facts
def clean_orders(orders: pd.DataFrame, id_map: pd.DataFrame) -> pd.DataFrame:
    o = orders.rename(columns={
        "customer_id": "olist_customer_id",
        "order_purchase_timestamp": "purchase_ts",
        "order_approved_at": "approved_ts",
        "order_delivered_carrier_date": "delivered_carrier_ts",
        "order_delivered_customer_date": "delivered_customer_ts",
        "order_estimated_delivery_date": "estimated_delivery_date",
    }).copy()
    for c in ["purchase_ts", "approved_ts", "delivered_carrier_ts", "delivered_customer_ts", "estimated_delivery_date"]:
        o[c] = to_ts(o[c])
    o = o.merge(id_map, on="olist_customer_id", how="left")
    o["order_status"] = o.order_status.str.strip().str.lower()
    # Revenue counts only orders that were not canceled / unavailable
    o["is_completed"] = ~o.order_status.isin(["canceled", "unavailable"])
    o["purchase_date"] = o.purchase_ts.dt.date
    o["in_analysis_period"] = (o.purchase_ts >= ANALYSIS_START) & (o.purchase_ts < ANALYSIS_END)

    # Delivery metrics (only when the order actually reached the customer)
    delivered = o.delivered_customer_ts
    o["delivery_days"] = ((delivered - o.purchase_ts).dt.total_seconds() / 86400).round(2)
    o["delay_days"] = ((delivered - o.estimated_delivery_date).dt.total_seconds() / 86400).round(2)
    # Bad data: delivered before purchase -> treat delivery timestamps as unknown
    bad = o.delivery_days < 0
    o.loc[bad, ["delivered_customer_ts", "delivery_days", "delay_days"]] = np.nan
    o["is_late"] = (o.delay_days > 0).astype("boolean")
    o.loc[o.delay_days.isna(), "is_late"] = pd.NA
    o["estimated_delivery_date"] = o.estimated_delivery_date.dt.date
    return o.drop_duplicates("order_id")


def clean_order_items(items: pd.DataFrame, products: pd.DataFrame) -> pd.DataFrame:
    i = items.copy()
    i["order_item_id"] = to_num(i.order_item_id).astype(int)
    i["shipping_limit_ts"] = to_ts(i.shipping_limit_date)
    i["price"] = to_num(i.price)
    i["freight_value"] = to_num(i.freight_value)
    # Outlier flag (kept, not removed): price above the 99th percentile of its category
    i = i.merge(products[["product_id", "category"]], on="product_id", how="left")
    p99 = i.groupby("category").price.transform(lambda s: s.quantile(0.99))
    i["is_price_outlier"] = i.price > p99
    return i[["order_id", "order_item_id", "product_id", "seller_id", "shipping_limit_ts",
              "price", "freight_value", "is_price_outlier"]].drop_duplicates(["order_id", "order_item_id"])


def clean_payments(payments: pd.DataFrame) -> pd.DataFrame:
    p = payments.copy()
    p["payment_sequential"] = to_num(p.payment_sequential).astype(int)
    p["installments"] = to_num(p.payment_installments).fillna(1).astype(int).clip(lower=1)
    p["payment_value"] = to_num(p.payment_value)
    p["payment_type"] = p.payment_type.replace({"not_defined": "unknown"})
    return p[["order_id", "payment_sequential", "payment_type", "installments", "payment_value"]] \
        .drop_duplicates(["order_id", "payment_sequential"])


def clean_reviews(reviews: pd.DataFrame) -> pd.DataFrame:
    r = reviews.copy()
    for col in ["review_comment_title", "review_comment_message"]:
        # collapse whitespace/newlines; empty -> NULL
        r[col] = r[col].fillna("").str.replace(r"\s+", " ", regex=True).str.strip().replace("", np.nan)
    r["review_score"] = to_num(r.review_score).astype(int)
    r["created_ts"] = to_ts(r.review_creation_date)
    r["answered_ts"] = to_ts(r.review_answer_timestamp)
    r["response_hours"] = ((r.answered_ts - r.created_ts).dt.total_seconds() / 3600).round(2)
    r["has_text"] = r.review_comment_message.notna() | r.review_comment_title.notna()
    out = r.rename(columns={"review_comment_title": "comment_title", "review_comment_message": "comment_message"})
    return out[["review_id", "order_id", "review_score", "comment_title", "comment_message", "has_text",
                "created_ts", "answered_ts", "response_hours"]].drop_duplicates(["review_id", "order_id"])
