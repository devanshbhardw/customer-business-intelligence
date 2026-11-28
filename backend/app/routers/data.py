"""Business listings: customers, products, categories, orders (+ invoice) - paginated, searchable, sortable.

Data sources: real Olist facts + core.customer_profile / core.product_inventory / core.order_financials
(database/05_business_details.sql). Names, e-mails, phones and stock levels are SYNTHETIC; discounts are real
voucher payments; tax is an ESTIMATE. Every response says so in `notes`.

RBAC: needs `view_dashboards`. Customer e-mail, phone and surname are masked unless the role has
`view_customer_pii` (admin, manager).
"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.app.auth import can, require
from backend.app.db import one, rows

router = APIRouter(prefix="/data", tags=["data"])
viewer = require("view_dashboards")
Dir = Literal["asc", "desc"]

SYNTHETIC_CUSTOMER = "Names, e-mails and phone numbers are synthetic (Olist is anonymised); e-mails use example.com."
SYNTHETIC_STOCK = "Salable / total quantities are synthetic (Olist has no inventory). Units sold and prices are real."
ORDER_NOTE = "Discount = real voucher payments. Tax = estimated ICMS included in the price (18% same state, 12% between states)."


def page(sql_from: str, select: str, order_by: str, params: dict, page_no: int, size: int) -> dict:
    total = one(f"select count(*) n {sql_from}", **params)["n"]
    data = rows(f"select {select} {sql_from} order by {order_by} limit :lim offset :off",
                **params, lim=size, off=(page_no - 1) * size)
    return {"rows": data, "total": total, "page": page_no, "page_size": size,
            "pages": max(1, -(-total // size))}


def like(q: str | None) -> dict:
    q = (q or "").strip()
    return {"q": q or None, "like": f"%{q}%", "prefix": f"{q.lower()}%"}


# ------------------------------------------------------------------ PII masking
def mask_customer(r: dict, user: dict) -> dict:
    if can(user, "view_customer_pii"):
        return r
    r = dict(r)
    if r.get("email"):
        local, _, domain = r["email"].partition("@")
        r["email"] = f"{local[:1]}•••@{domain}"
    if r.get("phone"):
        r["phone"] = r["phone"][:9] + "•••••-" + r["phone"][-4:]
    if r.get("last_name"):
        r["last_name"] = r["last_name"][:1] + "."
    for k in ("full_name", "customer_name"):
        if r.get(k):
            parts = r[k].split()
            r[k] = parts[0] + (f" {parts[-1][:1]}." if len(parts) > 1 else "")
    r["pii_masked"] = True
    return r


# ------------------------------------------------------------------ customers
CUSTOMER_SORT = {"name": "p.full_name", "revenue": "s.monetary", "clv": "v.clv_12m", "orders": "s.orders",
                 "last_order": "s.last_order_ts", "state": "c.state_code"}


@router.get("/customers")
def customers(q: str | None = Query(None, max_length=80), page_no: int = Query(1, alias="page", ge=1),
              size: int = Query(25, alias="page_size", ge=5, le=100),
              sort: Literal["name", "revenue", "clv", "orders", "last_order", "state"] = "revenue",
              dir: Dir = "desc", user: dict = Depends(viewer)):
    p = like(q)
    res = page("""from core.customer_profile p join core.dim_customer c using (customer_key)
                  left join analytics.customer_summary s using (customer_key)
                  left join ml.customer_clv v using (customer_key)
                  where cast(:q as text) is null or p.full_name ilike :like or p.email ilike :like
                        or p.customer_key like :prefix""",
               """p.customer_key, p.first_name, p.last_name, p.full_name, p.email, p.phone, c.city, c.state_code,
                  coalesce(s.orders, 0) orders, coalesce(s.monetary, 0) revenue, v.clv_12m, v.clv_tier,
                  s.last_order_ts::date last_order""",
               f"{CUSTOMER_SORT[sort]} {dir} nulls last, p.customer_key", p, page_no, size)
    res["rows"] = [mask_customer(r, user) for r in res["rows"]]
    res["notes"] = [SYNTHETIC_CUSTOMER, "Revenue = lifetime spend (completed orders). CLV 12m = predicted spend in the next 12 months."]
    return res


@router.get("/customers/{key}/recommendations")
def customer_recommendations(key: str, user: dict = Depends(viewer)):
    """3 products recommended from the customer's LAST purchase ('Because you bought...' first)."""
    last = one("""select o.order_id, o.purchase_ts::date purchased_on, i.product_id, pr.product_name, pr.category,
                         pi.sku, i.price
                  from core.fact_order o join core.fact_order_item i using (order_id)
                  join core.dim_product pr using (product_id) join core.product_inventory pi using (product_id)
                  where o.customer_key = :k and o.is_completed order by o.purchase_ts desc, i.price desc limit 1""", k=key)
    if not last:
        raise HTTPException(404, "No completed purchase for this customer.")
    recs = rows("""select r.rank, r.product_id, pi.sku, r.product_name, r.category, r.reason, r.source,
                          pi.median_price as price, pi.salable_qty
                   from ml.recommendations r join core.product_inventory pi using (product_id)
                   where r.customer_key = :k
                   order by (r.source = 'last_purchase') desc, r.rank limit 3""", k=key)
    return {"customer_key": key, "last_purchase": last, "recommendations": recs}


