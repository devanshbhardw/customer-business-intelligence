"""ONE COMMAND to rebuild the whole database from the CSV files.

    python -m pipeline.run_pipeline

Steps:  1 extract CSVs  ->  2 load raw schema  ->  3 clean  ->  4 generate missing data
        ->  5 build core star schema  ->  6 load core  ->  7 data-quality checks
        ->  8 refresh analytics views (if present)
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from sqlalchemy import text

from pipeline import clean, generate_missing as gen, transform
from pipeline.db import PROJECT_ROOT, copy_dataframe, get_engine, load_raw_table, run_sql_file
from pipeline.extract import extract_all
from pipeline.validate import run_checks

DB_DIR = PROJECT_ROOT / "database"


def step(msg: str):
    print(f"\n==> {msg}", flush=True)
    return time.perf_counter()


def done(t0: float, extra: str = ""):
    print(f"    done in {time.perf_counter() - t0:.1f}s {extra}", flush=True)


def table_columns(engine, table: str) -> list[str]:
    schema, name = table.split(".")
    with engine.connect() as conn:
        rows = conn.execute(text("""select column_name from information_schema.columns
                                    where table_schema = :s and table_name = :t order by ordinal_position"""),
                            {"s": schema, "t": name}).all()
    return [r[0] for r in rows]


def load_core(engine, table: str, df) -> None:
    cols = table_columns(engine, table)
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise ValueError(f"{table}: DataFrame is missing columns {missing}")
    n = copy_dataframe(engine, transform.bool_cols_to_text(df[cols]), table, cols)
    print(f"    {table:<28} {n:>10,} rows")


def main() -> int:
    engine = get_engine()

    t = step("1. Extract CSV files from data/raw/")
    raw = extract_all()
    done(t, f"({len(raw)} files)")

    t = step("2. Load raw schema (exact copy of the CSVs)")
    run_sql_file(engine, DB_DIR / "01_schemas.sql")
    for name, df in raw.items():
        load_raw_table(engine, df, name)
        print(f"    raw.{name:<24} {len(df):>10,} rows")
    done(t)

    t = step("3. Clean")
    geo = clean.clean_geolocation(raw["geolocation"])
    customers, id_map = clean.clean_customers(raw["customers"], raw["orders"], geo)
    sellers = clean.clean_sellers(raw["sellers"], geo)
    products = clean.clean_products(raw["products"], raw["category_translation"])
    orders = clean.clean_orders(raw["orders"], id_map)
    items = clean.clean_order_items(raw["order_items"], products)
    payments = clean.clean_payments(raw["payments"])
    reviews = clean.clean_reviews(raw["reviews"])
    done(t)

    t = step("4. Generate missing data (product cost & names, returns, web sessions) [synthetic]")
    products = gen.add_product_cost_and_name(products)
    items = transform.enrich_items(items, products)
    orders = transform.enrich_orders(orders, items, payments, reviews)
    returns = gen.generate_returns(items, orders, reviews)
    sessions = gen.generate_web_sessions(orders, customers)
    customers = transform.build_dim_customer(customers, orders)
    gen_dir = PROJECT_ROOT / "data" / "generated"
    gen_dir.mkdir(parents=True, exist_ok=True)
    returns.to_csv(gen_dir / "returns.csv", index=False)
    sessions.to_parquet(gen_dir / "web_sessions.parquet", index=False)
    products[["product_id", "product_name", "cost_ratio"]].to_csv(gen_dir / "product_cost_and_names.csv", index=False)
    done(t, f"(returns={len(returns):,}, sessions={len(sessions):,})")

    t = step("5. Create core star schema")
    run_sql_file(engine, DB_DIR / "02_core_tables.sql")
    done(t)

    t = step("6. Load core tables")
    load_core(engine, "core.dim_date", clean.build_dim_date())
    load_core(engine, "core.dim_region", clean.build_dim_region())
    load_core(engine, "core.dim_customer", customers)
    load_core(engine, "core.dim_product", products)
    load_core(engine, "core.dim_seller", sellers)
    load_core(engine, "core.fact_order", orders)
    load_core(engine, "core.fact_order_item", items)
    load_core(engine, "core.fact_payment", payments)
    load_core(engine, "core.fact_review", reviews)
    load_core(engine, "core.fact_return", returns)
    load_core(engine, "core.fact_web_session", sessions)
    with engine.begin() as conn:
        conn.execute(text("ANALYZE"))
    done(t)

    t = step("7. Data-quality checks")
    raw_counts = {k: len(v) for k, v in raw.items()}
    raw_counts["unique_customers"] = raw["customers"].customer_unique_id.nunique()
    ok = run_checks(engine, raw_counts)
    done(t)
    if not ok:
        print("\nPIPELINE FAILED: fix the FAIL checks above.")
        return 1

    later = sorted(p for p in DB_DIR.glob("*.sql") if p.name[:2] >= "03")
    if later:
        t = step("8. Refresh analytics / ml SQL")
        for p in later:
            run_sql_file(engine, p)
            print(f"    applied {p.name}")
        done(t)

    print("\nPIPELINE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
