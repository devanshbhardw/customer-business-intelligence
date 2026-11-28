"""SQL guard tests for Ask AI (no Gemini calls needed)."""
import pytest

from backend.app.ask import UnsafeSQL, check_sql, run_sql

OK = [
    "select revenue from analytics.kpi_overview",
    "SELECT region_name, sum(revenue) FROM analytics.sales_by_region GROUP BY 1 ORDER BY 2 DESC;",
    "with t as (select * from ml.churn_scores) select risk_band, count(*) from t group by 1",
    "select o.order_id from core.fact_order o where o.order_status = 'delivered; drop table x' limit 5",
    "select comment_title from core.fact_review limit 3",
    "select ml.risk_band, count(*) from ml.churn_scores ml group by 1",
    "select c.orders, ml.churn_probability from analytics.customer_summary c join ml.churn_scores as ml using (customer_key)",
]
BAD = [
    "delete from core.fact_order",
    "select 1; drop table core.fact_order",
    "select * from raw.orders",
    "select * from raw.orders raw",
    "select * from pg_catalog.pg_user",
    "select pg_sleep(30) from analytics.kpi_overview",
    "select * from ml.llm_cache",
    "select * from information_schema.tables",
    "select 1",
    "select * from analytics.kpi_overview -- sneaky",
    "update analytics.kpi_overview set revenue = 0",
    "select set_config('statement_timeout','0',false) from analytics.kpi_overview",
]


@pytest.mark.parametrize("sql", OK)
def test_allowed(sql):
    check_sql(sql)


@pytest.mark.parametrize("sql", BAD)
def test_blocked(sql):
    with pytest.raises(UnsafeSQL):
        check_sql(sql)


def test_run_sql_returns_rows_and_caps():
    r = run_sql("select customer_key from analytics.customer_summary")
    assert r["columns"] == ["customer_key"] and len(r["rows"]) == 200 and r["truncated"]


def test_run_sql_timeout_and_readonly():
    with pytest.raises(Exception):   # 8-second statement timeout
        run_sql("select count(*) from core.fact_order a cross join core.fact_order b cross join core.dim_date c")
