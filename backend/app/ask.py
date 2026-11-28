"""'Ask AI': answer business questions in plain English by letting Gemini query the database.

Flow: question -> Gemini (knows the schema) -> calls run_sql(query) one or more times -> we run each query
safely and return the rows -> Gemini writes the answer. The UI shows every SQL query and its result so
numbers can be checked.

Safety (defence in depth):
  1. Gemini can only call one tool, run_sql, and the SQL must be a single SELECT/WITH statement.
  2. Only tables/views in the analytics, ml and core schemas are allowed; system catalogs and internal
     tables (LLM cache) are blocked; no write/DDL keywords; no functions that touch files or settings.
  3. Executed as the read-only DB user, inside a READ ONLY transaction, with an 8-second timeout and a
     200-row cap.
Privacy: query RESULTS are sent to Gemini to write the answer. Data is the public Olist dataset; customer
IDs are anonymised hashes. Gemini is told to prefer aggregates.
"""
from __future__ import annotations

import copy
import datetime as dt
import decimal
import hashlib
import json
import re
import time
from functools import lru_cache

from sqlalchemy import text

from backend.app.db import _engine
from backend.app import ask_scope as scope
from ml import llm

MAX_ROWS = 200
ROWS_TO_MODEL = 60
MAX_TOOL_CALLS = 5
TIMEOUT_MS = 8000                 # per SQL query
LLM_TIMEOUT_MS = 20_000           # per Gemini request (interactive: fail fast, try the next model)
THINKING = "MINIMAL"              # Gemini 3 'thinking' before each reply; minimal = much faster for SQL + summary
CACHE_SECONDS = 600               # identical question (+ same history) within 10 min -> instant cached answer
CACHE_MAX = 200
TOTAL_SECONDS = 150               # whole question, stays below the web proxy's 180 s limit

# Curated tables Gemini may use, with what they mean. Columns are read from the database at startup.
TABLES = {
    "analytics.orders_completed": "BEST FOR EXACT ANSWERS: one row per completed order in the analysis period with order_value, items_count, freight_value, gross_profit*, delivery_days, delay_days, is_late, review_score, customer_key, state_code, region_name, year, month, year_month, day_name, is_weekend, holiday_name, purchase_ts.",
    "analytics.kpi_overview": "One row of headline KPIs (revenue, orders, customers, AOV, margin*, review, late %, returns*).",
    "analytics.sales_monthly": "Revenue/orders per month 2017-01..2018-08, MoM/YoY growth, new vs returning customers. is_complete_month=false for 2018-08.",
    "analytics.sales_daily": "Revenue/orders per day.",
    "analytics.sales_by_region": "Per Brazilian state: revenue, share, AOV, freight, delivery days, late %, review score; region_name = macro-region.",
    "analytics.category_performance": "Per product category (English names with underscores, e.g. health_beauty): units, revenue, share, profit*, margin*, review, return rate*.",
    "analytics.product_performance": "Per product: product_name, category, units_sold, revenue, gross_profit*, avg_review_score, return_rate_pct*, revenue_rank.",
    "analytics.customer_summary": "Per customer: city, state, region, first/last order, recency_days, orders, monetary (total spent), AOV, reviews, late orders, favourite_category, payment.",
    "analytics.customer_rfm": "Per customer RFM scores (1-5) and segment (Champions, Loyal Customers, At Risk, Can't Lose Them, New Customers, Promising, Need Attention, Hibernating, Lost).",
    "analytics.segment_summary": "Per RFM segment: customers, revenue share, avg recency/orders/spend, recommended_action.",
    "analytics.cohort_retention": "Monthly cohort retention: cohort (first purchase month), months_since_first, retention_pct.",
    "analytics.delivery_monthly": "Per month: avg delivery days, late %, avg review late vs on time.",
    "analytics.review_monthly": "Per month: reviews, avg score, positive/negative %.",
    "analytics.payment_summary": "Per payment type: orders, value, share, avg instalments.",
    "analytics.holiday_sales": "Brazilian holidays/Black Friday: orders, revenue, revenue_vs_avg_day.",
    "analytics.seasonality_weekday_hour": "Orders and revenue by day_of_week/day_name and hour.",
    "analytics.returns_summary": "Return reasons* with counts and refunds.",
    "ml.churn_scores": "Per customer churn model output (snapshot 2018-09-01): churn_probability, repurchase_probability, risk_band (Low/Medium/High), reason_1..3, recommended_action, historical_revenue.",
    "ml.customer_clv": "Per customer lifetime value: clv_6m, clv_12m, clv_tier (Platinum/Gold/Silver/Bronze), expected_purchases_12m, historical_revenue.",
    "ml.customer_segments": "Per customer behavioural K-Means cluster: cluster_id, cluster_name.",
    "ml.segment_profiles": "Per K-Means cluster: size, revenue share, averages, recommended_action.",
    "ml.sales_forecast_monthly": "Forecast for 2018-09..2018-11 (metric revenue/orders): forecast, lower, upper, yoy_growth_pct, recent_runrate_scenario.",
    "ml.sales_forecast": "Daily actual + forecast (metric revenue/orders, is_forecast).",
    "ml.demand_summary": "Per category: last_13w_units, next_13w_units_forecast, change_pct, trend (Rising/Stable/Falling), black_friday_week_units, backtest_wape.",
    "ml.product_demand_forecast": "Top 100 products by expected units in the next 13 weeks.",
    "ml.review_topics": "Complaint and praise themes: polarity, label, reviews, share_pct, avg_stars, late_delivery_pct, description, root_cause, recommended_action.",
    "ml.category_review_insights": "Per top-15 category: reviews, avg_stars, negative_pct, positive_pct, complaint_mix, summary, recommendation.",
    "ml.review_sentiment": "Per review: review_score, sentiment (negative/neutral/positive), sentiment_score, mismatch.",
    "ml.recommendations": "Top-10 product recommendations per customer: rank, product_name, category, reason, source.",
    "ml.category_affinity": "Which category customers buy next: from_category, to_category, probability, lift.",
    "ml.trending_products": "Current top-50 trending products.",
    "ml.model_runs": "Model registry: model_name, trained_at, params, metrics (jsonb).",
    "core.fact_order": "Orders: order_id, customer_key, order_status, is_completed, purchase_ts, purchase_date, delivery_days, delay_days, is_late, order_value, items_count, freight_value, payment_value, review_score, in_analysis_period.",
    "core.fact_order_item": "Order lines: order_id, product_id, seller_id, price, freight_value, gross_profit*.",
    "core.dim_product": "Products: product_id, product_name, category, weight/size, cost_ratio*.",
    "core.dim_customer": "Customers: customer_key, city, state_code, first/last order, total_orders.",
    "core.dim_seller": "Sellers: seller_id, city, state_code.",
    "core.dim_region": "state_code -> state_name, region_name.",
    "core.dim_date": "Calendar: date_key, year, month, year_month, day_name, is_weekend, holiday_name.",
    "core.fact_review": "Reviews: review_id, order_id, review_score, comment_title, comment_message (Portuguese).",
}
ALLOWED = set(TABLES)
FORBIDDEN = re.compile(
    r"\b(insert|update|delete|merge|drop|alter|create|truncate|grant|revoke|copy|vacuum|analyze|refresh|"
    r"call|do|execute|prepare|listen|notify|lock|set|reset|comment|security|pg_\w+|lo_\w+|dblink\w*|"
    r"current_setting|set_config|information_schema|pg_catalog)\b", re.I)