# ------------------------------------------------------------------ products
PRODUCT_SORT = {"name": "pr.product_name", "sku": "pi.sku", "category": "pr.category", "units_sold": "pi.units_sold",
                "salable": "pi.salable_qty", "total": "pi.total_qty", "price": "pi.median_price", "revenue": "pp.revenue"}


@router.get("/products")
def products(q: str | None = Query(None, max_length=80), category: str | None = Query(None, max_length=80),
             stock: Literal["all", "in_stock", "out_of_stock"] = "all",
             page_no: int = Query(1, alias="page", ge=1), size: int = Query(25, alias="page_size", ge=5, le=100),
             sort: Literal["name", "sku", "category", "units_sold", "salable", "total", "price", "revenue"] = "units_sold",
             dir: Dir = "desc", user: dict = Depends(viewer)):
    p = {**like(q), "cat": category, "stock": stock}
    res = page("""from core.dim_product pr join core.product_inventory pi using (product_id)
                  left join analytics.product_performance pp using (product_id)
                  where (cast(:q as text) is null or pi.sku ilike :like or pr.product_name ilike :like
                         or pr.product_id like :prefix)
                    and (cast(:cat as text) is null or coalesce(pr.category, 'unknown') = :cat)
                    and (:stock = 'all' or (:stock = 'in_stock') = (pi.salable_qty > 0))""",
               """pr.product_id, pi.sku, pr.product_name, coalesce(pr.category, 'unknown') category,
                  pi.units_sold, pi.salable_qty, pi.total_qty, pi.median_price price, pi.last_price,
                  coalesce(pp.revenue, 0) revenue, pp.avg_review_score""",
               f"{PRODUCT_SORT[sort]} {dir} nulls last, pr.product_id", p, page_no, size)
    res["notes"] = [SYNTHETIC_STOCK, "Price = median selling price. Overall quantity = units sold + salable quantity."]
    return res


@router.get("/products/{product_id}")
def product_detail(product_id: str, user: dict = Depends(viewer)):
    d = one("""select pr.*, pi.sku, pi.units_sold, pi.salable_qty, pi.total_qty, pi.median_price, pi.last_price,
                      pi.min_price, pi.max_price, pi.sellers, pi.first_sold, pi.last_sold,
                      pp.revenue, pp.gross_profit, pp.margin_pct, pp.orders, pp.customers, pp.avg_review_score,
                      pp.returns, pp.return_rate_pct, pp.revenue_rank,
                      (select count(*) from core.fact_review v join core.fact_order_item i using (order_id)
                        where i.product_id = pr.product_id) as reviews
               from core.dim_product pr join core.product_inventory pi using (product_id)
               left join analytics.product_performance pp using (product_id)
               where pr.product_id = :p""", p=product_id)
    if not d:
        raise HTTPException(404, "Product not found.")
    d["top_sellers"] = rows("""select s.seller_id, s.city, s.state_code, count(*) units
                               from core.fact_order_item i join core.dim_seller s using (seller_id)
                               where i.product_id = :p group by 1, 2, 3 order by units desc limit 5""", p=product_id)
    d["notes"] = [SYNTHETIC_STOCK, "Cost / margin and returns are synthetic. Size, weight, photos and description length are real."]
    return d


