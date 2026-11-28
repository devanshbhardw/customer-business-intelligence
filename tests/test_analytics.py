"""Consistency checks between core tables and analytics views (run: pytest -q)."""
import pytest
from sqlalchemy import text

from pipeline.db import get_engine


@pytest.fixture(scope="module")
def conn():
    with get_engine(readonly=True).connect() as c:
        yield c


def val(conn, sql):
    return conn.execute(text(sql)).scalar()


def test_kpi_revenue_matches_core(conn):
    kpi = val(conn, "select revenue from analytics.kpi_overview")
    core = val(conn, "select round(sum(order_value), 2) from core.fact_order where is_completed and in_analysis_period")
    assert kpi == core


def test_monthly_sums_to_total(conn):
    assert val(conn, "select sum(revenue) from analytics.sales_monthly") == \
           val(conn, "select revenue from analytics.kpi_overview")


def test_region_shares_sum_to_100(conn):
    assert abs(val(conn, "select sum(revenue_share_pct) from analytics.sales_by_region") - 100) < 0.1


def test_every_customer_has_one_rfm_segment(conn):
    assert val(conn, "select count(*) from analytics.customer_rfm") == \
           val(conn, "select count(*) from analytics.customer_summary")
    assert val(conn, "select count(*) from analytics.customer_rfm where segment is null") == 0


def test_rfm_scores_in_range(conn):
    assert val(conn, """select count(*) from analytics.customer_rfm
                        where r_score not between 1 and 5 or f_score not between 1 and 5
                           or m_score not between 1 and 5""") == 0


def test_cohort_month0_is_100pct(conn):
    assert val(conn, "select min(retention_pct) from analytics.cohort_retention where months_since_first = 0") == 100


def test_readonly_cannot_write(conn):
    with pytest.raises(Exception):
        conn.execute(text("create table analytics.should_fail (x int)"))