class UnsafeSQL(ValueError):
    pass


def check_sql(sql: str) -> str:
    """Return a cleaned single SELECT statement or raise UnsafeSQL with a reason Gemini can act on."""
    q = sql.strip().rstrip(";").strip()
    no_strings = re.sub(r"'(?:[^']|'')*'", "''", q)          # ignore keywords inside string literals
    if not re.match(r"(?is)^(select|with)\b", q):
        raise UnsafeSQL("Only SELECT (or WITH ... SELECT) queries are allowed.")
    if ";" in no_strings:
        raise UnsafeSQL("Only one statement is allowed.")
    if "--" in no_strings or "/*" in no_strings:
        raise UnsafeSQL("SQL comments are not allowed.")
    m = FORBIDDEN.search(no_strings)
    if m:
        raise UnsafeSQL(f"Keyword '{m.group(0)}' is not allowed (read-only analytics queries only).")
    # aliases defined in the query (e.g. "join ml.churn_scores ml") are not schemas: "ml.risk_band" is a column
    aliases = {a.lower() for a in re.findall(r"\b(?:from|join)\s+[\w.]+\s+(?:as\s+)?([a-z_]\w*)", no_strings, re.I)}
    aliases |= {a.lower() for a in re.findall(r"\bas\s+([a-z_]\w*)", no_strings, re.I)}
    aliases -= {"on", "where", "join", "left", "right", "inner", "full", "cross", "group", "order", "limit", "using"}
    tables_in_from = {f"{s}.{t}".lower() for s, t in
                      re.findall(r"\b(?:from|join)\s+([a-z_]+)\s*\.\s*([a-z_][a-z0-9_]*)", no_strings, re.I)}
    refs = {f"{s}.{t}".lower() for s, t in re.findall(r"\b([a-z_]+)\s*\.\s*([a-z_][a-z0-9_]*)\b", no_strings, re.I)
            if s.lower() in ("analytics", "ml", "core", "raw", "public") and s.lower() not in aliases}
    refs |= tables_in_from
    bad = sorted(r for r in refs if r not in ALLOWED)
    if bad:
        raise UnsafeSQL(f"Unknown or not allowed table(s): {', '.join(bad)}. Use only the listed tables.")
    if not refs:
        raise UnsafeSQL("Query must read from at least one listed table (use schema-qualified names).")
    return q


