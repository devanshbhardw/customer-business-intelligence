"""Sanity checks on ML outputs (run after `python -m ml.run_all`)."""
import pytest
from sqlalchemy import text

from pipeline.db import get_engine


@pytest.fixture(scope="module")
def conn():
    with get_engine(readonly=True).connect() as c:
        yield c


def val(conn, sql):
    return conn.execute(text(sql)).scalar()


def test_every_customer_has_a_cluster(conn):
    assert val(conn, "select count(*) from ml.customer_segments") == \
           val(conn, "select count(*) from analytics.customer_summary")


def test_cluster_names_unique(conn):
    assert val(conn, "select count(*) = count(distinct cluster_name) from ml.segment_profiles")


def test_clv_non_negative_and_ordered(conn):
    assert val(conn, "select count(*) from ml.customer_clv where clv_12m < 0 or clv_6m < 0") == 0
    assert val(conn, "select count(*) from ml.customer_clv where clv_12m + 1e-6 < clv_6m") == 0


def test_clv_prob_alive_in_range(conn):
    assert val(conn, "select count(*) from ml.customer_clv where prob_alive < 0 or prob_alive > 1") == 0


def test_clv_holdout_error_reasonable(conn):
    err = val(conn, """select (metrics->>'revenue_error_pct')::float from ml.model_runs
                       where model_name = 'clv_bgnbd_gg' order by run_id desc limit 1""")
    assert abs(err) < 30, f"CLV holdout revenue error {err:.1f}% too large"


def test_platinum_tier_is_top_10pct(conn):
    share = val(conn, "select avg((clv_tier = 'Platinum')::int) from ml.customer_clv")
    assert 0.09 <= share <= 0.11


def test_churn_scores_cover_all_customers(conn):
    assert val(conn, "select count(*) from ml.churn_scores") == val(conn, "select count(*) from ml.customer_clv")


def test_churn_probabilities_valid(conn):
    assert val(conn, """select count(*) from ml.churn_scores
                        where churn_probability not between 0 and 1
                           or abs(churn_probability + repurchase_probability - 1) > 1e-4""") == 0


def test_churn_bands_and_reasons(conn):
    bands = {r[0]: r[1] for r in conn.execute(text("select risk_band, avg(repurchase_probability) from ml.churn_scores group by 1"))}
    assert set(bands) == {"Low", "Medium", "High"}
    assert bands["Low"] > bands["Medium"] > bands["High"]
    assert val(conn, "select count(*) from ml.churn_scores where reason_1 is null") == 0


def test_churn_model_beats_random_on_test(conn):
    auc = val(conn, "select (metrics->>'roc_auc')::float from ml.model_runs where model_name='churn' order by run_id desc limit 1")
    assert auc > 0.55, f"churn test ROC-AUC {auc:.3f} is no better than random"


def test_sales_forecast_covers_horizon(conn):
    assert str(val(conn, "select max(date) from ml.sales_forecast where is_forecast"))[:10] == "2018-11-30"
    assert val(conn, "select count(*) from ml.sales_forecast where is_forecast and (forecast < 0 or lower > forecast or upper < forecast)") == 0


def test_sales_forecast_includes_black_friday(conn):
    bf = val(conn, "select forecast from ml.sales_forecast where metric='revenue' and date='2018-11-23'")
    normal = val(conn, "select avg(forecast) from ml.sales_forecast where metric='revenue' and date between '2018-11-01' and '2018-11-15'")
    assert bf > 3 * normal


def test_sales_backtest_total_error_reasonable(conn):
    err = val(conn, "select (metrics->>'total_error_pct')::float from ml.model_runs where model_name='sales_forecast_revenue' order by run_id desc limit 1")
    assert abs(err) < 15


def test_demand_summary_complete(conn):
    assert val(conn, "select count(*) from ml.demand_summary") == 21
    assert val(conn, "select count(*) from ml.demand_summary where trend not in ('Rising','Stable','Falling')") == 0
    assert val(conn, "select count(*) from ml.demand_forecast where is_forecast and units_forecast < 0") == 0


def test_every_review_has_sentiment(conn):
    assert val(conn, "select count(*) from ml.review_sentiment") == val(conn, "select count(*) from core.fact_review")
    assert val(conn, "select count(*) from ml.review_sentiment where sentiment not in ('negative','neutral','positive')") == 0


