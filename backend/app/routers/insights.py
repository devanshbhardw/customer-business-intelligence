"""Churn, forecasts, reviews and model registry endpoints."""
from __future__ import annotations

import csv
import io
import json
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from backend.app.auth import require
from backend.app.db import one, rows

router = APIRouter(tags=["insights"])


# ------------------------------------------------------------------ churn
@router.get("/churn/summary")
def churn_summary():
    return {
        "bands": rows("""select risk_band, count(*) customers, avg(repurchase_probability) * 100 avg_buy_again_pct,
                                sum(historical_revenue) historical_revenue
                         from ml.churn_scores group by 1
                         order by array_position(array['Low','Medium','High'], risk_band)"""),
        "actions": rows("""select recommended_action, count(*) customers, sum(historical_revenue) historical_revenue
                           from ml.churn_scores group by 1 order by 3 desc"""),
        "models": rows("select * from ml.churn_model_comparison"),
        "deciles": rows("select * from ml.churn_deciles order by decile"),
        "drivers": rows("select * from ml.churn_feature_importance order by mean_abs_contribution desc limit 12"),
        "run": one("select trained_at, metrics, params from ml.model_runs where model_name = 'churn' order by run_id desc limit 1"),
    }


CHURN_LIST_SQL = """
    select c.customer_key, c.risk_band, c.churn_probability, c.repurchase_probability, c.historical_revenue,
           c.reason_1, c.reason_2, c.reason_3, c.recommended_action, r.segment, s.state_code, s.recency_days
    from ml.churn_scores c
    join analytics.customer_rfm r using (customer_key)
    join analytics.customer_summary s using (customer_key)
    where (cast(:band as text) is null or c.risk_band = cast(:band as text))
      and (cast(:action as text) is null or c.recommended_action = cast(:action as text))
      and c.historical_revenue >= :min_value
    order by c.historical_revenue desc"""


@router.get("/churn/customers")
def churn_customers(band: Literal["Low", "Medium", "High"] | None = None, action: str | None = None,
                    min_value: float = 0, limit: int = Query(50, le=500), offset: int = 0):
    total = one(f"select count(*) n from ({CHURN_LIST_SQL}) x", band=band, action=action, min_value=min_value)["n"]
    data = rows(CHURN_LIST_SQL + " limit :lim offset :off", band=band, action=action, min_value=min_value,
                lim=limit, off=offset)
    return {"total": total, "rows": data}


@router.get("/churn/customers.csv")
def churn_csv(band: Literal["Low", "Medium", "High"] | None = None, action: str | None = None,
              min_value: float = 0, user: dict = Depends(require("export_data"))):
    data = rows(CHURN_LIST_SQL, band=band, action=action, min_value=min_value)
    buf = io.StringIO()
    if data:
        w = csv.DictWriter(buf, fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=churn_risk_customers.csv"})


# ------------------------------------------------------------------ forecasts
@router.get("/forecast/sales")
def forecast_sales(metric: Literal["revenue", "orders"] = "revenue"):
    weekly = rows("""select date_trunc('week', date)::date as week,
                            sum(actual) filter (where not is_forecast) actual,
                            sum(forecast) filter (where is_forecast) forecast,
                            sum(lower) filter (where is_forecast) lower,
                            sum(upper) filter (where is_forecast) upper
                     from ml.sales_forecast where metric = :m and date >= '2017-06-01'
                     group by 1 order by 1""", m=metric)
    return {
        "weekly": weekly,
        "monthly": rows("select * from ml.sales_forecast_monthly where metric = :m order by month", m=metric),
        "backtest": rows("""select model, avg(wape_daily) wape_daily, avg(mape_weekly) mape_weekly,
                                   avg(total_error_pct) total_error_pct
                            from ml.forecast_backtest where metric = :m group by 1 order by 3""", m=metric),
        "data_complete_until": "2018-08-21",
    }


@router.get("/forecast/demand")
def forecast_demand():
    return {
        "summary": rows("select * from ml.demand_summary order by next_13w_units_forecast desc"),
        "products": rows("select * from ml.product_demand_forecast order by next_13w_units_forecast desc limit 25"),
        "backtest": rows("""select model, avg(wape) wape from ml.demand_backtest where series = 'ALL'
                            group by 1 order by 2"""),
    }


@router.get("/forecast/demand/{category}")
def forecast_demand_category(category: str):
    return rows("""select week_start, units_actual, units_forecast, lower, upper, is_forecast
                   from ml.demand_forecast where category = :c and week_start >= '2017-06-01'
                   order by week_start""", c=category)


# ------------------------------------------------------------------ reviews
@router.get("/reviews/summary")
def reviews_summary():
    es = one("select * from ml.review_executive_summary")
    if es:
        for k in ("key_points", "actions"):
            es[k] = json.loads(es[k]) if es.get(k) else []
    return {
        "executive": es,
        "sentiment": rows("select sentiment, count(*) n from ml.review_sentiment group by 1"),
        "by_stars": rows("""select review_score, sentiment, count(*) n from ml.review_sentiment
                            where source = 'text_model' group by 1, 2 order by 1"""),
        "monthly": rows("""select to_char(o.purchase_ts, 'YYYY-MM') year_month,
                                  100 * avg((s.sentiment = 'positive')::int) positive_pct,
                                  100 * avg((s.sentiment = 'negative')::int) negative_pct, count(*) reviews
                           from ml.review_sentiment s join core.fact_order o using (order_id)
                           where o.in_analysis_period group by 1 order by 1"""),
        "run": one("select metrics from ml.model_runs where model_name = 'review_sentiment' order by run_id desc limit 1"),
    }


@router.get("/reviews/topics")
def review_topics():
    out = rows("""select topic_id, polarity, label, reviews, share_pct, avg_stars, late_delivery_pct, top_categories,
                         keywords, description, root_cause, recommended_action, examples_en, examples_pt, labelled_by
                  from ml.review_topics order by polarity, share_pct desc""")
    for t in out:
        t["examples"] = json.loads(t.pop("examples_en") or "null") or json.loads(t["examples_pt"])[:3]
        t.pop("examples_pt")
    return out


@router.get("/reviews/categories")
def review_categories():
    out = rows("select * from ml.category_review_insights order by negative_pct desc")
    for c in out:
        c["top_issues"] = json.loads(c["top_issues"]) if c.get("top_issues") else []
    return out


@router.get("/reviews/mismatches")
def review_mismatches(limit: int = Query(20, le=100)):
    return rows("""select r.review_score, r.comment_title, r.comment_message, s.sentiment, s.p_negative, s.p_positive
                   from ml.review_sentiment s join core.fact_review r using (review_id, order_id)
                   where s.mismatch order by greatest(s.p_negative, s.p_positive) desc limit :lim""", lim=limit)


# ------------------------------------------------------------------ models
@router.get("/models")
def models():
    return rows("""select distinct on (model_name) model_name, trained_at, params, metrics, notes
                   from ml.model_runs order by model_name, run_id desc""")