def _clean(v):
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return v


def run_sql(sql: str) -> dict:
    q = check_sql(sql)
    with _engine.connect() as c:
        with c.begin():
            c.execute(text("SET TRANSACTION READ ONLY"))
            c.execute(text(f"SET LOCAL statement_timeout = {TIMEOUT_MS}"))
            res = c.execute(text(f"SELECT * FROM ({q}) AS _q LIMIT {MAX_ROWS + 1}"))
            cols = list(res.keys())
            data = [[_clean(v) for v in r] for r in res]
    return {"columns": cols, "rows": data[:MAX_ROWS], "truncated": len(data) > MAX_ROWS}


@lru_cache(maxsize=1)
def key_figures() -> str:
    """Verified headline numbers given to Gemini up front, so common questions need no (or fewer) SQL round trips."""
    with _engine.connect() as c:
        k = c.execute(text("select * from analytics.kpi_overview")).mappings().one()
        last = c.execute(text("""select year_month, revenue, orders from analytics.sales_monthly
                                 where is_complete_month order by year_month desc limit 1""")).mappings().one()
        fc = c.execute(text("""select month, round(forecast) f, round(lower) lo, round(upper) hi from ml.sales_forecast_monthly
                               where metric = 'revenue' order by month""")).mappings().all()
    lines = [f"- Whole period Jan 2017-Aug 2018: revenue R${k['revenue']:,.2f}, orders {k['orders']:,}, customers {k['customers']:,}, "
             f"average order value R${k['avg_order_value']:,.2f}, items sold {k['items_sold']:,}, repeat customers {k['repeat_customer_pct']}%, "
             f"average review {k['avg_review_score']}, late deliveries {k['late_delivery_pct']}%, average delivery {k['avg_delivery_days']} days, "
             f"gross margin* {k['gross_margin_pct']}%, return rate* {k['return_rate_pct']}%.",
             f"- Last complete month {last['year_month']}: revenue R${last['revenue']:,.2f}, orders {last['orders']:,}.",
             "- Revenue forecast: " + "; ".join(f"{r['month']} R${r['f']:,.0f} (90% range R${r['lo']:,.0f}-{r['hi']:,.0f})" for r in fc) + "."]
    return "\n".join(lines)


@lru_cache(maxsize=1)
def schema_text() -> str:
    lines = []
    with _engine.connect() as c:
        for t, meaning in TABLES.items():
            s, n = t.split(".")
            cols = c.execute(text("""select a.attname from pg_attribute a join pg_class k on k.oid = a.attrelid
                                     join pg_namespace ns on ns.oid = k.relnamespace
                                     where ns.nspname = :s and k.relname = :n and a.attnum > 0 and not a.attisdropped
                                     order by a.attnum"""), {"s": s, "n": n}).scalars().all()
            if cols:
                lines.append(f"- {t}: {meaning}\n  columns: {', '.join(cols)}")
    return "\n".join(lines)


SYSTEM = """You are the data analyst inside a Customer & Business Intelligence platform for a Brazilian
e-commerce marketplace (Olist public dataset). Answer the manager's question using the PostgreSQL database.

Facts about the data:
- Period: Jan 2017 - Aug 2018 (analysis period). Money is Brazilian Real (R$). Aug 2018 is incomplete
  (the extract ends 2018-08-21) - mention this when monthly trends include it.
- Revenue = item price + freight of completed orders (is_completed). Use analytics views when possible.
- Columns marked * (profit, margin, cost, returns, web sessions) are SYNTHETIC - say so if you use them.
- Snapshot date for churn/CLV/recommendations is 2018-09-01. Forecasts cover Sep-Nov 2018.
- Category names are English with underscores (e.g. bed_bath_table); show them with spaces.

Rules:
- Never invent or guess numbers. If the 'Key figures' below answer the question, use them directly (no query
  needed). Otherwise call run_sql (several times if needed, but prefer ONE well-designed query).
- Use the WHOLE analysis period unless the question asks for a specific time. Never answer an overall
  question from only the latest month.
- Never AVG() percentages or averages across groups - that weights small groups too much. Recompute from
  order-level data (analytics.orders_completed), e.g. 100.0 * avg(is_late::int) or
  avg(review_score) filter (where is_late), or weight by counts: sum(late_pct * orders) / sum(orders).
- Use only the tables below, schema-qualified. PostgreSQL syntax. Prefer aggregates; at most 200 rows return.
- If a query fails, read the error and fix the query.
- If the question cannot be answered from this data, say so briefly and suggest what can be answered.
- Answer in English: first a direct 1-2 sentence answer with the key numbers, then up to 5 short bullets
  with supporting detail or a recommended action. Use R$ and thousands separators. Do not paste SQL.

{scope}
Key figures (verified, from the database):
{figures}

Tables:
{schema}"""


