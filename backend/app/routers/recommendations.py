"""Product recommendation endpoints."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from backend.app.db import one, rows

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


def _valid_key(k: str) -> None:
    if not (8 <= len(k) <= 40) or not k.isalnum():
        raise HTTPException(400, "Invalid id")


@router.get("/summary")
def summary():
    return {
        "evaluation": rows("select * from ml.recommender_evaluation order by period desc, hit_rate_at_10 desc"),
        "run": one("select trained_at, params, metrics from ml.model_runs where model_name = 'recommender' order by run_id desc limit 1"),
        "sources": rows("""select source, count(*) n, round(100.0 * count(*) / sum(count(*)) over (), 1) pct
                           from ml.recommendations group by 1 order by 2 desc"""),
        "trending": rows("select * from ml.trending_products order by rank limit 15"),
        "most_recommended": rows("""select product_id, product_name, category, count(*) customers
                                    from ml.recommendations group by 1, 2, 3 order by 4 desc limit 10"""),
    }


@router.get("/customer/{customer_key}")
def for_customer(customer_key: str, limit: int = Query(10, le=10)):
    _valid_key(customer_key)
    recs = rows("""select r.rank, r.product_id, r.product_name, r.category, r.score, r.reason, r.source,
                          pp.avg_price, pp.avg_review_score, pp.units_sold
                   from ml.recommendations r left join analytics.product_performance pp using (product_id)
                   where r.customer_key = :k order by r.rank limit :lim""", k=customer_key, lim=limit)
    history = rows("""select distinct on (i.product_id) i.product_id, p.product_name, p.category, o.purchase_ts, o.review_score
                      from core.fact_order o join core.fact_order_item i using (order_id) join core.dim_product p using (product_id)
                      where o.customer_key = :k and o.is_completed order by i.product_id, o.purchase_ts desc""", k=customer_key)
    fallback = False
    if not recs:                                    # unknown / brand-new customer -> trending products
        fallback = True
        recs = rows("""select rank, product_id, product_name, category, pop_score as score, 'Trending now' as reason,
                              'trending' as source from ml.trending_products order by rank limit :lim""", lim=limit)
    return {"customer_key": customer_key, "fallback_to_trending": fallback, "history": history, "recommendations": recs}


@router.get("/product/{product_id}/similar")
def similar(product_id: str):
    _valid_key(product_id)
    return {
        "product": one("""select p.product_id, p.product_name, p.category, pp.units_sold, pp.avg_price, pp.avg_review_score
                          from core.dim_product p left join analytics.product_performance pp using (product_id)
                          where p.product_id = :p""", p=product_id),
        "also_bought": rows("""select rank, similar_product_id, similar_product_name, similar_category, score, shared_customers
                               from ml.similar_products where product_id = :p order by rank""", p=product_id),
    }


@router.get("/category-affinity")
def category_affinity(category: str | None = None):
    return rows("""select from_category, to_category, probability, lift from ml.category_affinity
                   where (cast(:c as text) is null or from_category = cast(:c as text)) and to_category <> 'unknown'
                   order by from_category, probability desc""", c=category)
