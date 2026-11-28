"""Overview, sales and product endpoints."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query

from backend.app.db import one, rows

router = APIRouter(tags=["sales"])


@router.get("/overview")
def overview():
    return {
        "kpis": one("select * from analytics.kpi_overview"),
        "monthly": rows("""select year_month, revenue, orders, avg_order_value, revenue_mom_growth_pct, is_complete_month
                           from analytics.sales_monthly order by year_month"""),
        "next_months": rows("""select month, forecast, lower, upper, recent_runrate_scenario
                               from ml.sales_forecast_monthly where metric = 'revenue' order by month"""),
        "top_categories": rows("""select category, revenue, revenue_share_pct from analytics.category_performance
                                  order by revenue desc limit 6"""),
        "regions": rows("""select region_name, sum(revenue) revenue, round(100 * sum(revenue) / sum(sum(revenue)) over (), 1) share_pct,
                                  round(sum(late_pct * orders) / sum(orders), 1) late_pct,
                                  round(sum(avg_review_score * orders) / sum(orders), 2) avg_review
                           from analytics.sales_by_region group by 1 order by 2 desc"""),
        "review_headline": one("select headline from ml.review_executive_summary"),
        "segments": rows("select segment, customers, revenue_pct from analytics.segment_summary order by revenue desc"),
    }


@router.get("/sales/monthly")
def sales_monthly():
    return rows("select * from analytics.sales_monthly order by year_month")


@router.get("/sales/regions")
def sales_regions():
    return rows("select * from analytics.sales_by_region order by revenue desc")


@router.get("/sales/weekday-hour")
def weekday_hour():
    return rows("select day_of_week, day_name, hour, orders, revenue from analytics.seasonality_weekday_hour")


@router.get("/sales/holidays")
def holidays():
    return rows("select * from analytics.holiday_sales order by revenue_vs_avg_day desc")


@router.get("/sales/payments")
def payments():
    return rows("select * from analytics.payment_summary order by value desc")


@router.get("/sales/delivery")
def delivery():
    return rows("select * from analytics.delivery_monthly order by year_month")


@router.get("/products/categories")
def categories():
    return rows("select * from analytics.category_performance order by revenue desc")


SORTS = {"revenue": "revenue", "profit": "gross_profit", "units": "units_sold", "review": "avg_review_score",
         "returns": "return_rate_pct"}


@router.get("/products/top")
def top_products(sort: Literal["revenue", "profit", "units", "review", "returns"] = "revenue",
                 order: Literal["asc", "desc"] = "desc",
                 category: str | None = None, min_units: int = 5, limit: int = Query(20, le=200)):
    col = SORTS[sort]                                   # whitelisted -> safe to format
    return rows(f"""select product_id, product_name, category, units_sold, revenue, gross_profit, margin_pct,
                           avg_review_score, return_rate_pct, revenue_rank
                    from analytics.product_performance
                    where units_sold >= :min_units and (cast(:cat as text) is null or category = cast(:cat as text)) and {col} is not null
                    order by {col} {order} limit :lim""", min_units=min_units, cat=category, lim=limit)


@router.get("/products/pareto")
def pareto():
    r = rows("""with p as (select revenue, row_number() over (order by revenue desc) rn, count(*) over () n,
                                  sum(revenue) over (order by revenue desc) / sum(revenue) over () cum
                           from analytics.product_performance)
                select round(100.0 * rn / n, 1) pct_products, round(100 * cum, 1) pct_revenue
                from p where rn % greatest(n / 100, 1) = 0 or rn = n order by rn""")
    n80 = one("""with p as (select sum(revenue) over (order by revenue desc) / sum(revenue) over () cum,
                                   count(*) over () n from analytics.product_performance)
                 select count(*) filter (where cum < 0.8) + 1 products_for_80pct, max(n) products from p""")
    return {"curve": r, **n80}
