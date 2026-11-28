"""Listings: customers, products, categories, orders, invoice (runs as the fake admin from conftest)."""
from fastapi.testclient import TestClient

from backend.app.main import app

c = TestClient(app)


def test_customers_listing_has_contact_and_value():
    d = c.get("/api/data/customers?page_size=10&sort=revenue&dir=desc").json()
    assert d["total"] > 90_000 and len(d["rows"]) == 10
    r = d["rows"][0]
    for k in ("first_name", "last_name", "email", "phone", "revenue", "clv_12m"):
        assert k in r
    revenues = [x["revenue"] for x in d["rows"]]
    assert revenues == sorted(revenues, reverse=True)


def test_customer_search_and_bad_sort():
    assert c.get("/api/data/customers?q=silva&page_size=5").json()["total"] > 0
    assert c.get("/api/data/customers?sort=password").status_code == 422      # whitelisted sort only


def test_customer_recommendations_follow_last_purchase():
    key = c.get("/api/data/customers?page_size=5&sort=orders&dir=desc").json()["rows"][0]["customer_key"]
    d = c.get(f"/api/data/customers/{key}/recommendations").json()
    assert d["last_purchase"]["sku"] and 1 <= len(d["recommendations"]) <= 3
    assert c.get("/api/data/customers/does-not-exist/recommendations").status_code == 404


def test_products_listing_and_detail():
    d = c.get("/api/data/products?page_size=5").json()
    r = d["rows"][0]
    for k in ("sku", "units_sold", "salable_qty", "total_qty", "price"):
        assert k in r
    assert r["total_qty"] == r["units_sold"] + r["salable_qty"]
    det = c.get(f"/api/data/products/{r['product_id']}").json()
    assert det["sku"] == r["sku"] and "weight_g" in det and det["top_sellers"]
    assert c.get("/api/data/products?stock=out_of_stock&page_size=5").json()["rows"][0]["salable_qty"] == 0


def test_categories_and_their_products():
    cats = c.get("/api/data/categories").json()["rows"]
    assert len(cats) > 50
    top = cats[0]
    d = c.get(f"/api/data/products?category={top['category']}&page_size=5").json()
    assert d["total"] == top["products"]


def test_orders_listing_and_invoice():
    d = c.get("/api/data/orders?page_size=10&status=delivered").json()
    r = d["rows"][0]
    for k in ("order_id", "customer_key", "skus", "quantity", "amount", "tax", "discount"):
        assert k in r
    inv = c.get(f"/api/data/orders/{r['order_id']}/invoice").json()
    assert inv["invoice_number"].startswith("INV-") and inv["lines"] and inv["payments"]
    assert abs(sum(l["line_total"] for l in inv["lines"]) - inv["subtotal"]) < 0.02
    assert c.get("/api/data/orders/nope/invoice").status_code == 404


def test_analyst_sees_masked_pii(as_role):
    as_role("analyst")
    r = c.get("/api/data/orders?page_size=5").json()["rows"][0]
    assert r["customer_name"].endswith(".")
    inv = c.get(f"/api/data/orders/{r['order_id']}/invoice").json()
    assert "•" in inv["email"]
