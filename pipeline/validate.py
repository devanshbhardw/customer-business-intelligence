"""Validate: data-quality checks run against the loaded core schema.

severity 'error' -> pipeline fails;  'warn' -> printed but pipeline continues.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.engine import Engine

from pipeline.db import scalar


@dataclass
class Check:
    name: str
    sql: str            # must return a single boolean (true = pass)
    detail_sql: str     # returns a value shown next to the result
    severity: str = "error"


def checks(raw_counts: dict[str, int]) -> list[Check]:
    rc = raw_counts
    return [
        Check("orders: row count matches source",
              f"select count(*) = {rc['orders']} from core.fact_order",
              "select count(*) from core.fact_order"),
        Check("order items: row count matches source",
              f"select count(*) = {rc['order_items']} from core.fact_order_item",
              "select count(*) from core.fact_order_item"),
        Check("payments: row count matches source",
              f"select count(*) = {rc['payments']} from core.fact_payment",
              "select count(*) from core.fact_payment"),
        Check("reviews: row count matches source",
              f"select count(*) = {rc['reviews']} from core.fact_review",
              "select count(*) from core.fact_review"),
        Check("products: row count matches source",
              f"select count(*) = {rc['products']} from core.dim_product",
              "select count(*) from core.dim_product"),
        Check("sellers: row count matches source",
              f"select count(*) = {rc['sellers']} from core.dim_seller",
              "select count(*) from core.dim_seller"),
        Check("customers: one row per unique person",
              f"select count(*) = {rc['unique_customers']} from core.dim_customer",
              "select count(*) from core.dim_customer"),
        Check("every customer has at least one order",
              "select count(*) = 0 from core.dim_customer where total_orders = 0",
              "select count(*) from core.dim_customer where total_orders = 0"),
        Check("revenue reconciles with payments (completed orders, < 1% diff)",
              """select abs(sum(order_value) - sum(payment_value)) / sum(payment_value) < 0.01
                 from core.fact_order where is_completed and items_count > 0 and payment_value > 0""",
              """select round(100 * (sum(order_value) - sum(payment_value)) / sum(payment_value), 3) || ' %'
                 from core.fact_order where is_completed and items_count > 0 and payment_value > 0"""),
        Check("no negative prices or payments",
              """select (select count(*) from core.fact_order_item where price < 0 or freight_value < 0)
                      + (select count(*) from core.fact_payment where payment_value < 0) = 0""",
              "select count(*) from core.fact_order_item where price < 0"),
        Check("profit never exceeds price",
              "select count(*) = 0 from core.fact_order_item where gross_profit > price",
              "select count(*) from core.fact_order_item where gross_profit > price"),
        Check("delivered orders have a delivery date (>= 99.9%)",
              """select avg((delivered_customer_ts is not null)::int) >= 0.999
                 from core.fact_order where order_status = 'delivered'""",
              """select count(*) || ' missing' from core.fact_order
                 where order_status = 'delivered' and delivered_customer_ts is null""", "warn"),
        Check("most orders fall in the analysis period (> 95%)",
              "select avg(in_analysis_period::int) > 0.95 from core.fact_order",
              "select round(100 * avg(in_analysis_period::int), 2) || ' %' from core.fact_order"),
        Check("generated return rate is realistic (1% - 10% of delivered items)",
              """select (select count(*) from core.fact_return)::numeric
                        / (select count(*) from core.fact_order_item i join core.fact_order o using (order_id)
                           where o.order_status = 'delivered') between 0.01 and 0.10""",
              """select round(100.0 * (select count(*) from core.fact_return)
                        / (select count(*) from core.fact_order_item), 2) || ' %'"""),
        Check("every order has exactly one converting web session",
              """select count(*) = (select count(*) from core.fact_order)
                 from core.fact_web_session where converted_order_id is not null""",
              "select count(*) from core.fact_web_session where converted_order_id is not null"),
    ]


def run_checks(engine: Engine, raw_counts: dict[str, int]) -> bool:
    ok = True
    print("\nData-quality checks")
    print("-" * 78)
    for c in checks(raw_counts):
        passed = bool(scalar(engine, c.sql))
        detail = scalar(engine, c.detail_sql)
        mark = "PASS" if passed else ("WARN" if c.severity == "warn" else "FAIL")
        print(f"  [{mark}] {c.name:<62} {detail}")
        if not passed and c.severity == "error":
            ok = False
    print("-" * 78)
    return ok