def test_sentiment_agrees_with_stars_reasonably(conn):
    agree = val(conn, "select (metrics->>'agreement_with_stars')::float from ml.model_runs where model_name='review_sentiment' order by run_id desc limit 1")
    assert agree > 0.6


def test_review_topics_exist_and_labelled(conn):
    assert val(conn, "select count(*) from ml.review_topics where polarity='complaint'") >= 6
    assert val(conn, "select count(*) from ml.review_topics where label is null or label = ''") == 0
    assert abs(val(conn, "select sum(share_pct) from ml.review_topics where polarity='complaint'") - 100) < 0.5


def test_recommendations_top10_with_reasons(conn):
    assert val(conn, "select max(rank) from ml.recommendations") == 10
    assert val(conn, "select count(*) from ml.recommendations where reason is null or product_id is null") == 0
    assert val(conn, "select count(*) from (select customer_key from ml.recommendations group by 1 having count(*) > 10) x") == 0


def test_recommender_beats_trending_baseline(conn):
    m = conn.execute(text("select metrics from ml.model_runs where model_name='recommender' order by run_id desc limit 1")).scalar()
    assert m["hit_rate_at_10"] > m["baseline_hit_rate_at_10"]
    assert m["category_hit_rate_at_3"] > m["baseline_category_hit_rate_at_3"]


def test_accuracy_report_covers_every_model():
    from ml.accuracy_report import build_report
    rows = build_report()
    assert not [r for r in rows if r["metric"] == "ERROR"], rows
    models = {r["model"] for r in rows}
    for m in ("Sales forecast (revenue)", "Demand forecast", "Churn prediction", "Customer lifetime value",
              "Review sentiment", "Recommender", "Customer segments"):
        assert m in models
    # forecast totals must be reported as absolute errors (signed averages hide errors that cancel out)
    assert all(r["value"] >= 0 for r in rows if "error" in r["metric"])


def test_online_retail_churn_is_honest_and_beats_rule(conn):
    m = conn.execute(text("""select metrics from ml.model_runs where model_name = 'churn_online_retail'
                             order by run_id desc limit 1""")).scalar()
    if m is None:
        pytest.skip("run python -m ml.run_all churn_retail first")
    assert m["roc_auc"] > m["rule_roc_auc"]                     # model beats the recency rule
    assert m["accuracy"] > m["majority_class_accuracy"]         # and beats always guessing the majority
    assert 0.65 < m["roc_auc"] < 0.95                           # a suspiciously perfect score would mean leakage
    n = conn.execute(text("select count(*) from ml.retail_churn_scores where churn_probability not between 0 and 1")).scalar()
    assert n == 0


def test_overall_average_accuracy_is_a_valid_percentage():
    from ml.accuracy_report import accuracy_components, overall_accuracy
    comps = accuracy_components()
    assert len(comps) >= 6                                   # every trained model contributes
    assert all(0 <= c["accuracy"] <= 100 for c in comps)
    assert 0 < overall_accuracy(comps) < 100


def test_recommendations_follow_last_purchase(conn):
    """Business rule: the top 10 includes products from the category of the customer's last purchase,
    and 'Because you bought' reasons carry that customer's own last purchase date."""
    rows = conn.execute(text("""
        with last as (select distinct on (o.customer_key) o.customer_key, p.category, o.purchase_ts
                      from core.fact_order o join core.fact_order_item i using (order_id)
                      join core.dim_product p using (product_id)
                      where o.is_completed and o.purchase_ts < '2018-08-22'
                      order by o.customer_key, o.purchase_ts desc)
        select l.customer_key, l.category, to_char(l.purchase_ts, 'DD Mon YYYY') d,
               bool_or(r.category = l.category) same_cat,
               bool_and(r.reason not like 'Because you bought%%' or r.reason like '%%' || to_char(l.purchase_ts, 'DD Mon YYYY')) date_ok
        from last l join ml.recommendations r using (customer_key)
        where l.category <> 'unknown'
        group by 1, 2, 3 order by md5(l.customer_key) limit 500""")).fetchall()
    assert rows
    assert sum(r.same_cat for r in rows) / len(rows) > 0.9
    assert all(r.date_ok for r in rows)