# ------------------------------------------------------------------ categories
@router.get("/categories")
def categories(user: dict = Depends(viewer)):
    data = rows("""select coalesce(pr.category, 'unknown') category, max(pr.category_pt) category_pt,
                          count(*) products, sum(pi.units_sold) units_sold, sum(pi.salable_qty) salable_qty,
                          count(*) filter (where pi.salable_qty = 0) out_of_stock,
                          round(sum(coalesce(pp.revenue, 0)), 2) revenue, round(avg(pi.median_price)::numeric, 2) avg_price,
                          round(avg(pp.avg_review_score), 2) avg_review
                   from core.dim_product pr join core.product_inventory pi using (product_id)
                   left join analytics.product_performance pp using (product_id)
                   group by 1 order by revenue desc""")
    return {"rows": data, "total": len(data), "notes": [SYNTHETIC_STOCK]}


# ------------------------------------------------------------------ orders
ORDER_SORT = {"date": "o.purchase_ts", "amount": "f.total", "items": "o.items_count", "tax": "f.tax_estimated",
              "discount": "f.discount", "status": "o.order_status"}


@router.get("/orders")
def orders(q: str | None = Query(None, max_length=80),
           status: Literal["all", "delivered", "shipped", "canceled", "unavailable", "invoiced", "processing",
                           "created", "approved"] = "all",
           page_no: int = Query(1, alias="page", ge=1), size: int = Query(25, alias="page_size", ge=5, le=100),
           sort: Literal["date", "amount", "items", "tax", "discount", "status"] = "date",
           dir: Dir = "desc", user: dict = Depends(viewer)):
    p = {**like(q), "status": status}
    res = page("""from core.fact_order o join core.order_financials f using (order_id)
                  join core.customer_profile cp using (customer_key)
                  where (cast(:q as text) is null or o.order_id like :prefix or o.customer_key like :prefix
                         or cp.full_name ilike :like)
                    and (:status = 'all' or o.order_status = :status)""",
               """o.order_id, o.customer_key, cp.full_name customer_name, o.purchase_ts, o.order_status status,
                  o.items_count quantity, f.subtotal, f.freight, f.total amount, f.tax_estimated tax, f.discount""",
               f"{ORDER_SORT[sort]} {dir} nulls last, o.order_id", p, page_no, size)
    ids = ",".join(r["order_id"] for r in res["rows"])
    skus = {r["order_id"]: r for r in rows("""
        select i.order_id, string_agg(distinct pi.sku, ', ') skus, count(distinct i.product_id) products
        from core.fact_order_item i join core.product_inventory pi using (product_id)
        where i.order_id = any(string_to_array(:ids, ',')) group by 1""", ids=ids)} if ids else {}
    for r in res["rows"]:
        s = skus.get(r["order_id"], {})
        r["skus"], r["products"] = s.get("skus"), s.get("products", 0)
    res["rows"] = [mask_customer(r, user) for r in res["rows"]]
    res["notes"] = [ORDER_NOTE, SYNTHETIC_CUSTOMER]
    return res


@router.get("/orders/{order_id}/invoice")
def invoice(order_id: str, user: dict = Depends(viewer)):
    h = one("""select o.order_id, 'INV-' || upper(left(o.order_id, 8)) invoice_number, o.purchase_ts, o.approved_ts,
                      o.order_status status, o.delivered_customer_ts, o.estimated_delivery_date,
                      o.customer_key, cp.full_name customer_name, cp.email, cp.phone, c.city, c.state_code, c.zip_code_prefix,
                      f.subtotal, f.freight, f.total, f.discount, f.tax_rate, f.tax_estimated, f.paid
               from core.fact_order o join core.order_financials f using (order_id)
               join core.customer_profile cp using (customer_key) join core.dim_customer c using (customer_key)
               where o.order_id = :o""", o=order_id)
    if not h:
        raise HTTPException(404, "Order not found.")
    h = mask_customer(h, user)
    h["lines"] = rows("""select pi.sku, pr.product_name, coalesce(pr.category, 'unknown') category, count(*) quantity,
                                round(avg(i.price), 2) unit_price, round(sum(i.price), 2) line_total,
                                round(sum(i.freight_value), 2) freight, max(s.city) || ' / ' || max(s.state_code) seller
                         from core.fact_order_item i join core.dim_product pr using (product_id)
                         join core.product_inventory pi using (product_id) join core.dim_seller s using (seller_id)
                         where i.order_id = :o group by pi.sku, pr.product_name, pr.category order by line_total desc""",
                      o=order_id)
    h["payments"] = rows("""select payment_sequential seq, payment_type method, installments, payment_value amount
                            from core.fact_payment where order_id = :o order by 1""", o=order_id)
    h["notes"] = [ORDER_NOTE, SYNTHETIC_CUSTOMER]
    return h
