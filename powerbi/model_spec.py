"""Single source of truth for the Power BI semantic model.

Every table here becomes (1) a CSV in powerbi/data/ (exported from PostgreSQL with the SQL below) and
(2) a TMDL table in CBI.SemanticModel/ that loads that CSV.  Column names in the SQL are the names users
see in Power BI, so the export and the model can never drift apart (build_powerbi.py checks this).

Conventions (same as the web app / analytics schema):
  * Sales tables contain COMPLETED orders in the analysis period (2017-01-01 .. 2018-08-31) only, so
    Power BI totals equal the web app's KPI cards.  August 2018 is incomplete (data ends 2018-08-21).
  * Percentages are stored as fractions (0.25 = 25 %) and formatted as % in Power BI.
  * Columns marked "(synthetic)" come from generated data (cost/profit, returns, web sessions).
"""
from __future__ import annotations

from dataclasses import dataclass, field

# kind -> (M type, TMDL dataType, default formatString, default summarizeBy)
KINDS = {
    "key":   ("type text",    "string",   None,             "none"),
    "text":  ("type text",    "string",   None,             "none"),
    "int":   ("Int64.Type",   "int64",    "#,0",            "none"),
    "count": ("Int64.Type",   "int64",    "#,0",            "sum"),
    "num":   ("type number",  "double",   "#,0.00",         "none"),
    "money": ("type number",  "double",   "\\R$ #,0.00",    "sum"),
    "pct":   ("type number",  "double",   "0.0%",           "none"),
    "date":  ("type date",    "dateTime", "yyyy-mm-dd",     "none"),
    "bool":  ("type logical", "boolean",  None,             "none"),
}

MONEY = "\\R$ #,0"          # whole Reais, e.g. R$ 15,683,707
MONEY2 = "\\R$ #,0.00"
PCT = "0.0%"
INT = "#,0"
DEC2 = "0.00"


@dataclass
class Col:
    name: str
    kind: str
    hidden: bool = False
    sort_by: str | None = None
    summarize: str | None = None       # override default summarizeBy
    fmt: str | None = None
    description: str | None = None
    is_key: bool = False               # date table key


@dataclass
class Measure:
    name: str
    expr: str
    fmt: str
    folder: str
    description: str


@dataclass
class Table:
    name: str
    csv: str
    sql: str
    columns: list[Col]
    description: str
    measures: list[Measure] = field(default_factory=list)
    is_date_table: bool = False
    hidden: bool = False


C = Col
M = Measure
PERIOD = "o.is_completed AND o.in_analysis_period"

