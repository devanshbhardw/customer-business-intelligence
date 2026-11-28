"""API tests (run from project root: pytest -q backend/tests). Needs the populated cbi database."""
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app

c = TestClient(app)


@pytest.fixture(scope="module")
def key():
    return c.get("/api/customers/examples").json()[0]["customer_key"]


GET_200 = ["/api/health", "/api/overview", "/api/sales/monthly", "/api/sales/regions", "/api/sales/weekday-hour",
           "/api/sales/holidays", "/api/sales/payments", "/api/sales/delivery", "/api/products/categories",
           "/api/products/top?sort=profit&limit=5", "/api/products/top?category=health_beauty", "/api/products/pareto",
           "/api/customers/segments", "/api/customers/clusters", "/api/customers/clv-tiers", "/api/customers/cohorts",
           "/api/churn/summary", "/api/churn/customers?band=High&limit=3", "/api/forecast/sales",
           "/api/forecast/sales?metric=orders", "/api/forecast/demand", "/api/forecast/demand/health_beauty",
           "/api/reviews/summary", "/api/reviews/topics", "/api/reviews/categories", "/api/reviews/mismatches",
           "/api/models", "/api/recommendations/summary", "/api/recommendations/category-affinity",
           "/api/recommendations/category-affinity?category=bed_bath_table"]


@pytest.mark.parametrize("path", GET_200)
def test_endpoints_ok(path):
    r = c.get(path)
    assert r.status_code == 200, r.text[:200]
    assert r.json() not in (None, [], {})


def test_health_uses_readonly_user():
    assert c.get("/api/health").json()["database"]["user"] == "cbi_readonly"


def test_customer_360(key):
    d = c.get(f"/api/customers/{key}").json()
    assert d["profile"]["customer_key"] == key
    assert d["orders"] and d["profile"]["segment"]


def test_search_finds_customer(key):
    assert any(r["customer_key"] == key for r in c.get(f"/api/customers/search?q={key[:6]}").json())


def test_overview_kpis_match_view():
    k = c.get("/api/overview").json()["kpis"]
    assert k["orders"] > 90_000 and k["revenue"] > 15_000_000


def test_churn_csv_export():
    r = c.get("/api/churn/customers.csv?band=Low")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.text.splitlines()[0].startswith("customer_key")


@pytest.mark.parametrize("path,code", [("/api/customers/bad'key", 400), ("/api/customers/0000000000000000", 404),
                                       ("/api/products/top?sort=drop", 422), ("/api/churn/customers?band=x", 422),
                                       ("/api/customers/search?q=a", 422)])
def test_bad_input_rejected(path, code):
    assert c.get(path).status_code == code


def test_recommendations_for_customer(key):
    d = c.get(f"/api/recommendations/customer/{key}").json()
    assert not d["fallback_to_trending"] and 1 <= len(d["recommendations"]) <= 10
    assert all(r["reason"] for r in d["recommendations"])


def test_unknown_customer_gets_trending():
    d = c.get("/api/recommendations/customer/00000000000000000000").json()
    assert d["fallback_to_trending"] and len(d["recommendations"]) == 10


def test_similar_products():
    pid = c.get("/api/recommendations/summary").json()["trending"][0]["product_id"]
    assert c.get(f"/api/recommendations/product/{pid}/similar").json()["product"]["product_id"] == pid
