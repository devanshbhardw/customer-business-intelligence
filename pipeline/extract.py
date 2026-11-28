"""Extract: read the 9 Olist CSV files from data/raw/ as text (no type guessing)."""
from __future__ import annotations

import pandas as pd

from pipeline.db import PROJECT_ROOT

RAW_DIR = PROJECT_ROOT / "data" / "raw"

# short name -> file name
SOURCES = {
    "customers": "olist_customers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "products": "olist_products_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}


def extract_all() -> dict[str, pd.DataFrame]:
    missing = [f for f in SOURCES.values() if not (RAW_DIR / f).exists()]
    if missing:
        raise FileNotFoundError(f"Missing files in {RAW_DIR}: {missing}. Download the Olist dataset first.")
    frames = {}
    for name, fname in SOURCES.items():
        # dtype=str keeps zip codes like '01037' intact; encoding handles the BOM in the translation file
        frames[name] = pd.read_csv(RAW_DIR / fname, dtype=str, keep_default_na=False, na_values=[""],
                                   encoding="utf-8-sig")
    return frames