TABLES: list[Table] = [
    # ------------------------------------------------------------------ dimensions
    Table("Date", "date.csv", """
        SELECT d.date_key AS "Date", d.year AS "Year", 'Q' || d.quarter AS "Quarter",
               d.month AS "MonthNo", to_char(d.date_key, 'Mon') AS "Month",
               d.year_month AS "Year Month", date_trunc('month', d.date_key)::date AS "Month Start",
               d.week_of_year AS "Week of Year", d.day_of_week AS "WeekdayNo",
               left(d.day_name, 3) AS "Weekday", d.is_weekend AS "Is Weekend",
               d.holiday_name AS "Holiday", d.is_holiday AS "Is Holiday",
               (date_trunc('month', d.date_key) + interval '1 month - 1 day')::date
                   <= (SELECT data_complete_until FROM analytics.settings) AS "Is Complete Month",
               d.date_key BETWEEN '2017-01-01' AND '2018-08-31' AS "In Analysis Period"
        FROM core.dim_date d ORDER BY 1""",
          [C("Date", "date", is_key=True, fmt="yyyy-mm-dd"), C("Year", "int", fmt="0"), C("Quarter", "text"),
           C("MonthNo", "int", hidden=True), C("Month", "text", sort_by="MonthNo"), C("Year Month", "text"),
           C("Month Start", "date", fmt="mmm yyyy"), C("Week of Year", "int"), C("WeekdayNo", "int", hidden=True),
           C("Weekday", "text", sort_by="WeekdayNo"), C("Is Weekend", "bool"), C("Holiday", "text"),
           C("Is Holiday", "bool"),
           C("Is Complete Month", "bool", description="FALSE for Aug 2018 and later (data ends 2018-08-21)."),
           C("In Analysis Period", "bool")],
          "Calendar 2016-08-01 .. 2018-12-31 (marked as date table). Brazilian holidays included.",
          is_date_table=True),

    Table("Regions", "regions.csv", """
        SELECT state_code AS "State Code", state_name AS "State", region_name AS "Region"
        FROM core.dim_region ORDER BY 1""",
          [C("State Code", "key"), C("State", "text"), C("Region", "text")],
          "27 Brazilian states and their 5 macro-regions."),

    Table("Customers", "customers.csv", """
        SELECT c.customer_key AS "Customer Key", c.city AS "City", c.state_code AS "State Code",
               c.first_order_ts::date AS "First Order Date", c.total_orders AS "Total Orders",
               r.segment AS "RFM Segment", r.r_score AS "R Score", r.f_score AS "F Score", r.m_score AS "M Score",
               r.recency_days AS "Recency Days", r.monetary AS "Lifetime Spend",
               s.cluster_name AS "Cluster",
               v.clv_6m AS "CLV 6m", v.clv_12m AS "CLV 12m", v.expected_purchases_12m AS "Expected Purchases 12m",
               v.prob_alive AS "Prob Alive", v.clv_tier AS "CLV Tier",
               CASE v.clv_tier WHEN 'Platinum' THEN 1 WHEN 'Gold' THEN 2 WHEN 'Silver' THEN 3
                               WHEN 'Bronze' THEN 4 END AS "TierRank",
               ch.churn_probability AS "Churn Probability", ch.repurchase_probability AS "Repurchase Probability",
               ch.risk_band AS "Risk Band",
               CASE ch.risk_band WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 WHEN 'Low' THEN 3 END AS "RiskRank",
               ch.reason_1 AS "Churn Reason 1", ch.reason_2 AS "Churn Reason 2", ch.reason_3 AS "Churn Reason 3",
               ch.value_at_risk AS "Value at Risk", ch.recommended_action AS "Recommended Action"
        FROM core.dim_customer c
        LEFT JOIN analytics.customer_rfm r USING (customer_key)
        LEFT JOIN ml.customer_segments s USING (customer_key)
        LEFT JOIN ml.customer_clv v USING (customer_key)
        LEFT JOIN ml.churn_scores ch USING (customer_key)
        ORDER BY 1""",
          [C("Customer Key", "key"), C("City", "text"), C("State Code", "key", hidden=True),
           C("First Order Date", "date"), C("Total Orders", "int"),
           C("RFM Segment", "text"), C("R Score", "int"), C("F Score", "int"), C("M Score", "int"),
           C("Recency Days", "int"), C("Lifetime Spend", "money", summarize="none"),
           C("Cluster", "text", description="K-Means segment (ml.customer_segments)."),
           C("CLV 6m", "money"), C("CLV 12m", "money", description="Predicted spend in the next 12 months (BG/NBD + Gamma-Gamma)."),
           C("Expected Purchases 12m", "num", summarize="sum"), C("Prob Alive", "pct"),
           C("CLV Tier", "text", sort_by="TierRank"), C("TierRank", "int", hidden=True),
           C("Churn Probability", "pct", description="1 - probability of buying again within 180 days."),
           C("Repurchase Probability", "pct"),
           C("Risk Band", "text", sort_by="RiskRank"), C("RiskRank", "int", hidden=True),
           C("Churn Reason 1", "text"), C("Churn Reason 2", "text"), C("Churn Reason 3", "text"),
           C("Value at Risk", "money"), C("Recommended Action", "text")],
          "One row per real customer (customer_unique_id) with RFM, K-Means cluster, CLV and churn scores.",
          measures=[
              M("Customer Count", "COUNTROWS(Customers)", INT, "Customers", "Customers in the current filter."),
              M("Total CLV 12m", "SUM(Customers[CLV 12m])", MONEY, "Customers", "Predicted revenue from these customers in the next 12 months."),
              M("Avg CLV 12m", "AVERAGE(Customers[CLV 12m])", MONEY2, "Customers", "Average predicted 12-month CLV per customer."),
              M("Avg Prob Alive", "AVERAGE(Customers[Prob Alive])", PCT, "Customers", "Average probability the customer is still active."),
              M("Avg Repurchase Probability", "AVERAGE(Customers[Repurchase Probability])", "0.00%", "Churn", "Average predicted probability of buying again in 180 days."),
              M("High Risk Customers", "CALCULATE(COUNTROWS(Customers), Customers[Risk Band] = \"High\")", INT, "Churn", "Customers in the High churn-risk band."),
              M("Total Value at Risk", "SUM(Customers[Value at Risk])", MONEY, "Churn", "Historical revenue of customers weighted by churn probability."),
          ]),

    Table("Segment Profiles", "segment_profiles.csv", """
        SELECT cluster_name AS "Cluster", customers AS "Customers", customers_pct / 100 AS "Share of Customers",
               revenue_pct / 100 AS "Share of Revenue", avg_recency_days AS "Avg Recency Days",
               avg_orders AS "Avg Orders", avg_monetary AS "Avg Spend", avg_review_score AS "Avg Review",
               late_ratio AS "Late Delivery Share", avg_installments AS "Avg Installments",
               recommended_action AS "Recommended Action"
        FROM ml.segment_profiles ORDER BY total_revenue DESC""",
          [C("Cluster", "key"), C("Customers", "int"), C("Share of Customers", "pct"), C("Share of Revenue", "pct"),
           C("Avg Recency Days", "num", fmt="0"), C("Avg Orders", "num"), C("Avg Spend", "money", summarize="none"),
           C("Avg Review", "num"), C("Late Delivery Share", "pct"), C("Avg Installments", "num", fmt="0.0"),
           C("Recommended Action", "text")],
          "Profile of each K-Means customer segment (7 clusters)."),

    Table("Products", "products.csv", """
        SELECT product_id AS "Product ID", product_name AS "Product Name", category AS "Category",
               category_pt AS "Category (PT)", weight_g AS "Weight g", photos_qty AS "Photos",
               cost_ratio AS "Cost Ratio"
        FROM core.dim_product ORDER BY 1""",
          [C("Product ID", "key"), C("Product Name", "text"), C("Category", "text"), C("Category (PT)", "text"),
           C("Weight g", "num", fmt="#,0"), C("Photos", "int"),
           C("Cost Ratio", "pct", description="(synthetic) unit cost / price.")],
          "Product catalogue. Product names are generated (Olist only has IDs)."),

    Table("Sellers", "sellers.csv", """
        SELECT seller_id AS "Seller ID", city AS "Seller City", state_code AS "Seller State"
        FROM core.dim_seller ORDER BY 1""",
          [C("Seller ID", "key"), C("Seller City", "text"), C("Seller State", "text")],
          "Marketplace sellers (not linked to Regions on purpose: one region path per fact keeps filters unambiguous)."),

    # ------------------------------------------------------------------ facts
    Table("Orders", "orders.csv", f"""
        SELECT o.order_id AS "Order ID", o.customer_key AS "Customer Key", o.purchase_date AS "Purchase Date",
               extract(hour FROM o.purchase_ts)::int AS "Purchase Hour", o.order_status AS "Order Status",
               p.payment_type AS "Payment Type", o.delivery_days AS "Delivery Days", o.delay_days AS "Delay Days",
               o.is_late::int AS "Late Flag", o.items_count AS "Items", o.items_value AS "Product Value",
               o.freight_value AS "Freight", o.order_value AS "Order Value", o.gross_profit AS "Gross Profit",
               o.review_score AS "Review Score"
        FROM core.fact_order o
        LEFT JOIN core.fact_payment p ON p.order_id = o.order_id AND p.payment_sequential = 1
        WHERE {PERIOD} ORDER BY o.purchase_ts""",
          [C("Order ID", "key"), C("Customer Key", "key", hidden=True), C("Purchase Date", "date"),
           C("Purchase Hour", "int"), C("Order Status", "text"), C("Payment Type", "text"),
           C("Delivery Days", "num", fmt="0.0"), C("Delay Days", "num", fmt="0.0"),
           C("Late Flag", "int", hidden=True, description="1 = delivered after the estimated date, blank = not delivered."),
           C("Items", "count"), C("Product Value", "money"), C("Freight", "money"),
           C("Order Value", "money", description="Item price + freight (= revenue)."),
           C("Gross Profit", "money", description="(synthetic cost) product value - unit costs."),
           C("Review Score", "int")],
          "Completed orders in the analysis period (2017-01-01 .. 2018-08-31). Same rows as analytics.orders_completed.",
          measures=[
              M("Revenue", "SUM(Orders[Order Value])", MONEY, "Sales", "Item price + freight of completed orders."),
              M("Product Revenue", "SUM(Orders[Product Value])", MONEY, "Sales", "Item price only (no freight)."),
              M("Total Gross Profit", "SUM(Orders[Gross Profit])", MONEY, "Sales", "(synthetic cost) Product revenue minus product cost."),
              M("Gross Margin %", "DIVIDE([Total Gross Profit], [Product Revenue])", PCT, "Sales", "(synthetic cost) Gross profit / product revenue."),
              M("Order Count", "COUNTROWS(Orders)", INT, "Sales", "Number of completed orders."),
              M("Buying Customers", "DISTINCTCOUNT(Orders[Customer Key])", INT, "Sales", "Distinct customers who ordered."),
              M("Avg Order Value", "DIVIDE([Revenue], [Order Count])", MONEY2, "Sales", "Revenue / orders."),
              M("Items Sold", "SUM(Orders[Items])", INT, "Sales", "Units sold."),
              M("Repeat Customer %",
                "VAR cust = VALUES(Orders[Customer Key])\n"
                "VAR repeaters = COUNTROWS(FILTER(cust, CALCULATE(COUNTROWS(Orders)) > 1))\n"
                "RETURN DIVIDE(repeaters, COUNTROWS(cust))",
                "0.00%", "Customers", "Share of customers with more than one order in the current filter."),
              M("Avg Review Score", "AVERAGE(Orders[Review Score])", DEC2, "Service", "Average star rating (1-5) of orders."),
              M("Late Delivery %", "AVERAGE(Orders[Late Flag])", PCT, "Service", "Delivered orders that arrived after the estimated date."),
              M("Avg Delivery Days", "AVERAGE(Orders[Delivery Days])", "0.0", "Service", "Days from purchase to delivery."),
              M("Revenue LY", "CALCULATE([Revenue], SAMEPERIODLASTYEAR('Date'[Date]))", MONEY, "Time intelligence", "Revenue in the same period one year earlier."),
              M("Revenue YoY %", "DIVIDE([Revenue] - [Revenue LY], [Revenue LY])", PCT, "Time intelligence", "Growth vs the same period last year."),
              M("Revenue PM", "CALCULATE([Revenue], DATEADD('Date'[Date], -1, MONTH))", MONEY, "Time intelligence", "Revenue in the previous month."),
              M("Revenue MoM %", "DIVIDE([Revenue] - [Revenue PM], [Revenue PM])", PCT, "Time intelligence", "Growth vs the previous month."),
              M("Revenue YTD", "TOTALYTD([Revenue], 'Date'[Date])", MONEY, "Time intelligence", "Year-to-date revenue."),
          ]),

    Table("Order Items", "order_items.csv", f"""
        SELECT i.order_id AS "Order ID", i.order_item_id AS "Item No", i.product_id AS "Product ID",
               i.seller_id AS "Seller ID", i.price AS "Price", i.freight_value AS "Item Freight",
               i.unit_cost AS "Unit Cost", i.gross_profit AS "Item Gross Profit"
        FROM core.fact_order_item i JOIN core.fact_order o USING (order_id)
        WHERE {PERIOD} ORDER BY 1, 2""",
          [C("Order ID", "key", hidden=True), C("Item No", "int"), C("Product ID", "key", hidden=True),
           C("Seller ID", "key", hidden=True), C("Price", "money"), C("Item Freight", "money"),
           C("Unit Cost", "money", description="(synthetic)"), C("Item Gross Profit", "money", description="(synthetic cost)")],
          "One row per item of a completed order. Use these measures for product / category / seller analysis.",
          measures=[
              M("Units Sold", "COUNTROWS('Order Items')", INT, "Products", "Items sold (one row per unit)."),
              M("Item Revenue", "SUM('Order Items'[Price])", MONEY, "Products", "Product revenue (price only) - use with Products / Sellers."),
              M("Item Profit", "SUM('Order Items'[Item Gross Profit])", MONEY, "Products", "(synthetic cost) Gross profit of the items."),
              M("Item Margin %", "DIVIDE([Item Profit], [Item Revenue])", PCT, "Products", "(synthetic cost) Item gross profit / item revenue."),
              M("Avg Price", "AVERAGE('Order Items'[Price])", MONEY2, "Products", "Average item price."),
          ]),

    Table("Payments", "payments.csv", f"""
        SELECT p.order_id AS "Order ID", p.payment_sequential AS "Payment No", p.payment_type AS "Payment Method",
               p.installments AS "Installments", p.payment_value AS "Payment Value"
        FROM core.fact_payment p JOIN core.fact_order o USING (order_id)
        WHERE {PERIOD} ORDER BY 1, 2""",
          [C("Order ID", "key", hidden=True), C("Payment No", "int"), C("Payment Method", "text"),
           C("Installments", "int"), C("Payment Value", "money")],
          "Payments of completed orders (an order can have several payments).",
          measures=[
              M("Amount Paid", "SUM(Payments[Payment Value])", MONEY, "Sales", "Amount paid."),
              M("Avg Payment Installments", "AVERAGE(Payments[Installments])", "0.0", "Sales", "Average number of instalments."),
          ]),

    Table("Returns", "returns.csv", f"""
        SELECT r.return_id AS "Return ID", r.order_id AS "Order ID", r.product_id AS "Product ID",
               r.return_ts::date AS "Return Date", r.reason AS "Return Reason", r.status AS "Return Status",
               r.refund_amount AS "Refund"
        FROM core.fact_return r JOIN core.fact_order o USING (order_id)
        WHERE {PERIOD} ORDER BY 1""",
          [C("Return ID", "key"), C("Order ID", "key", hidden=True), C("Product ID", "key", hidden=True),
           C("Return Date", "date"), C("Return Reason", "text"), C("Return Status", "text"), C("Refund", "money")],
          "(synthetic) Returns, generated with realistic links to late delivery and low ratings.",
          measures=[
              M("Returned Items", "COUNTROWS(Returns)", INT, "Returns", "(synthetic) Returned items."),
              M("Return Rate %", "DIVIDE([Returned Items], [Units Sold])", "0.00%", "Returns", "(synthetic) Returned items / items sold."),
              M("Refunds", "SUM(Returns[Refund])", MONEY, "Returns", "(synthetic) Refunded amount."),
          ]),

    Table("Reviews", "reviews.csv", f"""
        SELECT v.review_id AS "Review ID", v.order_id AS "Order ID", v.review_score AS "Stars",
               v.has_text AS "Has Text", s.sentiment AS "Sentiment", s.sentiment_score AS "Sentiment Score",
               s.source AS "Sentiment Source", s.agrees_with_stars AS "Text Agrees With Stars",
               t.topic_id AS "Topic ID", v.created_ts::date AS "Review Date",
               v.comment_title AS "Title", left(v.comment_message, 500) AS "Comment"
        FROM core.fact_review v
        JOIN core.fact_order o USING (order_id)
        LEFT JOIN ml.review_sentiment s USING (review_id, order_id)
        LEFT JOIN ml.review_topic_assignments t USING (review_id, order_id)
        WHERE {PERIOD} ORDER BY v.created_ts""",
          [C("Review ID", "key"), C("Order ID", "key", hidden=True), C("Stars", "int"), C("Has Text", "bool"),
           C("Sentiment", "text"), C("Sentiment Score", "num", description="-1 (negative) .. +1 (positive)."),
           C("Sentiment Source", "text", description="'text_model' = XLM-RoBERTa + classifier tuned on our reviews, 'stars' = no text, derived from the rating."),
           C("Text Agrees With Stars", "bool"), C("Topic ID", "key", hidden=True),
           C("Review Date", "date"), C("Title", "text"), C("Comment", "text", description="Original Portuguese text (first 500 characters).")],
          "Reviews of completed orders with AI sentiment and complaint/praise topic.",
          measures=[
              M("Review Count", "COUNTROWS(Reviews)", INT, "Reviews", "Number of reviews."),
              M("Text Reviews", "CALCULATE(COUNTROWS(Reviews), Reviews[Has Text] = TRUE())", INT, "Reviews", "Reviews with a written comment."),
              M("Positive %", "DIVIDE(CALCULATE(COUNTROWS(Reviews), Reviews[Sentiment] = \"positive\"), [Review Count])", PCT, "Reviews", "Share of reviews with positive sentiment."),
              M("Negative %", "DIVIDE(CALCULATE(COUNTROWS(Reviews), Reviews[Sentiment] = \"negative\"), [Review Count])", PCT, "Reviews", "Share of reviews with negative sentiment."),
              M("Avg Review Stars", "AVERAGE(Reviews[Stars])", DEC2, "Reviews", "Average star rating of the reviews."),
              M("Sentiment/Stars Agreement %",
                "DIVIDE(CALCULATE(COUNTROWS(Reviews), Reviews[Text Agrees With Stars] = TRUE(), Reviews[Sentiment Source] = \"model\"),"
                " CALCULATE(COUNTROWS(Reviews), Reviews[Sentiment Source] = \"model\"))",
                PCT, "Reviews", "How often the text sentiment model agrees with the star rating (text reviews only)."),
          ]),

    Table("Review Topics", "review_topics.csv", """
        SELECT topic_id AS "Topic ID", polarity AS "Polarity", label AS "Topic", description AS "Topic Description",
               root_cause AS "Root Cause", recommended_action AS "Topic Action", share_pct / 100 AS "Share of Polarity",
               avg_stars AS "Topic Avg Stars", late_delivery_pct / 100 AS "Topic Late Share", keywords AS "Keywords",
               examples_en AS "Examples (EN)"
        FROM ml.review_topics ORDER BY 1""",
          [C("Topic ID", "key"), C("Polarity", "text"), C("Topic", "text"), C("Topic Description", "text"),
           C("Root Cause", "text"), C("Topic Action", "text"), C("Share of Polarity", "pct"),
           C("Topic Avg Stars", "num"), C("Topic Late Share", "pct"), C("Keywords", "text"), C("Examples (EN)", "text")],
          "15 complaint/praise themes found by clustering review text (labels written by Gemini)."),

    Table("Category Insights", "category_insights.csv", """
        SELECT category AS "Category", reviews AS "Reviews", avg_stars AS "Avg Stars",
               negative_pct / 100 AS "Negative Share", positive_pct / 100 AS "Positive Share",
               summary AS "Summary", top_issues AS "Top Issues", what_customers_like AS "What Customers Like",
               recommendation AS "Recommendation"
        FROM ml.category_review_insights ORDER BY reviews DESC""",
          [C("Category", "key"), C("Reviews", "int"), C("Avg Stars", "num"), C("Negative Share", "pct"),
           C("Positive Share", "pct"), C("Summary", "text"), C("Top Issues", "text"),
           C("What Customers Like", "text"), C("Recommendation", "text")],
          "AI (Gemini) review summaries for the 15 largest categories. Not related to other tables."),

    Table("Web Sessions", "web_sessions.csv", """
        SELECT session_date AS "Date", device AS "Device", channel AS "Channel", count(*) AS "Sessions",
               sum(pages_viewed) AS "Pages Viewed", count(*) FILTER (WHERE added_to_cart) AS "Added to Cart",
               count(converted_order_id) AS "Converted"
        FROM core.fact_web_session
        WHERE session_date BETWEEN '2017-01-01' AND '2018-08-31'
        GROUP BY 1, 2, 3 ORDER BY 1, 2, 3""",
          [C("Date", "date", hidden=True), C("Device", "text"), C("Channel", "text"), C("Sessions", "count"),
           C("Pages Viewed", "count"), C("Added to Cart", "count"), C("Converted", "count")],
          "(synthetic) Website sessions per day, device and channel.",
          measures=[
              M("Total Sessions", "SUM('Web Sessions'[Sessions])", INT, "Web (synthetic)", "(synthetic) Website sessions."),
              M("Add-to-Cart %", "DIVIDE(SUM('Web Sessions'[Added to Cart]), [Total Sessions])", PCT, "Web (synthetic)", "(synthetic) Sessions with an add-to-cart."),
              M("Conversion %", "DIVIDE(SUM('Web Sessions'[Converted]), [Total Sessions])", "0.00%", "Web (synthetic)", "(synthetic) Sessions that ended in an order."),
          ]),

    # ------------------------------------------------------------------ predictions
    Table("Sales Forecast", "sales_forecast.csv", """
        SELECT date::date AS "Date", metric AS "Metric", actual AS "Actual", forecast AS "Forecast",
               lower AS "Lower", upper AS "Upper", is_forecast AS "Is Forecast", model AS "Model"
        FROM ml.sales_forecast ORDER BY 2, 1""",
          [C("Date", "date", hidden=True), C("Metric", "text"), C("Actual", "num", summarize="sum"),
           C("Forecast", "num", summarize="sum"), C("Lower", "num", summarize="sum"), C("Upper", "num", summarize="sum"),
           C("Is Forecast", "bool"), C("Model", "text")],
          "Daily revenue & orders: actuals and the forecast to 2018-11-30 with a 90% range.",
          measures=[
              M("Actual Revenue (daily)", "CALCULATE(SUM('Sales Forecast'[Actual]), 'Sales Forecast'[Metric] = \"revenue\")", MONEY, "Forecast", "Actual revenue in the forecast table."),
              M("Forecast Revenue", "CALCULATE(SUM('Sales Forecast'[Forecast]), 'Sales Forecast'[Metric] = \"revenue\", 'Sales Forecast'[Is Forecast] = TRUE())", MONEY, "Forecast", "Forecast revenue (future dates only)."),
              M("Forecast Revenue Lower", "CALCULATE(SUM('Sales Forecast'[Lower]), 'Sales Forecast'[Metric] = \"revenue\", 'Sales Forecast'[Is Forecast] = TRUE())", MONEY, "Forecast", "Lower bound of the 90% range."),
              M("Forecast Revenue Upper", "CALCULATE(SUM('Sales Forecast'[Upper]), 'Sales Forecast'[Metric] = \"revenue\", 'Sales Forecast'[Is Forecast] = TRUE())", MONEY, "Forecast", "Upper bound of the 90% range."),
              M("Forecast Orders", "CALCULATE(SUM('Sales Forecast'[Forecast]), 'Sales Forecast'[Metric] = \"orders\", 'Sales Forecast'[Is Forecast] = TRUE())", INT, "Forecast", "Forecast orders (future dates only)."),
          ]),

    Table("Monthly Forecast", "monthly_forecast.csv", """
        SELECT month AS "Month", metric AS "Metric", forecast AS "Forecast", lower AS "Lower", upper AS "Upper",
               same_month_last_year AS "Same Month Last Year", yoy_growth_pct / 100 AS "YoY Growth",
               recent_runrate_scenario AS "Run-rate Scenario", model AS "Model"
        FROM ml.sales_forecast_monthly ORDER BY 2 DESC, 1""",
          [C("Month", "text"), C("Metric", "text"), C("Forecast", "num", fmt="#,0"), C("Lower", "num", fmt="#,0"),
           C("Upper", "num", fmt="#,0"), C("Same Month Last Year", "num", fmt="#,0"), C("YoY Growth", "pct"),
           C("Run-rate Scenario", "num", fmt="#,0"), C("Model", "text")],
          "Monthly forecast for Sep-Nov 2018 (revenue in R$, orders in count)."),

    Table("Demand Forecast", "demand_forecast.csv", """
        SELECT week_start::date AS "Week Start", category AS "Category", units_actual AS "Units Actual",
               units_forecast AS "Units Forecast", lower AS "Lower", upper AS "Upper",
               is_forecast AS "Is Forecast", is_black_friday_week AS "Black Friday Week"
        FROM ml.demand_forecast ORDER BY 2, 1""",
          [C("Week Start", "date", hidden=True), C("Category", "text"), C("Units Actual", "num", summarize="sum", fmt="#,0"),
           C("Units Forecast", "num", summarize="sum", fmt="#,0"), C("Lower", "num", summarize="sum", fmt="#,0"),
           C("Upper", "num", summarize="sum", fmt="#,0"), C("Is Forecast", "bool"), C("Black Friday Week", "bool")],
          "Weekly units per category (top 20 + other): history and 13-week forecast.",
          measures=[
              M("Actual Units", "SUM('Demand Forecast'[Units Actual])", INT, "Forecast", "Units sold per week (history)."),
              M("Forecast Units", "CALCULATE(SUM('Demand Forecast'[Units Forecast]), 'Demand Forecast'[Is Forecast] = TRUE())", INT, "Forecast", "Forecast units (future weeks)."),
          ]),

    Table("Product Demand", "product_demand.csv", """
        SELECT product_name AS "Product Name", category AS "Category", share_of_category AS "Share of Category",
               last_13w_units AS "Units Last 13w", next_13w_units_forecast AS "Units Next 13w"
        FROM ml.product_demand_forecast ORDER BY next_13w_units_forecast DESC""",
          [C("Product Name", "text"), C("Category", "text"), C("Share of Category", "pct"),
           C("Units Last 13w", "int"), C("Units Next 13w", "num", fmt="#,0")],
          "Top 100 products expected to have high demand in the next 13 weeks."),

    Table("Churn Deciles", "churn_deciles.csv", """
        SELECT decile AS "Decile", customers AS "Customers", returned AS "Returned",
               actual_repurchase_rate AS "Actual Repurchase Rate", predicted_repurchase_rate AS "Predicted Repurchase Rate",
               lift AS "Lift", cumulative_capture AS "Cumulative Capture"
        FROM ml.churn_deciles ORDER BY 1""",
          [C("Decile", "int"), C("Customers", "int"), C("Returned", "int"), C("Actual Repurchase Rate", "pct"),
           C("Predicted Repurchase Rate", "pct"), C("Lift", "num"), C("Cumulative Capture", "pct")],
          "Churn model test (snapshot 2018-03-01): decile 1 = customers the model ranks most likely to return."),

    Table("Churn Drivers", "churn_drivers.csv", """
        SELECT feature AS "Feature", mean_abs_contribution AS "Importance", direction AS "Direction"
        FROM ml.churn_feature_importance ORDER BY 2 DESC""",
          [C("Feature", "text"), C("Importance", "num", fmt="0.000"), C("Direction", "text")],
          "Average absolute SHAP contribution of each feature to the churn model."),

    Table("Trending Products", "trending_products.csv", """
        SELECT rank AS "Rank", product_name AS "Product Name", category AS "Category",
               units_last_90d AS "Units Last 90d", review_score_adj AS "Adjusted Review"
        FROM ml.trending_products ORDER BY 1""",
          [C("Rank", "int"), C("Product Name", "text"), C("Category", "text"),
           C("Units Last 90d", "num", fmt="#,0"), C("Adjusted Review", "num")],
          "Top 50 trending products (recommender fallback for new visitors)."),

    Table("Model Metrics", "model_metrics.csv", """
        SELECT r.model_name AS "Model", m.key AS "Metric", (m.value #>> '{}')::float AS "Value",
               r.trained_at::date AS "Trained On"
        FROM ml.model_runs r, jsonb_each(r.metrics) m
        WHERE r.run_id = (SELECT max(run_id) FROM ml.model_runs x WHERE x.model_name = r.model_name)
          AND jsonb_typeof(m.value) = 'number'
        ORDER BY 1, 2""",
          [C("Model", "text"), C("Metric", "text"), C("Value", "num", fmt="#,0.0000"), C("Trained On", "date")],
          "Latest evaluation metrics of every model (from ml.model_runs)."),
]

# (from = many side, to = one side)
RELATIONSHIPS = [
    ("Orders", "Purchase Date", "Date", "Date"),
    ("Orders", "Customer Key", "Customers", "Customer Key"),
    ("Customers", "State Code", "Regions", "State Code"),
    ("Customers", "Cluster", "Segment Profiles", "Cluster"),
    ("Order Items", "Order ID", "Orders", "Order ID"),
    ("Order Items", "Product ID", "Products", "Product ID"),
    ("Order Items", "Seller ID", "Sellers", "Seller ID"),
    ("Payments", "Order ID", "Orders", "Order ID"),
    ("Returns", "Order ID", "Orders", "Order ID"),
    ("Returns", "Product ID", "Products", "Product ID"),
    ("Reviews", "Order ID", "Orders", "Order ID"),
    ("Reviews", "Topic ID", "Review Topics", "Topic ID"),
    ("Web Sessions", "Date", "Date", "Date"),
    ("Sales Forecast", "Date", "Date", "Date"),
    ("Demand Forecast", "Week Start", "Date", "Date"),
]

TABLE_BY_NAME = {t.name: t for t in TABLES}
