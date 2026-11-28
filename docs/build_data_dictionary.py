"""Generate docs/data_dictionary.md from the live database (column names and types are never out of date).

    python docs/build_data_dictionary.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text  # noqa: E402

from pipeline.db import get_engine  # noqa: E402

DESCRIPTIONS = {
    # core: clean star schema
    "core.dim_customer": "One row per real customer (`customer_unique_id`, anonymised by Olist) with location and order counts.",
    "core.dim_product": "Product catalogue: category (English + Portuguese), size, photos. Names are generated; `cost_ratio` is *synthetic*.",
    "core.dim_seller": "Marketplace sellers and their location.",
    "core.dim_region": "27 Brazilian states → 5 macro-regions.",
    "core.dim_date": "Calendar 2016-08-01 .. 2018-12-31 with Brazilian holidays.",
    "core.fact_order": "One row per order: status, timestamps, delivery days/delay, value, freight, *synthetic* gross profit, review score, flags `is_completed` and `in_analysis_period`.",
    "core.fact_order_item": "One row per item in an order: product, seller, price, freight, *synthetic* unit cost and profit.",
    "core.fact_payment": "Payments per order (type, instalments, value).",
    "core.fact_review": "Customer reviews: score, Portuguese title/comment, timestamps.",
    "core.fact_return": "*Synthetic* returns with reason, status and refund (correlated with late delivery and low ratings).",
    "core.fact_web_session": "*Synthetic* website sessions (device, channel, pages, add-to-cart, converted order).",
    "core.customer_profile": "*Synthetic* customer identity for the admin listings: first/last name, e-mail (example.com), phone (+55 DDD 90000-xxxx). Not visible to Ask AI.",
    "core.product_inventory": "SKU (derived from category + product id), units sold (real), *synthetic* salable stock, total quantity, price statistics.",
    "core.order_financials": "Per order: subtotal, freight, discount (= real voucher payments), *estimated* ICMS tax, total, paid.",
    # analytics: views
    "analytics.settings": "Constants: snapshot date 2018-09-01, analysis period, data complete until 2018-08-21.",
    "analytics.orders_completed": "Completed orders in the analysis period + region and calendar fields. **Base of every KPI.**",
    "analytics.kpi_overview": "Headline KPI values (one row): revenue, orders, customers, AOV, repeat %, review, late %, returns.",
    "analytics.sales_daily": "Revenue, orders, customers per day.",
    "analytics.sales_monthly": "Monthly revenue, orders, new/returning customers, MoM/YoY growth, `is_complete_month`.",
    "analytics.sales_by_region": "Revenue, orders, delivery, late % and rating per state.",
    "analytics.seasonality_weekday_hour": "Orders and revenue by weekday × hour.",
    "analytics.holiday_sales": "Sales on Brazilian holidays vs an average day.",
    "analytics.category_performance": "Revenue, profit, margin, rating and return rate per category.",
    "analytics.category_monthly": "Monthly revenue and units per category.",
    "analytics.product_performance": "Materialised: per-product units, revenue, profit, rating, returns, ranks.",
    "analytics.customer_summary": "Materialised: per-customer orders, spend, first/last order, reviews, delivery experience.",
    "analytics.customer_rfm": "Materialised: recency/frequency/monetary scores 1-5 and the RFM segment name.",
    "analytics.cohort_retention": "Materialised: share of each monthly cohort that ordered again in month N.",
    "analytics.segment_summary": "Customers, revenue and averages per RFM segment.",
    "analytics.delivery_monthly": "Monthly delivery days and late %.",
    "analytics.review_monthly": "Monthly review count and average score.",
    "analytics.payment_summary": "Orders, value and instalments per payment type.",
    "analytics.returns_summary": "*Synthetic* returns by reason.",
    "analytics.web_funnel_monthly": "*Synthetic* monthly sessions → add-to-cart → orders.",
    # ml: model outputs
    "ml.model_runs": "Registry of every model run: parameters and metrics (JSON).",
    "ml.customer_segments": "K-Means cluster per customer (+ 2-D PCA position for plots).",
    "ml.segment_profiles": "Profile and recommended action per K-Means cluster.",
    "ml.segmentation_k_search": "Silhouette / inertia for each k tried.",
    "ml.customer_clv": "Expected purchases, probability alive, 6/12-month CLV and tier per customer.",
    "ml.clv_validation": "CLV holdout validation (predicted vs actual).",
    "ml.churn_scores": "Churn/repurchase probability, risk band, 3 reasons, value at risk and action per customer.",
    "ml.churn_model_comparison": "Cross-validation and test metrics of every churn candidate model.",
    "ml.churn_deciles": "Test-set repurchase rate and lift per model decile.",
    "ml.churn_feature_importance": "Mean absolute SHAP contribution per feature.",
    "ml.sales_forecast": "Daily revenue/orders: actuals, forecast, 90% range.",
    "ml.sales_forecast_monthly": "Monthly forecast Sep-Nov 2018 with run-rate scenario.",
    "ml.forecast_backtest": "Backtest errors of each sales-forecast model and cut-off.",
    "ml.demand_forecast": "Weekly units per category: history and 13-week forecast.",
    "ml.demand_summary": "Per-category next-13-week total, momentum and backtest error.",
    "ml.demand_backtest": "Backtest errors of each demand model.",
    "ml.product_demand_forecast": "Top 100 products by expected units in the next 13 weeks.",
    "ml.review_sentiment": "Sentiment, score and probabilities per review; agreement with stars; mismatch flag.",
    "ml.review_sentiment_cache": "Cache of model outputs per review text (avoids re-running the transformer).",
    "ml.review_topics": "Complaint/praise themes with Gemini label, root cause, action, keywords, examples.",
    "ml.review_topic_assignments": "Theme assigned to each negative/positive text review.",
    "ml.category_review_insights": "Gemini summary, top issues and recommendation per category.",
    "ml.review_executive_summary": "One-row summary of satisfaction, complaint and praise mix.",
    "ml.llm_cache": "Cache of Gemini prompts → responses (batch jobs only).",
    "ml.recommendations": "Top-10 products per customer with score, source and reason.",
    "ml.similar_products": "'Customers also bought' product pairs.",
    "ml.category_affinity": "P(next category | category bought) and lift.",
    "ml.trending_products": "Top 50 trending products (fallback for new visitors).",
    "ml.recommender_evaluation": "HitRate / category hit of the recommender vs baseline.",
    "ml.retail_churn_scores": "Second dataset (UCI Online Retail II): churn probability, risk band and value at risk per active customer.",
    "ml.retail_churn_comparison": "Online Retail II churn: test metrics of the rule baseline, logistic regression and LightGBM.",
    "ml.retail_churn_feature_importance": "Online Retail II churn: mean absolute contribution per feature.",
}

SCHEMA_INTRO = {
    "core": "Clean star schema built by the pipeline (dimensions + facts).",
    "analytics": "KPI views and materialised views. Shared by the web app, notebooks, Ask AI and Power BI.",
    "ml": "Model outputs. Every ML job writes here and logs to `ml.model_runs`.",
}


def main() -> None:
    eng = get_engine(readonly=True)
    sql = text("""
        SELECT n.nspname AS schema, c.relname AS name,
               CASE c.relkind WHEN 'r' THEN 'table' WHEN 'v' THEN 'view' WHEN 'm' THEN 'materialised view' END AS kind,
               string_agg(a.attname || ' `' || format_type(a.atttypid, a.atttypmod) || '`', ', ' ORDER BY a.attnum) AS cols,
               c.reltuples::bigint AS est_rows
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
        WHERE n.nspname IN ('core', 'analytics', 'ml') AND c.relkind IN ('r', 'v', 'm')
        GROUP BY 1, 2, 3, 5 ORDER BY 1, 2""")
    with eng.connect() as conn:
        rows = conn.execute(sql).mappings().all()
    L = ["# Data dictionary", "",
         "Generated from the live database by `python docs/build_data_dictionary.py`. *Synthetic* = generated data "
         "(Olist has no cost, returns or web analytics). The `raw` schema holds the CSVs as loaded and is not listed.", ""]
    order = ["core", "analytics", "ml"]
    for schema in order:
        L += [f"## `{schema}` — {SCHEMA_INTRO[schema]}", "", "| Object | Type | Description | Columns |", "|---|---|---|---|"]
        for r in [r for r in rows if r["schema"] == schema]:
            full = f"{schema}.{r['name']}"
            desc = DESCRIPTIONS.get(full, "")
            L.append(f"| `{r['name']}` | {r['kind']} | {desc} | {r['cols']} |")
        L.append("")
    missing = [f"{r['schema']}.{r['name']}" for r in rows if f"{r['schema']}.{r['name']}" not in DESCRIPTIONS]
    out = Path(__file__).resolve().parent / "data_dictionary.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print(f"wrote {out} ({len(rows)} objects)" + (f"; no description for: {missing}" if missing else ""))


if __name__ == "__main__":
    main()