def _tool():
    from google.genai import types
    return types.Tool(function_declarations=[types.FunctionDeclaration(
        name="run_sql",
        description="Run one read-only PostgreSQL SELECT query on the listed tables. Returns columns and rows (max 200).",
        parameters=types.Schema(type="OBJECT", properties={
            "query": types.Schema(type="STRING", description="A single SELECT (or WITH ... SELECT) statement."),
            "purpose": types.Schema(type="STRING", description="One short sentence: what this query finds out."),
        }, required=["query"]),
    )])


_answer_cache: dict[str, tuple[float, dict]] = {}


def _cache_key(question: str, history: list[dict]) -> str:
    norm = " ".join(question.lower().split()).rstrip("?!. ")
    return hashlib.sha256(json.dumps([norm, history], sort_keys=True).encode()).hexdigest()


def ask(question: str, history: list[dict] | None = None) -> dict:
    """history: [{"role": "user"|"assistant", "text": "..."}] (last few turns, plain text).
    Scope-protected (backend/app/ask_scope.py): off-topic / unsafe questions get a fixed refusal.
    Successful answers are cached for CACHE_SECONDS (the data only changes when the pipeline / ML jobs run)."""
    reason = scope.precheck(question)
    if reason:                                   # refused before Gemini: instant, no quota used
        return {"answer": scope.REFUSAL, "queries": [], "model": None, "refused": True, "reason": reason}
    history = scope.clean_history(history or [])
    key = _cache_key(question, history)
    hit = _answer_cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return {**copy.deepcopy(hit[1]), "cached": True}
    out = _ask_gemini(question, history)
    if not out.get("refused") and not out.get("incomplete") and out.get("model"):
        if len(_answer_cache) >= CACHE_MAX:
            _answer_cache.pop(next(iter(_answer_cache)))
        _answer_cache[key] = (time.time(), copy.deepcopy(out))
    return out


def _ask_gemini(question: str, history: list[dict]) -> dict:
    if not llm.available():
        raise RuntimeError("Ask AI needs GEMINI_API_KEY in .env.")
    from google.genai import types
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM.format(schema=schema_text(), scope=scope.SCOPE_RULES, figures=key_figures()),
        tools=[_tool()], temperature=0.1,
        thinking_config=types.ThinkingConfig(thinking_level=THINKING),
        http_options=types.HttpOptions(timeout=LLM_TIMEOUT_MS))
    deadline = time.time() + TOTAL_SECONDS
    contents = [types.Content(role="user" if h["role"] == "user" else "model", parts=[types.Part(text=h["text"][:2000])])
                for h in (history or [])[-6:]]
    contents.append(types.Content(role="user", parts=[types.Part(text=question)]))
    queries, model_used = [], None

    for _ in range(MAX_TOOL_CALLS + 1):
        resp, model_used = llm.generate_raw(contents, config, deadline=deadline)
        cand = resp.candidates[0] if resp.candidates else None
        parts = (cand.content.parts if cand and cand.content else None) or []
        calls = [p.function_call for p in parts if getattr(p, "function_call", None)]
        if not calls:
            raw = "".join(p.text for p in parts if getattr(p, "text", None)).strip()
            answer, refused = scope.postcheck(raw, queries)
            return {"answer": answer, "queries": [] if refused else queries, "model": model_used,
                    "refused": refused, "reason": "model_out_of_scope" if refused else None}
        contents.append(cand.content)
        responses = []
        for call in calls:
            args = dict(call.args or {})
            sql = str(args.get("query", ""))
            entry = {"sql": sql, "purpose": args.get("purpose")}
            try:
                if len(queries) >= MAX_TOOL_CALLS:
                    raise UnsafeSQL("Query limit reached - answer with the data you already have.")
                result = run_sql(sql)
                entry.update(result)
                payload = {"columns": result["columns"], "rows": result["rows"][:ROWS_TO_MODEL],
                           "row_count": len(result["rows"]), "truncated": result["truncated"]}
            except Exception as e:  # noqa: BLE001 - errors go back to the model so it can fix the query
                msg = str(e).split("\n")[0][:300]
                entry["error"] = msg
                payload = {"error": msg}
            queries.append(entry)
            responses.append(types.Part.from_function_response(name="run_sql", response=json.loads(json.dumps(payload, default=str))))
        contents.append(types.Content(role="user", parts=responses))
    return {"answer": "I needed too many queries for this question — please ask something more specific.",
            "queries": queries, "model": model_used, "incomplete": True}
