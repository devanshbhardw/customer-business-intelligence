"""Customer analytics: segments, clusters, CLV, cohorts, search and the Customer 360 view."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from backend.app.db import one, rows

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("/segments")
def segments():
    return rows("select * from analytics.segment_summary order by revenue desc")


@router.get("/clusters")
def clusters():
    return rows("select * from ml.segment_profiles order by total_revenue desc")


@router.get("/clv-tiers")
def clv_tiers():
    return {
        "tiers": rows("""select clv_tier, count(*) customers, avg(clv_12m) avg_clv_12m, sum(clv_12m) total_clv_12m,
                                avg(historical_revenue) avg_historical, avg(repeat_purchases) avg_repeat_purchases
                         from ml.customer_clv group by 1
                         order by array_position(array['Platinum','Gold','Silver','Bronze'], clv_tier)"""),
        "total": one("""select (select sum(clv_12m) from ml.customer_clv) clv_12m,
                               (select sum(revenue) from analytics.sales_monthly
                                where year_month between '2017-09' and '2018-08') last_12m_revenue"""),
        "validation": one("""select metrics from ml.model_runs where model_name = 'clv_bgnbd_gg'
                             order by run_id desc limit 1"""),
    }


@router.get("/cohorts")
def cohorts(max_months: int = Query(12, le=20)):
    return rows("""select cohort, months_since_first, cohort_size, retention_pct from analytics.cohort_retention
                   where months_since_first between 1 and :m order by cohort, months_since_first""", m=max_months)


@router.get("/search")
def search(q: str = Query(..., min_length=3, max_length=40), limit: int = Query(10, le=50)):
    """Customer keys are 32-char hashes, so search is by prefix."""
    return rows("""select s.customer_key, s.city, s.state_code, s.orders, s.monetary, r.segment
                   from analytics.customer_summary s join analytics.customer_rfm r using (customer_key)
                   where s.customer_key like :p order by s.monetary desc limit :lim""",
                p=q.lower().strip() + "%", lim=limit)


@router.get("/examples")
def examples():
    """A few interesting customers to try in Customer 360."""
    return rows("""(select 'Top spender' as why, customer_key, monetary from analytics.customer_summary order by monetary desc limit 2)
                   union all
                   (select 'Most orders', customer_key, monetary from analytics.customer_summary order by orders desc, monetary desc limit 2)
                   union all
                   (select 'High value, high churn risk', c.customer_key, c.historical_revenue
                    from ml.churn_scores c where c.risk_band = 'High' order by c.historical_revenue desc limit 2)
                   union all
                   (select 'Hit by late delivery', s.customer_key, s.monetary from analytics.customer_summary s
                    join ml.customer_segments g using (customer_key)
                    where g.cluster_name like 'Hit by Late%' order by s.monetary desc limit 2)""")


@router.get("/{customer_key}")
def customer_360(customer_key: str):
    if not (8 <= len(customer_key) <= 40) or not customer_key.isalnum():
        raise HTTPException(400, "Invalid customer key")
    profile = one("""select s.*, r.r_score, r.f_score, r.m_score, r.rfm_code, r.segment,
                            g.cluster_name, sp.recommended_action as cluster_action,
                            v.clv_6m, v.clv_12m, v.clv_tier, v.expected_purchases_12m,
                            ch.churn_probability, ch.repurchase_probability, ch.risk_band, ch.propensity_percentile,
                            ch.reason_1, ch.reason_2, ch.reason_3, ch.recommended_action as churn_action,
                            ss.recommended_action as segment_action
                     from analytics.customer_summary s
                     join analytics.customer_rfm r using (customer_key)
                     left join ml.customer_segments g using (customer_key)
                     left join ml.segment_profiles sp using (cluster_id)
                     left join ml.customer_clv v using (customer_key)
                     left join ml.churn_scores ch using (customer_key)
                     left join analytics.segment_summary ss on ss.segment = r.segment
                     where s.customer_key = :k""", k=customer_key)
    if not profile:
        raise HTTPException(404, "Customer not found")
    orders = rows("""select o.order_id, o.purchase_ts, o.order_status, o.order_value, o.items_count, o.delivery_days,
                            o.delay_days, o.is_late, o.review_score,
                            (select string_agg(distinct p.category, ', ') from core.fact_order_item i
                             join core.dim_product p using (product_id) where i.order_id = o.order_id) categories
                     from core.fact_order o where o.customer_key = :k order by o.purchase_ts desc""", k=customer_key)
    reviews = rows("""select r.review_score, r.comment_title, r.comment_message, r.created_ts, s.sentiment, s.mismatch,
                             t.label as topic
                      from core.fact_review r join core.fact_order o using (order_id)
                      left join ml.review_sentiment s using (review_id, order_id)
                      left join ml.review_topic_assignments a using (review_id, order_id)
                      left join ml.review_topics t using (topic_id)
                      where o.customer_key = :k order by r.created_ts desc""", k=customer_key)
    return {"profile": profile, "orders": orders, "reviews": reviews}
