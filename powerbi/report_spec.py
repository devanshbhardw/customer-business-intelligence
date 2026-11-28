"""Report pages and visuals (Power BI PBIR format), described compactly and turned into JSON by build_powerbi.py.

Canvas: 1280 x 720.  Each visual = (type, position, fields, title).  Field helpers:
    m("Orders", "Revenue")          -> a measure
    c("Date", "Year Month")         -> a column (grouping)
    s("Churn Drivers", "Importance")-> Sum of a column (for numeric columns used as values)
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class F:
    table: str
    name: str
    kind: str            # "measure" | "column" | "sum"


def m(t, n): return F(t, n, "measure")
def c(t, n): return F(t, n, "column")
def s(t, n): return F(t, n, "sum")


@dataclass
class V:
    vtype: str                         # card, lineChart, clusteredBarChart, clusteredColumnChart, donutChart,
                                       # tableEx, pivotTable, slicer, textbox
    x: int
    y: int
    w: int
    h: int
    roles: dict = field(default_factory=dict)   # role name -> [F, ...]
    title: str | None = None
    sort: tuple | None = None                   # (F, "Ascending"|"Descending")
    text: list | None = None                    # textbox: [(text, size_pt, bold), ...]


@dataclass
class Page:
    id: str
    name: str
    visuals: list[V]


# ---------------------------------------------------------------- layout helpers
def header(title: str, subtitle: str) -> list[V]:
    return [V("textbox", 20, 8, 820, 64, text=[(title, 20, True), (subtitle, 10, False)])]


def kpi_row(measures: list[F], y: int = 80, h: int = 92, x0: int = 20, width: int = 1240) -> list[V]:
    gap = 12
    w = (width - gap * (len(measures) - 1)) // len(measures)
    return [V("card", x0 + i * (w + gap), y, w, h, {"Values": [f]}) for i, f in enumerate(measures)]


def slicer(x, y, f: F, title: str, w=190, h=64) -> V:
    return V("slicer", x, y, w, h, {"Values": [f]}, title=title)


def bar(x, y, w, h, cat: F, val: F | list, title, horizontal=True, sort_desc=True, series: F | None = None) -> V:
    vals = val if isinstance(val, list) else [val]
    roles = {"Category": [cat], "Y": vals}
    if series:
        roles["Series"] = [series]
    return V("clusteredBarChart" if horizontal else "clusteredColumnChart", x, y, w, h, roles, title,
             sort=(vals[0], "Descending") if sort_desc else (cat, "Ascending"))


def line(x, y, w, h, cat: F, vals: list[F], title) -> V:
    return V("lineChart", x, y, w, h, {"Category": [cat], "Y": vals}, title, sort=(cat, "Ascending"))


def table(x, y, w, h, fields: list[F], title, sort: tuple | None = None) -> V:
    return V("tableEx", x, y, w, h, {"Values": fields}, title, sort=sort)


DATA_NOTE = "Completed orders Jan 2017 – Aug 2018 · Aug 2018 is incomplete (data ends 21 Aug) · Source: Olist + CBI platform"
YEAR = c("Date", "Year")
YM = c("Date", "Year Month")

PAGES: list[Page] = [
    Page("executive", "Executive Summary", [
        *header("Executive Summary", DATA_NOTE),
        slicer(860, 8, YEAR, "Year"), slicer(1070, 8, c("Regions", "Region"), "Region"),
        *kpi_row([m("Orders", "Revenue"), m("Orders", "Order Count"), m("Orders", "Buying Customers"),
                  m("Orders", "Avg Order Value"), m("Orders", "Avg Review Score"), m("Orders", "Late Delivery %")]),
        line(20, 186, 760, 258, YM, [m("Orders", "Revenue")], "Revenue by month"),
        bar(792, 186, 468, 258, c("Regions", "Region"), m("Orders", "Revenue"), "Revenue by region"),
        bar(20, 456, 620, 256, c("Products", "Category"), m("Order Items", "Item Revenue"), "Top categories (product revenue)"),
        *kpi_row([m("Orders", "Repeat Customer %"), m("Orders", "Total Gross Profit"), m("Returns", "Return Rate %")],
                 y=456, h=120, x0=652, width=608),
        V("textbox", 652, 588, 608, 124, text=[
            ("How to read this report", 11, True),
            ("Revenue = item price + freight of completed orders. Gross profit and returns use synthetic cost/return "
             "data (marked 'synthetic'). Only ~3% of customers ever buy twice, so retention metrics are low by nature.", 9, False)]),
    ]),
    Page("sales", "Sales Trends", [
        *header("Sales Trends", "Growth, seasonality and buying patterns · " + DATA_NOTE),
        slicer(1070, 8, YEAR, "Year"),
        *kpi_row([m("Orders", "Revenue"), m("Orders", "Revenue YoY %"), m("Orders", "Product Revenue"),
                  m("Orders", "Total Gross Profit"), m("Orders", "Gross Margin %"), m("Orders", "Items Sold")]),
        line(20, 186, 760, 258, YM, [m("Orders", "Revenue"), m("Orders", "Revenue LY")], "Revenue vs same month last year"),
        V("pivotTable", 792, 186, 468, 258,
          {"Rows": [YM], "Values": [m("Orders", "Revenue"), m("Orders", "Order Count"),
                                    m("Orders", "Revenue MoM %"), m("Orders", "Revenue YoY %")]},
          "Monthly KPIs", sort=(YM, "Descending")),
        bar(20, 456, 400, 256, c("Date", "Weekday"), m("Orders", "Order Count"), "Orders by weekday",
            horizontal=False, sort_desc=False),
        bar(432, 456, 420, 256, c("Orders", "Purchase Hour"), m("Orders", "Order Count"), "Orders by hour of day",
            horizontal=False, sort_desc=False),
        bar(864, 456, 396, 256, c("Orders", "Payment Type"), m("Orders", "Revenue"), "Revenue by payment type"),
    ]),
    Page("products", "Products & Returns", [
        *header("Products & Returns", "Which categories and products drive revenue and returns · returns & cost are synthetic"),
        slicer(1070, 8, c("Products", "Category"), "Category"),
        *kpi_row([m("Order Items", "Units Sold"), m("Order Items", "Item Revenue"), m("Order Items", "Avg Price"),
                  m("Order Items", "Item Margin %"), m("Returns", "Returned Items"), m("Returns", "Return Rate %")]),
        bar(20, 186, 520, 526, c("Products", "Category"), m("Order Items", "Item Revenue"), "Product revenue by category"),
        table(552, 186, 708, 330, [c("Products", "Product Name"), c("Products", "Category"), m("Order Items", "Units Sold"),
                                   m("Order Items", "Item Revenue"), m("Order Items", "Item Margin %"),
                                   m("Returns", "Return Rate %")],
              "Products (sorted by revenue)", sort=(m("Order Items", "Item Revenue"), "Descending")),
        bar(552, 528, 708, 184, c("Returns", "Return Reason"), m("Returns", "Returned Items"), "Returns by reason (synthetic)"),
    ]),
    Page("regions", "Regions & Delivery", [
        *header("Regions & Delivery", "Where we sell and where delivery hurts customer satisfaction"),
        slicer(860, 8, YEAR, "Year"), slicer(1070, 8, c("Regions", "Region"), "Region"),
        *kpi_row([m("Orders", "Revenue"), m("Orders", "Avg Delivery Days"), m("Orders", "Late Delivery %"),
                  m("Orders", "Avg Review Score")]),
        bar(20, 186, 400, 526, c("Regions", "State"), m("Orders", "Revenue"), "Revenue by state"),
        table(432, 186, 828, 300, [c("Regions", "State"), c("Regions", "Region"), m("Orders", "Revenue"),
                                   m("Orders", "Order Count"), m("Orders", "Avg Order Value"),
                                   m("Orders", "Avg Delivery Days"), m("Orders", "Late Delivery %"),
                                   m("Orders", "Avg Review Score")],
              "State scorecard", sort=(m("Orders", "Revenue"), "Descending")),
        line(432, 498, 410, 214, YM, [m("Orders", "Late Delivery %")], "Late deliveries by month"),
        line(852, 498, 408, 214, YM, [m("Orders", "Avg Review Score")], "Average review score by month"),
    ]),
    Page("customers", "Customers & Segments", [
        *header("Customers & Segments", "RFM segments, K-Means clusters and predicted lifetime value (CLV)"),
        slicer(1070, 8, c("Regions", "Region"), "Region"),
        *kpi_row([m("Customers", "Customer Count"), m("Orders", "Repeat Customer %"), m("Customers", "Avg CLV 12m"),
                  m("Customers", "Total CLV 12m"), m("Customers", "Avg Prob Alive")]),
        V("donutChart", 20, 186, 400, 300, {"Category": [c("Customers", "RFM Segment")], "Y": [m("Customers", "Customer Count")]},
          "Customers by RFM segment"),
        bar(432, 186, 420, 300, c("Customers", "Cluster"), m("Customers", "Customer Count"), "Customers by cluster (K-Means)"),
        bar(864, 186, 396, 300, c("Customers", "CLV Tier"), m("Customers", "Total CLV 12m"), "Predicted 12-month value by CLV tier",
            horizontal=False, sort_desc=False),
        table(20, 498, 1240, 214, [c("Segment Profiles", "Cluster"), c("Segment Profiles", "Customers"),
                                   c("Segment Profiles", "Share of Customers"), c("Segment Profiles", "Share of Revenue"),
                                   c("Segment Profiles", "Avg Spend"), c("Segment Profiles", "Avg Review"),
                                   c("Segment Profiles", "Recommended Action")], "Segment profiles & recommended actions"),
    ]),
    Page("churn", "Churn Risk", [
        *header("Churn Risk", "Who is unlikely to buy again (next 180 days) · model ROC-AUC 0.60: use to prioritise, not to judge individuals"),
        slicer(860, 8, c("Customers", "Risk Band"), "Risk band"), slicer(1070, 8, c("Regions", "Region"), "Region"),
        *kpi_row([m("Customers", "High Risk Customers"), m("Customers", "Total Value at Risk"),
                  m("Customers", "Avg Repurchase Probability"), m("Customers", "Customer Count")]),
        bar(20, 186, 300, 250, c("Customers", "Risk Band"), m("Customers", "Customer Count"), "Customers by risk band",
            horizontal=False, sort_desc=False),
        bar(332, 186, 460, 250, c("Churn Drivers", "Feature"), s("Churn Drivers", "Importance"), "What drives the prediction (SHAP)"),
        bar(804, 186, 456, 250, c("Churn Deciles", "Decile"), [s("Churn Deciles", "Actual Repurchase Rate"),
                                                               s("Churn Deciles", "Predicted Repurchase Rate")],
            "Test: repurchase rate by model decile (1 = most likely)", horizontal=False, sort_desc=False),
        table(20, 448, 1240, 264, [c("Customers", "Customer Key"), c("Customers", "City"), c("Customers", "Risk Band"),
                                   c("Customers", "Churn Probability"), m("Customers", "Total Value at Risk"),
                                   c("Customers", "Churn Reason 1"), c("Customers", "Recommended Action")],
              "Customers to contact first (highest value at risk)", sort=(m("Customers", "Total Value at Risk"), "Descending")),
    ]),
    Page("forecasts", "Forecasts", [
        *header("Sales & Demand Forecasts", "Ensemble (Holt-Winters + seasonal naive) daily forecast to 30 Nov 2018 with 90% range · demand: multi-window moving average"),
        slicer(1070, 8, c("Demand Forecast", "Category"), "Category (demand)"),
        line(20, 80, 820, 300, c("Date", "Date"), [m("Sales Forecast", "Actual Revenue (daily)"), m("Sales Forecast", "Forecast Revenue"),
                                                   m("Sales Forecast", "Forecast Revenue Lower"), m("Sales Forecast", "Forecast Revenue Upper")],
             "Daily revenue: actual and forecast"),
        table(852, 80, 408, 300, [c("Monthly Forecast", "Month"), c("Monthly Forecast", "Metric"), c("Monthly Forecast", "Forecast"),
                                  c("Monthly Forecast", "Lower"), c("Monthly Forecast", "Upper"),
                                  c("Monthly Forecast", "YoY Growth")], "Monthly forecast"),
        line(20, 392, 820, 320, c("Date", "Date"), [m("Demand Forecast", "Actual Units"), m("Demand Forecast", "Forecast Units")],
             "Weekly units: actual and forecast (pick a category)"),
        table(852, 392, 408, 320, [c("Product Demand", "Product Name"), c("Product Demand", "Category"),
                                   c("Product Demand", "Units Next 13w")], "Products likely to have high demand",
              sort=(c("Product Demand", "Units Next 13w"), "Descending")),
    ]),
    Page("reviews", "Reviews & Sentiment", [
        *header("Reviews & Sentiment", "AI sentiment (XLM-RoBERTa tuned on our reviews) and complaint themes (embeddings + clustering, labelled by Gemini)"),
        slicer(860, 8, c("Review Topics", "Polarity"), "Theme type"), slicer(1070, 8, YEAR, "Year"),
        *kpi_row([m("Reviews", "Review Count"), m("Reviews", "Avg Review Stars"), m("Reviews", "Positive %"),
                  m("Reviews", "Negative %"), m("Reviews", "Sentiment/Stars Agreement %")]),
        bar(20, 186, 620, 300, c("Review Topics", "Topic"), m("Reviews", "Review Count"), "Review themes"),
        bar(652, 186, 608, 300, c("Reviews", "Stars"), m("Reviews", "Review Count"), "Reviews by stars and sentiment",
            horizontal=False, sort_desc=False, series=c("Reviews", "Sentiment")),
        table(20, 498, 1240, 214, [c("Category Insights", "Category"), c("Category Insights", "Avg Stars"),
                                   c("Category Insights", "Negative Share"), c("Category Insights", "Top Issues"),
                                   c("Category Insights", "Recommendation")], "What customers say per category (AI summary)"),
    ]),
    Page("web", "Web Funnel (synthetic)", [
        *header("Website Funnel (synthetic data)", "Olist has no web analytics; sessions were generated to demonstrate the funnel analysis"),
        slicer(1070, 8, YEAR, "Year"),
        *kpi_row([m("Web Sessions", "Total Sessions"), m("Web Sessions", "Add-to-Cart %"), m("Web Sessions", "Conversion %")]),
        bar(20, 186, 620, 260, c("Web Sessions", "Channel"), m("Web Sessions", "Conversion %"), "Conversion by channel"),
        bar(652, 186, 608, 260, c("Web Sessions", "Device"), m("Web Sessions", "Total Sessions"), "Sessions by device", horizontal=False),
        line(20, 458, 1240, 254, YM, [m("Web Sessions", "Total Sessions")], "Sessions by month"),
    ]),
    Page("models", "Model Quality", [
        *header("Model Quality", "Latest evaluation metrics of every model (ml.model_runs) · details in docs/*_findings.md"),
        table(20, 80, 720, 632, [c("Model Metrics", "Model"), c("Model Metrics", "Metric"), c("Model Metrics", "Value"),
                                 c("Model Metrics", "Trained On")], "Model metrics"),
        V("textbox", 752, 80, 508, 300, text=[
            ("Key results", 12, True),
            ("Churn: ROC-AUC 0.60; top 10% of scored customers contain 21% of those who came back (2.1x lift).", 10, False),
            ("Sales forecast: ensemble, 3-month total typically within ~7.5% (daily error 19%).", 10, False),
            ("Demand forecast: WAPE 28% (multi-window moving average beat Holt and LightGBM).", 10, False),
            ("Sentiment: tuned on our reviews, agrees with the stars on 87% of unseen reviews (75% before tuning).", 10, False),
            ("Recommender (driven by the last purchase): right product in top 10 for 9.0% of returning customers (4.2x the trending baseline).", 10, False)]),
        table(752, 392, 508, 320, [c("Trending Products", "Rank"), c("Trending Products", "Product Name"),
                                   c("Trending Products", "Category")], "Trending products (recommender fallback)",
              sort=(c("Trending Products", "Rank"), "Ascending")),
    ]),
]
